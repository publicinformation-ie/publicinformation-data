"""Document-specific parser for the Climate Action Plan 2026/2027 "Further
Actions" tables.

The plan prints one two-column `Action Number | Action` table per sector in
its chapters (pages 51-52, 65-66, 76-78, 83-84, 93-94 and 106-107). The rows
wrap across several text lines, section headings span both columns, and the
table continues on headerless pages. `clean_text`'s table reflow turns each
wrapped line into its own row with shifting column positions, so the generic
`extract_table` cannot rebuild one action per code.

This module re-reads the source PDF with PyMuPDF word coordinates (pdfplumber's
word extractor splits a few justified glyph pairs like "Incentivise" here).
It is activated only for documents whose documents.yml entry sets
`table_format: cap-further-actions`.

Contract: `extract_cap_further_actions(pdf_path, doc_slug) -> (actions, errors)`
where each action dict has the generic extract_actions shape and `columns`
carries `Action Number` as printed (the `resolve_action_identity` step parses
that reference into the stable identity and checks its edition year) and
`Reference Font`, the PostScript font name of the printed reference. The font
is the evidence for a curated `annex_marker_font` (bold or heavier references
mark actions that also appear in the Annex).

Three table layouts print this table:
  * the CAP26/27 layout: no ruled lines, the reference sits on the first
    text line of its row;
  * the CAP25 layout: ruled rows, the reference is centred vertically in a
    row whose text wraps over several lines, so text lines can print above the
    line that holds the reference;
  * the CAP24 layout: ruled rows, and the reference may carry a printed flag
    (`TR/24/1(TF)`, `TR/24/4 (TF)`).
When ruled rows exist, every text line is assigned to the row (band between
two horizontal rules) that holds it. Pages without rules keep the line order.
"""
import re
from collections import namedtuple
from datetime import datetime, timezone

import pymupdf

from lib.date_parse import structured_fields
from lib.text_utils import normalize_text

STEP_NAME = "extract_actions"
Word = namedtuple("Word", "text x0 x1 top bottom")

_LINE_TOLERANCE = 2.0       # words within this vertical gap share a line
_COLUMN_TOLERANCE = 0.5     # slack around the header's Action-column left edge
# A printed flag may follow the reference (`TR/24/1(TF)`, `TR/24/4 (TF)`,
# `TR/24/17 TF`, `(NR)`, `*`, `**`). It stays in the printed reference;
# `action_references.parse_reference` removes it from the identity.
_FLAG = r"(?:\(\s*(?:TF|NR)\s*\)|TF|\*{1,2})"
_CODE_RE = re.compile(
    r"^[A-Z]{2}/\d{2}/\s*\d+(?:/[A-Z]|[A-Z])?(?:\s*" + _FLAG + r")?$")
_RULE_TOLERANCE = 1.0       # a stroke this flat is a horizontal rule
_MIN_ROW_HEIGHT = 8.0       # two rules closer than this are one rule
_ALLOWED_HEADER = ["action", "number", "action"]


def _error(error_type: str, message: str, context: dict) -> dict:
    return {"step": STEP_NAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error_type": error_type, "error_message": message,
            "context": context}


def _norm(value) -> str:
    return normalize_text(value, file_type="pdf")


def group_lines(words) -> list:
    """Group words into text lines by `top`, each sorted left-to-right."""
    lines = []
    for word in sorted(words, key=lambda w: (round(w.top, 1), w.x0)):
        if lines and abs(word.top - lines[-1][0]) <= _LINE_TOLERANCE:
            lines[-1][1].append(word)
        else:
            lines.append((word.top, [word]))
    return [tuple(sorted(line, key=lambda w: w.x0)) for _, line in lines]


def header_action_x0(line):
    """Left edge of the Action column if `line` is the table header, else None."""
    names = [normalize_text(w.text, file_type="pdf", for_header=True) for w in line]
    if names == _ALLOWED_HEADER:
        return float(line[2].x0)
    return None


def column_rule_x(page, ref_word, action_x0: float):
    """The x of the vertical rule between the reference and the Action column,
    or None. Used when the header text does not mark the column edge."""
    best = None
    for drawing in page.get_drawings():
        for item in drawing["items"]:
            if item[0] != "l":
                continue
            p1, p2 = item[1], item[2]
            if abs(p1.x - p2.x) > _RULE_TOLERANCE:
                continue
            if (ref_word.x1 < p1.x < action_x0
                    and min(p1.y, p2.y) <= ref_word.bottom + 80
                    and max(p1.y, p2.y) >= ref_word.top):
                best = float(p1.x) if best is None else max(best, float(p1.x))
    return best


