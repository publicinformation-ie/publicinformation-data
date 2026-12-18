#!/usr/bin/env python3
"""List candidate successors for every open Climate Action Plan action.

Reads the derived action register, the chapter crosswalk and the newer Plan
edition's actions.json. For each open row (reconciliation == "open") it ranks up
to three candidate actions from the newer edition, limited to chapters mapped
by the crosswalk. An explicit "In addition to <ref>" citation in the newer
action's text is always included and flagged as `complements`.

This is a review aid only: candidates are never published in a dataset table or
bundle file, and the script writes nothing under `public/`.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = REPO_ROOT / "public" / "documents" / "climate-action-plan-2026-2027"
DEFAULT_STEP_DIR = (REPO_ROOT / "pipelines" / "document_pipeline" / "steps"
                    / "build_series_files" / "climate-action-plan-2026-2027")
DEFAULT_ACTIONS = (REPO_ROOT / "pipelines" / "document_pipeline" / "steps"
                   / "build_action_files" / "climate-action-plan-2026-2027"
                   / "actions.json")
SECTORS_PATH = REPO_ROOT / "pipelines" / "actions_pipeline" / "cap_sectors.yml"
_IN_ADDITION_RE = re.compile(
    r"(?i)in addition to(?:\s+action)?\s+([A-Z]{2}/\d{2}/\d+(?:/[A-Z]|[A-Z])?)")
_STOP = {"the", "and", "for", "with", "from", "that", "this", "will", "are", "its",
         "into", "over", "under", "within", "their", "have", "has", "been", "not",
         "all", "any", "new", "more", "than", "through", "support", "deliver",
         "develop", "establish", "provide", "ensure", "including", "other"}


def _natural_key(value):
    parts = []
    for token in re.split(r"(\d+)", str(value or "")):
        if not token:
            continue
        parts.append((0, int(token)) if token.isdigit() else (1, token.upper()))
    return tuple(parts)


def _tokens(text) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if len(w) >= 3 and w not in _STOP}


def _sector_prefixes(path=SECTORS_PATH) -> set:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return {p for s in raw.get("sectors") or [] for p in s.get("prefixes") or []}


def explicit_complements(text: str) -> list[str]:
    return [m.group(1) for m in _IN_ADDITION_RE.finditer(text or "")]


def build_report(register: dict, crosswalk: dict, newer_actions,
                 sector_prefixes=None) -> dict:
    """The deterministic candidate report as a dict (and markdown-ready)."""
    actions = newer_actions.get("actions") if isinstance(newer_actions, dict) \
        else newer_actions
    actions = actions or []
    mappings = crosswalk.get("mappings") or []
    from_to = {}
    mapped_targets = set()
    for mapping in mappings:
        fs, ts = mapping.get("from_chapter_slug"), mapping.get("to_chapter_slug")
        if fs and ts:
            from_to.setdefault(fs, set()).add(ts)
        if ts:
            mapped_targets.add(ts)

    newer_rows = []
    for row in actions:
        chapter = row.get("plan_chapter_slug") or row.get("chapter_slug")
        newer_rows.append({
            "action_id": row.get("action_id"),
            "id": row.get("id"),
            "chapter_slug": chapter,
            "text": row.get("text") or row.get("action_text_clean") or "",
            "tokens": _tokens(row.get("text") or row.get("action_text_clean")),
        })
    by_id = {r["id"]: r for r in newer_rows if r["id"]}

    open_rows = [r for r in register.get("actions") or []
                 if r.get("reconciliation") == "open"]
    report_rows = []
    for row in open_rows:
        open_chapter = row.get("plan_chapter_slug") or row.get("chapter_slug")
        allowed = from_to.get(open_chapter, mapped_targets)
        allowed = {a for a in allowed if a in mapped_targets}
        tokens = _tokens(row.get("text"))
        explicit = {}
        for candidate in newer_rows:
            for match in _IN_ADDITION_RE.finditer(candidate["text"]):
                if match.group(1) == row.get("id"):
                    explicit[candidate["action_id"]] = match.group(0)
        candidates = []
        for cand in newer_rows:
            if cand["chapter_slug"] not in allowed:
                continue
            union = tokens | cand["tokens"]
            score = (len(tokens & cand["tokens"]) / len(union)) if union else 0.0
            is_explicit = cand["action_id"] in explicit
            if not is_explicit and score <= 0:
                continue
            candidates.append({
                "action_id": cand["action_id"],
                "id": cand["id"],
                "chapter_slug": cand["chapter_slug"],
                "score": round(score, 4),
                "relationship": "complements" if is_explicit else None,
                "evidence": explicit.get(cand["action_id"], ""),
                "text": cand["text"],
            })
        candidates.sort(key=lambda c: (
            0 if c["relationship"] == "complements" else 1,
            -c["score"], _natural_key(c["id"]), c["action_id"] or ""))
        report_rows.append({
            "action_id": row.get("action_id"),
            "id": row.get("id"),
            "plan_slug": row.get("plan_slug"),
            "edition_year": row.get("edition_year"),
            "text": row.get("text"),
            "candidates": candidates[:3],
        })
    return {
        "series": register.get("series"),
        "newest_doc": register.get("newest_doc"),
        "open_count": len(report_rows),
        "rows": report_rows,
    }


def render_markdown(report: dict) -> str:
    lines = [
        "# Climate Action Plan legacy successor candidates",
        "",
        "Generated by `scripts/legacy_successor_candidates.py` from the action "
        "register, the chapter crosswalk and the newer edition's `actions.json`. "
        "Candidates are review aids only and are not published.",
        "",
        f"- Open rows: {report.get('open_count', 0)}",
        f"- Newest edition: `{report.get('newest_doc')}`",
        "",
        "Each open row lists up to three candidates from crosswalk-mapped chapters, "
        "ranked by token overlap; an explicit \"In addition to <ref>\" citation is "
        "always included and flagged `complements`.",
        "",
    ]
    for row in report.get("rows") or []:
        lines.append(f"## `{row['id']}` — `{row['plan_slug']}`")
        lines.append("")
        lines.append(f"> {row.get('text') or ''}")
        lines.append("")
        if not row["candidates"]:
            lines.append("No candidates in crosswalk-mapped chapters.")
            lines.append("")
            continue
        for cand in row["candidates"]:
            flag = " **complements**" if cand["relationship"] == "complements" else ""
            lines.append(f"- `{cand['id']}` (`{cand['action_id']}`) — "
                         f"chapter `{cand['chapter_slug']}`, score {cand['score']}{flag}")
            if cand.get("evidence"):
                lines.append(f"  - evidence: \"{cand['evidence']}\"")
            lines.append(f"  - text: {cand.get('text', '')}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _default_path(public_path: Path, step_path: Path) -> Path:
    return public_path if public_path.is_file() else step_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="List candidate successors for open CAP actions")
    parser.add_argument("--register", type=Path, default=None)
    parser.add_argument("--crosswalk", type=Path, default=None)
    parser.add_argument("--newer-actions", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None,
                        help="Write the markdown report here; default stdout. "
                             "Never permitted under public/.")
    args = parser.parse_args(argv)
    if args.output is not None:
        out = args.output.resolve()
        public_root = (REPO_ROOT / "public").resolve()
        if out == public_root or public_root in out.parents:
            raise SystemExit("refusing to write a candidate report under public/")
    register_path = args.register or _default_path(
        DEFAULT_DIR / "action-register.json", DEFAULT_STEP_DIR / "action-register.json")
    crosswalk_path = args.crosswalk or _default_path(
        DEFAULT_DIR / "crosswalk.json", DEFAULT_STEP_DIR / "crosswalk.json")
    actions_path = args.newer_actions or _default_path(
        DEFAULT_DIR / "actions.json", DEFAULT_ACTIONS)
    report = build_report(
        json.loads(register_path.read_text(encoding="utf-8")),
        json.loads(crosswalk_path.read_text(encoding="utf-8")),
        json.loads(actions_path.read_text(encoding="utf-8")))
    text = render_markdown(report)
    if args.output is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
