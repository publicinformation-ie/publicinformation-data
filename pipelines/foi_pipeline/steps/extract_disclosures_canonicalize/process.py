#!/usr/bin/env python3
import argparse
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body, merge_errors_replacing_body
from lib.file_utils import read_json, write_json, write_status
from lib.redact_emails import redact_emails
from lib.redact_personal import redact_personal
from lib.html_log_tables import html_row_id
from lib.log_period import LOG_PERIOD_HEADER, parse_log_period
from lib.column_map import (
    CANONICAL_COLUMNS,
    REQUIRED_COLUMNS,
    canonicalize_header,
    canonicalize_headers,
    compute_row_id,
    is_repeated_header_row,
)
from lib.requester_type_map import canonicalize_requester_type
from lib.status_map import canonicalize_status
from steps.extract_disclosures_canonicalize.row_repairs import (
    apply_row_overrides,
    merge_marked_continuations,
)
from steps.extract_disclosures_normalize_rows.process import (
    SKIP_DATE_VALUES,
    is_personal_placeholder,
    normalize_date_value,
)

STEP_NAME = "extract_disclosures_canonicalize"

_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def load_column_swaps(step_dir: Path) -> dict[str, list[tuple[str, str]]]:
    """Load column swap overrides from column_swaps.json."""
    swaps_path = step_dir / "column_swaps.json"
    if not swaps_path.exists():
        return {}
    raw = read_json(swaps_path)
    return {url: [tuple(pair) for pair in pairs] for url, pairs in raw.items()}


def _load_column_mappings(step_dir: Path) -> dict:
    """Load column_mappings.json if it exists."""
    mappings_path = step_dir / "column_mappings.json"
    if not mappings_path.exists():
        return {}
    return read_json(mappings_path)


def _apply_manual_mapping(item: dict, mapping: dict) -> tuple[list, list, int]:
    """Apply manual column mapping to a file's rows.

    Returns (results, errors, header_rows_dropped) matching canonicalize_file signature.
    """
    rows = item.get("rows", [])
    header_row_idx = item.get("header_row_idx", 0)

    if not rows or header_row_idx is None or header_row_idx >= len(rows):
        return [], [], 0

    column_mapping = mapping.get("column_mapping", {})
    meta = {
        "public_body_id": item["public_body_id"],
        "name": item["name"],
        "file_url": item["file_url"],
        "file_type": item["file_type"],
        "source_method": mapping.get("source_method", "manual"),
        "overridden": mapping.get("overridden", True),
    }

    # Validate mapping covers required columns
    mapped_canonical: set[str] = set()
    for target in column_mapping.values():
        if isinstance(target, str):
            mapped_canonical.add(target)
        elif isinstance(target, list):
            mapped_canonical.update(t for t in target if t is not None)

    missing_required = REQUIRED_COLUMNS - mapped_canonical
    if missing_required:
        return [], [{
            "error_type": "MissingRequiredColumns",
            "error_message": f"Manual mapping missing required columns: {sorted(missing_required)}",
            "context": {"file_url": item["file_url"], "public_body_id": item["public_body_id"]},
        }], 0

    results = []
    errors = []
    header_rows_dropped = 0
    date_known_issues = item.get("date_known_issues") or {}
    widths = Counter(len(r) for r in rows[header_row_idx + 1:] if r)
    usual_width = widths.most_common(1)[0][0] if widths else 0
    # Process data rows (skip header)
    for original_row_index, row in enumerate(rows[header_row_idx + 1:], start=header_row_idx + 1):
        if not row:
            continue
        # Some pages carry an extra empty column on the left, which shifts every field
        if len(row) == usual_width + 1 and row[0] in (None, ""):
            row = row[1:]
        record = {**meta}
        # Initialize all canonical columns to None
        for key in CANONICAL_COLUMNS:
            record[key] = None
        for col_str, target in column_mapping.items():
            try:
                col_idx = int(col_str)
            except ValueError:
                return [], [{
                    "error_type": "InvalidColumnMapping",
                    "error_message": f"column_mapping key {col_str!r} is not a valid integer column index",
                    "context": {"file_url": item["file_url"], "public_body_id": item["public_body_id"]},
                }], 0
            if col_idx >= len(row):
                continue
            cell_value = row[col_idx]
            if target is None:
                continue
            elif isinstance(target, str):
                record[target] = cell_value
            elif isinstance(target, list):
                # Split combined column (e.g. '05/01/2016 FOI/2016/0001')
                parts = str(cell_value or "").split() if cell_value else []
                for i, field in enumerate(target):
                    if field is None:
                        continue
                    record[field] = parts[i] if i < len(parts) else None
        if is_header_row(record):
            header_rows_dropped += 1
            continue
        if all(record.get(k) in (None, "") for k in CANONICAL_COLUMNS):
            errors.append({
                "error_type": "PhantomRecord",
                "error_message": "Record has no populated canonical fields; skipped",
                "context": {
                    "file_url": meta["file_url"],
                    "public_body_id": meta["public_body_id"],
                    "original_row_index": original_row_index,
                    "row_preview": list(row[:8]),
                },
            })
            continue
        record["row_id"] = _row_id(item, original_row_index)
        record["known_issues"] = list(date_known_issues.get(str(original_row_index), []))
        errors.extend(_finish_dates(record, meta, original_row_index))
        _redact(record)
        results.append(record)

    return results, errors, header_rows_dropped


