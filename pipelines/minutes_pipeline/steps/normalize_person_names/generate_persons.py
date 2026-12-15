#!/usr/bin/env python3
"""Generate the person registry (persons.json) and Tier-1 merge candidates.

Reads a motions corpus shaped like canonicalize_motions output, writes the
registry entries (one display form per body+person key) and a review file
listing merge candidates for a human to rule on — nothing here merges on its
own; approved merges are recorded by hand in persons.json merged_from.

Regeneration preserves reviewed display/merged_from/reason/source_method
fields for keys that still exist, and lists removed keys in the review file."""
import argparse
import collections
import json
import sys
from pathlib import Path

try:
    from steps.normalize_person_names.person_names import (
        is_single_person_value, person_key, tidy_display,
    )
except ImportError:  # run as a plain script from this directory
    sys.path.insert(0, str(Path(__file__).parent))
    from person_names import is_single_person_value, person_key, tidy_display


def _occurrences(records):
    """(slug, key, tidy, date) per non-comma, non-role-only person value."""
    out = []
    for r in records:
        slug = r.get("public_body_slug")
        date = r.get("meeting_date")
        for field in ("proposer", "seconder"):
            raw = r.get(field)
            if not is_single_person_value(raw):
                continue
            tidy = tidy_display(raw)
            key = person_key(raw)
            out.append((slug, key, tidy, date))
    return out


def _date_range(dates):
    ds = sorted(d for d in dates if d)
    return [ds[0], ds[-1]] if ds else [None, None]


def build_entries(records):
    forms = collections.defaultdict(collections.Counter)
    counts = collections.Counter()
    for slug, key, tidy, _date in _occurrences(records):
        forms[(slug, key)][tidy] += 1
        counts[(slug, key)] += 1
    entries = []
    for (slug, key) in sorted(forms):
        display = sorted(
            forms[(slug, key)].items(),
            key=lambda kv: (-kv[1], len(kv[0]), kv[0]),
        )[0][0]
        entries.append({
            "public_body_slug": slug,
            "key": key,
            "display": display,
            "merged_from": [],
            "count": counts[(slug, key)],
        })
    return entries


def _per_body_key_stats(records):
    """{(slug, key): {"count", "range"}} over the occurrence pool."""
    stats = {}
    for slug, key, _tidy, date in _occurrences(records):
        s = stats.setdefault((slug, key), {"count": 0, "dates": []})
        s["count"] += 1
        if date:
            s["dates"].append(date)
    for s in stats.values():
        s["range"] = _date_range(s["dates"])
    return stats


def _compatible_full(initial_key, full_key):
    it, ft = initial_key.split(), full_key.split()
    if len(ft) < 2 or not ft[0].startswith(it[0]) or ft[-1] != it[-1]:
        return False
    return len(it) == 2 or ft[1:-1] == it[1:-1]


def initial_full_candidates(records):
    """(candidates, ambiguous): initial keys vs compatible full-name keys."""
    stats = _per_body_key_stats(records)
    by_body = collections.defaultdict(list)
    for (slug, key) in stats:
        by_body[slug].append(key)
    candidates, ambiguous = [], []
    for slug in sorted(by_body):
        keys = by_body[slug]
        fulls = [k for k in keys if len(k.split()[0]) > 1]
        for ikey in sorted(k for k in keys if len(k.split()[0]) == 1):
            compat = sorted(f for f in fulls if _compatible_full(ikey, f))
            if len(compat) == 1:
                candidates.append({
                    "public_body_slug": slug,
                    "initial_key": ikey,
                    "full_key": compat[0],
                    "initial_count": stats[(slug, ikey)]["count"],
                    "full_count": stats[(slug, compat[0])]["count"],
                    "initial_range": stats[(slug, ikey)]["range"],
                    "full_range": stats[(slug, compat[0])]["range"],
                })
            elif len(compat) > 1:
                ambiguous.append({
                    "public_body_slug": slug,
                    "initial_key": ikey,
                    "compatible_full_keys": compat,
                    "initial_count": stats[(slug, ikey)]["count"],
                    "initial_range": stats[(slug, ikey)]["range"],
                })
    return candidates, ambiguous


def surname_only_candidates(records):
    """(candidates, ambiguous) for one-token (surname-only) keys."""
    stats = _per_body_key_stats(records)
    surname_only = collections.defaultdict(list)  # (slug, token) -> dates
    for slug, key, _tidy, date in _occurrences(records):
        if len(key.split()) == 1:
            surname_only[(slug, key)].append(date)
    candidates, ambiguous = [], []
    for (slug, surname) in sorted(surname_only):
        dates = surname_only[(slug, surname)]
        persons = sorted(
            k for (s, k) in stats
            if s == slug and len(k.split()) >= 2 and k.split()[-1] == surname
        )
        base = {
            "public_body_slug": slug,
            "surname_key": surname,
            "occurrences": len(dates),
            "surname_range": _date_range(dates),
        }
        if not persons:
            ambiguous.append({**base, "reason": "no_known_person", "person_keys": []})
        elif len(persons) > 1:
            ambiguous.append({**base, "reason": "multiple_persons", "person_keys": persons})
        else:
            lo, hi = stats[(slug, persons[0])]["range"]
            if lo is not None and all(d and lo <= d <= hi for d in dates):
                candidates.append({**base, "target_key": persons[0],
                                   "target_range": [lo, hi]})
            else:
                ambiguous.append({**base, "reason": "out_of_range",
                                  "person_keys": persons})
    return candidates, ambiguous


