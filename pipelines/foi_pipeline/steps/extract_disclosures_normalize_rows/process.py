#!/usr/bin/env python3
"""Normalize date values in disclosure rows to ISO 8601 format."""
import argparse
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from dateutil.parser import parse as dateutil_parse

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import read_json, write_json, write_status, IncrementalWriter, append_errors
from lib.column_map import canonicalize_header, is_repeated_header_row
from lib.status_map import canonicalize_status

STEP_NAME = "extract_disclosures_normalize_rows"

# Date column canonical names
DATE_COLUMNS = frozenset({"date_received", "decision_date"})

# Regex patterns for known date formats (ordered by specificity)
# Each pattern returns (year, month, day) groups
_DATE_PATTERNS = [
    # ISO 8601: YYYY-MM-DD
    (re.compile(r'^(\d{4})-(\d{1,2})-(\d{1,2})$'), True),
    
    # Short year formats: DD-Mon-YY, DD-Mon-YYYY, or DD-Mon- YY (stray space before year,
    # seen in Louth/Limerick PDF extraction)
    (re.compile(r'^(\d{1,2})-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[-\s]+(\d{2,4})$', re.IGNORECASE), True),
    
    # DD.MM.YYYY or D.M.YYYY
    (re.compile(r'^(\d{1,2})\.(\d{1,2})\.(\d{2,4})$'), False),
    
    # DD-MM-YYYY or D-M-YYYY
    (re.compile(r'^(\d{1,2})-(\d{1,2})-(\d{2,4})$'), False),
    
    # DD/MM/YYYY or D/M/YYYY
    (re.compile(r'^(\d{1,2})/(\d{1,2})/(\d{2,4})$'), False),
    
    # Month DD, YYYY (e.g., "February 01, 2023")
    (re.compile(r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{1,2}),\s*(\d{4})$', re.IGNORECASE), True),
    
    # DD Month YYYY (e.g., "01 February 2023" or "1 Feb 2023")
    (re.compile(r'^(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{4})$', re.IGNORECASE), True),
    
    # Ordinal formats: "14th July 2016", "1st January 2020", "21stSeptember 2016" (no space)
    (re.compile(r'^(\d{1,2})(st|nd|rd|th)?\s*(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{4})$', re.IGNORECASE), True),

    # DD.MM.'YY (apostrophe-abbreviated year, e.g. "23.02.'18")
    # Accepts ASCII apostrophe (U+0027) or Unicode right single quotation mark (U+2019, common PDF/OCR artifact)
    (re.compile(r"^(\d{1,2})\.(\d{2})\.['’](\d{2})$"), False),
]

# Matches a date at the start of a string that has trailing non-date content.
# Ordered longest-match first. The pattern intentionally has no $ anchor.
_LEADING_DATE_RE = re.compile(
    r'^('
    r'\d{4}-\d{1,2}-\d{1,2}'                                                            # ISO YYYY-MM-DD
    r'|\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{4}'  # DD[ord] Month YYYY
    r'|\d{1,2}/\d{1,2}/\d{2,4}'                                                         # DD/MM/YYYY
    r'|\d{1,2}-\d{1,2}-\d{2,4}'                                                         # DD-MM-YYYY
    r'|\d{1,2}\.\d{1,2}\.\d{2,4}'                                                       # DD.MM.YYYY
    r')\s+\S',                                                                           # followed by space + more content
    re.IGNORECASE,
)

# Strip LaTeX-style superscript ordinal markup: '6^{th} June 2023' -> '6th June 2023'
_SUPERSCRIPT_ORDINAL_RE = re.compile(r'\^\{(st|nd|rd|th)\}', re.IGNORECASE)

# Matches a date anywhere in a string (same alternation as _LEADING_DATE_RE but with
# no required trailing content). Used to pull the first date out of a labelled or
# multi-part value ('Ext to 13/06/2018', '(a) 01 April 2026 (b) 02 April 2026').
_YEAR_FIRST_RE = re.compile(r'(\d{4})[./](\d{1,2})[./](\d{1,2})')

_EMBEDDED_DATE_RE = re.compile(
    r'(?<!\d)('
    r'\d{4}-\d{1,2}-\d{1,2}'                                                            # ISO YYYY-MM-DD
    r'|\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{4}'  # DD[ord] Month YYYY
    r'|\d{1,2}/\d{1,2}/\d{2,4}'                                                         # DD/MM/YYYY
    r'|\d{1,2}-\d{1,2}-\d{2,4}'                                                         # DD-MM-YYYY
    r'|\d{1,2}\.\d{1,2}\.\d{2,4}'                                                       # DD.MM.YYYY
    r')',
    re.IGNORECASE,
)

# Two dates that differ in year, month and day; see normalize_date_value.
_PARSE_DEFAULTS = (datetime(2000, 1, 1), datetime(2004, 2, 2))

_MONTH_MAP = {
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
    'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
}

# Values in date columns that are intentionally non-dates (headers, status words, etc.)
SKIP_DATE_VALUES = frozenset({
    'n/a', 'na', 'null', 'none', '', '-', '---',
    'date received', 'date', 'received', 'decision date',
    'decision', 'date issued', 'date of request',
    'part granted', 'granted', 'refused', 'full granted',
    'pending', 'withdrawn', 'transferred',
    # Repeating page-header values from DSP multi-page PDFs
    'date of reply', 'reference no', 'reference no.',
    'a', 'b', 'c', 'd', 'e',
    # DSP 2023-q4 page-break header
    'category of requester date received',
    # DSP 2017 col-1 fragments from page-break rows with non-standard column alignment
    # ('Category of Requester', 'Member of the Public' split across cells)
    'category of', 'requester', 'member of the', 'public',
    # DSP 2017 col-6 section-header rows (long strings caught by length guard too)
    'summary of 2017 foi requests',
    # Decision-status labels that appear in date columns in DSP files
    'decision made',
    # Irish-language and bilingual column header values that leak into date cells
    # via repeated page-header rows in multi-page PDFs (Fingal, DLR, CRU, etc.)
    'dáta',                                    # Irish "Date" (standalone)
    'dáta fála',                               # Irish "Date Received"
    'dáta athbhreithniú',                      # Irish "Date of Review"
    'dáta eisiúna litir an chinnidh',          # Irish "Date of Issue of Decision Letter"
    'dáta a fuarthas/date received',           # bilingual date-received header
    'dáta a fuarthas/ date received',          # no-space variant
    'dáta a fuarthas /date receive d',         # OCR line-break artefact
    'eisiúna/date',                            # bilingual decision-date header fragment
    'eisiúna/date inmheánach/internal',        # combined bilingual header fragment
    'inmheánach/internal',                     # bilingual "Internal" (IR column)
    'inmheánach/ir decision',                  # bilingual IR decision header
    'athbhreithniú',                           # Irish "Review" (review_status header)
    'athbhreithniú sent',
    'sent athbhreithniú',
    'cineál',                                  # Irish "Type" (requester_type header)
    'cinneadh',                                # Irish "Decision" (decision_status header)
    'cinneadh/decision',                       # bilingual decision header
    'cinneadh eisithe/decision made',          # bilingual decision-date header
    'cinneadh eisithe/dec ision made',         # OCR line-break artefact
})


def _parse_month(month_str: str) -> int:
    """Convert month string to integer (1-12)."""
    return _MONTH_MAP[month_str[:3].lower()]


def normalize_date_value(raw_value: Optional[str]) -> Optional[str]:
    """Normalize a single date string to ISO 8601 format (YYYY-MM-DD).
    
    Args:
        raw_value: The raw date value to normalize. Can be None or empty string.
        
    Returns:
        ISO 8601 formatted date string (YYYY-MM-DD), or None if unparseable.
        
    Algorithm:
        1. Return None for None, empty string, or whitespace-only values
        2. Try regex patterns for known formats
        3. Fall back to dateutil.parser with dayfirst=True (Irish convention)
        4. Validate parsed date: year between 1900 and 2100
        5. Return ISO 8601 string
    """
    if raw_value is None:
        return None
    
    if not isinstance(raw_value, str):
        raw_value = str(raw_value)

    # Strip whitespace; some PDFs print U+2010/U+2011 for a hyphen
    value = raw_value.replace('\u2010', '-').replace('\u2011', '-').strip()

    # Return None for empty strings
    if not value:
        return None

    # Strip leading footnote/asterisk markers (e.g. "*02/01/2018 9557")
    if value.startswith('*'):
        value = value.lstrip('*').strip()
        if not value:
            return None

    if value.lower() in SKIP_DATE_VALUES:
        return None

    # Values longer than 60 characters cannot be dates — skip silently
    if len(value) > 60:
        return None

    # Values with no digits cannot be dates (catches header leaks, descriptive text)
    if not re.search(r'\d', value):
        return None

    # A hyphen typed beside another separator ("6/1-/2021") stands where a digit
    # should be. Reading it as a date would invent the month.
    if re.search(r'\d(-[/.]|[/.]-)\d', value):
        return None

    # Strip LaTeX-style superscript ordinal markup so '6^{th} June 2023' reaches the
    # ordinal date pattern as '6th June 2023'.
    value = _SUPERSCRIPT_ORDINAL_RE.sub(r'\1', value)

    # Year first with dots or slashes: '2025.07.02'
    m = _YEAR_FIRST_RE.fullmatch(value)
    if m:
        value = '-'.join(m.groups())

    # If the value starts with a recognisable date prefix followed by extra content,
    # extract just the leading date. Otherwise fall back to the first date embedded
    # anywhere in the string (labelled dates like 'Ext to 13/06/2018' and multi-part
    # values like '(a) 01 April 2026 (b) 02 April 2026').
    m = _LEADING_DATE_RE.match(value)
    if m:
        value = m.group(1).strip()
    else:
        em = _EMBEDDED_DATE_RE.search(value)
        if em:
            value = em.group(1).strip()

    # Try regex patterns first
    for pattern, is_iso_order in _DATE_PATTERNS:
        match = pattern.match(value)
        if match:
            try:
                groups = match.groups()
                if is_iso_order:
                    if pattern == _DATE_PATTERNS[0][0]:
                        # ISO format: YYYY-MM-DD
                        year, month, day = int(groups[0]), int(groups[1]), int(groups[2])
                    elif pattern == _DATE_PATTERNS[1][0]:
                        # DD-Mon-YY or DD-Mon-YYYY
                        day = int(groups[0])
                        month = _parse_month(groups[1])
                        year_str = groups[2]
                        year = int(year_str) if len(year_str) == 4 else _two_digit_year(year_str)
                    elif pattern == _DATE_PATTERNS[5][0]:
                        # Month DD, YYYY: groups = (month_name, day, year)
                        month = _parse_month(groups[0])
                        day = int(groups[1])
                        year = int(groups[2])
                    elif pattern == _DATE_PATTERNS[6][0]:
                        # DD Month YYYY: groups = (day, month_name, year)
                        day = int(groups[0])
                        month = _parse_month(groups[1])
                        year = int(groups[2])
                    elif pattern == _DATE_PATTERNS[7][0]:
                        # Ordinal DDth Month YYYY: groups = (day, suffix, month_name, year)
                        day = int(groups[0])
                        month = _parse_month(groups[2])
                        year = int(groups[3])
                    else:
                        continue
                else:
                    # DD/MM/YYYY order (Irish standard)
                    if len(groups) == 3:
                        if pattern == _DATE_PATTERNS[2][0]:
                            # DD.MM.YYYY
                            day, month, year_str = int(groups[0]), int(groups[1]), groups[2]
                        elif pattern == _DATE_PATTERNS[3][0]:
                            # DD-MM-YYYY
                            day, month, year_str = int(groups[0]), int(groups[1]), groups[2]
                        elif pattern == _DATE_PATTERNS[4][0]:
                            # DD/MM/YYYY; if month > 12 and day ≤ 12, assume MM/DD/YYYY (US)
                            day, month, year_str = int(groups[0]), int(groups[1]), groups[2]
                            if month > 12 and day <= 12:
                                day, month = month, day
                        elif pattern == _DATE_PATTERNS[8][0]:
                            # DD.MM.'YY (apostrophe abbreviated year)
                            day, month, year_str = int(groups[0]), int(groups[1]), groups[2]
                        else:
                            continue
                        year = int(year_str) if len(year_str) == 4 else _two_digit_year(year_str)
                    else:
                        continue
                
                # Validate date components
                if not _is_valid_date(year, month, day):
                    return None
                
                return f"{year:04d}-{month:02d}-{day:02d}"
            except (ValueError, KeyError, IndexError):
                continue
    
    # Fall back to dateutil.parser with Irish date convention (DD/MM/YYYY)
    try:
        # dateutil fills missing parts from its default date (today, unless told
        # otherwise). Parse against two defaults: if they disagree, the value has no
        # full date ("Jan 2025", "09-May") and must not be completed by guesswork.
        parsed, check = (
            dateutil_parse(value, dayfirst=True, default=default) for default in _PARSE_DEFAULTS
        )
        if parsed.date() != check.date():
            return None
        year = parsed.year
        month = parsed.month
        day = parsed.day
        
        # Validate year range
        if year < 1900 or year > 2100:
            return None
        
        return f"{year:04d}-{month:02d}-{day:02d}"
    except (ValueError, OverflowError, TypeError):
        return None


def _two_digit_year(year_str: str) -> int:
    """Convert 2-digit year to 4-digit year using Irish convention.
    
    00-29 -> 2000-2029
    30-99 -> 1930-1999
    """
    year = int(year_str)
    if year >= 0 and year <= 29:
        return 2000 + year
    elif year >= 30 and year <= 99:
        return 1900 + year
    return year


def _is_valid_date(year: int, month: int, day: int) -> bool:
    if year < 1900 or year > 2100:
        return False
    try:
        datetime(year, month, day)
        return True
    except ValueError:
        return False


def is_date_column(header: Optional[str]) -> bool:
    """Determine if a column header represents a date field.
    
    Args:
        header: The column header string to check.
        
    Returns:
        True if the header maps to a canonical date column, False otherwise.
    """
    if header is None:
        return False
    canonical = canonicalize_header(header)
    return canonical in DATE_COLUMNS


# "Withdrawn 06/06/2024": the status slid into the date column beside it
_STATUS_THEN_DATE_RE = re.compile(r'([A-Za-z][A-Za-z -]*?)\s+(\d{1,2}/\d{1,2}/\d{4})')


def _return_status_to_its_column(row: list, date_col: int, status_col: Optional[int]) -> None:
    """Move a status found in front of a date back to an empty status cell."""
    if status_col is None or row[status_col] not in (None, "") or date_col >= len(row):
        return
    m = _STATUS_THEN_DATE_RE.fullmatch(str(row[date_col] or "").strip())
    if m and canonicalize_status(m.group(1)):
        row[status_col], row[date_col] = m.groups()


_SLASH_DATE_RE = re.compile(r'\s*(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?!\d)')
_MIN_MONTH_FIRST = 3
_DAY_NUMBER_RE = re.compile(r'4\d{4}')
_DAY_NUMBER_EPOCH = datetime(1899, 12, 30)


def _date_cells(rows: list, header_row_idx: int, col: int) -> list[str]:
    return [str(r[col]).strip() for r in rows[header_row_idx + 1:]
            if r and col < len(r) and r[col] not in (None, "") and not is_repeated_header_row(r)]


def _month_first_year_lengths(cells: list[str]) -> set[int]:
    """The kinds of date (2 or 4-digit year) a file's own dates show to be month first.

    One file can hold both orders: Bord Iascaigh Mhara 2023 has 28/02/2023 and 8/21/23.

    '2/28/2019' can only be 28 February. Several such dates and none that can only
    be day first settle how the file's ambiguous dates ('1/2/2019') are read.
    """
    dates = [m for m in map(_SLASH_DATE_RE.match, cells) if m]
    out = set()
    for length in (2, 4):
        pairs = [(int(m[1]), int(m[2])) for m in dates if len(m[3]) == length]
        if (sum(second > 12 for _, second in pairs) >= _MIN_MONTH_FIRST
                and not any(first > 12 for first, _ in pairs)):
            out.add(length)
    return out


def _day_first(value, month_first: set[int]):
    """Rewrite a month-first date day first, the order normalize_date_value reads."""
    m = _SLASH_DATE_RE.match(value) if isinstance(value, str) else None
    if not m or len(m[3]) not in month_first:
        return value
    return f"{m[2]}/{m[1]}/{m[3]}{value[m.end():]}"


def _is_day_number_column(cells: list[str]) -> bool:
    """True when a column holds only spreadsheet day numbers (44287 is 1 April 2021)."""
    return len(cells) >= 3 and all(_DAY_NUMBER_RE.fullmatch(c) for c in cells)


def _from_day_number(value: str) -> str:
    return (_DAY_NUMBER_EPOCH + timedelta(days=int(value))).strftime('%Y-%m-%d')


def is_personal_placeholder(row: list) -> bool:
    """True for 'Request | For | Personal | Information' printed across the columns."""
    return " ".join(str(c).strip() for c in row if c).lower().endswith("request for personal information")


def process_file(item: dict, step_dir: Path, verbose: bool = False) -> tuple[dict, list[dict]]:
    """Process a single file record, normalizing date values in date columns.
    
    Args:
        item: A file record from the previous step output.
        step_dir: Path to the step directory.
        verbose: If True, print progress dots.
        
    Returns:
        A tuple of (updated_item, errors) where:
        - updated_item: The item with date values normalized in its rows
        - errors: List of error dicts for unparseable date values
    """
    rows = item.get("rows")
    header_row_idx = item.get("header_row_idx")
    file_url = item.get("file_url")
    public_body_id = item.get("public_body_id")
    public_body_name = item.get("name")
    
    # If no rows or no header row, return unchanged
    if rows is None or header_row_idx is None or header_row_idx >= len(rows):
        return item, []
    
    errors = []
    
    # Get headers from the header row
    headers = rows[header_row_idx]
    
    # Identify date column indices
    date_col_indices = []
    for col_idx, header in enumerate(headers):
        if is_date_column(header):
            date_col_indices.append(col_idx)
    
    if not date_col_indices:
        # No date columns found, return unchanged
        return item, []
    
    if verbose:
        print(f"  Found {len(date_col_indices)} date column(s) in {file_url}")

    status_cols = [i for i, h in enumerate(headers) if canonicalize_header(h) == "decision_status"]
    status_col = status_cols[0] if len(status_cols) == 1 else None

    cells = {c: _date_cells(rows, header_row_idx, c) for c in date_col_indices}
    month_first = _month_first_year_lengths([v for column in cells.values() for v in column])
    day_numbers = {c for c, column in cells.items() if _is_day_number_column(column)}

    # Process each data row (rows after header_row_idx)
    new_rows = list(rows)
    date_known_issues: dict[str, list[dict]] = {}
    for row_idx in range(header_row_idx + 1, len(rows)):
        row = list(rows[row_idx] or [])
        # A row that does not line up with the header has other values in the "date"
        # columns, and normalizing would erase them. extract_disclosures_canonicalize
        # realigns such rows and normalizes their dates afterwards.
        if len(row) != len(headers) or is_repeated_header_row(row) or is_personal_placeholder(row):
            continue
        for col_idx in date_col_indices:
            if col_idx < len(row):
                _return_status_to_its_column(row, col_idx, status_col)
                cell_value = row[col_idx]
                # Get the canonical header name for error context
                header_name = headers[col_idx] if col_idx < len(headers) else str(col_idx)
                canonical_col = canonicalize_header(header_name)
                
                if col_idx in day_numbers and cell_value not in (None, ""):
                    normalized = _from_day_number(str(cell_value).strip())
                else:
                    normalized = normalize_date_value(
                        _day_first(cell_value, month_first))
                
                cell_str = str(cell_value).strip() if cell_value is not None else ""
                if normalized is None and cell_str and cell_str.lower() not in SKIP_DATE_VALUES \
                        and len(cell_str) <= 60:
                    # Values with no digits can never be dates — this is contamination
                    # (header leaks, descriptive text) rather than a genuine date-parse
                    # failure, so it gets its own error type for separate triage.
                    if re.search(r'\d', cell_str):
                        error_type = "UnparseableDate"
                        error_message = f"Could not parse date value: {cell_value}"
                    else:
                        error_type = "TextInDateColumn"
                        error_message = f"Non-date text found in date column: {cell_value}"

                    error_context = {
                        "file_url": file_url,
                        "public_body_id": public_body_id,
                        "public_body_name": public_body_name,
                        "column_header": header_name,
                        "canonical_column": canonical_col,
                        "original_value": str(cell_value),
                        "row_index": row_idx,
                        "column_index": col_idx,
                    }
                    error = {
                        "error_type": error_type,
                        "error_message": error_message,
                        "context": error_context,
                        "step": STEP_NAME,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                    errors.append(error)
                    date_known_issues.setdefault(str(row_idx), []).append({
                        "field": canonical_col,
                        "issue_type": error_type,
                        "raw_value": str(cell_value),
                    })
                    if verbose:
                        print(f"  WARNING: {error_type} at row {row_idx}, col {col_idx}: {cell_value}")
                
                # Replace cell value with normalized date (or None)
                row[col_idx] = normalized
        new_rows[row_idx] = row

    updated_item = {**item, "rows": new_rows}
    if date_known_issues:
        updated_item["date_known_issues"] = date_known_issues
    return updated_item, errors


def process(input_data: dict, step_dir: Path, writer: IncrementalWriter, verbose: bool = False):
    """Process all items in the input data.
    
    Args:
        input_data: The input data dict with 'results' key containing file records.
        step_dir: Path to the step directory.
        writer: IncrementalWriter instance for output.
        verbose: If True, print progress information.
    """
    errors_path = step_dir / "errors.json"
    if not errors_path.exists():
        write_json(errors_path, [])
    
    for item in input_data.get("results", []):
        file_url = item.get("file_url")
        
        # Skip if already processed (handled by IncrementalWriter)
        if writer.is_processed(file_url):
            if verbose:
                print(f"  Skipping already processed: {file_url}")
            continue
        
        updated_item, file_errors = process_file(item, step_dir, verbose)
        
        # Append to writer
        writer.append([updated_item])
        
        # Append errors to errors.json (one read/write per file)
        append_errors(step_dir, file_errors)
        
        if verbose:
            print(".", end="", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Normalize date values in disclosure rows to ISO 8601 format"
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
    if args.public_body is not None and not (
        input_data.get("results") or input_data.get("public_bodies")
    ):
        print(f"No input record for public_body_id={args.public_body}", file=sys.stderr)
        sys.exit(0)

    writer = IncrementalWriter(
        output_path, STEP_NAME, key_field="file_url", force=args.force,
        override_path=override_path,
        upstream_dirty_path=Path(args.input).parent / "dirty_ids.json",
        target_public_body=args.public_body,
        input_path=args.input,
    )

    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    process(input_data, step_dir, writer, verbose=args.verbose)
    count = writer.finalize()
    write_status(step_dir, count)
    
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
