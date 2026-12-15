#!/usr/bin/env python3
"""Apply approved roster suggestions to persons.json.

Only suggestions marked `"approved": true` in the review file are applied.
Exact-match `link` suggestions are applied as a class only when the review
file sets `"approve_links": true` and a roster is supplied with `--roster`;
each link is re-validated against that roster before it is written.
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

try:
    from steps.normalize_person_names.person_names import person_key
    from steps.normalize_person_names.roster_suggest import roster_key
except ImportError:  # run as a plain script from this directory
    sys.path.insert(0, str(Path(__file__).parent))
    from person_names import person_key
    from roster_suggest import roster_key


def _reason(doc: dict, slug: str, source_key: str, roster_name) -> str:
    dated = (doc.get("council_last_update") or {}).get(slug)
    return (f"roster (contactyourtd.ie, unofficial, list dated {dated}): "
            f"sole current {slug} councillor matching '{source_key}' "
            f"is {roster_name}")


def _check_id(sug: dict, slug: str):
    """Return (councillor_id, error). An id must be present and prefixed by slug."""
    cid = (sug.get("roster") or {}).get("councillor_id")
    if not cid or not isinstance(cid, str):
        return None, f"suggestion has no councillor_id for {slug}"
    if not cid.startswith(f"{slug}/") or len(cid) <= len(slug) + 1:
        return None, f"councillor_id {cid!r} does not belong to {slug}"
    return cid, None


def _write_id(entry: dict, cid: str, reason: str) -> None:
    entry["councillor_id"] = cid
    entry["source_method"] = "manual"
    entry["reason"] = reason


def _roster_key_matches(rec: dict, source: str) -> bool:
    first = rec.get("first_name") or ""
    last = rec.get("last_name") or ""
    rkey, _split = roster_key(first, last)
    unsplit = person_key(f"{first} {last}")
    return source in (rkey, unsplit)


def apply_suggestions(registry: list[dict], doc: dict, roster=None):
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
            cid, err = _check_id(sug, slug)
            if err is None and cid is not None and tgt.get("councillor_id") not in (None, cid):
                err = (f"target already has councillor_id "
                       f"{tgt.get('councillor_id')!r}, not overwriting with {cid!r}")
            if err is not None or cid is None:
                skipped.append(f"{sid}: skipped, {err}")
                continue
            if source not in tgt.setdefault("merged_from", []):
                tgt["merged_from"].append(source)
            for alias in src.get("merged_from", []) or []:
                if alias not in (target_key, source) and \
                        alias not in tgt["merged_from"]:
                    tgt["merged_from"].append(alias)
            tgt["count"] = (tgt.get("count") or 0) + (src.get("count") or 0)
            _write_id(tgt, cid, reason)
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
            cid, err = _check_id(sug, slug)
            if err is None and cid is not None and entry.get("councillor_id") not in (None, cid):
                err = (f"entry already has councillor_id "
                       f"{entry.get('councillor_id')!r}, not overwriting with {cid!r}")
            if err is not None or cid is None:
                skipped.append(f"{sid}: skipped, {err}")
                continue
            entry["display"] = sug.get("display")
            _write_id(entry, cid, reason)
            applied.append(sid)
        elif kind == "link":
            if not doc.get("approve_links"):
                skipped.append(
                    f"{sid}: skipped, link suggestions require class approval "
                    f"(approve_links: true) and a roster")
            continue  # class approval only, handled below
        else:
            skipped.append(f"{sid}: skipped, unknown suggestion kind {kind!r}")

    if doc.get("approve_links"):
        links = [s for s in doc.get("suggestions", []) if s.get("kind") == "link"]
        if roster is None:
            skipped.append(
                f"approve_links ignored: no roster given "
                f"({len(links)} link(s) not applied)")
        else:
            roster_by_id = {
                rec.get("councillor_id"): rec for rec in roster
                if rec.get("councillor_id")
            }
            for sug in links:
                slug = sug.get("public_body_slug")
                source = sug.get("source_key")
                sid = sug.get("suggestion_id") or f"{slug}/{source}"
                entry = index.get((slug, source))
                if entry is None:
                    skipped.append(
                        f"{sid}: skipped, registry entry {source!r} "
                        f"for {slug} no longer exists")
                    continue
                cid, err = _check_id(sug, slug)
                rec = None
                if err is None and cid is not None:
                    rec = roster_by_id.get(cid)
                    if rec is None:
                        err = f"councillor_id {cid!r} is no longer on the roster"
                if err is None and rec is not None:
                    rec_slug = rec.get("authority_slug") or rec.get(
                        "public_body_slug") or ""
                    if rec_slug != slug:
                        err = (f"roster record authority {rec_slug!r} "
                               f"does not match {slug!r}")
                if err is None and rec is not None:
                    if not _roster_key_matches(rec, source):
                        err = (f"roster name {rec.get('name')!r} no longer "
                               f"matches suggestion key {source!r}")
                if err is None and rec is not None:
                    matches = [
                        r for r in roster
                        if (r.get("authority_slug") or r.get(
                            "public_body_slug") or "") == slug
                        and _roster_key_matches(r, source)
                    ]
                    if len(matches) != 1:
                        err = (f"roster now has {len(matches)} records matching "
                               f"{source!r} for {slug}; exact-match link not unique")
                if (err is None and cid is not None and rec is not None
                        and entry.get("councillor_id") not in (None, cid)):
                    err = (f"entry already has councillor_id "
                           f"{entry.get('councillor_id')!r}, not overwriting with {cid!r}")
                if err is not None or cid is None or rec is None:
                    skipped.append(f"{sid}: skipped, {err}")
                    continue
                _write_id(entry, cid, _reason(
                    doc, slug, source, rec.get("name")))
                applied.append(sid)
    return entries, applied, skipped


def _load_roster(path: str):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        if not isinstance(data.get("results"), list):
            raise ValueError(f"roster {path} has no results list")
        return data["results"]
    if not isinstance(data, list):
        raise ValueError(f"roster {path} is not a list or {{results: [...]}}")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-file", required=True,
                        help="roster-review.json with approved suggestions")
    parser.add_argument("--registry", required=True,
                        help="persons.json to update in place")
    parser.add_argument("--roster",
                        help="canonicalize_roster output.json for bulk link validation")
    args = parser.parse_args()

    doc = json.loads(Path(args.review_file).read_text(encoding="utf-8"))
    registry_path = Path(args.registry)
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    roster = _load_roster(args.roster) if args.roster else None

    new, applied, skipped = apply_suggestions(registry, doc, roster=roster)
    registry_path.write_text(
        json.dumps(new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for sid in applied:
        print(f"applied {sid}")
    for msg in skipped:
        print(f"Skipped {msg}", file=sys.stderr)
    print(f"{len(applied)} applied, {len(skipped)} skipped -> {args.registry}")


if __name__ == "__main__":
    main()
