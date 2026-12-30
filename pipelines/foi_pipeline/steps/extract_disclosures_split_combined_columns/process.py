#!/usr/bin/env python3
"""Split combined date+description columns into two separate columns.

Some disclosure logs use a single "Date and Details of Request Received" column
that contains both the date and the request description in a single cell, separated
by a space (after normalize_disclosure_cells converts PDF newlines to spaces).
This step splits such columns before extract_disclosures_normalize_rows runs, so
the description is not destroyed by date normalisation.
"""
import argparse
import datetime
import re
import sys
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import append_errors, read_json, write_json, write_status, IncrementalWriter
from lib.column_map import COMBINED_DATE_HEADERS, is_repeated_header_row
from lib.requester_type_map import canonicalize_requester_type
from lib.text_utils import normalize_header
from steps.extract_disclosures_canonicalize.column_map import canonicalize_header

STEP_NAME = "extract_disclosures_split_combined_columns"

# Replacement headers used when splitting. Both are already recognised synonyms
# in column_map.py: "Date Received" → date_received, "Request Details" → request_description.
_DATE_HEADER = "Date Received"
_DESC_HEADER = "Request Details"

# Matches a date prefix at the start of the string followed by a space and description text.
# Group 1: the date portion. Group 2: the description portion.
_SPLIT_RE = re.compile(
    r'^('
    r'\d{4}-\d{1,2}-\d{1,2}'                                                         # ISO YYYY-MM-DD
    r'|\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{4}'  # DD[ord] Month YYYY
    r'|\d{1,2}/\d{1,2}/\d{2,4}'                                                       # DD/MM/YYYY
    r'|\d{1,2}-\d{1,2}-\d{2,4}'                                                       # DD-MM-YYYY
    r'|\d{1,2}\.\d{1,2}\.\d{2,4}'                                                     # DD.MM.YYYY
    r')\s+(\S.*)',
    re.IGNORECASE | re.DOTALL,
)

# Matches: <asterisk?><date> <refID>   e.g. "06/07/2022 19447" or "*02/01/2018 9559"
_DATE_REFID_RE = re.compile(
    r'^\*?(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})\s+(\d{4,6})$'
)

# Matches: <refID> <date>   e.g. "7190 19/01/2017"
_REFID_DATE_RE = re.compile(
    r'^(\d{4,6})\s+(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})$'
)

# Matches a pure FOI reference ID (4–6 digits, optional leading asterisk)
_PURE_REFID_RE = re.compile(r'^\*?(\d{4,6})$')

# Replacement header used when inserting the extracted reference ID column.
# "FOI Reference Number" is already a synonym for foi_reference_id in column_map.py.
_REFID_HEADER = "FOI Reference Number"

# Two values run together in one column. A header is either printed like that or
# assigned by header_overrides.json to the files that need the split.
# header -> (pattern for the whole cell, the two replacement headers)
_JOINED_COLUMNS = {
    "date and reference": (
        re.compile(r'(\d{1,2}/\d{1,2}/\d{4})\s+(FOI/\d{4}/\d+)'),
        (_DATE_HEADER, _REFID_HEADER)),
    "reference and requester type": (
        re.compile(r'(FOI[ -]\d{3})\s+(\S.*)', re.DOTALL),
        (_REFID_HEADER, "Requester Type")),
    # The outcome, then usually the date it was sent: "Full disclosure, 20/11/2024".
    # Every cell matches, so a row with no date keeps its outcome.
    "decision & response date": (
        re.compile(r'(.*?)(?:,\s*(?:informed\s+)?(\d{1,2}/\d{1,2}/\d{4}))?\s*,?', re.DOTALL),
        ("Decision", "Decision Date")),
    # Printed as two headings but extracted as one column.
    # "Refused 10/04/2018. No Records Exist." Every cell matches; a note after the date
    # is not one of the fields.
    "decision & date": (
        re.compile(r'(.*?)(?:\s+(?:on\s+)?(\d{1,2}/\d{1,2}/\d{2,4})\b.*|\.?\s*)', re.DOTALL),
        ("Decision", "Decision Date")),
    "decisiondate category": (
        re.compile(r'(\d{2}/\d{2}/\d{4})\s+(\S.*)'),
        ("Decision Date", "Requester Type")),
}

# Canonical names for date columns — split detection applies only to these.
# 44287 is 1 April 2021 in a spreadsheet.
_DAY_NUMBER_RE = re.compile(r"4\d{4}")
_DATE_CANONICALS = frozenset({"date_received", "decision_date"})


