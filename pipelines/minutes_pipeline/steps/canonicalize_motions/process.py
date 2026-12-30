#!/usr/bin/env python3
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.body_refs import slugify
from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
from lib.file_utils import read_json, write_json, write_status

from steps.canonicalize_motions.address_rules import redact_address
from steps.canonicalize_motions.referrals import only_referred
from steps.canonicalize_motions.staff_reports import RULED_BODIES, report_status
from steps.canonicalize_motions.text_repair import repair

STEP_NAME = "canonicalize_motions"

CANONICAL_STATUSES = {
    "carried", "carried_as_amended", "not_carried", "withdrawn",
    "deferred", "not_recorded",
}

_STATUS_ALIASES = {
    "carried": "carried",
    "carried as amended": "carried_as_amended",
    "carried-as-amended": "carried_as_amended",
    "amended": "carried_as_amended",
    "not carried": "not_carried",
    "defeated": "not_carried",
    "lost": "not_carried",
    "withdrawn": "withdrawn",
    "deferred": "deferred",
}


def map_status(label) -> str:
    """Map a raw status_label to the closed set; unknown -> not_recorded.
    The caller logs the error — this function never raises."""
    if not isinstance(label, str):
        return "not_recorded"
    key = " ".join(label.strip().lower().split())
    if key in CANONICAL_STATUSES:
        return key
    if key in _STATUS_ALIASES:
        return _STATUS_ALIASES[key]
    return "not_recorded"


def _authority_map(authorities_data):
    """Map public_body_id -> {slug, name}."""
    out = {}
    for r in authorities_data.get("results", []):
        out[str(r["public_body_id"])] = {
            "slug": r["slug"], "name": r["name"],
        }
    return out


MEETING_TYPES = {"council", "municipal_district", "committee"}


def meeting_type_of(record):
    """meeting_scope from classify_meeting_scope; without it, the page district decides."""
    scope = record.get("meeting_scope")
    if scope in MEETING_TYPES:
        return scope
    return "council" if record.get("municipal_district") is None else "municipal_district"