def find_header(lines, page=None):
    """`(last_header_line_index, action_x0, ref_x0)` for the first table
    header on the page, else None.

    The header prints either as one line (`Action Number | Action`) or, when
    the narrow Number cell wraps, as two (`Action | Action` above `Number`,
    CAP24 layout). Both name the same two columns; the second layout's
    `Number` word sits under the first `Action`. There the second `Action` is
    centred in its cell, so the column edge is the vertical rule left of it
    when the page draws one."""
    for index, line in enumerate(lines):
        x0 = header_action_x0(line)
        if x0 is not None:
            return index, x0, float(line[0].x0)
        names = [normalize_text(w.text, file_type="pdf", for_header=True)
                 for w in line]
        if names == ["action", "action"] and index + 1 < len(lines):
            below = lines[index + 1]
            below_names = [normalize_text(w.text, file_type="pdf", for_header=True)
                           for w in below]
            if (below_names == ["number"]
                    and abs(below[0].x0 - line[0].x0) <= _COLUMN_TOLERANCE * 4):
                action_x0 = float(line[1].x0)
                rule = (column_rule_x(page, line[0], action_x0)
                        if page is not None else None)
                if rule is not None:
                    action_x0 = rule + 1.0
                return index + 1, action_x0, float(line[0].x0)
    return None


def is_page_footer(line, page_height: float) -> bool:
    text = " ".join(w.text for w in line).strip()
    return text.isdigit() and min(w.top for w in line) > float(page_height) * 0.85


def classify_line(line, action_x0: float) -> tuple:
    """Return `(kind, left_text, right_text)` for one line inside a table.

    `kind` is:
      * `action` — a row whose left column prints an action reference; the
        right column (if non-empty) starts its action text;
      * `heading` — a section heading (or other left-column text that is not
        an action reference), which ends the current action and is skipped;
      * `continuation` — a wrapped line wholly inside the Action column, which
        continues the current action.
    """
    ordered = sorted(line, key=lambda w: w.x0)
    boundary = action_x0 - _COLUMN_TOLERANCE
    if ordered[0].x0 < boundary:
        left_words = [w for w in ordered if w.x0 < boundary]
        right_words = [w for w in ordered if w.x0 >= boundary]
        left = _norm(" ".join(w.text for w in left_words))
        right = _norm(" ".join(w.text for w in right_words))
        if _CODE_RE.match(left):
            return "action", left, right
        return "heading", left, right
    return "continuation", "", _norm(" ".join(w.text for w in ordered))


def join_action_lines(parts) -> str:
    """Join wrapped lines, healing a hyphenated word split across a line break."""
    text = ""
    for raw in parts:
        part = _norm(raw)
        if not part:
            continue
        if not text:
            text = part
        elif text.endswith("-"):
            text += part
        else:
            text += " " + part
    return text


def _page_continues_table(lines, action_x0: float, page_height: float) -> bool:
    """A headerless page continues the table if it has an action row or opens
    with a line in the Action column (a continuation of the previous row)."""
    content = [line for line in lines
               if line and not is_page_footer(line, page_height)]
    if not content:
        return False
    if any(classify_line(line, action_x0)[0] == "action" for line in content):
        return True
    return content[0][0].x0 >= action_x0 - _COLUMN_TOLERANCE


def page_spans(page) -> list:
    """`(x0, top, x1, bottom, font)` for every text span on the page."""
    spans = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                x0, top, x1, bottom = span["bbox"]
                spans.append((float(x0), float(top), float(x1), float(bottom),
                              span["font"]))
    return spans


def font_of(spans, word):
    """The font of the span that holds the middle of `word`, else None."""
    cx, cy = (word.x0 + word.x1) / 2, (word.top + word.bottom) / 2
    for x0, top, x1, bottom, font in spans:
        if x0 <= cx <= x1 and top <= cy <= bottom:
            return font
    return None


def row_edges(page, ref_x0: float, action_x0: float) -> list:
    """Sorted y positions of the horizontal rules that cross the reference or
    the Action column: the borders of the table's rows. Empty when the page
    draws none (the CAP26/27 layout)."""
    found = []
    for drawing in page.get_drawings():
        for item in drawing["items"]:
            if item[0] != "l":
                continue
            p1, p2 = item[1], item[2]
            if abs(p1.y - p2.y) > _RULE_TOLERANCE:
                continue
            lo, hi = sorted((p1.x, p2.x))
            if any(lo <= x + _COLUMN_TOLERANCE and hi >= x - _COLUMN_TOLERANCE
                   for x in (ref_x0, action_x0)):
                found.append(float(p1.y))
    edges = []
    for y in sorted(found):
        if not edges or y - edges[-1] >= _MIN_ROW_HEIGHT:
            edges.append(y)
    return edges