def _column_has_embedded_refids(rows: list, col_idx: int, header_row_idx: int) -> bool:
    """Return True if any data-row cell in this column is a pure FOI reference ID."""
    cells = [str(r[col_idx]).strip() for r in rows[header_row_idx + 1:]
             if r and col_idx < len(r) and r[col_idx]]
    if cells and all(_DAY_NUMBER_RE.fullmatch(c) for c in cells):
        return False  # spreadsheet dates, read by extract_disclosures_normalize_rows
    for row in rows[header_row_idx + 1:]:
        if not row or col_idx >= len(row):
            continue
        cell = row[col_idx]
        if cell and isinstance(cell, str) and _PURE_REFID_RE.match(cell.strip()):
            return True
    return False


def split_cell(cell) -> tuple:
    """Split a combined date+description cell into (date_text, description_text).

    Returns (cell, None) when no description prefix is found (pure date or non-string).
    """
    if not isinstance(cell, str):
        return (cell, None)
    if not cell:
        return (cell, None)
    m = _SPLIT_RE.match(cell.strip())
    if m:
        return (m.group(1).strip(), m.group(2).strip() or None)
    return (cell, None)


def split_refid_date_cell(cell) -> tuple:
    """Split a cell that mixes a FOI reference ID with a date.

    Returns (refid, date_str). Either element may be None.

    Handles the patterns found in DSP multi-sub-column date headers:
      - pure date:         "18/01/2017"         → (None,    "18/01/2017")
      - pure refID:        "7191"                → ("7191",  None)
      - refID then date:   "7190 19/01/2017"     → ("7190",  "19/01/2017")
      - date then refID:   "06/07/2022 19447"    → ("19447", "06/07/2022")
      - asterisk-prefixed: "*02/01/2018 9559"    → ("9559",  "02/01/2018")
      - asterisk+refID:    "*9557"               → ("9557",  None)
    """
    if not isinstance(cell, str) or not cell.strip():
        return (None, None)
    value = cell.strip()

    m = _DATE_REFID_RE.match(value)
    if m:
        return (m.group(2), m.group(1))

    m = _REFID_DATE_RE.match(value)
    if m:
        return (m.group(1), m.group(2))

    m = _PURE_REFID_RE.match(value)
    if m:
        return (m.group(1), None)

    # Pure date or unrecognised — leave unchanged
    return (None, value)


def _split_requester(text: str) -> tuple:
    """Split 'Member of the Public Number of Parking Fines' after the requester type."""
    words = text.split()
    for n in range(len(words), 0, -1):
        if canonicalize_requester_type(" ".join(words[:n])):
            return " ".join(words[:n]), " ".join(words[n:]) or None
    return text, None


def split_joined_columns(item: dict) -> tuple:
    """Split the columns named in _JOINED_COLUMNS. Returns (item, errors).

    A row whose cell does not match is a header reprint or a torn row. Its other
    cells cannot be trusted either, so it is emptied (keeping row numbers) and
    logged unless it is a header.
    """
    rows, idx = item["rows"], item["header_row_idx"]
    errors = []
    for col, header in enumerate(rows[idx]):
        spec = _JOINED_COLUMNS.get(normalize_header(str(header or "")))
        if not spec:
            continue
        pattern, names = spec
        new_rows = [list(r or []) for r in rows]
        new_rows[idx][col:col + 1] = names
        for i in range(idx + 1, len(new_rows)):
            row = new_rows[i]
            m = pattern.fullmatch(str(row[col] or "").strip()) if col < len(row) else None
            if m:
                row[col:col + 1] = m.groups()
                if names[1] == "Requester Type" and row[col + 2] in (None, ""):
                    row[col + 1:col + 3] = _split_requester(row[col + 1])
                continue
            new_rows[i] = []
            if sum(c not in (None, "") for c in row) > 2 and not is_repeated_header_row(row):
                errors.append({
                    "error_type": "UnsplittableRow",
                    "error_message": f"Cell does not hold '{header}'; row skipped",
                    "context": {"file_url": item["file_url"],
                                "public_body_id": item.get("public_body_id"),
                                "original_row_index": i, "row_preview": row[:8]},
                })
        return {**item, "rows": new_rows}, errors
    return item, errors


# Logs that print their dates as six digits, DDMMYY ("290123" under "Date Request
# Received"), which would otherwise be taken for reference numbers.
_MU = "https://www.maynoothuniversity.ie/sites/default/files/assets/document/FOI%20Disclosure%20Log%20"
DDMMYY_DATE_LOGS = frozenset({_MU + "2021.pdf", _MU + "ANONYMISED%20311224_0.pdf"})


def _read_ddmmyy(value):
    """'290123' -> '2023-01-29'; anything that is not a real six-digit date is kept."""
    m = re.fullmatch(r"(\d\d)(\d\d)(\d\d)", str(value or "").strip())
    if not m:
        return value
    try:
        return datetime.date(2000 + int(m[3]), int(m[2]), int(m[1])).isoformat()
    except ValueError:
        return value


