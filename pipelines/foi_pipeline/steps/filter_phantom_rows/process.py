#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

from lib.continuation_rows import MULTI_ROW_TOLERANCE, is_continuation_row, is_sparse_layout, merge_continuation_rows  # noqa: F401
from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import append_errors, read_json, write_status, IncrementalWriter

STEP_NAME = "filter_phantom_rows"

# MULTI_ROW_TOLERANCE lives in lib.continuation_rows; re-exported because
# eval/evaluate.py imports it from here.


def _is_blank_cell(cell) -> bool:
    return cell is None or (isinstance(cell, str) and not cell.strip())


def _drop_blank_rows(rows):
    """Remove rows with no real content in any cell (all file types).

    Blank rows come from empty spreadsheet rows (xlsx/csv) and from PDF
    extraction artifacts. Returns (kept_rows, dropped_indices).
    """
    kept, dropped = [], []
    for i, row in enumerate(rows):
        if row and not all(_is_blank_cell(c) for c in row):
            kept.append(row)
        else:
            dropped.append(i)
    return kept, dropped


def _merge_continuation_rows(rows):
    """Merge PDF continuation rows into their preceding row.

    pdfplumber sometimes splits a single table row across two physical rows when
    cell text wraps. A continuation row has exactly 1 non-blank cell across >= 3
    columns; its string value is appended (with a space) to the same column in
    the preceding row. Returns (rows, n_merged). Logic lives in
    lib.continuation_rows so the structure scorer folds exactly the same rows.
    """
    return merge_continuation_rows(rows)


def _merge_bottom_aligned_rows(rows, column):
    """For tables whose other cells sit on the last line of a tall row.

    Lines holding only `column` belong to the row below them, not the one above.
    Returns (rows, n_merged, leftover_texts); lines with no row below are kept.
    """
    out, pending, merged = [], [], 0
    for row in rows:
        filled = [i for i, c in enumerate(row) if not _is_blank_cell(c)]
        if filled == [column]:
            pending.append(row)
            continue
        if pending and len(filled) > 1 and column in filled:
            text = " ".join(str(r[column]) for r in pending)
            row = [*row[:column], f"{text} {row[column]}", *row[column + 1:]]
            merged += len(pending)
        else:
            out.extend(pending)
        pending = []
        out.append(row)
    return out + pending, merged, [r[column] for r in pending]


def _prune_null_columns(rows):
    """Remove all-None columns from extracted PDF rows. Returns (rows, n_pruned)."""
    if not rows:
        return rows, 0
    ncols = max(len(r) for r in rows)
    to_drop = {
        col for col in range(ncols)
        if all(col < len(row) and row[col] is None for row in rows)
    }
    if not to_drop:
        return rows, 0
    return [[v for i, v in enumerate(row) if i not in to_drop] for row in rows], len(to_drop)


def process(input_data, writer, verbose=False, bottom_aligned=None):
    bottom_aligned = bottom_aligned or {}
    errors = []
    for item in input_data["results"]:
        file_url = item["file_url"]
        if writer.is_processed(file_url):
            continue

        rows = item.get("rows")
        if rows is None:
            writer.append([{**item}])
            if verbose:
                print(".", end="", flush=True)
            continue

        stats = {}
        if item.get("file_type") == "pdf":
            if file_url in bottom_aligned:
                rows, merged, leftover = _merge_bottom_aligned_rows(
                    rows, bottom_aligned[file_url]["column"])
                errors.extend({
                    "step": STEP_NAME,
                    "error_type": "UnattachedFragment",
                    "error_message": "Line has no row below it to join",
                    "context": {"file_url": file_url,
                                "public_body_id": item.get("public_body_id"), "text": text},
                } for text in leftover)
            else:
                rows, merged = _merge_continuation_rows(rows)
            if merged:
                stats["fragments_merged"] = merged
        rows, dropped = _drop_blank_rows(rows)
        if dropped:
            stats["blank_rows_dropped"] = len(dropped)
        if item.get("file_type") == "pdf":
            rows, pruned = _prune_null_columns(rows)
            if pruned:
                stats["null_columns_pruned"] = pruned

        out = {**item, "rows": rows}
        if stats:
            out["filter_stats"] = stats
        writer.append([out])
        if verbose:
            print(".", end="", flush=True)
    return errors


def main():
    parser = argparse.ArgumentParser(
        description="Drop blank rows and merge wrapped-cell fragments (phantom-row filter)"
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

    bottom_path = step_dir / "bottom_aligned_tables.json"
    errors = process(input_data, writer, verbose=args.verbose,
                     bottom_aligned=read_json(bottom_path) if bottom_path.exists() else {})
    if errors:
        append_errors(step_dir, errors)
    count = writer.finalize()
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