def _edit_distance_one(a, b):
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b):
        a, b = b, a
    i = j = diffs = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
        else:
            j += 1
            diffs += 1
        if diffs > 1:
            return False
    return True


def surname_spelling_candidates(records):
    """Same-body surname pairs at edit distance 1 sharing a compatible initial."""
    stats = _per_body_key_stats(records)
    by_body = collections.defaultdict(list)  # slug -> keys with >=2 tokens
    for (slug, key) in stats:
        if len(key.split()) >= 2:
            by_body[slug].append(key)
    out = []
    for slug in sorted(by_body):
        surnames = {}
        for key in by_body[slug]:
            s = surnames.setdefault(key.split()[-1],
                                    {"count": 0, "dates": [], "keys": set()})
            s["count"] += stats[(slug, key)]["count"]
            s["dates"] += stats[(slug, key)]["dates"]
            s["keys"].add(key)
        names = sorted(surnames)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if surnames[a]["count"] < 3 or surnames[b]["count"] < 3:
                    continue
                if not _edit_distance_one(a, b):
                    continue
                shared = any(
                    _compatible_full(ka, kb) or _compatible_full(kb, ka)
                    or ka.split()[0][0] == kb.split()[0][0]
                    for ka in surnames[a]["keys"] for kb in surnames[b]["keys"]
                )
                if not shared:
                    continue
                out.append({
                    "public_body_slug": slug,
                    "surname_a": a,
                    "surname_b": b,
                    "count_a": surnames[a]["count"],
                    "count_b": surnames[b]["count"],
                    "range_a": _date_range(surnames[a]["dates"]),
                    "range_b": _date_range(surnames[b]["dates"]),
                    "keys_a": sorted(surnames[a]["keys"]),
                    "keys_b": sorted(surnames[b]["keys"]),
                })
    return out


def merge_with_existing(entries, existing):
    """Preserve reviewed fields and merges; return (entries, removed_keys).

    Merged-away source keys are not re-emitted as standalone entries (their
    generated count is folded into the target), so the regenerated registry
    still passes build_lookup. Only manually reviewed displays are kept; auto
    frequency displays refresh from the corpus."""
    old = {(e.get("public_body_slug"), e.get("key")): e for e in existing}
    new_slots = {(e["public_body_slug"], e["key"]) for e in entries}
    removed = sorted(
        f"{slug}:{key}" for (slug, key) in old if (slug, key) not in new_slots
    )
    generated_counts = {
        (e["public_body_slug"], e["key"]): e["count"] for e in entries
    }
    merged_sources = {
        (e["public_body_slug"], k)
        for e in existing
        if (e.get("public_body_slug"), e.get("key")) in new_slots
        for k in e.get("merged_from", [])
    }
    kept = []
    for entry in entries:
        slot = (entry["public_body_slug"], entry["key"])
        if slot in merged_sources:
            continue
        prev = old.get(slot)
        if prev:
            if prev.get("source_method") == "manual" and prev.get("display"):
                entry["display"] = prev["display"]
            for field in ("merged_from", "reason", "source_method", "councillor_id"):
                if prev.get(field) not in (None, [], ""):
                    entry[field] = prev[field]
            folded = sum(
                generated_counts.get((entry["public_body_slug"], k), 0)
                for k in entry.get("merged_from", [])
            )
            entry["count"] += folded
        kept.append(entry)
    return kept, removed


def main():
    parser = argparse.ArgumentParser(
        description="Generate persons.json registry and Tier-1 review candidates")
    parser.add_argument("--corpus", required=True,
                        help="canonical motions output.json ({results: [...]})")
    parser.add_argument("--registry", required=True)
    parser.add_argument("--review", required=True)
    args = parser.parse_args()

    corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8"))
    records = corpus.get("results", []) if isinstance(corpus, dict) else corpus

    registry_path = Path(args.registry)
    existing = []
    if registry_path.exists():
        existing = json.loads(registry_path.read_text(encoding="utf-8"))

    entries = build_entries(records)
    entries, removed_keys = merge_with_existing(entries, existing)

    ic, ia = initial_full_candidates(records)
    sc, sa = surname_only_candidates(records)
    review = {
        "corpus_records": len(records),
        "registry_entries": len(entries),
        "initial_full": {"candidates": ic, "ambiguous": ia},
        "surname_only": {"candidates": sc, "ambiguous": sa},
        "surname_spelling": surname_spelling_candidates(records),
        "removed_keys": removed_keys,
    }
    registry_path.write_text(
        json.dumps(entries, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    review_path = Path(args.review)
    review_path.parent.mkdir(parents=True, exist_ok=True)
    review_path.write_text(
        json.dumps(review, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"registry: {len(entries)} entries -> {args.registry}")
    print(f"review: {len(ic)} initial/full candidates, {len(ia)} ambiguous; "
          f"{len(sc)} surname-only candidates, {len(sa)} ambiguous; "
          f"{len(review['surname_spelling'])} spelling pairs -> {args.review}")


if __name__ == "__main__":
    main()
