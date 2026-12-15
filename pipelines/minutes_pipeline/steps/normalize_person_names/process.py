#!/usr/bin/env python3
"""Normalise proposer/seconder person names to one display form per body.

Sits between canonicalize_motions and export_motions; also runs standalone on
the assembled publish file for backfill. Only proposer and seconder change."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
    from lib.file_utils import read_json, write_json, write_status
    from steps.normalize_person_names.person_names import (
        build_id_lookup,
        build_lookup,
        is_single_person_value,
        normalize_person,
        person_key,
    )
    from steps.normalize_person_names.roster_suggest import TERM_START
except ImportError:  # run as a plain script from this directory
    REPO = Path(__file__).resolve().parents[4]
    sys.path.insert(0, str(REPO / "src"))
    sys.path.insert(0, str(REPO / "pipelines" / "minutes_pipeline"))
    from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
    from lib.file_utils import read_json, write_json, write_status
    from steps.normalize_person_names.person_names import (
        build_id_lookup,
        build_lookup,
        is_single_person_value,
        normalize_person,
        person_key,
    )
    from steps.normalize_person_names.roster_suggest import TERM_START

STEP_NAME = "normalize_person_names"
REGISTRY_NAME = "persons.json"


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
            if single and (record.get("meeting_date") or "") >= TERM_START:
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


def run(input_path, output_path, step_dir, public_body=None, force=False):
    lookup, merged_keys, id_lookup = load_registry(step_dir)
    input_data = filter_by_public_body(read_json(input_path), public_body)
    normalised, notes = normalize_records(
        input_data.get("results", []), lookup,
        body_id=public_body, merged_keys=merged_keys, id_lookup=id_lookup)

    output_path = Path(output_path)
    if public_body is not None and not force and output_path.exists():
        existing = read_json(output_path).get("results", [])
        normalised = merge_replacing_body(existing, normalised, public_body)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "total_records_output": len(normalised),
            **notes,
        },
        "results": normalised,
    })
    write_json(Path(step_dir) / "errors.json", [])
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
