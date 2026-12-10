#!/usr/bin/env python3
"""Label each minutes document with the meeting scope it records: full council,
municipal district, or committee. A pure per-record label: no record is
dropped, and the decision uses only facts about the file. Free: no model calls."""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
from lib.file_utils import read_json, write_json, write_status

from steps.classify_meeting_scope.scope import COMMITTEE, MUNICIPAL_DISTRICT, classify

STEP_NAME = "classify_meeting_scope"


def classify_records(input_records, body_id=None):
    """Return (labeled_records, errors). Each record gains meeting_scope,
    meeting_scope_via and committee; municipal_district is set from the file
    when the page did not set it."""
    labeled, errors = [], []
    now = datetime.now(timezone.utc).isoformat()
    for record in input_records:
        if body_id is not None and str(record.get("public_body_id")) != str(body_id):
            continue
        result = classify(record)
        out = dict(record)
        out["meeting_scope"] = result["scope"]
        out["meeting_scope_via"] = result["via"]
        out["municipal_district"] = result["municipal_district"]
        out["committee"] = result["committee"]
        missing = ((result["scope"] == MUNICIPAL_DISTRICT and not result["municipal_district"])
                   or (result["scope"] == COMMITTEE and not result["committee"]))
        if missing:
            errors.append({
                "error_type": "UnnamedMeetingScope",
                "error_message": f"{result['scope']} minutes, but no "
                                 f"{'district' if result['scope'] == MUNICIPAL_DISTRICT else 'committee'}"
                                 " name was found",
                "step": STEP_NAME,
                "timestamp": now,
                "context": {"public_body_id": record.get("public_body_id"),
                            "file_url": record.get("file_url"),
                            "via": result["via"]},
            })
        labeled.append(out)
    return labeled, errors


def run(input_path, output_path, step_dir, public_body=None, force=False):
    input_data = filter_by_public_body(read_json(input_path), public_body)
    labeled, errors = classify_records(input_data.get("results", []), body_id=public_body)

    output_path = Path(output_path)
    if public_body is not None and not force and output_path.exists():
        existing = read_json(output_path).get("results", [])
        labeled = merge_replacing_body(existing, labeled, public_body)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "total_records_output": len(labeled),
        },
        "results": labeled,
    })
    write_json(Path(step_dir) / "errors.json", errors)
    write_status(step_dir, len(labeled))
    return len(labeled)


def main():
    parser = argparse.ArgumentParser(
        description="Label each minutes document as council, municipal district or committee")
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