# {file_url: {"moved": {id by position: published id}, "retired": [published ids]}} for
# files whose rows moved when they were read again. See the README.
_PUBLISHED_ROW_IDS = read_json(Path(__file__).parent / "published_row_ids.json")


def _row_id(item: dict, index: int) -> str:
    """Id for one row, keeping the id it was first published under.

    A row must never take over an id that belonged to another request, so one that
    lands on such an id gets an id of its own.

    An HTML row's id comes from the request, not its position.
    """
    if item.get("file_type") == "html":
        return html_row_id(item["file_url"], item["row_keys"][index])
    row_id = _positional_row_id(item, index)
    published = _PUBLISHED_ROW_IDS.get(item["file_url"])
    if not published:
        return row_id
    moved = published["moved"]
    if row_id in moved:
        return moved[row_id]
    if row_id in moved.values() or row_id in published["retired"]:
        return compute_row_id(item["file_url"], f"recovered:{index}")
    return row_id


def _positional_row_id(item: dict, index: int) -> str:
    """Id from the row's position. Rows recovered later get ids of their own, so
    the rows that were already published keep the ids they have."""
    recovered = item.get("recovered_row_indexes") or []
    if index in recovered:
        return compute_row_id(item["file_url"], f"recovered:{index}")
    earlier = sum(i < index for i in recovered)
    return compute_row_id(item["file_url"], index - earlier - (item.get("row_index_offset") or 0))


def _is_not_a_reference(value) -> bool:
    """True for text that cannot be a reference: no digit, or eight or more
    words, or a date at the start. Real references with notes run to six words;
    description fragments that land in the reference column run longer."""
    text = str(value).strip()
    if re.match(r"\d{1,2}/\d{1,2}/\d{4}\b", text):
        return True
    return not any(c.isdigit() for c in text) or len(text.split()) >= 8


def is_header_row(row: dict, threshold: int = 2) -> bool:
    """Return True if 2+ field values in the row match known column header synonyms."""
    matches = sum(
        1 for key in CANONICAL_COLUMNS
        if canonicalize_header(str(row.get(key) or "")) is not None
    )
    return matches >= threshold


# Must run before any length-based branch in canonicalize_file()'s row loop: a
# reprinted header can also be one cell short or long, and realigning it would
# turn it into a fabricated record.
_is_repeated_header_row = is_repeated_header_row


def _rejoin_split_description(row: list, columns: dict) -> list:
    """Rejoin a description broken over two cells in a row with one cell too many.

    Only when the break is certain: the next column is a requester type or a
    status, the cell sitting under it is not one, and the cell after that is.
    """
    col = columns.get("request_description")
    checks = {"requester_type": canonicalize_requester_type, "decision_status": canonicalize_status}
    for field, recognise in checks.items():
        if col is not None and columns.get(field) == col + 1 \
                and not recognise(str(row[col + 1])) and recognise(str(row[col + 2])):
            return [*row[:col], f"{row[col]} {row[col + 1]}", *row[col + 2:]]
    return row


