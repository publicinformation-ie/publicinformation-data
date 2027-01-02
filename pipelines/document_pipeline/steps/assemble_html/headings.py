"""Curated repairs of converter text, checked against the PDF text layer.

Opt-in per page (override.json `restore_heading_pages`): the text is the PDF's
own text layer inside the converter's box, never a guess. An empty box stays
empty."""
import re
from html import escape


def _inside(span: dict, box: list) -> bool:
    x0, y0, x1, y1 = span["bbox"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return box[0] <= cx <= box[2] and box[1] <= cy <= box[3]


def restore_empty_headings(blocks: list, text_pages: dict, pages: set) -> tuple:
    """(blocks, [(page, text)]) with empty SectionHeader blocks on `pages` filled."""
    out, restored = [], []
    for block in blocks:
        page = int(block["page"])
        if page in pages and block["type"] == "SectionHeader" and not block.get("html"):
            text = " ".join("".join(
                s["text"] for s in text_pages.get(page, []) if _inside(s, block["bbox"])
            ).split())
            if text:
                block = {**block, "html": f"<h4>{escape(text, quote=False)}</h4>"}
                restored.append((page, text))
        out.append(block)
    return out, restored


def _in_layer(replacement: str, layer: str) -> bool:
    """Every word of `replacement`, ignoring its markup, is in the text layer."""
    return all(word in layer for word in re.sub(r"<[^>]+>", " ", replacement).split())


def apply_ocr_corrections(blocks: list, text_pages: dict, corrections: list,
                          literal_newlines: bool = False) -> tuple:
    """(blocks, unused corrections) with curated OCR misreadings put right.

    A correction {page, from, to} replaces the whole word `from` in that page's
    blocks, and only when `to` is in the page's text layer. `literal_newlines`
    turns the two characters backslash-n, which OCR writes into cells, into a
    space."""
    out, used = [], set()
    for block in blocks:
        html = block.get("html") or ""
        if literal_newlines:
            html = html.replace("\\n", " ")
        page = int(block["page"])
        layer = " ".join(s["text"] for s in text_pages.get(page, []))
        for i, fix in enumerate(corrections):
            if int(fix["page"]) != page or not _in_layer(fix["to"], layer):
                continue
            html, n = re.subn(rf"(?<![\w]){re.escape(fix['from'])}(?![\w])",
                              lambda _, to=fix["to"]: to, html)
            if n:
                used.add(i)
        out.append(block if html == (block.get("html") or "") else {**block, "html": html})
    return out, [f for i, f in enumerate(corrections) if i not in used]
