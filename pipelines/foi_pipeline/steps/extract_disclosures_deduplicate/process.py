#!/usr/bin/env python3
"""Deduplicate FOI disclosure records by reference ID per public body."""

import argparse
import re
import sys
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
from lib.file_utils import read_json, write_json, write_status

STEP_NAME = "extract_disclosures_deduplicate"

_RESTARTING_RE = re.compile(r"\d+\.*|R\d{3}")
_SHORT_COUNTER_RE = re.compile(r"FOI[ -]?\d{1,3}", re.IGNORECASE)

# Canonical content fields used to fingerprint null-ref records
_CONTENT_FIELDS = (
    "date_received",
    "decision_date",
    "requester_type",
    "decision_status",
    "review_status",
    "related_request",
    "request_description",
)


def _content_key(record):
    """Composite key for content-based dedup of null-ref records.

    Scoped to (public_body_id, file_url) so the same description appearing in
    two different disclosure log files is not collapsed (they may be distinct
    re-publications or corrections).
    """
    return (
        record.get("public_body_id"),
        record.get("file_url", ""),
        *tuple(str(record.get(f) or "").strip() for f in _CONTENT_FIELDS),
        # Two rows can differ only in a value that was logged and emptied ("Jan 2025")
        *sorted(str(i.get("raw_value")) for i in record.get("known_issues") or []),
    )


def _year(record):
    return str(record.get("date_received") or record.get("decision_date") or "")[:4]


def _text(record):
    return "".join(c for c in str(record.get("request_description") or "").lower() if c.isalnum())


def _is_new_request(record, other):
    """True if two records share a reference but are not the same request.

    Two long descriptions with little in common are two requests, wherever they
    were published: bodies do misnumber. Otherwise the records must come from
    different files and have a different year, plus either different descriptions or a reference that
    is only a short counter ("FOI-027"). A different year alone can be a typo.
    """
    a, b = _text(record)[:300], _text(other)[:300]
    received = {str(r.get("date_received") or "") for r in (record, other)}
    clear = min(len(a), len(b)) > 25 or (a and b and len(received - {""}) == 2)
    if clear and a[:60] != b[:60] \
            and SequenceMatcher(None, a, b, autojunk=False).ratio() < 0.5:
        return True
    if record.get("file_url") == other.get("file_url"):
        # One log, one reference, two outcomes and neither text inside the other:
        # the body gave two requests the same number.
        a, b = _text(record), _text(other)
        outcomes = {r.get("decision_status") for r in (record, other)}
        return bool(a and b and a not in b and b not in a
                    and len(outcomes) == 2 and all(outcomes))
    a, b = _year(record), _year(other)
    if not a or not b or a == b:
        return False
    if _SHORT_COUNTER_RE.fullmatch(str(record["foi_reference_id"]).strip()):
        return True
    a, b = _text(record)[:60], _text(other)[:60]
    return bool(a and b and a != b)


def deduplicate_records(records, keep=frozenset()):
    """Deduplicate records by reference ID, or by content for null-ref records.

    Records with a foi_reference_id are deduplicated by
    (public_body_id, foi_reference_id), or by (public_body_id, file_url,
    foi_reference_id) when the reference is a bare number.  Records without one are deduplicated
    by full content within the same file, which removes repeated page-header
    rows and blank separator rows that PDF extraction produces.

    Args:
        records: List of canonical FOI record dicts
        keep: row_ids from keep_rows.json, never dropped as a repeat

    Returns:
        Tuple of (deduplicated_records, duplicate_count, null_id_count)
        where null_id_count counts null-ref records kept (after dedup).
    """
    seen_ref: dict[tuple, list] = {}
    seen_content = set()
    deduplicated = []
    duplicate_count = 0
    null_id_count = 0

    for record in records:
        body_id = record.get("public_body_id")
        ref_id = record.get("foi_reference_id")

        if ref_id is None or ref_id == "":
            key = _content_key(record)
            if key in seen_content:
                duplicate_count += 1
                continue
            seen_content.add(key)
            null_id_count += 1
            deduplicated.append(record)
            continue

        # Create composite key: (public_body_id, normalized_foi_reference_id)
        ref = str(ref_id).strip()
        key = (body_id, ref)
        # A bare number (1, 2, 3...) only identifies a request within its own
        # log: some bodies restart numbering in each file.
        # The Health and Safety Authority does the same with R001, R002...
        if _RESTARTING_RE.fullmatch(ref):
            key = (body_id, record.get("file_url", ""), ref)

        # Some bodies restart "FOI-001" every year. A later log's FOI-001 is then a
        # new request, not a republication of the first.
        earlier = seen_ref.setdefault(key, [])
        if record.get("row_id") not in keep and \
                any(not _is_new_request(record, other) for other in earlier):
            duplicate_count += 1
            continue

        earlier.append(record)
        deduplicated.append(record)

    return deduplicated, duplicate_count, null_id_count


def main():
    parser = argparse.ArgumentParser(
        description="Deduplicate FOI disclosure records by reference ID"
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

    # Extract records from input
    records = input_data.get("results", [])
    total_before = len(records)

    # Deduplicate
    keep_path = step_dir / "keep_rows.json"
    keep = read_json(keep_path) if keep_path.exists() else {}
    deduplicated, duplicates_removed, null_ids = deduplicate_records(records, set(keep))

    if args.public_body is not None and output_path.exists():
        existing = read_json(output_path).get("results", [])
        deduplicated = merge_replacing_body(existing, deduplicated, args.public_body)

    total_after = len(deduplicated)

    # Write output with enhanced metadata
    write_json(
        output_path,
        {
            "metadata": {
                "step": STEP_NAME,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "total_records_before": total_before,
                "total_records_after": total_after,
                "duplicate_records_removed": duplicates_removed,
                "records_with_null_id_kept": null_ids,
            },
            "results": deduplicated,
        },
    )

    write_status(step_dir, len(deduplicated))

    if args.verbose:
        print(f"Deduplication complete:")
        print(f"  Before: {total_before} records")
        print(f"  After:  {total_after} records")
        print(f"  Removed: {duplicates_removed} duplicates")
        print(f"  Null IDs: {null_ids} records (kept)")


if __name__ == "__main__":
    main()
