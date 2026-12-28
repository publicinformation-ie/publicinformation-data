#!/usr/bin/env python3
"""Publish only the links and general remits that review.json accepts.

review.json:
  decisions: "<proposal_key>" -> {"decision": "accept"|"reject", "reason",
             "confirmed_by_user", "link_type" (optional correction)}
  manual_links: hand-added links with evidence, a reason and confirmed_by_user
Nothing the user has not confirmed reaches the public files.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.file_utils import append_errors, errors_outside_bodies, read_json, write_json, write_status

STEP_NAME = "apply_links"
LINK_TYPES = ("oversees", "names", "same_as")
LINK_FIELDS = ("unit_key", "public_body_id", "link_type", "evidence", "evidence_url", "retrieved")


def apply_review(units: list, proposals: list, review: dict, valid_ids: set) -> tuple[list[dict], list[dict], list[dict]]:
    decisions = review["decisions"]
    by_key = {u["unit_key"]: u for u in units}
    stale = sorted(set(decisions) - {p["proposal_key"] for p in proposals})
    if stale:
        raise ValueError(f"review.json has a stale decision, no longer proposed: {stale}")
    links, remits, errors = [], {}, []

    def hold(kind, message, unit_key, **context):
        errors.append({"step": STEP_NAME, "error_type": kind, "error_message": message,
                       "context": {"public_body_id": by_key[unit_key]["department_id"],
                                   "unit_key": unit_key, **context}})

    def publish(link):
        if link["link_type"] not in LINK_TYPES:
            raise ValueError(f"unknown link_type: {link['link_type']!r}")
        if link["public_body_id"] not in valid_ids:
            raise ValueError(f"unknown public_body_id: {link['public_body_id']!r}")
        if any((x["unit_key"], x["public_body_id"]) == (link["unit_key"], link["public_body_id"]) for x in links):
            raise ValueError(f"linked twice: {link['unit_key']} and {link['public_body_id']}")
        links.append({field: link[field] for field in LINK_FIELDS})

    for proposal in proposals:
        key, unit_key = proposal["proposal_key"], proposal["unit_key"]
        decision = decisions.get(key)
        if decision is None:
            hold("undecided_proposal", "no decision in review.json", unit_key, proposal_key=key)
            continue
        if decision["decision"] not in ("accept", "reject"):
            raise ValueError(f"{key}: decision must be accept or reject")
        if not decision.get("confirmed_by_user"):
            hold("awaiting_user_confirmation", "the user has not confirmed this decision", unit_key, proposal_key=key)
            continue
        if decision["decision"] == "reject":
            continue
        if proposal["kind"] == "general_remit":
            remits[unit_key] = proposal
        else:
            publish({**proposal, "link_type": decision.get("link_type", proposal["link_type"])})

    for link in review["manual_links"]:
        missing = [f for f in LINK_FIELDS + ("reason",) if not link.get(f)]
        if missing:
            raise ValueError(f"manual link lacks {missing}: {link}")
        if link["unit_key"] not in by_key:
            raise ValueError(f"manual link names an unknown unit: {link['unit_key']}")
        if not link.get("confirmed_by_user"):
            hold("awaiting_user_confirmation", "the user has not confirmed this manual link", link["unit_key"],
                 linked_body_id=link["public_body_id"])
            continue
        publish(link)

    linked = {link["unit_key"] for link in links}
    result = []
    for unit in units:
        key = unit["unit_key"]
        status = "linked" if key in linked else "general_remit" if key in remits else "none_found"
        remit = remits[key] if status == "general_remit" else None
        result.append({**unit, "body_link_status": status,
                       "general_remit_evidence": remit["evidence"] if remit else "",
                       "general_remit_source_url": remit["evidence_url"] if remit else ""})
    return result, links, errors


def main():
    parser = argparse.ArgumentParser(description="Apply reviewed link decisions to department units")
    parser.add_argument("--input", required=True, help="propose_body_links output.json")
    parser.add_argument("--output", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--public-body", type=int, default=None, dest="public_body")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    repo_root = step_dir.parent.parent.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    if not args.force and output_path.exists():
        print(f"Output exists at {output_path}, skipping (use --force to re-run)")
        return

    try:
        data = read_json(args.input)
        review = read_json(step_dir / "review.json")
        if args.public_body is not None:
            prefix = f"{args.public_body}/"
            review = {"decisions": {k: v for k, v in review["decisions"].items() if k.startswith(prefix)},
                      "manual_links": [x for x in review["manual_links"] if x["unit_key"].startswith(prefix)]}
        bodies = read_json(repo_root / "pipelines/foi_pipeline/steps/find_public_bodies/output.json")
        valid_ids = {b["public_body_id"] for b in bodies["public_bodies"]}
        units, links, errors = apply_review(data["units"], data["proposals"], review, valid_ids)
    except Exception as e:
        print(f"Fatal: {e}", file=sys.stderr)
        sys.exit(1)

    errors_path = step_dir / "errors.json"
    kept = [] if args.public_body is None else errors_outside_bodies(errors_path, {args.public_body})
    if errors_path.exists():
        errors_path.unlink()
    append_errors(step_dir, kept + errors)
    write_json(output_path, {
        "metadata": {"step": STEP_NAME, "completed_at": datetime.now(timezone.utc).isoformat()},
        "units": units,
        "links": links,
    })
    write_status(step_dir, len(units))
    print(f"{len(units)} units, {len(links)} links published; {len(errors)} items for review")


if __name__ == "__main__":
    main()
