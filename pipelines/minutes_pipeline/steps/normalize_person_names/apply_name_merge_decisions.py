#!/usr/bin/env python3
"""Apply maintainer-confirmed name-merge review decisions to persons.json.

Only decisions marked `"confirm"` are applied; rejects are ignored. Skips are
fail-closed: if any confirmed merge cannot be applied, no registry changes are
returned/written. Entries are copied before mutation; existing aliases and
counts are folded into the target.
"""
import argparse
import json
import sys
from pathlib import Path


def _copy_registry(registry):
    out = []
    for entry in registry:
        copy = dict(entry)
        if copy.get("merged_from"):
            copy["merged_from"] = list(copy["merged_from"])
        out.append(copy)
    return out


def apply_decisions(registry, decisions_doc, *, review_label):
    """Return (new_registry, applied_ids, skipped_messages)."""
    base = _copy_registry(registry)
    entries = _copy_registry(registry)
    index = {
        (e.get("public_body_slug"), e.get("key")): e for e in entries
    }
    owners = {}
    for e in entries:
        slug = e.get("public_body_slug")
        owners[(slug, e.get("key"))] = e
        for alias in e.get("merged_from", []) or []:
            owners[(slug, alias)] = e

    applied = []
    skipped = []
    decisions = decisions_doc.get("decisions") if isinstance(decisions_doc, dict) else None
    if not isinstance(decisions, dict):
        return base, [], ["decisions file has no decisions mapping"]

    ordered = sorted(
        decisions.items(),
        key=lambda item: (
            item[1].get("public_body_slug", "") if isinstance(item[1], dict) else "",
            item[1].get("source_key", "") if isinstance(item[1], dict) else "",
            item[0],
        ),
    )

    for candidate_id, rec in ordered:
        if not isinstance(rec, dict):
            skipped.append(f"{candidate_id}: decision is not an object")
            continue
        value = rec.get("decision")
        if value == "reject":
            continue
        if value != "confirm":
            skipped.append(f"{candidate_id}: unknown decision {value!r}")
            continue

        slug = rec.get("public_body_slug")
        source = rec.get("source_key")
        target = rec.get("target_key")
        if not all(isinstance(v, str) and v for v in (slug, source, target)):
            skipped.append(f"{candidate_id}: missing slug/source/target")
            continue
        if source == target:
            skipped.append(f"{candidate_id}: source and target are equal")
            continue

        src = index.get((slug, source))
        tgt = index.get((slug, target))
        if src is None or tgt is None:
            missing = source if src is None else target
            skipped.append(
                f"{candidate_id}: registry entry {missing!r} for {slug} no longer exists")
            continue
        if src is tgt:
            skipped.append(f"{candidate_id}: source and target entry are the same")
            continue

        src_cid = src.get("councillor_id")
        tgt_cid = tgt.get("councillor_id")
        if src_cid and src_cid != tgt_cid:
            skipped.append(
                f"{candidate_id}: source councillor_id {src_cid!r} conflicts with "
                f"target {tgt_cid!r}")
            continue

        new_aliases = [
            alias for alias in (list(src.get("merged_from", []) or []) + [source])
            if alias != target
        ]
        existing = tgt.setdefault("merged_from", [])
        alias_problem = None
        for alias in new_aliases:
            owner = owners.get((slug, alias))
            if owner is not None and owner is not src and owner is not tgt:
                alias_problem = f"alias {alias!r} already belongs to another entry"
                break
        if alias_problem:
            skipped.append(f"{candidate_id}: {alias_problem}")
            continue

        for alias in new_aliases:
            if alias not in existing:
                existing.append(alias)
            owners[(slug, alias)] = tgt

        tgt["count"] = (tgt.get("count") or 0) + (src.get("count") or 0)
        tgt["source_method"] = "manual"
        note = (f"{review_label}: maintainer-confirmed name merge "
                f"({source!r} -> {tgt.get('display')!r})")
        old_reason = tgt.get("reason")
        if old_reason:
            if note not in old_reason:
                tgt["reason"] = f"{old_reason}; {note}"
        else:
            tgt["reason"] = note

        entries.remove(src)
        index.pop((slug, source), None)
        for alias in list(src.get("merged_from", []) or []) + [source]:
            if owners.get((slug, alias)) is src:
                owners.pop((slug, alias), None)
        applied.append(candidate_id)

    if skipped:
        return base, [], skipped
    return entries, applied, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Apply confirmed name-merge review decisions to persons.json")
    parser.add_argument("--decisions", required=True)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--review-label", required=True)
    args = parser.parse_args(argv)

    registry = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    if not isinstance(registry, list):
        print(f"Fatal: registry is not a list: {args.registry}", file=sys.stderr)
        return 1
    doc = json.loads(Path(args.decisions).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("decisions"), dict):
        print("Fatal: decisions file must be an object with a decisions mapping",
              file=sys.stderr)
        return 1

    new, applied, skipped = apply_decisions(
        registry, doc, review_label=args.review_label)
    if skipped:
        for msg in skipped:
            print(f"Skipped {msg}", file=sys.stderr)
        print("No changes written", file=sys.stderr)
        return 1

    Path(args.registry).write_text(
        json.dumps(new, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    for cid in applied:
        print(f"applied {cid}")
    print(f"{len(applied)} applied -> {args.registry}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
