"""Text recall guard (design D8, task 5.4).

Reference = the PDF text layer from `extract_pages` (the document's own text,
not our reflow). Furniture exclusion has two sources:

1. A reference span is dropped when its centre lies inside (margin-expanded) the
   bbox of a converter furniture block (page header/footer) on the same page.
   That is the converter's own judgement of running heads, applied to the PDF's
   own spans.
2. A span is also dropped when it belongs to a *repeated margin line*: a line
   wholly inside the top or bottom band of the page whose text (digits removed,
   casefolded) repeats on at least three pages of the same document at a
   consistent height. This catches running heads and footers a converter drops
   without flagging them as furniture, which would otherwise be scored as text
   loss on every page. The rule is deterministic and derived from the document's
   own text layer, not from a guess about the converter.

Unflagged text anywhere else that the converter drops still counts as loss.
Words are compared as a multiset after casefold, ligature repair, end-of-line
de-hyphenation and punctuation stripping.
"""
import re
from collections import Counter, defaultdict
from html.parser import HTMLParser

_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi",
              "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
_WORD = re.compile(r"[^\W_]+")
_HYPHEN_EOL = re.compile(r"(?<=\w)[-­‐]\s*\n\s*(?=\w)")
_SPAN_GAP_PT = 1.0


def normalise_words(text: str) -> list:
    for lig, plain in _LIGATURES.items():
        text = text.replace(lig, plain)
    text = _HYPHEN_EOL.sub("", text)
    return _WORD.findall(text.casefold())


def _inside(span_bbox, boxes, margin: float) -> bool:
    cx = (span_bbox[0] + span_bbox[2]) / 2
    cy = (span_bbox[1] + span_bbox[3]) / 2
    return any(b[0] - margin <= cx <= b[2] + margin and b[1] - margin <= cy <= b[3] + margin
               for b in boxes)


def reference_text(spans: list, furniture_boxes: list, margin: float = 3.0) -> str:
    """Text-layer text of a page in span order, furniture spans removed, one
    line per (block, line) so end-of-line hyphens can be joined."""
    kept = [s for s in spans if not _inside(s["bbox"], furniture_boxes, margin)]
    kept.sort(key=lambda s: (s.get("block", 0), s.get("line", 0), s.get("span", 0)))
    out, prev = [], None
    for s in kept:
        key = (s.get("block", 0), s.get("line", 0))
        text = s["text"]
        if prev is None:
            pass
        elif key != prev[0]:
            out.append("\n")
        elif not (out and (out[-1][-1:].isspace() or text[:1].isspace())) \
                and s["bbox"][0] - prev[1] > _SPAN_GAP_PT:
            out.append(" ")
        out.append(text)
        prev = (key, s["bbox"][2])
    return "".join(out)


def margin_furniture_boxes(pages: dict, *, band_share: float = 0.15,
                           min_pages: int = 3, y_tolerance: float = 12.0) -> dict:
    """Bounding boxes of repeated running heads/footers, per page.

    A line counts when it sits wholly inside the top or bottom `band_share` of
    its page, its text (digits removed, casefolded) appears on at least
    `min_pages` pages of the document, and its height varies by no more than
    `y_tolerance` between those pages. Digits are removed so a printed page
    number does not defeat the match; a line that is only a number matches the
    same way. Deterministic: it uses nothing but the document's text layer.
    """
    if not pages:
        return {}
    height = max(round(p.get("height") or 0, 1) for p in pages.values())
    if height <= 0:
        return {}
    seen: dict = defaultdict(lambda: {"pages": set(), "y0": [], "boxes": []})
    for number, page in pages.items():
        lines: dict = defaultdict(list)
        for span in page.get("spans") or []:
            lines[(span.get("block", 0), span.get("line", 0))].append(span)
        for spans in lines.values():
            y0 = min(s["bbox"][1] for s in spans)
            y1 = max(s["bbox"][3] for s in spans)
            if y1 <= band_share * height:
                side = "top"
            elif y0 >= height * (1 - band_share):
                side = "bottom"
            else:
                continue
            spans.sort(key=lambda s: s["bbox"][0])
            text = " ".join(s["text"] for s in spans)
            key = (side, re.sub(r"\d+", " ", text.casefold()).strip() or "<number>")
            entry = seen[key]
            entry["pages"].add(number)
            entry["y0"].append(y0)
            entry["boxes"].append((number, [s["bbox"] for s in spans]))
    out: dict = defaultdict(list)
    for entry in seen.values():
        ys = entry["y0"]
        if len(entry["pages"]) < min_pages or (max(ys) - min(ys)) > y_tolerance:
            continue
        for number, boxes in entry["boxes"]:
            out[number].extend(boxes)
    return dict(out)


class _Pages(HTMLParser):
    """Text of each top-level element, keyed by its `data-page`."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.page = None
        self.by_page: dict = {}
        self._void = {"br", "img"}

    def handle_starttag(self, tag, attrs):
        if tag == "br" and self.page is not None:
            self.by_page.setdefault(self.page, []).append(" ")
        if self.depth == 0:
            page = dict(attrs).get("data-page")
            self.page = int(page) if page and page.isdigit() else None
        if tag not in self._void:
            self.depth += 1

    def handle_endtag(self, tag):
        if tag not in self._void:
            self.depth = max(0, self.depth - 1)
            if tag not in {"em", "strong", "sub", "sup"} and self.page is not None:
                self.by_page.setdefault(self.page, []).append(" ")   # block boundary

    def handle_data(self, data):
        if self.page is not None and self.depth > 0:
            self.by_page.setdefault(self.page, []).append(data)


def published_text_by_page(rendered_html: list) -> dict:
    parser = _Pages()
    for html in rendered_html:
        parser.feed(html)
    parser.close()
    return {p: "".join(parts) for p, parts in parser.by_page.items()}


def page_recall(reference: str, published: str, *, min_words: int,
                max_missing: int) -> dict | None:
    """`{recall, reference_words, missing}` or None when the reference has
    fewer than `min_words` words (too little to judge)."""
    ref_list = normalise_words(reference)
    if len(ref_list) < min_words:
        return None
    ref, pub = Counter(ref_list), Counter(normalise_words(published))
    found = sum((ref & pub).values())
    lost = ref - pub
    seen, missing = set(), []
    for w in ref_list:          # first-appearance order
        if w in lost and w not in seen:
            seen.add(w)
            missing.append(w)
    return {"recall": found / len(ref_list), "reference_words": len(ref_list),
            "missing": missing[:max_missing]}
