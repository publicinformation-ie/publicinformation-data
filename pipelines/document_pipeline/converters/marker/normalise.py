"""Normalise Marker's JSON-renderer output to the common block schema.

Stdlib only: imported by marker/worker.py (inside the Marker venv) and by the tests
(main env). It must never import marker.

Input is the dict form of Marker's `JSONOutput`: a `Document -> Page -> block` tree
(see design D2, Spike S1). `metadata` is `rendered.metadata`; its
`page_stats[].text_extraction_method` ("pdftext" or "surya") is how Marker records
whether a page's text came from the PDF text layer or from OCR. Marker's JSON blocks
carry no per-block extraction method, so a block's `ocr` is its page's.
"""

from __future__ import annotations

import base64
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (  # noqa: E402
    MARKER_FURNITURE_TYPES,
    Unpositioned,
    image_ext,
    round_bbox,
    safe_image_name,
)

_PAGE_ID = re.compile(r"^/page/(\d+)/")
_CONTENT_REF = re.compile(r"""<content-ref\s+src=(['"])(.*?)\1\s*>\s*</content-ref>""", re.DOTALL)
_LIST_WRAP = re.compile(r"^\s*<p block-type='ListGroup'>(.*)</p>\s*$", re.DOTALL)
_HEADING = re.compile(r"<h([1-6])[\s>]")


def _index(block: dict, into: dict[str, dict]) -> None:
    block_id = block.get("id")
    if block_id:
        into[block_id] = block
    for child in block.get("children") or []:
        _index(child, into)


def _resolve(block: dict, by_id: dict[str, dict], seen: tuple[str, ...] = ()) -> str:
    """Block html with every content-ref replaced by the referenced block's resolved html.

    A ref to a block not in the tree is dropped (S1: one Table starts with a ref to a
    Reference that is not part of the tree).
    """
    html = block.get("html") or ""

    def sub(match: re.Match[str]) -> str:
        ref = match.group(2)
        child = by_id.get(ref)
        if child is None or ref in seen:
            return ""
        return _resolve(child, by_id, (*seen, block.get("id", ""), ref))

    html = _CONTENT_REF.sub(sub, html)
    wrapped = _LIST_WRAP.match(html)
    if wrapped:
        html = wrapped.group(1)
    return html


def _collect_images(block: dict, into: dict[str, str]) -> None:
    for key, value in (block.get("images") or {}).items():
        into[key] = value
    for child in block.get("children") or []:
        _collect_images(child, into)


def _bbox(value: Any, what: str) -> list[float]:
    if (
        not isinstance(value, list)
        or len(value) != 4
        or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    ):
        raise Unpositioned(f"{what}: missing or malformed bbox")
    return [float(v) for v in value]


def normalise(
    document: dict,
    metadata: dict,
    page_sizes: list[tuple[float, float]] | None = None,
) -> tuple[dict, dict[str, bytes]]:
    """Return ({"page_count", "pages", "blocks"}, {"images/<name>.<ext>": bytes}).

    page_sizes: exact PDF page size in points per page (index 0 = page 1). Marker's page
    box is the mediabox ceilinged to whole points; when it differs, bboxes are rescaled
    to the exact size. Raises Unpositioned when a page or block lacks a page number or
    bbox, before anything is returned.
    """
    by_id: dict[str, dict] = {}
    _index(document, by_id)
    ocr_by_page: dict[int, bool] = {}
    for stat in (metadata or {}).get("page_stats") or []:
        ocr_by_page[int(stat["page_id"]) + 1] = stat.get("text_extraction_method") == "surya"

    pages_out: list[dict] = []
    blocks_out: list[dict] = []
    images_out: dict[str, bytes] = {}
    seen_pages: set[int] = set()

    for page in document.get("children") or []:
        if page.get("block_type") != "Page":
            raise Unpositioned(f"unexpected top-level block {page.get('block_type')!r}")
        match = _PAGE_ID.match(page.get("id") or "")
        if not match:
            raise Unpositioned(f"page without page number: id={page.get('id')!r}")
        number = int(match.group(1)) + 1  # Marker ids are zero-based
        if number in seen_pages:
            raise Unpositioned(f"duplicate page {number}")
        seen_pages.add(number)
        page_box = _bbox(page.get("bbox"), f"page {number}")
        box_w, box_h = page_box[2] - page_box[0], page_box[3] - page_box[1]
        if box_w <= 0 or box_h <= 0:
            raise Unpositioned(f"page {number}: empty page box")
        if page_sizes is not None and number - 1 < len(page_sizes):
            width, height = page_sizes[number - 1]
        else:
            width, height = box_w, box_h
        sx, sy = width / box_w, height / box_h
        if number not in ocr_by_page:
            raise ValueError(f"page {number}: no page_stats entry in Marker metadata")
        ocr = ocr_by_page[number]
        pages_out.append(
            {"page": number, "width": round(width, 2), "height": round(height, 2), "ocr": ocr}
        )

        for block in page.get("children") or []:
            block_id = block.get("id")
            if not block_id:
                raise Unpositioned(f"page {number}: block without id")
            id_match = _PAGE_ID.match(block_id)
            if not id_match or int(id_match.group(1)) + 1 != number:
                raise Unpositioned(f"{block_id}: page number does not match its page")
            x0, y0, x1, y1 = _bbox(block.get("bbox"), block_id)
            bbox = round_bbox([x0 * sx, y0 * sy, x1 * sx, y1 * sy])
            block_type = block.get("block_type") or ""
            furniture = block_type in MARKER_FURNITURE_TYPES
            html = _resolve(block, by_id)
            if furniture:
                html = ""
            raw_images: dict[str, str] = {}
            _collect_images(block, raw_images)
            refs: list[str] = []
            for image_id in raw_images:
                data = base64.b64decode(raw_images[image_id])
                rel = f"images/{safe_image_name(image_id)}.{image_ext(data)}"
                images_out[rel] = data
                refs.append(rel)
            heading = _HEADING.search(html) if block_type == "SectionHeader" else None
            blocks_out.append(
                {
                    "id": block_id,
                    "page": number,
                    "bbox": bbox,
                    "type": block_type,
                    "html": html,
                    "images": refs,
                    "ocr": ocr,
                    "furniture": furniture,
                    "level": int(heading.group(1)) if heading else None,
                }
            )

    return {"page_count": len(pages_out), "pages": pages_out, "blocks": blocks_out}, images_out
