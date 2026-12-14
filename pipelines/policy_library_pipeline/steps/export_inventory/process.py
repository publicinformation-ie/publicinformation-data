#!/usr/bin/env python3
import argparse
import copy
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.body_refs import slugify
from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

STEP_NAME = "export_inventory"
STEP_DIR = Path(__file__).parent


def build_exports(input_data: dict) -> tuple:
    candidates = input_data.get("results", [])
    domains = input_data.get("domain_register", [])
    clusters = input_data.get("motion_clusters", [])
    audit = input_data.get("lifecycle_audit", [])

    clusters_by_domain = {}
    for cluster in clusters:
        clusters_by_domain.setdefault(cluster.get("domain_id"), []).append(cluster)

    domain_register = []
    for domain in domains:
        record = copy.deepcopy(domain)
        record["motion_clusters"] = copy.deepcopy(
            clusters_by_domain.get(domain.get("domain_id"), []))
        domain_register.append(record)

    new_candidates = [
        candidate for candidate in candidates
        if candidate.get("match_status") == "new"
    ]
    document_candidates = []
    for candidate in new_candidates:
        record = copy.deepcopy(candidate)
        record["evidence_tier"] = "Tier 0"
        document_candidates.append(record)

    policy_groups = {}
    for candidate in new_candidates:
        policy_title = candidate.get("policy_title")
        if not policy_title:
            continue
        policy_id = slugify(policy_title)
        group = policy_groups.setdefault(policy_id, {
            "policy_id": policy_id,
            "policy_title": policy_title,
            "publisher_names": [],
            "domain_refs": [],
            "document_candidate_ids": [],
            "document_count": 0,
        })
        publisher = candidate.get("publisher_name")
        if publisher and publisher not in group["publisher_names"]:
            group["publisher_names"].append(publisher)
        for domain_ref in candidate.get("domain_refs") or []:
            if domain_ref not in group["domain_refs"]:
                group["domain_refs"].append(domain_ref)
        candidate_id = candidate.get("candidate_id")
        if candidate_id and candidate_id not in group["document_candidate_ids"]:
            group["document_candidate_ids"].append(candidate_id)
        group["document_count"] = len(group["document_candidate_ids"])
    policy_candidates = list(policy_groups.values())

    lifecycle_gaps = [
        copy.deepcopy(row) for row in audit
        if row.get("status") not in ("present_listing", "present_verified")
    ]

    files = {
        "domain_register.json": domain_register,
        "policy_candidates.json": policy_candidates,
        "document_candidates.json": document_candidates,
        "lifecycle_gaps.json": lifecycle_gaps,
    }
    status_counts = {}
    for candidate in candidates:
        status = candidate.get("match_status")
        status_counts[status] = status_counts.get(status, 0) + 1
    summary = {
        "domain_count": len(domain_register),
        "policy_candidate_count": len(policy_candidates),
        "document_candidate_count": len(document_candidates),
        "lifecycle_gap_count": len(lifecycle_gaps),
        "candidate_match_status_counts": status_counts,
    }
    return files, summary


def main():
    parser = argparse.ArgumentParser(
        description="Export the four policy library inventory artefacts"
    )
    add_common_args(parser)
    parser.add_argument("--output-dir", default=None,
                        help="Directory for the four JSON exports "
                             "(defaults to the export_inventory step directory)")
    args = parser.parse_args()

    step_dir = STEP_DIR
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    output_dir = Path(args.output_dir) if args.output_dir else step_dir

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    files, summary = build_exports(input_data)
    output_dir.mkdir(parents=True, exist_ok=True)
    file_results = []
    for file_name, content in files.items():
        write_json(output_dir / file_name, content)
        file_results.append({
            "file_name": file_name,
            "record_count": len(content),
        })

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "summary": summary,
        "results": file_results,
    })
    write_json(step_dir / "errors.json", [])
    write_status(step_dir, len(file_results))
    print(f"Wrote {len(file_results)} inventory files to {output_dir} ({summary})")


if __name__ == "__main__":
    main()
