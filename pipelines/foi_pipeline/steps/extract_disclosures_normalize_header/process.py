#!/usr/bin/env python3
import argparse
import sys
from collections import Counter
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.table_utils import normalize_header_row  # used below; also imported from here by tests and experiments
from lib.file_utils import read_json, write_json, write_status, IncrementalWriter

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
    # Judge the width by the usual row; canonicalize realigns or rejects odd ones.
    width = Counter(len(row) for row in body).most_common(1)[0][0] if body else 0
    # Spreadsheets can carry hundreds of empty columns to the right of the table.
    filled = max((i + 1 for row in body if len(row) == width
                  for i, c in enumerate(row) if c not in (None, "")), default=0)
    if not filled <= len(headers) <= width:
        return item, _error(item, "HeaderOverrideMismatch",
                            f"Override names {len(headers)} columns but the table has {filled} filled")
    header = [*headers, *[""] * (width - len(headers))]
    return {**item, "rows": [header, *body], "header_row_idx": 0}, None


def process(input_data, step_dir, writer, verbose=False):
    errors_path = Path(step_dir) / "errors.json"
    errors = []
    write_json(errors_path, errors)
    overrides_path = Path(step_dir) / "header_overrides.json"
    overrides = read_json(overrides_path) if overrides_path.exists() else {}

    for item in input_data["results"]:
        file_url = item["file_url"]
        if writer.is_processed(file_url):
            continue

        rows = item.get("rows")
        header_row_idx = item.get("header_row_idx")

        if rows is None or header_row_idx is None:
            writer.append([{**item}])
            if verbose:
                print(".", end="", flush=True)
            continue

        override = overrides.get(file_url)
        # A headerless table must not go through header repair: its first rows are data.
        if not (override and override["action"] == "insert"):
            new_rows, new_idx = normalize_header_row(rows, header_row_idx)
            item = {**item, "rows": new_rows, "header_row_idx": new_idx}
        if override:
            item, error = apply_header_override(item, override)
            if error:
                errors.append(error)
        writer.append([item])

        if verbose:
            print(".", end="", flush=True)

    write_json(errors_path, errors)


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