NAME_PLACEHOLDER = "[name removed]"
_REDACTIONS = read_json(Path(__file__).parent / "redactions.json")


def _redact(record: dict) -> None:
    """Remove personal details, listed email addresses, and names listed in redactions.json.

    Neither list holds the address or name itself.
    """
    for key, value in record.items():
        if isinstance(value, str):
            record[key] = redact_emails(redact_personal(value))
    for issue in record["known_issues"]:
        if isinstance(issue.get("raw_value"), str):
            issue["raw_value"] = redact_emails(redact_personal(issue["raw_value"]))
    entry = _REDACTIONS.get(record["row_id"])
    # The transform step has already removed names from the raw rows
    if not entry and record.get("requester_type") == NAME_PLACEHOLDER:
        entry = {"field": "requester_type"}
    if entry:
        record[entry["field"]] = None
        record["known_issues"].append({
            "field": entry["field"], "issue_type": "UnrecognizedRequesterType",
            "raw_value": "[personal name redacted]"})


def check_redactions(records: list, input_urls: set | None) -> None:
    """Raise if a redaction recorded for an HTML page matches none of its rows.

    Such entries carry file_url. ``input_urls`` limits the check to the pages of
    a scoped run; None checks every entry.
    """
    published = {(r["file_url"], r["row_id"]) for r in records}
    unmatched = [
        f"{row_id} ({entry['file_url']})" for row_id, entry in _REDACTIONS.items()
        if "file_url" in entry and (input_urls is None or entry["file_url"] in input_urls)
        and (entry["file_url"], row_id) not in published
    ]
    if unmatched:
        raise ValueError(f"redactions.json entries match no row: {', '.join(unmatched)}")


def _column_rank(rows: list, header_row_idx: int, col_idx: int, field: str) -> tuple:
    """Order columns that claim the same field: usable values first, then distinct values.

    'TYPE' (Personal/Non-Personal) and 'CATEGORY' (Journalist, Business...) both map
    to requester_type, and only the second says who asked.
    """
    usable = 0
    if field in ("requester_type", "decision_status"):
        for row in rows[header_row_idx + 1:]:
            value = str(row[col_idx] or "") if row and col_idx < len(row) else ""
            if field == "decision_status":
                usable += canonicalize_status(value) is not None
            else:
                usable += canonicalize_requester_type(value) not in (None, "Personal", "Non-Personal")
    return usable, _column_cardinality(rows, header_row_idx, col_idx)


def _finish_dates(record: dict, meta: dict, original_row_index: int) -> list[dict]:
    """Bring dates the previous step could not reach to ISO form.

    extract_disclosures_normalize_rows only touches rows that line up with the
    header, and only columns whose header it recognises. Rows realigned here, and
    files with a manual column mapping, still carry raw dates. A value that holds
    no full date is emptied and logged, with the raw text kept in known_issues.
    """
    errors = []
    for field in ("date_received", "decision_date"):
        raw = record.get(field)
        if raw in (None, "") or _ISO_DATE_RE.fullmatch(str(raw)):
            continue
        record[field] = normalize_date_value(str(raw))
        if record[field] is not None or str(raw).strip().lower() in SKIP_DATE_VALUES:
            continue
        error_type = "UnparseableDate" if any(c.isdigit() for c in str(raw)) else "TextInDateColumn"
        if any(i["field"] == field for i in record["known_issues"]):
            continue
        errors.append({
            "error_type": error_type,
            "error_message": f"{field} holds no full date; left empty",
            "context": {
                "file_url": meta["file_url"],
                "public_body_id": meta["public_body_id"],
                "original_row_index": original_row_index,
                "raw_value": raw,
            },
        })
        record["known_issues"].append(
            {"field": field, "issue_type": error_type, "raw_value": str(raw)})
    return errors


