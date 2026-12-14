#!/usr/bin/env python3
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
from lib.file_utils import read_json, write_json, write_status

from steps.resolve_meeting_date.date_resolver import resolve
from steps.resolve_meeting_date.yearbook import split_yearbook

STEP_NAME = "resolve_meeting_date"


def read_overrides(step_dir):
    """{file_url: meeting_date} from override.json: dates checked by hand."""
    path = Path(step_dir) / "override.json"
    if not path.exists():
        return {}
    return {o["file_url"]: o["meeting_date"] for o in read_json(path)}


def resolve_records(input_records, body_id=None, overrides=None):
    """Return (resolved_records, errors). meeting_date is overwritten with the
    resolved ISO date (or None); stated_date is dropped. A file that holds a
    year of meetings gives one record per meeting (see yearbook.py)."""
    overrides = overrides or {}
    resolved, errors = [], []
    for record in input_records:
        if body_id is not None and str(record.get("public_body_id")) != str(body_id):
            continue
        parts, found = split_yearbook(record)
        for part in parts:
            if part.get("meeting_part"):
                iso, err = part["meeting_date"], None
            elif part.get("file_url") in overrides:
                iso, err = overrides[part["file_url"]], None
            else:
                iso, err = resolve(part)
            if err is not None:
                found.append(err)
            out = {k: v for k, v in part.items() if k != "stated_date"}
            out["meeting_date"] = iso
            resolved.append(out)
        for err in found:
            err.setdefault("step", STEP_NAME)
            err.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
        errors.extend(found)
    return resolved, errors


def run(input_path, output_path, step_dir, public_body=None, force=False):
    input_data = filter_by_public_body(read_json(input_path), public_body)
    resolved, errors = resolve_records(input_data.get("results", []),
                                       body_id=public_body,
                                       overrides=read_overrides(step_dir))

    output_path = Path(output_path)
    if public_body is not None and not force and output_path.exists():
        existing = read_json(output_path).get("results", [])
        resolved = merge_replacing_body(existing, resolved, public_body)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "total_records_output": len(resolved),
        },
        "results": resolved,
    })
    write_json(Path(step_dir) / "errors.json", errors)
    write_status(step_dir, len(resolved))
    return len(resolved)


def main():
    parser = argparse.ArgumentParser(
        description="Resolve each minutes document's meeting_date (deterministic)")
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    try:
        count = run(args.input, args.output, step_dir,
                    public_body=args.public_body, force=args.force)
    except Exception as e:
        print(f"Fatal: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Wrote {count} records to {args.output}")


if __name__ == "__main__":
    main()
