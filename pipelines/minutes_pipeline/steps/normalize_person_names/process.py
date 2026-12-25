#!/usr/bin/env python3
"""Normalise proposer/seconder person names to one display form per body.

Sits between keep_published_motions and export_motions, so a reviewed name
merge also reaches motions that are already published. Only proposer and seconder change."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
    from lib.file_utils import read_json, write_json, write_status
    from steps.normalize_person_names.generate_persons import (
        initial_full_candidates,
        surname_only_candidates,
        surname_spelling_candidates,
    )
    from steps.normalize_person_names.person_names import (
        build_id_lookup,
        build_lookup,
        is_single_person_value,
        normalize_person,
        person_key,
    )
    from steps.normalize_person_names.roster_suggest import (
        build_suggestions,
        is_current_term_date,
    )
    from steps.normalize_person_names.suggest_from_roster import render_digest
except ImportError:  # run as a plain script from this directory
    REPO = Path(__file__).resolve().parents[4]
    sys.path.insert(0, str(REPO / "src"))
    sys.path.insert(0, str(REPO / "pipelines" / "minutes_pipeline"))
    from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
    from lib.file_utils import read_json, write_json, write_status
    from steps.normalize_person_names.generate_persons import (
        initial_full_candidates,
        surname_only_candidates,
        surname_spelling_candidates,
    )
    from steps.normalize_person_names.person_names import (
        build_id_lookup,
        build_lookup,
        is_single_person_value,
        normalize_person,
        person_key,
    )
    from steps.normalize_person_names.roster_suggest import (
        build_suggestions,
        is_current_term_date,
    )
    from steps.normalize_person_names.suggest_from_roster import render_digest

STEP_NAME = "normalize_person_names"
REGISTRY_NAME = "persons.json"
ROSTER_RELATIVE = Path(
    "pipelines/councillors_pipeline/steps/canonicalize_roster/output.json")
PACK_NAME = "roster-review.json"
DIGEST_NAME = "roster-review.md"
ROSTER_STALE_DAYS = 30


def load_registry(step_dir):
    """Registry lookup and merged-key set from step_dir/persons.json.

    A missing registry file is fatal: the step must not silently fall back to
    tidy-only for the whole corpus."""
    path = Path(step_dir) / REGISTRY_NAME
    if not path.exists():
        raise FileNotFoundError(f"registry missing: {path}")
    entries = json.loads(path.read_text(encoding="utf-8"))
    lookup = build_lookup(entries)
    merged = {
        (e["public_body_slug"], key)
        for e in entries for key in e.get("merged_from", [])
    }
    id_lookup = build_id_lookup(entries)
    return lookup, merged, id_lookup


def _count_unregistered(unreg, slug, key):
    per_body = unreg.setdefault(slug, {})
    per_body[key] = per_body.get(key, 0) + 1


def normalize_records(records, lookup, body_id=None, merged_keys=None,
                      id_lookup=None):
    """Return (records, notes). Copies each record, rewriting only proposer and
    seconder; records of other bodies are skipped when body_id is scoped."""
    merged_keys = merged_keys or set()
    id_lookup = id_lookup or {}
    out = []
    changed = registry_hits = tier1 = 0
    councillor_linked = councillor_unlinked = 0
    unregistered = {}
    for record in records:
        if body_id is not None and record.get("public_body_id") != body_id:
            continue
        slug = record.get("public_body_slug")
        copy = dict(record)
        rec_changed = False
        for field in ("proposer", "seconder"):
            raw = record.get(field)
            after = normalize_person(raw, slug, lookup)
            if after != raw:
                copy[field] = after
                rec_changed = True
            single = is_single_person_value(raw)
            key = person_key(raw) if single else ""
            if single:
                if lookup.get((slug, key)) is not None:
                    registry_hits += 1
                    if (slug, key) in merged_keys or key != person_key(lookup[(slug, key)]):
                        tier1 += 1
                else:
                    _count_unregistered(unregistered, slug, key)
            cid = None
            if single and is_current_term_date(record.get("meeting_date")):
                cid = id_lookup.get((slug, key))
            copy[f"{field}_councillor_id"] = cid
            if cid is not None:
                councillor_linked += 1
            elif single:
                councillor_unlinked += 1
        if rec_changed:
            changed += 1
        out.append(copy)
    notes = {
        "changed": changed,
        "registry_hits": registry_hits,
        "tier1_merges_applied": tier1,
        "councillor_linked": councillor_linked,
        "councillor_unlinked": councillor_unlinked,
        "unregistered_keys": unregistered,
    }
    return out, notes


def _roster_error(error_type: str, message: str, context: dict) -> dict:
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def build_review(records) -> dict:
    ic, ia = initial_full_candidates(records)
    sc, sa = surname_only_candidates(records)
    return {
        "initial_full": {"candidates": ic, "ambiguous": ia},
        "surname_only": {"candidates": sc, "ambiguous": sa},
        "surname_spelling": surname_spelling_candidates(records),
    }


def _suggestion_identity(sug: dict):
    return (sug.get("public_body_slug"), sug.get("kind"),
            sug.get("source_key"), sug.get("target_key"),
            (sug.get("roster") or {}).get("councillor_id"),
            sug.get("display"))


def _roster_path(step_dir) -> Path:
    return Path(step_dir).parents[3] / ROSTER_RELATIVE


def generate_roster_pack(step_dir, records, registry_entries, public_body):
    """Build the roster review pack (fail-soft caller wraps failures).

    Returns (metadata_dict, errors_list). Scoped runs never touch the pack."""
    if public_body is not None:
        return {"pack_written": False, "scope": "scoped"}, []

    step_dir = Path(step_dir)
    path = _roster_path(step_dir)
    if not path.exists():
        return (
            {"pack_written": False, "scope": "all", "roster_fetched_at": None},
            [_roster_error(
                "RosterMissing",
                f"roster not found: {path}; run councillors_pipeline first",
                {})],
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        if not isinstance(data.get("results"), list):
            raise ValueError(f"roster has no results list: {path}")
        roster = data["results"]
    else:
        roster = data
    if not isinstance(roster, list):
        raise ValueError(f"roster results is not a list: {path}")
    if not roster:
        return (
            {"pack_written": False, "scope": "all", "roster_fetched_at": None},
            [_roster_error("RosterMissing", "roster is empty", {})],
        )

    fetched_times = [
        rec["provenance"]["fetched_at"] for rec in roster
        if isinstance(rec, dict)
        and isinstance(rec.get("provenance"), dict)
        and rec["provenance"].get("fetched_at")
    ]
    fetched_at = max(fetched_times) if fetched_times else None
    errors = []
    roster_stale = False
    if not fetched_at:
        roster_stale = True
        errors.append(_roster_error(
            "StaleRoster",
            "roster has no provenance.fetched_at; cannot confirm freshness",
            {}))
    else:
        try:
            ts = datetime.fromisoformat(fetched_at)
        except ValueError:
            roster_stale = True
            errors.append(_roster_error(
                "StaleRoster",
                f"roster fetched_at {fetched_at!r} is unparseable; "
                "cannot confirm freshness",
                {"fetched_at": fetched_at}))
        else:
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - ts > timedelta(days=ROSTER_STALE_DAYS):
                roster_stale = True
                errors.append(_roster_error(
                    "StaleRoster",
                    f"roster fetched_at {fetched_at} is older than "
                    f"{ROSTER_STALE_DAYS} days",
                    {"fetched_at": fetched_at}))

    doc = build_suggestions(roster, records, registry_entries, build_review(records))

    old_path = step_dir / PACK_NAME
    if old_path.exists():
        try:
            old = json.loads(old_path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            raise ValueError(
                f"existing roster pack is unreadable: {old_path}; "
                f"fix or remove it before regenerating (pending approvals "
                f"would be lost): {exc}") from exc
        if not isinstance(old, dict):
            raise ValueError(
                f"existing roster pack is not a JSON object: {old_path}; "
                f"fix or remove it before regenerating (pending approvals "
                f"would be lost)")
        approved_ids = {
            _suggestion_identity(s)
            for s in old.get("suggestions", []) or []
            if isinstance(s, dict) and s.get("approved")
        }
        for s in doc["suggestions"]:
            if _suggestion_identity(s) in approved_ids:
                s["approved"] = True

    write_json(old_path, doc)
    (step_dir / DIGEST_NAME).write_text(render_digest(doc), encoding="utf-8")

    stale_by_slug: dict[str, list] = {}
    for sl in doc.get("stale_links", []):
        stale_by_slug.setdefault(sl["public_body_slug"], []).append(
            sl["councillor_id"])
    for slug in sorted(stale_by_slug):
        errors.append(_roster_error(
            "StaleCouncillorLink",
            f"stored councillor_id(s) for {slug} are no longer on the roster",
            {"public_body_slug": slug,
             "councillor_ids": sorted(stale_by_slug[slug])}))

    suggestions = doc["suggestions"]
    meta = {
        "pack_written": True,
        "scope": "all",
        "suggestions": len(suggestions),
        "merges": sum(1 for s in suggestions if s.get("kind") == "merge"),
        "display_changes": sum(
            1 for s in suggestions if s.get("kind") == "display_change"),
        "links": sum(1 for s in suggestions if s.get("kind") == "link"),
        "unsettled": len(doc.get("unsettled", [])),
        "not_on_roster": len(doc.get("not_on_roster", [])),
        "stale_links": len(doc.get("stale_links", [])),
        "roster_fetched_at": fetched_at,
        "roster_stale": roster_stale,
    }
    return meta, errors


def run(input_path, output_path, step_dir, public_body=None, force=False):
    step_dir = Path(step_dir)
    lookup, merged_keys, id_lookup = load_registry(step_dir)
    raw_input = read_json(input_path)
    unfiltered_records = raw_input.get("results", [])
    input_data = filter_by_public_body(raw_input, public_body)
    normalised, notes = normalize_records(
        input_data.get("results", []), lookup,
        body_id=public_body, merged_keys=merged_keys, id_lookup=id_lookup)

    output_path = Path(output_path)
    if public_body is not None and not force and output_path.exists():
        existing = read_json(output_path).get("results", [])
        normalised = merge_replacing_body(existing, normalised, public_body)

    registry_entries = json.loads(
        (step_dir / REGISTRY_NAME).read_text(encoding="utf-8"))
    try:
        roster_meta, roster_errors = generate_roster_pack(
            step_dir, unfiltered_records, registry_entries, public_body)
    except Exception as exc:
        roster_meta = {
            "pack_written": False,
            "scope": "scoped" if public_body is not None else "all",
        }
        roster_errors = [_roster_error("RosterSuggestFailed", str(exc), {})]

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "scope": "scoped" if public_body is not None else "all",
            "total_records_output": len(normalised),
            **notes,
            "roster": roster_meta,
        },
        "results": normalised,
    })
    write_json(step_dir / "errors.json", roster_errors)
    write_status(step_dir, len(normalised))
    return len(normalised), notes


def main():
    parser = argparse.ArgumentParser(
        description="Normalise proposer/seconder names to one form per body (deterministic)")
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    try:
        count, notes = run(args.input, args.output, step_dir,
                           public_body=args.public_body, force=args.force)
    except Exception as e:
        print(f"Fatal: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Wrote {count} records to {args.output} "
          f"({notes['changed']} changed, {notes['registry_hits']} registry hits, "
          f"{notes['tier1_merges_applied']} Tier-1 merges, "
          f"{sum(sum(v.values()) for v in notes['unregistered_keys'].values())} "
          f"unregistered)")


if __name__ == "__main__":
    main()