_DATE_FIELDS = ("date_received", "decision_date")
_YEAR_TEXT = re.compile(r"(?<!\d)20\d\d(?!\d)")


def _dates_contradict(records: list, period: str) -> bool:
    """True when a file's own dates show that ``period`` is not what it covers.

    A file name can give the day a running log was put online. Two signs, each
    on more than a quarter of the evidence: years named in date fields (read or
    not) two or more years before the period, or requests received after the
    period ends. Decisions after it are normal.
    """
    years, received = [], []
    for record in records:
        dates = [str(record[f]) for f in _DATE_FIELDS if record.get(f)]
        years.extend(int(d[:4]) for d in dates)
        if record.get("date_received"):
            received.append(str(record["date_received"]))
        for issue in record.get("known_issues") or []:
            if issue.get("field") in _DATE_FIELDS:
                years.extend(int(y) for y in _YEAR_TEXT.findall(str(issue.get("raw_value"))))
    old = sum(y < int(period[:4]) - 1 for y in years)
    end = _last_month(period)
    later = sum(day[:7] > end for day in received)
    return old * 4 > len(years) or later * 4 > len(received)


def _last_month(period: str) -> str:
    """``YYYY-MM`` of the last month in ``YYYY``, ``YYYY-Qn`` or ``YYYY-MM``."""
    part = period[5:]
    month = 12 if not part else int(part[1]) * 3 if part[0] == "Q" else int(part)
    return f"{period[:4]}-{month:02d}"


def _sheet_period_column(item: dict) -> int | None:
    """Index of the column that names each row's sheet year, if the file has one."""
    rows, header_idx = item.get("rows"), item.get("header_row_idx")
    if rows is None or header_idx is None or header_idx >= len(rows):
        return None
    header = rows[header_idx]
    return header.index(LOG_PERIOD_HEADER) if LOG_PERIOD_HEADER in header else None


def add_log_periods(records: list, items: list) -> None:
    """Give rows with neither date the period their log names for itself.

    ``log_period`` is not a received or decision date. It is read from the
    file URL and link text; the key is absent from every other row. Rows of
    bodies or files not in ``items`` are left as they are.
    """
    periods: dict[tuple, set] = {}
    for item in items:
        if item.get("rows") is None:
            continue
        key = (item["public_body_id"], item["file_url"])
        # Each row of such a file already has the year of its own sheet
        if _sheet_period_column(item) is not None:
            continue
        periods.setdefault(key, set()).add(parse_log_period(item["file_url"], item.get("link_text")))
    for record in records:
        if record.get("log_period") and any(record.get(f) for f in _DATE_FIELDS):
            del record["log_period"]
    files: dict[tuple, list] = {}
    for record in records:
        files.setdefault((record.get("public_body_id"), record.get("file_url")), []).append(record)
    for key, rows in files.items():
        if key not in periods:
            continue
        for record in rows:
            record.pop("log_period", None)
        found = periods[key]
        # Two entries for one file that do not agree are unclear
        if len(found) != 1 or None in found:
            continue
        period = next(iter(found))
        if _dates_contradict(rows, period):
            continue
        for record in rows:
            if not any(record.get(f) for f in _DATE_FIELDS):
                record["log_period"] = period


def finish_records(items: list, records: list, overrides: dict) -> tuple[list, list]:
    """Apply row_overrides.json, then log_period, which depends on the final dates."""
    errors: list = []
    if overrides:
        records, errors = apply_row_overrides(records, overrides)
    add_log_periods(records, items)
    return records, errors


def _is_column_letter_row(row: list) -> bool:
    non_none = [cell for cell in row if cell is not None]
    return bool(non_none) and all(
        isinstance(cell, str) and len(cell.strip()) == 1
        and cell.strip().isupper() and cell.strip().isalpha()
        for cell in non_none
    )


