#!/usr/bin/env python3
import argparse
import re
import sys
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import read_json, write_json, write_status, IncrementalWriter
from lib.step_journal import Journal, read_journal
from lib.text_utils import normalize_cell

STEP_NAME = "normalize_disclosure_cells"

_CID_RE = re.compile(r'\(cid:\d+\)')
_MULTI_SPACE_RE = re.compile(r' {2,}')


def _normalize_cell(file_type, value):
    """Normalize a single cell value. Delegates to shared utility.
    
    Maintains backward compatibility by tracking which rules were applied.
    """
    if not isinstance(value, str):
        return value, []

    rules = []
    result = value

    if file_type == "pdf":
        new = _CID_RE.sub("", result)
        if new != result:
            rules.append("cid_stripped")
            result = new

        new = result.replace("\n", " ").replace("\r", " ")
        if new != result:
            rules.append("newline_to_space")
            result = new

        new = _MULTI_SPACE_RE.sub(" ", result)
        if new != result:
            rules.append("collapse_spaces")
            result = new

    new = result.strip()
    if new != result:
        rules.append("strip_whitespace")
        result = new

    # Verify we produce the same output as the shared utility
    assert result == normalize_cell(value, file_type=file_type)

    return result, rules


def process(input_data, step_dir, writer, force=False, verbose=False):
    changes_path = Path(step_dir) / "changes.json"

    # changes.json is written at the end; until then new entries are journalled.
    partial = Path(step_dir) / "changes.partial.ndjson"
    new_changes = []
    if writer.resumed and partial.exists():
        # A file that was not saved is normalised, and logged, again.
        new_changes = [c for c in read_journal(partial)[1]
                       if c["file_url"] in writer.processed_keys]

    changes = None
    if not force and changes_path.exists():
        try:
            changes = read_json(changes_path)
        except Exception:
            pass
    if changes is None:
        changes = []
        write_json(changes_path, changes)
    # Dying just after the final write leaves the entries in both places.
    if new_changes and changes[-len(new_changes):] == new_changes:
        new_changes = []
    journal = Journal.create(partial, {"version": 1, "step": STEP_NAME})
    journal.append(new_changes)

    for item in input_data["results"]:
        file_url = item["file_url"]
        if writer.is_processed(file_url):
            continue

        file_type = item.get("file_type", "")
        rows = item.get("rows")

        if rows is None:
            writer.append([{**item}])
            if verbose:
                print(".", end="", flush=True)
            continue

        normalized_rows = []
        file_changes = []
        for row_idx, row in enumerate(rows):
            normalized_row = []
            for col_idx, cell in enumerate(row):
                normalized, rules = _normalize_cell(file_type, cell)
                normalized_row.append(normalized)
                if rules:
                    file_changes.append({
                        "file_url": file_url,
                        "file_type": file_type,
                        "row_idx": row_idx,
                        "col_idx": col_idx,
                        "rules_applied": rules,
                        "before": cell,
                        "after": normalized,
                    })
            normalized_rows.append(normalized_row)

        journal.append(file_changes)
        new_changes.extend(file_changes)
        writer.append([{**item, "rows": normalized_rows}])

        if verbose:
            print(".", end="", flush=True)

    journal.close()
    write_json(changes_path, changes + new_changes)
    partial.unlink()


def main():
    parser = argparse.ArgumentParser(
        description="Normalize cell values in extracted disclosure log data"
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

    process(input_data, step_dir, writer, force=args.force, verbose=args.verbose)
    count = writer.finalize()
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