def read_ddmmyy_dates(item: dict) -> dict:
    rows, idx = item["rows"], item["header_row_idx"]
    columns = [i for i, h in enumerate(rows[idx])
               if h and canonicalize_header(str(h)) in _DATE_CANONICALS]
    new_rows = [[_read_ddmmyy(c) if i in columns and n > idx else c for i, c in enumerate(row)]
                if row else row for n, row in enumerate(rows)]
    return {**item, "rows": new_rows}


def split_file(item: dict) -> tuple:
    """Split combined date+description columns in one file record.

    Returns (updated_item, errors). Returns (item, []) unchanged if no combined
    column is found or if the item has no rows/header.
    """
    rows = item.get("rows")
    header_row_idx = item.get("header_row_idx")
    if rows is None or header_row_idx is None or header_row_idx >= len(rows):
        return item, []
    if item.get("file_type") == "html":
        return item, []  # each HTML cell sits under the column the page gave it

    if item.get("file_url") in DDMMYY_DATE_LOGS:
        item = read_ddmmyy_dates(item)
        rows = item["rows"]

    original = item
    item, errors = split_joined_columns(item)
    if item is not original:
        return item, errors

    headers = rows[header_row_idx]

    # Find indices of combined columns. Process right-to-left so inserting a new
    # column at index N doesn't shift the position of columns at index < N.
    combined_indices = [
        i for i, h in enumerate(headers)
        if h and normalize_header(str(h)) in COMBINED_DATE_HEADERS
    ]

    new_rows = [list(r) if r is not None else r for r in rows]
    header_row = new_rows[header_row_idx]
    if header_row is None:
        return item, []

    for col_idx in reversed(combined_indices):
        # Replace combined header with two separate headers
        header_row[col_idx] = _DATE_HEADER
        header_row.insert(col_idx + 1, _DESC_HEADER)

        # Split each data row
        for row_idx in range(header_row_idx + 1, len(new_rows)):
            row = new_rows[row_idx]
            if not row:
                continue
            cell = row[col_idx] if col_idx < len(row) else None
            date_text, desc_text = split_cell(cell)
            if col_idx < len(row):
                row[col_idx] = date_text
                row.insert(col_idx + 1, desc_text)

    # --- Detect and split date columns that contain embedded FOI reference IDs ---
    # Some PDFs use a two-sub-column layout (RefID | Date) under a single "Date of Request"
    # header. The PDF extractor collapses these into one column, producing cells like
    # "7190 19/01/2017", "7191" (pure refID), "19447" (pure refID), or "06/07/2022 19447".
    refid_indices = [
        i for i, h in enumerate(header_row)
        if h and canonicalize_header(str(h)) in _DATE_CANONICALS
        and item.get("file_url") not in DDMMYY_DATE_LOGS
        and _column_has_embedded_refids(new_rows, i, header_row_idx)
    ]

    if not combined_indices and not refid_indices:
        return item, []  # the input, or the copy whose DDMMYY dates were read

    for col_idx in reversed(refid_indices):
        # Insert new FOI Reference Number header after the date column
        header_row.insert(col_idx + 1, _REFID_HEADER)

        for row_idx in range(header_row_idx + 1, len(new_rows)):
            row = new_rows[row_idx]
            if not row:
                continue
            cell = row[col_idx] if col_idx < len(row) else None
            refid, date_str = split_refid_date_cell(cell)
            if col_idx < len(row):
                row[col_idx] = date_str
                row.insert(col_idx + 1, refid)
            else:
                row.insert(col_idx + 1, None)

    return {**item, "rows": new_rows}, []


def process(input_data, step_dir, writer) -> int:
    """Split every unprocessed file. Returns the number of files changed."""
    write_json(Path(step_dir) / "errors.json", [])
    splits_count = 0
    for item in input_data.get("results", []):
        if writer.is_processed(item.get("file_url")):
            continue
        updated_item, errors = split_file(item)
        if updated_item is not item:
            splits_count += 1
        # Before the record: an unsaved file is redone and logs them again.
        append_errors(step_dir, errors, sanitize=False)
        writer.append([updated_item])
    return splits_count


def main():
    parser = argparse.ArgumentParser(
        description="Split combined date+description columns into two separate columns"
    )
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)
    override_path = step_dir / "override.json"

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    input_data = filter_by_public_body(input_data, args.public_body)

    writer = IncrementalWriter(
        output_path, STEP_NAME, key_field="file_url", force=args.force,
        override_path=override_path,
        upstream_dirty_path=Path(args.input).parent / "dirty_ids.json",
        target_public_body=args.public_body,
        input_path=args.input,
    )

    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    splits_count = process(input_data, step_dir, writer)
    count = writer.finalize()
    write_status(step_dir, count)

    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path} ({splits_count} file(s) had columns split)")


if __name__ == "__main__":
    main()