def _column_cardinality(rows: list, header_row_idx: int, col_idx: int) -> int:
    """Count distinct non-blank values in one column across the data rows.

    Used to break header→canonical collisions (analysis §4 M1a): a constant
    generic column (e.g. "General" in every row) has cardinality 1 and loses
    to the real column that holds varied requester/decision values.
    """
    seen: set[str] = set()
    for row in rows[header_row_idx + 1:]:
        if col_idx < len(row):
            value = row[col_idx]
            if value is not None and str(value).strip():
                seen.add(str(value).strip().lower())
    return len(seen)


def _unmapped_columns(item: dict, mapping: dict, period_col: int | None) -> list:
    """One error per heading that maps to no field but has values under it."""
    rows, idx = item["rows"], item["header_row_idx"]
    errors = []
    for col, header in enumerate(rows[idx]):
        if col == period_col or mapping.get(header) or not str(header or "").strip():
            continue
        values = sum(1 for row in rows[idx + 1:]
                     if row and col < len(row) and str(row[col] or "").strip())
        if values:
            name = " ".join(str(header).split())
            errors.append({
                "error_type": "UnmappedColumn",
                "error_message": f"Heading '{name}' maps to no field; its values are not published",
                "context": {"file_url": item["file_url"],
                            "public_body_id": item["public_body_id"],
                            "header": name, "values": values},
            })
    return errors


