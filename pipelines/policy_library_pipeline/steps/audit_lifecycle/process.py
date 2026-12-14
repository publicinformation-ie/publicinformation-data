#!/usr/bin/env python3
import argparse
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from lib.body_refs import slugify
from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from domain_model import STAGES

STEP_NAME = "audit_lifecycle"


def _error(error_type, message, context):
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def _hints_of(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def _source_matches_domain(source: dict, domain: dict) -> bool:
    hint = source.get("domain_hint")
    if hint is not None:
        return any(
            h == domain["domain_id"] or slugify(h) == slugify(domain["title"])
            for h in _hints_of(hint)
        )
    public_body_id = source.get("public_body_id")
    return (
        public_body_id is not None
        and public_body_id in (domain.get("owner_public_body_ids") or [])
    )


def audit_lifecycle(candidates: list, domain_register: list, fetch_rows: list,
                    searched_on=None) -> tuple:
    searched_on = searched_on or date.today().isoformat()
    rows, errors = [], []

    for domain in domain_register:
        domain_id = domain["domain_id"]
        domain_candidates = [
            c for c in candidates
            if domain_id in (c.get("domain_refs") or [])
            and c.get("match_status") != "conflict"
        ]
        searched_sources = []
        for source in fetch_rows:
            if not source.get("fetch_ok"):
                continue
            if _source_matches_domain(source, domain):
                source_id = source.get("source_id")
                if source_id and source_id not in searched_sources:
                    searched_sources.append(source_id)

        for stage in STAGES:
            stage_candidates = [
                c for c in domain_candidates if c.get("lifecycle_stage") == stage
            ]
            candidate_ids = []
            for candidate in stage_candidates:
                candidate_id = candidate.get("candidate_id")
                if candidate_id and candidate_id not in candidate_ids:
                    candidate_ids.append(candidate_id)
            if stage_candidates:
                if any(c.get("match_status") == "existing_document"
                       for c in stage_candidates):
                    status = "present_verified"
                else:
                    status = "present_listing"
            else:
                status = "not_found" if searched_sources else "requires_verification"
            rows.append({
                "domain_id": domain_id,
                "stage": stage,
                "status": status,
                "candidate_ids": candidate_ids,
                "searched_sources": list(searched_sources),
                "searched_on": searched_on,
            })
    return rows, errors


def main():
    parser = argparse.ArgumentParser(
        description="Audit each domain against the lifecycle stages with evidence"
    )
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    errors = []
    fetch_path = pipeline_dir / "steps" / "fetch_listings" / "output.json"
    fetch_rows = []
    if fetch_path.exists():
        try:
            fetch_rows = read_json(fetch_path).get("results", [])
        except Exception as e:
            errors.append(_error(
                "FetchOutputUnreadable",
                f"Could not read fetch_listings output {fetch_path}: {e}",
                {"path": str(fetch_path)},
            ))
    else:
        errors.append(_error(
            "FetchOutputMissing",
            f"fetch_listings output not found at {fetch_path}",
            {"path": str(fetch_path)},
        ))

    audit_rows, audit_errors = audit_lifecycle(
        input_data.get("results", []),
        input_data.get("domain_register", []),
        fetch_rows,
    )
    errors.extend(audit_errors)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "results": input_data.get("results", []),
        "domain_register": input_data.get("domain_register", []),
        "motion_clusters": input_data.get("motion_clusters", []),
        "lifecycle_audit": audit_rows,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(audit_rows))
    print(f"Wrote {len(audit_rows)} lifecycle audit rows to {output_path} "
          f"({len(errors)} errors)")


if __name__ == "__main__":
    main()
