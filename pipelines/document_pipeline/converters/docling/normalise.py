"""Normalise a DoclingDocument JSON to the common block schema.

Stdlib only: imported by docling/worker.py (inside the Docling venv) and by the tests
(main env). It must never import docling.

Docling's JSON carries no html, so html is built here from the item tree: text labels
to <p>/<hN>/<pre>, list groups to <ul>/<ol>, table cells to a <table> with spans.

Coordinates: every bbox in the cached JSON has coord_origin BOTTOMLEFT (y up, `t` > `b`).
They are flipped to the top-left frame using the page height. Page sizes in the JSON
are the exact PDF sizes in points, so no rescale is needed.

OCR: the serialised DoclingDocument does not record which cells were OCR'd (`from_ocr`
lives on the in-memory TextCell only). The worker reads it from the conversion result
and passes the set of OCR'd pages as `ocr_pages`; when that is None every page is
reported `ocr: false` because nothing is known.
"""

from __future__ import annotations

import base64
import html as htmllib
import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (  # noqa: E402
    DOCLING_FURNITURE_LABELS,
    Unpositioned,
    image_ext,
    round_bbox,
    safe_image_name,
)

_COLLECTIONS = ("texts", "tables", "pictures", "groups", "key_value_items", "form_items")
_LIST_LABELS = {"list", "ordered_list"}
_DATA_URI = re.compile(r"^data:[^;,]*;base64,(.*)$", re.DOTALL)


def _esc(text: str) -> str:
    return htmllib.escape(text or "", quote=False)


def _item(doc: dict, ref: str) -> dict:
    match = re.fullmatch(r"#/(\w+)/(\d+)", ref)
    if not match or match.group(1) not in _COLLECTIONS:
        raise ValueError(f"unsupported reference {ref!r}")
    return doc[match.group(1)][int(match.group(2))]


def _page_height(doc: dict, page: int) -> float:
    entry = (doc.get("pages") or {}).get(str(page))
    if not entry:
        raise Unpositioned(f"page {page} has no size")
    return float(entry["size"]["height"])


def _flip(doc: dict, prov: dict, what: str) -> tuple[int, list[float]]:
    page = prov.get("page_no")
    box = prov.get("bbox")
    if not isinstance(page, int) or not isinstance(box, dict):
        raise Unpositioned(f"{what}: missing page or bbox")
    try:
        left, right = float(box["l"]), float(box["r"])
        top, bottom = float(box["t"]), float(box["b"])
    except (KeyError, TypeError, ValueError):
        raise Unpositioned(f"{what}: malformed bbox") from None
    if box.get("coord_origin") == "BOTTOMLEFT":
        height = _page_height(doc, page)
        y0, y1 = height - top, height - bottom
    else:
        y0, y1 = top, bottom
    return page, [min(left, right), min(y0, y1), max(left, right), max(y0, y1)]


def _union(boxes: list[list[float]]) -> list[float]:
    return [
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    ]


def _provs(doc: dict, item: dict, what: str) -> dict[int, list[list[float]]]:
    """Item bboxes grouped by page, in provenance order."""
    out: dict[int, list[list[float]]] = {}
    for prov in item.get("prov") or []:
        page, box = _flip(doc, prov, what)
        out.setdefault(page, []).append(box)
    if not out:
        raise Unpositioned(f"{what}: no provenance (page/bbox)")
    return out


def _text_html(item: dict, text: str) -> tuple[str, int | None]:
    label = item.get("label")
    if label == "title":
        return f"<h1>{_esc(text)}</h1>", 1
    if label == "section_header":
        level = min(int(item.get("level") or 1) + 1, 6)  # docling level 1 -> <h2>
        return f"<h{level}>{_esc(text)}</h{level}>", level
    if label == "code":
        return f"<pre>{_esc(text)}</pre>", None
    if label == "list_item":
        return f"<ul><li>{_esc(text)}</li></ul>", None
    return f"<p>{_esc(text)}</p>", None