def canonicalize_file(item, column_swaps=None, column_mappings=None):
    """Convert one file record into a list of canonical FOI row dicts.

    Returns (results, errors, header_rows_dropped).
    """
    if item.get("file_type") == "html" and item.get("rows") is not None:
        keys = item.get("row_keys")
        if keys is None or len(keys) != len(item["rows"]):
            raise ValueError(
                f"{item['file_url']}: row_keys ({'none' if keys is None else len(keys)}) "
                f"do not match rows ({len(item['rows'])}); rerun from transform_disclosure_files")

    # Check for manual column mapping override
    file_url = item.get("file_url")
    if column_mappings and file_url in column_mappings:
        return _apply_manual_mapping(item, column_mappings[file_url])

    rows = item.get("rows")
    header_row_idx = item.get("header_row_idx")
    if rows is None:
        return [], [], 0

    if header_row_idx is None or header_row_idx >= len(rows):
        return [], [], 0

    meta = {
        "public_body_id": item["public_body_id"],
        "name": item["name"],
        "file_url": item["file_url"],
        "file_type": item["file_type"],
    }

    headers = rows[header_row_idx]
    mapping = canonicalize_headers(headers)

    canonical_to_col_idx: dict[str, int] = {}
    for col_idx, header in enumerate(headers):
        canonical = mapping.get(header)
        if not canonical:
            continue
        existing = canonical_to_col_idx.get(canonical)
        if existing is None:
            canonical_to_col_idx[canonical] = col_idx
        elif _column_rank(rows, header_row_idx, col_idx, canonical) > \
                _column_rank(rows, header_row_idx, existing, canonical):
            # Collision (M1a): two headers claim the same canonical field. Keep the
            # column with more usable values, then the one with more distinct values.
            # Ties keep the first-by-index column (stable, prior behaviour).
            canonical_to_col_idx[canonical] = col_idx

    if len(canonical_to_col_idx) < 2:
        return [], [{
            "error_type": "InsufficientColumns",
            "error_message": f"Only {len(canonical_to_col_idx)} canonical column(s) mapped",
            "context": {
                "file_url": item["file_url"],
                "public_body_id": item["public_body_id"],
                "mapped_columns": list(canonical_to_col_idx.keys()),
            },
        }], 0

    missing_columns = sorted(k for k in CANONICAL_COLUMNS if k not in canonical_to_col_idx)
    date_known_issues = item.get("date_known_issues") or {}
    file_swaps = column_swaps.get(item["file_url"], []) if column_swaps else []

    # Compute the "spacer column" position for row-length correction (Root Cause A / B).
    # Priority 1: an actual None/blank header — a physical blank spacer column in the PDF.
    # Priority 2: the first header that duplicates a canonical key already seen
    #             (e.g. two "Request Description" columns → the second is a spacer).
    # Unmapped string headers (e.g. an untranslated Irish column name) are NOT spacers;
    # skipping them prevents padding at the wrong position (body 1135 regression).
    _seen_for_dup: set[str] = set()
    none_header_idx: int | None = None
    for _i, _h in enumerate(headers):
        if not _h or not str(_h).strip():  # actual blank/None header (Priority 1)
            none_header_idx = _i
            break
        _c = mapping.get(_h)
        if _c is not None:
            if _c in _seen_for_dup:  # duplicate canonical key (Priority 2)
                none_header_idx = _i
                break
            _seen_for_dup.add(_c)

    period_col = _sheet_period_column(item)

    results = []
    errors = _unmapped_columns(item, mapping, period_col)
    header_rows_dropped = 0
    for original_row_index, row in enumerate(rows[header_row_idx + 1:], start=header_row_idx + 1):
        if not row:
            continue
        if _is_column_letter_row(row):
            continue
        if _is_repeated_header_row(row):
            header_rows_dropped += 1
            continue
        # A withheld personal request: one sentence spread over the cells after the
        # reference. Put it in the description and leave the other columns empty.
        desc_col = canonical_to_col_idx.get("request_description")
        if desc_col is not None and is_personal_placeholder(row):
            row = [*row[:desc_col], "Request for Personal Information"]
            row += [None] * (len(headers) - len(row))

        # Root Cause A: when a row is shorter than the header by exactly one cell,
        # restore the dropped spacer column so that all subsequent values align.
        if none_header_idx is not None and len(row) == len(headers) - 1:
            row = list(row)
            row.insert(none_header_idx, None)
        # Root Cause B (symmetric): when a row is longer than the header by exactly one
        # cell, pdfplumber added an extra blank column on this PDF page. Remove the first
        # None to restore alignment.
        elif len(row) == len(headers) + 1:
            for _extra_idx, _cell in enumerate(row):
                if _cell is None:
                    row = list(row)
                    del row[_extra_idx]
                    break
            else:
                row = _rejoin_split_description(row, canonical_to_col_idx)
        elif len(row) > len(headers) + 1:
            non_blank = [cell for cell in row if cell not in (None, "")]
            if len(non_blank) == len(headers):
                # Root Cause D: a wrapped multi-line text cell (commonly the
                # description field) caused pdfplumber to inject extra blank
                # columns into this row, but every real value is still present,
                # blank-free, and in original column order. Collapse the blanks
                # instead of dropping a recoverable record.
                row = non_blank
            elif len(non_blank) <= 2:
                # Root Cause E: a stray continuation fragment of a wrapped line
                # bleeding into its own pseudo-row (e.g. "...vacan" / "t" split
                # off the previous row's description). Not a standalone record —
                # drop silently rather than logging a misleading
                # RowLengthMismatch error.
                header_rows_dropped += 1
                continue
            else:
                # Rows that are neither a clean blank-collapse nor an obvious
                # fragment cannot be reliably realigned (e.g. DEASP 2017 8-col
                # sub-table pages vs 6-col header). Drop and log rather than
                # emit a record with misaligned field values.
                errors.append({
                    "error_type": "RowLengthMismatch",
                    "error_message": (
                        f"Row has {len(row)} cells but header has {len(headers)}; "
                        "cannot reliably realign — row skipped"
                    ),
                    "context": {
                        "file_url": meta["file_url"],
                        "public_body_id": meta["public_body_id"],
                        "expected_cols": len(headers),
                        "actual_cols": len(row),
                        "row_preview": list(row[:8]),
                    },
                })
                continue

        record = {**meta}
        for key in CANONICAL_COLUMNS:
            if key in canonical_to_col_idx:
                col_idx = canonical_to_col_idx[key]
                record[key] = row[col_idx] if col_idx < len(row) else None
            else:
                record[key] = None
        for col_a, col_b in file_swaps:
            record[col_a], record[col_b] = record.get(col_b), record.get(col_a)
        if is_header_row(record):
            header_rows_dropped += 1
            continue

        ref = record.get("foi_reference_id")
        if ref not in (None, "") and _is_not_a_reference(ref):
            errors.append({
                "error_type": "InvalidReferenceValue",
                "error_message": (
                    "Reference cell has no digit, or holds prose or a date; "
                    "foi_reference_id left empty"
                ),
                "context": {
                    "file_url": meta["file_url"],
                    "public_body_id": meta["public_body_id"],
                    "original_row_index": original_row_index,
                    "raw_value": ref,
                },
            })
            record["foi_reference_id"] = None

        if all(record.get(k) in (None, "") for k in CANONICAL_COLUMNS):
            errors.append({
                "error_type": "PhantomRecord",
                "error_message": "Record has no populated canonical fields; skipped",
                "context": {
                    "file_url": meta["file_url"],
                    "public_body_id": meta["public_body_id"],
                    "original_row_index": original_row_index,
                    "row_preview": list(row[:8]),
                },
            })
            continue

        # Root Cause B: drop rows where pdfplumber split a multi-word description
        # ("Request For Personal Information") across columns — every cell holds one word.
        req_desc = record.get("request_description")
        if req_desc and isinstance(req_desc, str) and req_desc.strip().lower() == "request":
            continue

        record["row_id"] = _row_id(item, original_row_index)
        record["known_issues"] = list(date_known_issues.get(str(original_row_index), []))
        # The transform step emptied this decision; no cell text travels with it
        if item.get("withheld_decision_keys") and \
                item["row_keys"][original_row_index] in item["withheld_decision_keys"]:
            record["known_issues"].append(
                {"field": "decision_status", "issue_type": "HtmlDecisionWithheld"})
        errors.extend(_finish_dates(record, meta, original_row_index))
        _redact(record)
        if period_col is not None and period_col < len(row) and row[period_col] \
                and not any(record.get(f) for f in _DATE_FIELDS):
            record["log_period"] = row[period_col]
        if missing_columns:
            record["missing_columns"] = missing_columns
        results.append(record)

    return results, errors, header_rows_dropped


