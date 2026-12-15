#!/usr/bin/env python3
"""Apply approved roster suggestions to persons.json.

Only suggestions marked `"approved": true` in the review file are applied.
A suggestion whose source or target entry is no longer in the registry is
reported and skipped, never forced. The registry is written back in its
existing order and format (indent=1 JSON).

Councillor names come from contactyourtd.ie, an independent, manually
maintained aggregator that is not an official source. Its list may lag
resignations and co-options. Treat each suggestion as a lead to confirm,
not as proof.
"""
import argparse
import json
import sys
from pathlib import Path


def _reason(doc: dict, slug: str, source_key: str, roster_name) -> str:
    dated = (doc.get("council_last_update") or {}).get(slug)
    return (f"roster (contactyourtd.ie, unofficial, list dated {dated}): "
            f"sole current {slug} councillor matching '{source_key}' "
            f"is {roster_name}")


def apply_suggestions(registry: list[dict], doc: dict):
    """Return (new registry, applied suggestion_ids, skipped messages)."""
    entries = [dict(e) for e in registry]
    for e in entries:
        if e.get("merged_from"):
            e["merged_from"] = list(e["merged_from"])
    index = {(e.get("public_body_slug"), e.get("key")): e for e in entries}

    applied: list[str] = []
    skipped: list[str] = []
    for sug in doc.get("suggestions", []):
        if not sug.get("approved"):
            continue
        slug = sug.get("public_body_slug")
        source = sug.get("source_key")
        sid = sug.get("suggestion_id") or f"{slug}/{source}"
        roster_name = (sug.get("roster") or {}).get("name")
        reason = _reason(doc, slug, source, roster_name)
        kind = sug.get("kind")

        if kind == "merge":
            target_key = sug.get("target_key")
            src = index.get((slug, source))
            tgt = index.get((slug, target_key))
            if src is None or tgt is None:
                missing = source if src is None else target_key
                skipped.append(
                    f"{sid}: skipped, registry entry {missing!r} "
                    f"for {slug} no longer exists")
                continue
            if source not in tgt.setdefault("merged_from", []):
                tgt["merged_from"].append(source)
            tgt["count"] = (tgt.get("count") or 0) + (src.get("count") or 0)
            tgt["source_method"] = "manual"
            tgt["reason"] = reason
            entries.remove(src)
            del index[(slug, source)]
            applied.append(sid)
        elif kind == "display_change":
            entry = index.get((slug, source))
            if entry is None:
                skipped.append(
                    f"{sid}: skipped, registry entry {source!r} "
                    f"for {slug} no longer exists")
                continue
            entry["display"] = sug.get("display")
            entry["source_method"] = "manual"
            entry["reason"] = reason
            applied.append(sid)
        else:
            skipped.append(f"{sid}: skipped, unknown suggestion kind {kind!r}")
    return entries, applied, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-file", required=True,
                        help="roster-review.json with approved suggestions")
    parser.add_argument("--registry", required=True,
                        help="persons.json to update in place")
    args = parser.parse_args()

    doc = json.loads(Path(args.review_file).read_text(encoding="utf-8"))
    registry_path = Path(args.registry)
    registry = json.loads(registry_path.read_text(encoding="utf-8"))

    new, applied, skipped = apply_suggestions(registry, doc)
    registry_path.write_text(
        json.dumps(new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for sid in applied:
        print(f"applied {sid}")
    for msg in skipped:
        print(f"Skipped {msg}", file=sys.stderr)
    print(f"{len(applied)} applied, {len(skipped)} skipped -> {args.registry}")


if __name__ == "__main__":
    main()
