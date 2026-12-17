"""Curated text alternatives for figures (design D8).

`documents.yml` `text_alternatives` gives, for a page, a table that stands in
for a diagram the converter could only publish as an image plus OCR labels.
`apply_text_alternatives` rewrites the block list before the cut:

* the page's first image gets the caption as `alt`; its other image parts keep
  `alt=""` because they are pieces of one diagram;
* OCR'd headings on the page become paragraphs, so chart labels leave the
  outline;
* a synthetic `Table` block follows the page's last image, placed by the
  image's bottom edge so the cut keeps it on that page.

A page with no image block is `TextAlternativeUnmatched` (blocking). No new
asset is made. The alternative's words are extra, never lost, so recall and
image coverage are unchanged.
"""
import html as _html
import re

TYPE = "TextAlternative"
_HEADING_OPEN = re.compile(r"<h[1-6]\b[^>]*>", re.I)
_HEADING_CLOSE = re.compile(r"</h[1-6]>", re.I)


def _esc(text: str) -> str:
    return _html.escape(text, quote=False)


def alternative_table(alt: dict) -> str:
    head = "".join(f'<th scope="col">{_esc(c)}</th>' for c in alt["columns"])
    rows = "".join("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in row) + "</tr>"
                   for row in alt["rows"])
    return (f"<table><caption>{_esc(alt['caption'])}</caption>"
            f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>")


def _is_heading(block: dict) -> bool:
    return str(block.get("type", "")).replace("_", "").lower() in {
        "sectionheader", "title"}


def apply_text_alternatives(blocks: list, alternatives, page_count: int):
    """(new block list, [(error_type, message, context)])."""
    if not alternatives:
        return list(blocks), []
    out = list(blocks)
    errors = []
    for alt in sorted(alternatives, key=lambda a: a["page"]):
        page = alt["page"]
        if page > page_count:
            errors.append(("TextAlternativeUnmatched",
                           f"text_alternatives names page {page}, but the document has "
                           f"{page_count} pages.", {"page": page}))
            continue
        images = sorted(
            [(i, b) for i, b in enumerate(out)
             if int(b["page"]) == page and not b.get("furniture") and b.get("images")],
            key=lambda t: (float(t[1]["bbox"][1]), t[0]))
        if not images:
            errors.append(("TextAlternativeUnmatched",
                           f"text_alternatives for page {page} found no image block on that "
                           "page to attach to. Check the page number.", {"page": page}))
            continue
        for n, (i, b) in enumerate(images):
            out[i] = {**b, "alt_override": alt["caption"] if n == 0 else ""}
        for i, b in enumerate(out):
            if int(b["page"]) == page and not b.get("furniture") and b.get("ocr") and _is_heading(b) \
                    and not b.get("images"):
                text = _HEADING_CLOSE.sub("</p>", _HEADING_OPEN.sub("<p>", b.get("html") or ""))
                out[i] = {**b, "type": "Text", "level": None, "html": text}
        last = max(images, key=lambda t: float(t[1]["bbox"][3]))[1]
        x0, _top, x1, bottom = (float(v) for v in last["bbox"])
        out.append({"id": f"text-alternative-p{page:03d}", "page": page,
                    "bbox": [x0, bottom, x1, bottom + 0.01], "type": "Table",
                    "html": alternative_table(alt), "images": [], "ocr": False,
                    "furniture": False, "level": None})
    return out, errors
