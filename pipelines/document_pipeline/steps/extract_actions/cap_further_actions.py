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
that reference into the stable identity and checks its edition year).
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
_CODE_RE = re.compile(r"^[A-Z]{2}/\d{2}/\s*\d+(?:/[A-Z]|[A-Z])?$")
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


def extract_cap_further_actions(pdf_path, doc_slug):
    """Extract every row of the plan's Further Actions tables from the PDF.

    Returns `(actions, errors)`. Rows with no recoverable action text are
    logged as `CapActionTextMissing` and skipped, never emitted empty."""
    errors = []
    found_header = False
    active_x0 = None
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
            header_index = None
            header_x0 = None
            for index, line in enumerate(lines):
                x0 = header_action_x0(line)
                if x0 is not None:
                    header_index, header_x0 = index, x0
                    break

            if header_index is not None:
                found_header = True
                active_x0 = header_x0
                current = None
                page_lines = lines[header_index + 1:]
            elif (active_x0 is not None
                  and _page_continues_table(lines, active_x0, page_height)):
                page_lines = lines
            else:
                active_x0 = None
                current = None
                continue

            for line in page_lines:
                if not line or is_page_footer(line, page_height):
                    continue
                kind, left, right = classify_line(line, active_x0)
                if kind == "action":
                    current = {"number": left, "page": page_number,
                               "parts": [right] if right else []}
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
            "columns": {"Action Number": item["number"]},
        })
    return actions, errors
