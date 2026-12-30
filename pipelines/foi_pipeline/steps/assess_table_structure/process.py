#!/usr/bin/env python3
"""Fail-closed gate on PDF table structure.

Scores every record's rows with lib.table_structure. A PDF whose best table is
still structurally unreliable is emptied (rows -> []) and flagged, so malformed
tables never reach downstream status/decision parsing. xlsx/xls are scored for
information only and never emptied. PDFs with a manual column_mappings.json
override are gated like any other, but scored with the override's own
column_mapping as the role map (instead of the header row). A PDF whose printed
header is replaced by header_overrides.json is scored with the replacement, the
header its records are published from.
"""
import argparse
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.column_map import canonicalize_header, canonicalize_headers
from lib.file_utils import IncrementalWriter, append_errors, read_json, write_json, write_status
from lib.value_kinds import ROLE_KIND
from lib.table_structure import DEFAULT_THRESHOLDS, StructureScore, failed_checks, passes, score_table, unswap_cells
from lib.table_utils import detect_header_row

STEP_NAME = "assess_table_structure"
ERROR_MESSAGE = "no extractor produced a structurally reliable table"
# The whole of a cell that says the period had no requests.
_NIL_STATEMENT_RE = re.compile(
    r"(?:there (?:were|was) )?no (?:non[-\u2010\u2011 ]personal )?(?:freedom of information|foi) requests?"
    r"(?: (?:were )?received)?(?: (?:this (?:quarter|period|year|month)|during \d{4}))?\.?",
    re.IGNORECASE)
_NIL_CELLS = frozenset({"n/a", "nil", "none"})


def is_nil_log(record) -> bool:
    """True when the one-page table holds a header and, below it, only a
    statement that there were no requests or cells filled with N/A."""
    if record.get("sheet_name") != "page 1":
        return False
    rows = [[" ".join(str(c).split()) for c in row if c is not None and str(c).strip()]
            for row in record["rows"]]
    header = detect_header_row(record["rows"])
    if sum(map(bool, canonicalize_headers(rows[header]).values())) < 2 or any(len(r) > 1 for r in rows[:header]):
        return False
    body = [r for r in rows[header + 1:] if r]
    return bool(body) and all(
        _NIL_STATEMENT_RE.fullmatch(r[0]) if len(r) == 1
        else all(c.lower() in _NIL_CELLS for c in r)
        for r in body)


def _load_override_role_maps(step_dir) -> dict[str, dict[int, str]]:
    """file_url -> {column index: role} for each manual override in
    extract_disclosures_canonicalize/column_mappings.json. Only roles the scorer
    measures are kept; mapping keys are string indices in the json."""
    if step_dir is None:
        return {}
    path = Path(step_dir).parent / "extract_disclosures_canonicalize" / "column_mappings.json"
    if not path.exists():
        return {}
    out = {}
    for url, entry in json.loads(path.read_text()).items():
        out[url] = {int(i): role for i, role in entry.get("column_mapping", {}).items()
                    if isinstance(role, str) and role in ROLE_KIND}
    return out


def _load_header_role_maps(step_dir) -> dict[str, dict[int, str]]:
    """file_url -> {column index: role} for each 'replace' entry in
    extract_disclosures_normalize_header/header_overrides.json.

    An 'insert' entry is left out: that table has no header row, so its first
    row is a request and the scorer already leaves its roles unmeasured."""
    if step_dir is None:
        return {}
    path = Path(step_dir).parent / "extract_disclosures_normalize_header" / "header_overrides.json"
    if not path.exists():
        return {}
    out = {}
    for url, entry in json.loads(path.read_text()).items():
        if entry["action"] == "replace":
            roles = ((i, canonicalize_header(h)) for i, h in enumerate(entry["headers"]))
            out[url] = {i: role for i, role in roles if role in ROLE_KIND}
    return out


def _error_for(record) -> dict:
    score = record["table_structure"]
    return {
        "step": STEP_NAME,
        "error_type": "TableStructureUnreliable",
        "error_message": ERROR_MESSAGE,
        "context": {
            "public_body_id": record.get("public_body_id"),
            "file_url": record["file_url"],
            "pdf_extractor": record.get("pdf_extractor"),
            "failed_checks": failed_checks(StructureScore.from_dict(score), DEFAULT_THRESHOLDS),
            "score": score,
        },
    }


def _swap_error_for(record) -> dict:
    return {
        "step": STEP_NAME,
        "error_type": "SwappedDecisionCells",
        "error_message": "Decision and date were printed in each other's column; put back",
        "context": {
            "public_body_id": record.get("public_body_id"),
            "file_url": record["file_url"],
            "row_indices": record["swapped_decision_rows"],
        },
    }


def _rebuild_errors(step_dir, results):
    """Rewrite errors.json from the final results: one entry per excluded file.

    Derived from state rather than appended, so resume/force/scoped reruns can
    never duplicate or orphan an entry.
    """
    errors_path = Path(step_dir) / "errors.json"
    write_json(errors_path, [])
    append_errors(step_dir, [_error_for(r) for r in results if r.get("table_structure_unreliable")])
    append_errors(step_dir, [_swap_error_for(r) for r in results if r.get("swapped_decision_rows")])


def process(input_data, writer, step_dir=None, verbose=False):
    override_maps = _load_override_role_maps(step_dir)
    role_maps = {**_load_header_role_maps(step_dir), **override_maps}
    for item in input_data["results"]:
        file_url = item["file_url"]
        if writer.is_processed(file_url):
            continue

        rows = item.get("rows")
        if rows is None or rows == []:
            writer.append([{**item}])
            continue

        swapped = []
        if item.get("file_type") == "pdf" and file_url not in override_maps:
            fixed = unswap_cells(rows)
            swapped = [i for i, (old, new) in enumerate(zip(rows, fixed)) if old != new]
            rows = fixed
        score = score_table(rows, role_map=role_maps.get(file_url))
        out = {**item, "rows": rows, "table_structure": asdict(score)}
        if swapped:
            out["swapped_decision_rows"] = swapped
        # A hand-entered table that a small-sample measure gets wrong says so itself
        checked = item.get("overridden") and item.get("structure_checked_by_hand")
        if item.get("file_type") == "pdf" and not checked \
                and not passes(score, DEFAULT_THRESHOLDS):
            out["rows"] = []
            out["nil_log" if is_nil_log(item) else "table_structure_unreliable"] = True
        writer.append([out])
        if verbose:
            print(".", end="", flush=True)

    if step_dir is not None:
        _rebuild_errors(step_dir, writer.results)


def main():
    parser = argparse.ArgumentParser(
        description="Fail closed on PDF tables whose extracted structure is unreliable"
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
    if args.public_body is not None and not (
        input_data.get("results") or input_data.get("public_bodies")
    ):
        print(f"No input record for public_body_id={args.public_body}", file=sys.stderr)
        sys.exit(0)

    writer = IncrementalWriter(
        output_path, STEP_NAME, key_field="file_url", force=args.force,
        upstream_dirty_path=Path(args.input).parent / "dirty_ids.json",
        target_public_body=args.public_body,
        input_path=args.input,
    )
    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    process(input_data, writer, step_dir=step_dir, verbose=args.verbose)
    count = writer.finalize()
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