def process(input_data, results_out, errors_out, column_swaps=None, column_mappings=None, verbose=False):
    total_dropped = 0
    for item in input_data["results"]:
        if item.get("rows") is None:
            continue
        file_records, file_errors, dropped = canonicalize_file(item, column_swaps, column_mappings)
        file_records, repair_errors = merge_marked_continuations(file_records)
        file_errors = [*file_errors, *repair_errors]
        results_out.extend(file_records)
        errors_out.extend(file_errors)
        total_dropped += dropped
        if verbose:
            print(".", end="", flush=True)
    return total_dropped


def main():
    parser = argparse.ArgumentParser(
        description="Canonicalize disclosure log rows into flat FOI records"
    )
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)
    input_data = filter_by_public_body(input_data, args.public_body)

    results: list = []
    errors: list = []

    column_swaps = load_column_swaps(step_dir)
    column_mappings = _load_column_mappings(step_dir)
    header_rows_dropped = process(input_data, results, errors, column_swaps=column_swaps, column_mappings=column_mappings, verbose=args.verbose)
    try:
        check_redactions(results, None if args.public_body is None
                         else {i.get("file_url") for i in input_data.get("results", [])})
    except ValueError as e:
        print(f"Fatal: {e}", file=sys.stderr)
        sys.exit(1)

    if args.public_body is not None and output_path.exists():
        existing = read_json(output_path).get("results", [])
        results = merge_replacing_body(existing, results, args.public_body)

    overrides_path = step_dir / "row_overrides.json"
    overrides = read_json(overrides_path) if overrides_path.exists() else {}
    results, override_errors = finish_records(input_data.get("results", []), results, overrides)
    errors.extend(override_errors)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "header_rows_dropped": header_rows_dropped,
        },
        "results": results,
    })

    errors_path = step_dir / "errors.json"
    if args.public_body is not None and errors_path.exists():
        errors = merge_errors_replacing_body(
            read_json(errors_path), errors, args.public_body,
            file_urls={i.get("file_url") for i in input_data.get("results", [])},
        )
    write_json(errors_path, errors)

    write_status(step_dir, len(results))
    if args.verbose:
        print()
    print(f"Wrote {len(results)} records to {output_path}")


if __name__ == "__main__":
    main()
