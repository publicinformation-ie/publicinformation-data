#!/usr/bin/env python3
"""Propose person-name merge candidates for maintainer review (pure core + CLI).

Reads the committed person registry (`persons.json`) for one council and the
currently published per-body motions CSV for counts/date ranges. Nothing here
writes `persons.json` or merges automatically: pairs are proposals for the
review page, which records confirm/reject decisions.
"""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

NICKNAMES = {
    "eddie": "edward",
    "jim": "james",
    "jimmy": "james",
    "willie": "william",
    "nick": "nicholas",
    "mick": "michael",
    "mike": "michael",
    "tommy": "thomas",
    "tom": "thomas",
    "paddy": "patrick",
    "pat": "patrick",
    "patsy": "patrick",
}


def _canonical_first(token):
    return NICKNAMES.get(token, token)


def _damerau_levenshtein(a, b):
    """Optimal-string-alignment Damerau-Levenshtein distance."""
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    d = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        d[i][0] = i
    for j in range(lb + 1):
        d[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(
                d[i - 1][j] + 1,
                d[i][j - 1] + 1,
                d[i - 1][j - 1] + cost,
            )
            if (i > 1 and j > 1
                    and a[i - 1] == b[j - 2]
                    and a[i - 2] == b[j - 1]):
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[la][lb]


def _strip_middle_initials(tokens):
    if len(tokens) < 3:
        return tokens
    return [tokens[0], *[t for t in tokens[1:-1] if len(t) > 1], tokens[-1]]


def names_likely_same(a_key, b_key):
    """Conservative pair rule for two full-name keys (>= 2 tokens each)."""
    if not isinstance(a_key, str) or not isinstance(b_key, str):
        return False
    ta, tb = a_key.split(), b_key.split()
    if len(ta) < 2 or len(tb) < 2:
        return False
    fa, fb = ta[0], tb[0]
    sa, sb = ta[-1], tb[-1]

    if _strip_middle_initials(ta) == _strip_middle_initials(tb):
        return True
    if (len(fa) == 1 and len(fb) > 1 and fb.startswith(fa)
            and ta[1:] == tb[1:]):
        return True
    if (len(fb) == 1 and len(fa) > 1 and fa.startswith(fb)
            and ta[1:] == tb[1:]):
        return True
    if len(ta) < len(tb) and tb[-len(ta):] == ta:
        return True
    if len(tb) < len(ta) and ta[-len(tb):] == tb:
        return True
    if _damerau_levenshtein(a_key.replace(" ", ""),
                            b_key.replace(" ", "")) <= 1:
        return True

    if sa == sb:
        if fa == fb or _canonical_first(fa) == _canonical_first(fb):
            return True
        if _damerau_levenshtein(fa, fb) <= 2:
            return True
    if _canonical_first(fa) == _canonical_first(fb):
        if _damerau_levenshtein(sa, sb) <= 1:
            return True
    return False


def _canonical_score(entry):
    return (
        entry.get("councillor_id") is not None,
        entry.get("count", 0),
        entry.get("key", ""),
    )


def _conflicting_ids(a, b):
    ca, cb = a.get("councillor_id"), b.get("councillor_id")
    return bool(ca and cb and ca != cb)


def propose_merges(entries, slug):
    """Return proposed source_key -> target_key merges for one council."""
    scoped = [e for e in entries if e.get("public_body_slug") == slug]
    full = [e for e in scoped if len(e.get("key", "").split()) >= 2]
    single = [e for e in scoped if len(e.get("key", "").split()) == 1]

    parent = {e["key"]: e["key"] for e in full}

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i, a in enumerate(full):
        for b in full[i + 1:]:
            if a["key"] == b["key"]:
                continue
            if _conflicting_ids(a, b):
                continue
            if names_likely_same(a["key"], b["key"]):
                union(a["key"], b["key"])

    components = {}
    for e in full:
        components.setdefault(find(e["key"]), []).append(e)

    proposals = []
    canonical_target = {}
    for comp in components.values():
        cids = {e.get("councillor_id") for e in comp if e.get("councillor_id")}
        if len(cids) > 1:
            for e in comp:
                canonical_target[e["key"]] = None
            continue
        target = max(comp, key=_canonical_score)
        for e in comp:
            canonical_target[e["key"]] = target
        if len(comp) < 2:
            continue
        for e in comp:
            if e is target:
                continue
            proposals.append({
                "public_body_slug": slug,
                "source_key": e["key"],
                "target_key": target["key"],
            })

    for e in single:
        matched = [
            canonical_target.get(f["key"])
            for f in full
            if f["key"].split()[-1] == e["key"]
        ]
        by_target_key = {
            t["key"]: t for t in matched
            if t is not None and not _conflicting_ids(e, t)
        }
        if not by_target_key:
            continue
        target = max(by_target_key.values(), key=_canonical_score)
        proposals.append({
            "public_body_slug": slug,
            "source_key": e["key"],
            "target_key": target["key"],
        })

    proposals.sort(key=lambda p: (p["target_key"], p["source_key"]))
    return proposals


def published_stats(rows, entries, slug):
    """Per registry key counts/date ranges from published motion rows."""
    scoped = [e for e in entries if e.get("public_body_slug") == slug]
    display_to_key = {}
    for e in scoped:
        display = e.get("display")
        if display in display_to_key:
            raise ValueError(f"duplicate display {display!r} for {slug}")
        display_to_key[display] = e["key"]

    counts = {e["key"]: 0 for e in scoped}
    dates = {e["key"]: [] for e in scoped}
    for row in rows:
        for field in ("proposer", "seconder"):
            key = display_to_key.get(row.get(field))
            if key is None:
                continue
            counts[key] += 1
            date = row.get("meeting_date")
            if isinstance(date, str) and date:
                dates[key].append(date)

    stats = {}
    for e in scoped:
        key = e["key"]
        ds = dates[key]
        stats[key] = {
            "count": counts[key],
            "range": [min(ds), max(ds)] if ds else None,
        }
    return stats


def build_review_candidates(entries, slug, rows):
    """Proposed merges enriched with displays, counts and date ranges."""
    stats = published_stats(rows, entries, slug)
    by_key = {
        e["key"]: e for e in entries if e.get("public_body_slug") == slug
    }
    candidates = []
    for p in propose_merges(entries, slug):
        src = by_key[p["source_key"]]
        tgt = by_key[p["target_key"]]
        candidates.append({
            "id": f"{slug}:{p['source_key']}->{p['target_key']}",
            "public_body_slug": slug,
            "source_key": p["source_key"],
            "source_display": src["display"],
            "source_count": stats[src["key"]]["count"],
            "source_range": stats[src["key"]]["range"],
            "target_key": tgt["key"],
            "target_display": tgt["display"],
            "target_count": stats[tgt["key"]]["count"],
            "target_range": stats[tgt["key"]]["range"],
        })
    candidates.sort(key=lambda c: (
        c["target_display"].casefold(),
        c["source_display"].casefold(),
        c["id"],
    ))
    return candidates


def build_review_document(entries, slug, rows):
    return {
        "council": slug,
        "candidates": build_review_candidates(entries, slug, rows),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build name-merge review candidates for one council")
    parser.add_argument("--council", required=True)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--published-csv", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    entries = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError(f"registry is not a list: {args.registry}")
    with open(args.published_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    doc = build_review_document(entries, args.council, rows)
    doc = {
        "council": doc["council"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "candidates": doc["candidates"],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"{len(doc['candidates'])} candidates for {args.council} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
