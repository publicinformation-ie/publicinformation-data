#!/usr/bin/env python3
"""Propose links from units to public bodies. Nothing here is published.

Looks for whole-word full names, and the reviewed short names in
short_names.json, in unit names and in captured role-page sentences.
apply_links publishes only what review.json accepts.
"""
import argparse
import csv
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.file_utils import append_errors, errors_outside_bodies, read_json, write_json, write_status

STEP_NAME = "propose_body_links"
BODIES_PATH = "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
BODIES_CSV = "public/latest/public-bodies/public-bodies.csv"

_OVERSIGHT = re.compile(r"\b(?:governance|oversight|oversees?|responsib(?:le|ility) for)\b", re.IGNORECASE)
_REMIT_SUBJECT = re.compile(r"\b(?:state bod(?:y|ies)|state boards?|agenc(?:y|ies)|aegis)\b", re.IGNORECASE)
_STRENGTH = {"names": 0, "oversees": 1, "same_as": 2}


def _quotes(text):
    """Pages and the body register differ in apostrophe style."""
    return text.replace("\u2019", "'")


def _plain(name):
    """A body or unit name without a leading 'The' or bracketed suffix."""
    text = " ".join(re.sub(r"\([^)]*\)", " ", _quotes(name)).split())
    return text[4:] if text.lower().startswith("the ") else text


def _matchers(bodies, short_names):
    """[(pattern, name, body ids)], longest name first."""
    names = {}
    for body in bodies:
        if body["name"].startswith("Department of "):
            continue
        plain = _plain(body["name"])
        # A one-word name ("Pobal") must keep its capital, or it matches prose.
        flags = re.IGNORECASE if " " in plain else 0
        names.setdefault((plain.casefold() if flags else plain, flags), (plain, set()))[1].add(body["public_body_id"])
    for short, ids in short_names.items():
        names[(short, 0)] = (short, set(ids if isinstance(ids, list) else [ids]))
    matchers = [(re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", flags), name, ids)
                for (_, flags), (name, ids) in names.items()]
    return sorted(matchers, key=lambda m: len(m[1]), reverse=True)


def _mentions(text, matchers):
    """[(name, ids)] found in text; a name inside a longer match is not counted."""
    found, taken = [], []
    for pattern, name, ids in matchers:
        for match in pattern.finditer(_quotes(text)):
            start, end = match.span()
            if any(start < e and s < end for s, e in taken):
                continue
            taken.append((start, end))
            found.append((name, ids))
    return found


def propose(units: list, bodies: list, short_names: dict, role_pages: dict) -> tuple[list[dict], list[dict]]:
    matchers = _matchers(bodies, short_names)
    department_of = {b["public_body_id"]: b.get("government_department_id") for b in bodies}
    proposals, errors = [], []

    for unit in units:
        quote = next((t for t in unit["role_titles"] if unit["name"] in t), unit["name"])
        # (text searched, quote, source, date, is the unit's own name)
        texts = [(unit["name"], quote, unit["source_url"], unit["retrieved"], True)]
        for url in unit["role_urls"]:
            page = role_pages.get(url)
            if page:
                texts += [(s, s, url, page["retrieved"], False) for s in page["sentences"]]

        links, remit, ambiguous = {}, None, set()
        for text, evidence, evidence_url, retrieved, is_name in texts:
            mentions = _mentions(text, matchers)
            source = {"evidence": evidence, "evidence_url": evidence_url, "retrieved": retrieved}
            for name, ids in mentions:
                if len(ids) > 1:
                    if name not in ambiguous:
                        ambiguous.add(name)
                        errors.append({"step": STEP_NAME, "error_type": "ambiguous_short_name",
                                       "error_message": "the name could mean more than one body",
                                       "context": {"public_body_id": unit["department_id"],
                                                   "unit_key": unit["unit_key"], "name": name,
                                                   "candidates": sorted(ids)}})
                    continue
                body_id = next(iter(ids))
                if is_name and _plain(text).casefold() == name.casefold():
                    link_type = "same_as"
                elif _OVERSIGHT.search(text):
                    link_type = "oversees"
                else:
                    link_type = "names"
                if body_id not in links or _STRENGTH[link_type] > _STRENGTH[links[body_id][0]]:
                    links[body_id] = (link_type, source)
            if remit is None and not mentions and _REMIT_SUBJECT.search(text) and _OVERSIGHT.search(text):
                remit = source

        for body_id, (link_type, source) in links.items():
            department = department_of.get(body_id)
            proposals.append({
                "proposal_key": f"{unit['unit_key']}|{body_id}|{link_type}", "unit_key": unit["unit_key"],
                "kind": "link", "public_body_id": body_id, "link_type": link_type, **source,
                "cross_department": department is not None and department != unit["department_id"]})
        if remit is not None:
            proposals.append({
                "proposal_key": f"{unit['unit_key']}|general_remit", "unit_key": unit["unit_key"],
                "kind": "general_remit", "public_body_id": None, "link_type": None, **remit,
                "cross_department": False})
    return proposals, errors


def load_bodies(repo_root: Path, departments: list) -> list:
    """Pipeline bodies, each with the id of its parent department if it has one."""
    bodies = read_json(repo_root / BODIES_PATH)["public_bodies"]
    department_ids = {d["slug"]: d["public_body_id"] for d in departments}
    with open(repo_root / BODIES_CSV, encoding="utf-8") as f:
        published = {row["name"]: row["government_department_id"].rsplit("/", 1)[-1] for row in csv.DictReader(f)}
    return [{**b, "government_department_id": department_ids.get(published.get(b["name"], ""))} for b in bodies]


def main():
    parser = argparse.ArgumentParser(description="Propose unit-to-body links for review")
    parser.add_argument("--input", required=True, help="resolve_units output.json")
    parser.add_argument("--output", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--public-body", type=int, default=None, dest="public_body")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    repo_root = pipeline_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    if not args.force and output_path.exists():
        print(f"Output exists at {output_path}, skipping (use --force to re-run)")
        return

    try:
        units = read_json(args.input)["units"]
        short_names = read_json(step_dir / "short_names.json")
        departments = read_json(pipeline_dir / "data/departments.json")
        role_pages = {page["role_url"]: page
                      for path in sorted((pipeline_dir / "data/role_pages").glob("*.json"))
                      for page in read_json(path)}
        bodies = load_bodies(repo_root, departments)
        proposals, errors = propose(units, bodies, short_names, role_pages)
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
        "proposals": proposals,
    })
    write_status(step_dir, len(proposals))
    print(f"{len(proposals)} proposals; {len(errors)} items for review")


if __name__ == "__main__":
    main()