def canonicalize_records(input_records, authorities, body_id=None, errors_out=None,
                         referred_out=None, reports_out=None):
    """Return (canonical_motions, errors). input_records are extract_motions
    records (each with a 'motions' list or None). `referred_out` collects a
    note for each motion whose status was set because the minutes only send
    it to a committee, and `reports_out` one for each motion whose status
    was set from the council's decision on a staff report."""
    canonical = []
    errors = errors_out if errors_out is not None else []
    meeting_state = {}

    for record in input_records:
        bid = record["public_body_id"]
        if body_id is not None and str(bid) != str(body_id):
            continue
        auth = authorities.get(str(bid))
        if auth is None:
            errors.append({
                "error_type": "UnknownAuthority",
                "error_message": f"no authority for public_body_id {bid}",
                "context": {"public_body_id": bid},
            })
            continue
        motions = record.get("motions")
        if not motions:            # None (failed/skipped LLM) or [] (empty document)
            skip_reason = record.get("skip_reason")
            context = {"public_body_id": bid, "file_url": record.get("file_url")}
            if skip_reason:
                context["skip_reason"] = skip_reason
                error_type = "SkippedDocument"
                error_message = f"document skipped: {skip_reason}"
            else:
                error_type = "NoMotionsExtracted"
                error_message = "document produced no motions"
            errors.append({
                "error_type": error_type,
                "error_message": error_message,
                "context": context,
            })
            continue
        meeting_date = record.get("meeting_date")
        if not meeting_date:
            errors.append({
                "error_type": "MissingMeetingDate",
                "error_message": "meeting_date unresolved; motion cannot get a stable id",
                "context": {"public_body_id": bid, "file_url": record.get("file_url")},
            })
            continue
        district = record.get("municipal_district")
        committee = record.get("committee")
        meeting_type = meeting_type_of(record)
        if (meeting_type == "municipal_district" and not district
                or meeting_type == "committee" and not committee):
            errors.append({
                "error_type": "MissingMeetingName",
                "error_message": f"{meeting_type} has no confirmed name; "
                                 "motion cannot get a stable id",
                "context": {"public_body_id": bid, "file_url": record.get("file_url")},
            })
            continue
        # Districts and committees meet on the same day as the council, so
        # the district or committee is part of the id.
        id_parts = [auth["slug"]]
        if meeting_type == "municipal_district":
            id_parts.append(slugify(district))
        elif meeting_type == "committee":
            id_parts.append(slugify(committee))
        id_prefix = "/".join([*id_parts, meeting_date])
        meeting_key = (bid, id_prefix)
        state = meeting_state.setdefault(meeting_key, {"seq": 0, "seen_texts": set()})
        for motion in motions:
            raw = repair(motion.get("motion_text") or "")
            norm = " ".join(raw.lower().split())
            if not norm or norm in state["seen_texts"]:
                continue  # duplicate within the meeting, or empty
            state["seen_texts"].add(norm)
            state["seq"] += 1
            status_label = map_status(motion.get("status_label"))
            if status_label == "not_recorded" and motion.get("status_label") not in (None, "not_recorded"):
                errors.append({
                    "error_type": "UnknownStatusLabel",
                    "error_message": f"unmapped status_label {motion.get('status_label')!r}",
                    "context": {"public_body_id": bid, "file_url": record.get("file_url")},
                })
            motion_id = f"{id_prefix}/m{state['seq']:03d}"
            if (status_label not in ("not_recorded", "withdrawn")
                    and only_referred(record.get("text"), motion["motion_text"])):
                if referred_out is not None:
                    referred_out.append({"motion_id": motion_id,
                                         "extracted_status": status_label,
                                         "file_url": record.get("file_url")})
                status_label = "not_recorded"
            elif bid in RULED_BODIES:
                decided = report_status(record.get("text"), motion["motion_text"])
                if decided == "not_recorded" and status_label not in ("carried", "not_carried"):
                    decided = None  # no decision here does not undo a later step
                if decided and decided != status_label:
                    if reports_out is not None:
                        reports_out.append({"motion_id": motion_id,
                                            "extracted_status": status_label,
                                            "status": decided,
                                            "file_url": record.get("file_url")})
                    status_label = decided
            text, redacted = redact_address(raw, bid, meeting_date)
            if not redacted:
                errors.append({
                    "error_type": "AddressRuleNotApplied",
                    "error_message": "motion left out: its home address could not be located",
                    "context": {"public_body_id": bid, "file_url": record.get("file_url"),
                                "motion_id": motion_id},
                })
                continue
            canonical.append({
                "motion_id": motion_id,
                "public_body_id": bid,
                "public_body_slug": auth["slug"],
                "public_body_name": auth["name"],
                "municipal_district": district,
                "committee": committee,
                "meeting_date": meeting_date,
                "meeting_type": meeting_type,
                "source_file_url": record.get("file_url"),
                "motion_text": text,
                "proposer": repair(motion.get("proposer")),
                "seconder": repair(motion.get("seconder")),
                "status": status_label,
            })

    return canonical, errors


def main():
    parser = argparse.ArgumentParser(
        description="Canonicalize extracted motions: status, date, id, dedupe"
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

    # Join slug/name from find_local_authorities (sibling step).
    la_path = step_dir.parent / "find_local_authorities" / "output.json"
    authorities = _authority_map(read_json(la_path))

    errors, referred, reports = [], [], []
    canonical, errors = canonicalize_records(
        input_data.get("results", []), authorities,
        body_id=args.public_body, errors_out=errors, referred_out=referred,
        reports_out=reports)

    # Shape-b merge-back for --public-body scoping.
    if args.public_body is not None and not args.force and output_path.exists():
        existing = read_json(output_path).get("results", [])
        canonical = merge_replacing_body(existing, canonical, args.public_body)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "total_records_output": len(canonical),
            "referred_to_committee": referred,
            "decided_by_staff_report": reports,
        },
        "results": canonical,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(canonical))
    print(f"Wrote {len(canonical)} canonical motions to {output_path}")


if __name__ == "__main__":
    main()
