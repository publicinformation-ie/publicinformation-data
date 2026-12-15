#!/usr/bin/env python3
"""Suggest roster-backed merges for the person registry (hand-run tool).

Inputs: the councillors roster (`--roster`), the motions corpus
(`--corpus`), the person registry (`--registry`) and the Tier-1 review
file (`--review`). Outputs `roster-review.json` (machine-readable
suggestions, all `"approved": false`) and `roster-review.md` (a digest
grouped by council) in `--out-dir`. Nothing is merged automatically;
approve suggestions in the JSON and run `apply_roster_suggestions.py`.

Councillor names come from contactyourtd.ie, an independent, manually
maintained aggregator that is not an official source. Its list may lag
resignations and co-options. Treat each suggestion as a lead to confirm,
not as proof.
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

try:
    from steps.normalize_person_names.roster_suggest import build_suggestions
except ImportError:  # run as a plain script from this directory
    sys.path.insert(0, str(Path(__file__).parent))
    from roster_suggest import build_suggestions


def _load(path: str):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return data.get("results", data)
    return data


def _load_roster(path: str):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        if not isinstance(data.get("results"), list):
            raise ValueError(f"roster {path} has no results list")
        return data["results"]
    if not isinstance(data, list):
        raise ValueError(f"roster {path} is not a list or {{results: [...]}}")
    return data


def render_digest(doc: dict) -> str:
    lines = [doc.get("caveat", ""), ""]
    lines += ["## Roster list dates", "",
              "| Council | Last update |", "|---|---|"]
    for slug in sorted(doc.get("council_last_update") or {}):
        lines.append(f"| {slug} | {doc['council_last_update'][slug]} |")
    lines.append("")

    def grouped(items, key):
        out: dict[str, list] = defaultdict(list)
        for item in items:
            out[item.get(key, "")].append(item)
        return out

    lines += ["## Suggestions", ""]
    all_sugg = doc.get("suggestions", [])
    merges = sum(1 for s in all_sugg if s.get("kind") == "merge")
    displays = sum(1 for s in all_sugg if s.get("kind") == "display_change")
    links = sum(1 for s in all_sugg if s.get("kind") == "link")
    lines.append(
        f"{len(all_sugg)} suggestion(s): {merges} merge(s), "
        f"{displays} display change(s), {links} link(s).")
    lines.append("")
    sugg = grouped(all_sugg, "public_body_slug")
    if not sugg:
        lines.append("None.")
    for slug in sorted(sugg):
        lines += [f"### {slug}", ""]
        for s in sugg[slug]:
            if s["kind"] == "merge":
                target = f"merge into `{s['target_key']}`"
            elif s["kind"] == "link":
                target = f"link `{(s.get('roster') or {}).get('councillor_id')}`"
            else:
                target = f"display `{s.get('display')}`"
            flags = f" ({', '.join(s['flags'])})" if s.get("flags") else ""
            src_range = " .. ".join(str(d) for d in s.get("source_range") or [])
            span = ""
            if "source_current_term_count" in s:
                span = (f" [{s.get('source_current_term_count')} current term, "
                        f"{s.get('source_earlier_term_count')} earlier/undated]")
            lines.append(
                f"- `{s['source_key']}` ({s['case']}, {s.get('source_count')} "
                f"occurrence(s){span}, {src_range}) -> {target}; roster: "
                f"{s['roster'].get('name')} [{s['roster'].get('lea_name')}]"
                f"{flags} — {s['roster'].get('source_url')}")
        lines.append("")

    lines += ["## Unsettled", ""]
    uns = grouped(doc.get("unsettled", []), "public_body_slug")
    if not uns:
        lines.append("None.")
    for slug in sorted(uns):
        lines += [f"### {slug}", ""]
        for u in uns[slug]:
            lines.append(f"- `{u['source_key']}` ({u['case']}): "
                         f"{u['reason']} — {u['detail']}")
        lines.append("")

    lines += ["## Registry keys not on the roster (current term)", ""]
    nor = grouped(doc.get("not_on_roster", []), "public_body_slug")
    if not nor:
        lines.append("None.")
    for slug in sorted(nor):
        lines += [f"### {slug}", ""]
        for r in nor[slug]:
            rng = " .. ".join(str(d) for d in r.get("range") or [])
            lines.append(f"- `{r['key']}` ({r.get('count')} occurrence(s), {rng})")
        lines.append("")

    lines += ["## Stale links", ""]
    stale = sorted(
        doc.get("stale_links") or [],
        key=lambda r: (r.get("public_body_slug", ""), r.get("key", "")))
    if not stale:
        lines.append("None.")
    else:
        for sl in stale:
            lines.append(
                f"- {sl['public_body_slug']}: `{sl['key']}` stored "
                f"`{sl['councillor_id']}` is no longer on the roster")
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", required=True,
                        help="canonicalize_roster output.json ({results: [...]})")
    parser.add_argument("--corpus", required=True,
                        help="canonical motions output.json ({results: [...]})")
    parser.add_argument("--registry", required=True, help="persons.json")
    parser.add_argument("--review", required=True,
                        help="Tier-1 review-candidates.json from generate_persons.py")
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    roster = _load_roster(args.roster)
    records = _load(args.corpus)
    registry = _load(args.registry)
    review = _load(args.review)
    if isinstance(review, list) or not isinstance(review, dict):
        review = {}

    doc = build_suggestions(roster, records, registry, review)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "roster-review.json").write_text(
        json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "roster-review.md").write_text(
        render_digest(doc), encoding="utf-8")
    print(f"{len(doc['suggestions'])} suggestion(s), "
          f"{len(doc['unsettled'])} unsettled, "
          f"{len(doc['not_on_roster'])} not on roster -> {out_dir}")


if __name__ == "__main__":
    main()
