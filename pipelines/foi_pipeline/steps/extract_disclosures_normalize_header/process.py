#!/usr/bin/env python3
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.table_utils import normalize_header_row  # used below; also imported from here by tests and experiments
from lib.column_map import canonicalize_header
from lib.file_utils import append_errors, read_json, write_json, write_status, IncrementalWriter

STEP_NAME = "extract_disclosures_normalize_header"


def _error(item, error_type, message):
    return {
        "error_type": error_type,
        "error_message": message,
        "context": {"file_url": item["file_url"], "public_body_id": item.get("public_body_id")},
    }


def apply_header_override(item, override):
    """Apply one header_overrides.json entry. Returns (item, error or None).

    insert:   the file has no header row; add one above the first request.
    replace:  the printed header is wrong or ambiguous; swap it.
    exclude:  the file is not a disclosure log.
    keep_ids: rows once lost into the header are back; shift row numbering so
              requests that were already published keep their ids.
    """
    action = override["action"]
    if action == "exclude":
        return ({**item, "rows": None, "header_row_idx": None},
                _error(item, "ExcludedFile", f"Not published: {override['reason']}"))
    if action == "keep_ids":
        return {**item, "row_index_offset": override["recovered_rows"]}, None

    rows, headers = item["rows"], override["headers"]
    body = rows if action == "insert" else rows[item["header_row_idx"] + 1:]
    # The rest of a header printed over several lines. A request has a digit.
    fragments, body = body[:override.get("fragment_rows", 0)], body[override.get("fragment_rows", 0):]
    if any(re.search(r"\d", str(c)) for row in fragments for c in row if c is not None):
        return item, _error(item, "HeaderOverrideMismatch",
                            "A row named as part of the header holds a number")
    # Judge the width by the usual row; canonicalize realigns or rejects odd ones.
    width = Counter(len(row) for row in body).most_common(1)[0][0] if body else 0
    # Spreadsheets can carry hundreds of empty columns to the right of the table.
    filled = max((i + 1 for row in body if len(row) == width
                  for i, c in enumerate(row) if c not in (None, "")), default=0)
    if not filled <= len(headers) <= width:
        return item, _error(item, "HeaderOverrideMismatch",
                            f"Override names {len(headers)} columns but the table has {filled} filled")
    header = [*headers, *[""] * (width - len(headers))]
    out = {**item, "rows": [header, *body], "header_row_idx": 0}
    if "row_index_offset" in override:
        out["row_index_offset"] = override["row_index_offset"]
    return out, None


def mark_recovered_rows(item: dict, indexes: list[int]) -> dict:
    """Note which rows were added after the file was first published.

    recovered_rows.json lists them by position in the rows this step writes, so
    that extract_disclosures_canonicalize can leave the other rows' ids alone.
    """
    return {**item, "recovered_row_indexes": indexes}


def process(input_data, step_dir, writer, verbose=False):
    errors_path = Path(step_dir) / "errors.json"
    write_json(errors_path, [])
    overrides_path = Path(step_dir) / "header_overrides.json"
    overrides = read_json(overrides_path) if overrides_path.exists() else {}
    recovered_path = Path(step_dir) / "recovered_rows.json"
    recovered = read_json(recovered_path) if recovered_path.exists() else {}

    for item in input_data["results"]:
        file_url = item["file_url"]
        if writer.is_processed(file_url):
            continue

        rows = item.get("rows")
        header_row_idx = item.get("header_row_idx")

        # An HTML header is already exact: repair could merge a sparse first row
        # into it, or rename a "Date" the body's settings have decided
        if rows is None or header_row_idx is None or item.get("file_type") == "html":
            writer.append([{**item}])
            if verbose:
                print(".", end="", flush=True)
            continue

        errors = []
        override = overrides.get(file_url)
        # A headerless table must not go through header repair: its first rows are data.
        if not (override and override["action"] == "insert"):
            new_rows, new_idx = normalize_header_row(rows, header_row_idx)
            item = {**item, "rows": new_rows, "header_row_idx": new_idx}
        if override:
            item, error = apply_header_override(item, override)
            if error:
                errors.append(error)
        if item.get("rows"):
            item, error = name_bare_date(item)
            if error:
                errors.append(error)
        if file_url in recovered:
            item = mark_recovered_rows(item, recovered[file_url])
        # Before the record: an unsaved file is redone and logs them again.
        append_errors(step_dir, errors, sanitize=False)
        writer.append([item])

        if verbose:
            print(".", end="", flush=True)


_DATE_RE = re.compile(r"\s*\d{1,4}[-/. ]\w+[-/. ]\d{2,4}")
_BARE_DATE = ("date", "dáta")


def name_bare_date(item: dict) -> tuple[dict, dict | None]:
    """Rename a column headed only 'Date' to say which date it holds.

    With a named decision date and no date received, or as the first column, it is the date received. After
    the date received, or straight after the decision, it is the decision date.
    Otherwise the log does not say: rename it to a header nothing maps, and log it.
    """
    idx = item["header_row_idx"]
    header = list(item["rows"][idx])
    for col, label in enumerate(header):
        # Holds the outcome in some Tipperary logs and the date in others
        if " ".join(str(label or "").lower().split()) == "date decision":
            cells = [str(r[col]) for r in item["rows"][idx + 1:] if r and col < len(r) and r[col]]
            if sum(_DATE_RE.match(c) is not None for c in cells) * 2 > len(cells):
                header[col] = "Date of Decision"
                item = {**item, "rows": [*item["rows"][:idx], header, *item["rows"][idx + 1:]]}
    labels = [str(h or "").strip().lower() for h in header]
    bare = [i for i, label in enumerate(labels) if label in _BARE_DATE]
    if not bare:
        return item, None
    fields = [None if label in _BARE_DATE else canonicalize_header(label) for label in labels]
    if "date_received" in fields:
        return item, None
    error = None
    # A log lists requests as they arrive, so a leading date column is the date received
    # (confirmed by the maintainer from the Tailte Éireann, RTÉ and HEA logs).
    if "decision_date" in fields or not any(labels[:bare[0]]):
        name = "Date Received"
    elif bare[0] and fields[bare[0] - 1] == "decision_status":
        return item, None
    else:
        name = "Date (received or decided not stated)"
        error = _error(item, "AmbiguousDateColumn", "Column 'Date' could be the date received or decided; left out")
    header[bare[0]] = name
    rows = [*item["rows"][:idx], header, *item["rows"][idx + 1:]]
    return {**item, "rows": rows}, error


def main():
    parser = argparse.ArgumentParser(
        description="Normalize header rows: merge continuations and forward-fill nulls"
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