def band_of(edges: list, line) -> int | None:
    """Index of the row (between two rules) that holds the line, else None."""
    middle = (min(w.top for w in line) + max(w.bottom for w in line)) / 2
    for index in range(len(edges) - 1):
        if edges[index] <= middle < edges[index + 1]:
            return index
    return None


def group_by_band(lines, edges) -> list:
    """Split a page's lines into groups: the lines of one ruled row together,
    every line outside the ruled rows alone. Without rules every line is its
    own group, so the line-by-line reading is unchanged."""
    if len(edges) < 2:
        return [[line] for line in lines]
    groups, last = [], object()
    for line in lines:
        band = band_of(edges, line)
        if band is not None and band == last:
            groups[-1].append(line)
        else:
            groups.append([line])
        last = band
    return groups


def extract_cap_further_actions(pdf_path, doc_slug):
    """Extract every row of the plan's Further Actions tables from the PDF.

    Returns `(actions, errors)`. Rows with no recoverable action text are
    logged as `CapActionTextMissing` and skipped, never emitted empty."""
    errors = []
    found_header = False
    active_x0 = None
    active_ref_x0 = None
    current = None
    raw_actions = []

    with pymupdf.open(str(pdf_path)) as pdf:
        for page in pdf:
            page_number = page.number + 1
            page_words = [Word(text, float(x0), float(x1), float(top), float(bottom))
                          for x0, top, x1, bottom, text, _block, _line, _word
                          in page.get_text("words")]
            lines = group_lines(page_words)
            page_height = float(page.rect.height)
            header = find_header(lines, page)

            if header is not None:
                header_index, header_x0, header_ref_x0 = header
                found_header = True
                active_x0 = header_x0
                active_ref_x0 = header_ref_x0
                current = None
                page_lines = lines[header_index + 1:]
            elif (active_x0 is not None
                  and _page_continues_table(lines, active_x0, page_height)):
                page_lines = lines
            else:
                active_x0 = None
                current = None
                continue

            page_lines = [line for line in page_lines
                          if line and not is_page_footer(line, page_height)]
            edges = row_edges(page, active_ref_x0, active_x0)
            spans = None  # read lazily: only pages with action rows need fonts

            def start_action(line, left, right, parts):
                nonlocal spans
                if spans is None:
                    spans = page_spans(page)
                boundary = active_x0 - _COLUMN_TOLERANCE
                ref_word = min((w for w in line if w.x0 < boundary),
                               key=lambda w: w.x0)
                return {"number": left, "page": page_number, "parts": parts,
                        "font": font_of(spans, ref_word)}

            for group in group_by_band(page_lines, edges):
                kinds = [classify_line(line, active_x0) for line in group]
                actions_in_group = [i for i, k in enumerate(kinds) if k[0] == "action"]
                if (len(group) > 1 and len(actions_in_group) == 1
                        and all(k[0] in ("action", "continuation") for k in kinds)):
                    # One ruled row: its reference may sit on any of its
                    # lines (centred vertically), so its text is every line.
                    at = actions_in_group[0]
                    parts = [right for _kind, _left, right in kinds if right]
                    current = start_action(group[at], kinds[at][1], kinds[at][2], parts)
                    raw_actions.append(current)
                    continue
                for line, (kind, left, right) in zip(group, kinds):
                    if kind == "action":
                        current = start_action(line, left, right,
                                               [right] if right else [])
                        raw_actions.append(current)
                    elif kind == "heading":
                        current = None
                    elif kind == "continuation":
                        if current is None:
                            errors.append(_error(
                                "CapContinuationWithoutAction",
                                "Continuation text in the Action column has no "
                                "preceding action row; skipped.",
                                {"doc_slug": doc_slug, "page": page_number,
                                 "text": right}))
                        elif right:
                            current["parts"].append(right)

    if not found_header:
        errors.append(_error(
            "CapHeaderNotFound",
            "No 'Action Number | Action' table header found in the PDF.",
            {"doc_slug": doc_slug}))
        return [], errors

    actions = []
    row_counter = {}
    for item in raw_actions:
        page = item["page"]
        text = join_action_lines(item["parts"])
        if not text:
            errors.append(_error(
                "CapActionTextMissing",
                "Action row has no recoverable Action-column text; skipped.",
                {"doc_slug": doc_slug, "page": page, "reference": item["number"]}))
            continue
        row_counter[page] = row_counter.get(page, 0) + 1
        actions.append({
            "action_id": f"p{page:03d}-t01-r{row_counter[page]:02d}",
            "action": text,
            "raw_date": "",
            **structured_fields(None),
            "source_page": page,
            "source_table": 0,
            "columns": {"Action Number": item["number"],
                        "Reference Font": item["font"]},
        })
    return actions, errors