def _table_html(item: dict) -> str:
    data = item.get("data") or {}
    rows: dict[int, list[dict]] = {}
    for cell in data.get("table_cells") or []:
        rows.setdefault(int(cell["start_row_offset_idx"]), []).append(cell)
    parts = ["<table><tbody>"]
    for row in sorted(rows):
        parts.append("<tr>")
        for cell in sorted(rows[row], key=lambda c: int(c["start_col_offset_idx"])):
            tag = "th" if cell.get("column_header") or cell.get("row_header") else "td"
            attrs = ""
            if int(cell.get("row_span") or 1) > 1:
                attrs += f' rowspan="{int(cell["row_span"])}"'
            if int(cell.get("col_span") or 1) > 1:
                attrs += f' colspan="{int(cell["col_span"])}"'
            parts.append(f"<{tag}{attrs}>{_esc(cell.get('text', ''))}</{tag}>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def _captions(doc: dict, item: dict) -> str:
    out = []
    for ref in item.get("captions") or []:
        caption = _item(doc, ref["$ref"])
        out.append(f"<p>{_esc(caption.get('text', ''))}</p>")
    return "".join(out)


def _list_html(doc: dict, group: dict, pages: set[int] | None) -> tuple[str, list[tuple[int, list[float]]]]:
    """<ul>/<ol> for a list group restricted to `pages`, plus the items' (page, bbox)."""
    ordered = group.get("label") == "ordered_list" or any(
        _item(doc, c["$ref"]).get("enumerated") for c in group.get("children") or []
    )
    tag = "ol" if ordered else "ul"
    parts = [f"<{tag}>"]
    boxes: list[tuple[int, list[float]]] = []
    for child in group.get("children") or []:
        node = _item(doc, child["$ref"])
        if node.get("label") in _LIST_LABELS:
            inner, inner_boxes = _list_html(doc, node, pages)
            parts.append(inner)
            boxes.extend(inner_boxes)
            continue
        for page, page_boxes in _provs(doc, node, child["$ref"]).items():
            if pages is not None and page not in pages:
                continue
            parts.append(f"<li>{_esc(node.get('text', ''))}</li>")
            boxes.extend((page, b) for b in page_boxes)
            break
    parts.append(f"</{tag}>")
    return "".join(parts), boxes


def _group_pages(doc: dict, group: dict) -> list[int]:
    pages: list[int] = []
    for child in group.get("children") or []:
        node = _item(doc, child["$ref"])
        found = (
            _group_pages(doc, node)
            if node.get("label") in _LIST_LABELS
            else list(_provs(doc, node, child["$ref"]))
        )
        for page in found:
            if page not in pages:
                pages.append(page)
    return pages


def _read_image(
    item: dict, read_image: Callable[[str], bytes]
) -> bytes | None:
    image = item.get("image") or {}
    uri = image.get("uri")
    if not uri:
        return None
    match = _DATA_URI.match(uri)
    if match:
        return base64.b64decode(match.group(1))
    return read_image(uri)


def normalise(
    doc: dict,
    read_image: Callable[[str], bytes],
    ocr_pages: Iterable[int] | None = None,
) -> tuple[dict, dict[str, bytes]]:
    """Return ({"page_count", "pages", "blocks"}, {"images/<name>.<ext>": bytes}).

    read_image: loads a picture's `image.uri` (relative to the JSON file) as bytes.
    ocr_pages: 1-based pages the worker found OCR cells on, or None if unknown.
    Raises Unpositioned when an emitted item lacks a page number or bbox.
    """
    ocr_set = set(ocr_pages) if ocr_pages is not None else set()
    page_numbers = sorted(int(k) for k in (doc.get("pages") or {}))
    pages_out = []
    for number in page_numbers:
        size = doc["pages"][str(number)]["size"]
        pages_out.append(
            {
                "page": number,
                "width": round(float(size["width"]), 2),
                "height": round(float(size["height"]), 2),
                "ocr": number in ocr_set,
            }
        )

    blocks: list[dict] = []
    images: dict[str, bytes] = {}

    def emit(block_id: str, page: int, bbox: list[float], block_type: str, html: str,
             furniture: bool, level: int | None, image_bytes: bytes | None = None) -> None:
        refs: list[str] = []
        if image_bytes is not None:
            rel = f"images/{safe_image_name(block_id)}.{image_ext(image_bytes)}"
            images[rel] = image_bytes
            refs.append(rel)
        blocks.append(
            {
                "id": block_id,
                "page": page,
                "bbox": round_bbox(bbox),
                "type": block_type,
                "html": "" if furniture else html,
                "images": refs,
                "ocr": page in ocr_set,
                "furniture": furniture,
                "level": level,
            }
        )

    def walk(ref: str, in_furniture: bool) -> None:
        item = _item(doc, ref)
        label = item.get("label") or ""
        furniture = (
            in_furniture
            or label in DOCLING_FURNITURE_LABELS
            or item.get("content_layer") == "furniture"
        )
        if ref.startswith("#/groups/"):
            if label in _LIST_LABELS:
                pages = _group_pages(doc, item)
                if not pages:
                    raise Unpositioned(f"{ref}: list group without positioned items")
                for page in pages:
                    html, boxes = _list_html(doc, item, {page})
                    emit(
                        ref if len(pages) == 1 else f"{ref}@{page}",
                        page,
                        _union([b for _, b in boxes]),
                        label,
                        html,
                        furniture,
                        None,
                    )
            else:  # plain container: its children are the top-level blocks
                for child in item.get("children") or []:
                    walk(child["$ref"], furniture)
            return
        by_page = _provs(doc, item, ref)
        if ref.startswith("#/tables/"):
            page = next(iter(by_page))
            emit(ref, page, _union(by_page[page]), label,
                 _captions(doc, item) + _table_html(item), furniture, None)
        elif ref.startswith("#/pictures/"):
            page = next(iter(by_page))
            emit(ref, page, _union(by_page[page]), label, _captions(doc, item), furniture,
                 None, _read_image(item, read_image))
        else:
            text = item.get("text", "")
            span_pages = list(by_page)
            for page in span_pages:
                provs = [p for p in item["prov"] if p.get("page_no") == page]
                piece = text
                if len(span_pages) > 1 and provs and provs[0].get("charspan"):
                    # one block per page: slice the text by each provenance's charspan
                    piece = " ".join(
                        text[p["charspan"][0]:p["charspan"][1]].strip() for p in provs
                    )
                html, level = _text_html(item, piece)
                emit(ref if len(span_pages) == 1 else f"{ref}@{page}", page,
                     _union(by_page[page]), label, html, furniture, level)

    for child in (doc.get("body") or {}).get("children") or []:
        walk(child["$ref"], False)
    for child in (doc.get("furniture") or {}).get("children") or []:
        walk(child["$ref"], True)

    return {"page_count": len(pages_out), "pages": pages_out, "blocks": blocks}, images
