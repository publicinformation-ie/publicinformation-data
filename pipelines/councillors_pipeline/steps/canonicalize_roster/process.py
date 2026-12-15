#!/usr/bin/env python3
"""Canonicalise fetched roster records: IDs, overrides, consistency checks.

Councillor names come from contactyourtd.ie, an independent, manually
maintained aggregator that is not an official source. Its list may lag
resignations and co-options. Treat each suggestion as a lead to confirm,
not as proof.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args, merge_replacing_body
from lib.file_utils import append_error, read_json, write_json, write_status

from steps.canonicalize_roster.canonical import (
    CAVEAT,
    STEP_NAME,
    canonicalize,
    load_existing,
)

SOURCE = "contactyourtd.ie"


def _repo_root(step_dir: Path) -> Path:
    # steps/canonicalize_roster -> pipelines -> repo root
    return step_dir.parents[3]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)
    errors_path = step_dir / "errors.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(errors_path, [])

    input_data = read_json(args.input)
    raw = input_data.get("results", [])

    override_path = step_dir / "override.json"
    overrides = read_json(override_path) if override_path.exists() else {}
    repo = _repo_root(step_dir)
    existing = load_existing(
        repo / "pipelines" / "minutes_pipeline" / "reference" / "councillors.csv",
        repo / "pipelines" / "spc_pipeline" / "reference" / "councillors.json",
    )

    # Scoped run: canonicalise only that body's slice of the (already
    # merged) fetch output, then merge back. Canonicalising the whole
    # input and merging would duplicate every other council.
    effective_raw = raw
    only_authority = None
    if args.public_body is not None:
        effective_raw = [r for r in raw
                         if r.get("public_body_id") == args.public_body]
        only_authority = (effective_raw[0]["authority_slug"]
                          if effective_raw else None)
        if not effective_raw:
            append_error(step_dir, {
                "step": STEP_NAME,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error_type": "EmptyRoster",
                "error_message": f"no fetched records for public_body_id "
                                 f"{args.public_body}; refusing to overwrite",
                "context": {"public_body_id": args.public_body},
            })
            print(f"Fatal: no fetched records for scoped body "
                  f"{args.public_body}", file=sys.stderr)
            sys.exit(1)

    records, errors = canonicalize(effective_raw, overrides, existing,
                                   only_authority=only_authority)
    for entry in errors:
        append_error(step_dir, entry)

    if effective_raw and not records:
        print("Fatal: canonicalisation produced no records from "
              f"{len(effective_raw)} fetched record(s); refusing to write",
              file=sys.stderr)
        sys.exit(1)

    results = records
    if args.public_body is not None and output_path.exists():
        kept = read_json(output_path).get("results", [])
        results = merge_replacing_body(kept, records, args.public_body)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "source": SOURCE,
            "official": False,
            "caveat": CAVEAT,
        },
        "results": results,
    })
    write_status(step_dir, len(results))
    print(f"Wrote {len(results)} councillor record(s) to {output_path}; "
          f"{len(errors)} error(s)")


if __name__ == "__main__":
    main()
