#!/usr/bin/env python3
"""Merge roles into units and give each unit its parents.

A unit is a department plus a name. override.json holds reviewed decisions:
  roles: "<role_url>|<title>" -> {"unit_name", "parent"} or {"exclude": reason}
  units: "<department_id>/<slug>" -> {"multi_parent_confirmed": true},
         {"merge_into": "<unit_key>"} or {"rename": "<name>"}
"""
import argparse
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from lib.body_refs import slugify
from lib.file_utils import append_errors, errors_outside_bodies, read_json, write_json, write_status

STEP_NAME = "resolve_units"


def unit_slug(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    text = text.replace("/", " ").replace("&", " and ")
    return re.sub(r"-{2,}", "-", slugify(text))


def _key(department_id, name):
    return f"{department_id}/{unit_slug(name)}"


def _error(kind, message, **context):
    return {"step": STEP_NAME, "error_type": kind, "error_message": message, "context": context}


def _apply_role_overrides(roles, unresolved, decisions):
    """(entries, still unresolved). An entry is one role's claim to a unit."""
    used, entries, remaining = set(), [], []
    meta = {}
    for role in roles:
        meta.setdefault(role["department_id"], {k: role[k] for k in ("source_url", "source_updated", "retrieved")})

    def entry(department_id, name, parent, title, url):
        entries.append({"department_id": department_id, "name": name, "parent": parent,
                        "title": title, "role_url": url})

    for role in roles:
        key = f"{role['role_url']}|{role['title']}"
        decision = decisions.get(key)
        if decision is not None:
            used.add(key)
            if "exclude" not in decision:
                entry(role["department_id"], decision["unit_name"], decision["parent"],
                      role["title"], role["role_url"])
        elif role["unit_name"]:
            parent = role["section"] if role["position"] == "report" else None
            entry(role["department_id"], role["unit_name"], parent or None, role["title"], role["role_url"])

    for item in unresolved:
        context = item["context"]
        key = f"{context.get('role_url')}|{context.get('title')}"
        decision = decisions.get(key)
        if decision is None:
            remaining.append(item)
            continue
        used.add(key)
        if "exclude" not in decision:
            entry(context["public_body_id"], decision["unit_name"], decision["parent"],
                  context["title"], context["role_url"])

    stale = sorted(set(decisions) - used)
    if stale:
        raise ValueError(f"override.json role keys not in the source: {stale}")
    return entries, remaining, meta


def _check_cycles(units):
    parents = {u["unit_key"]: u["parent_keys"] for u in units}
    done = set()

    def visit(key, path):
        if key in path:
            raise ValueError(f"parent cycle at {key}")
        if key in done:
            return
        for parent in parents.get(key, []):
            visit(parent, path | {key})
        done.add(key)

    for key in parents:
        visit(key, frozenset())


def resolve(roles: list, sections: list, unresolved: list, overrides: dict) -> tuple[list[dict], list[dict]]:
    entries, errors, meta = _apply_role_overrides(roles, unresolved, overrides["roles"])
    headings = [{"department_id": s["department_id"], "name": s["name"], "parent": None,
                 "title": None, "role_url": None} for s in sections]
    claims = headings + entries  # headings first, so their spelling wins

    decisions = overrides["units"]
    by_original = {}
    for claim in claims:
        by_original.setdefault(_key(claim["department_id"], claim["name"]), claim["name"])
    stale = sorted(set(decisions) - set(by_original))
    if stale:
        raise ValueError(f"override.json unit keys not in the source: {stale}")

    def final_name(department_id, name):
        decision = decisions.get(_key(department_id, name), {})
        if "rename" in decision:
            return decision["rename"]
        if "merge_into" in decision:
            target = decision["merge_into"]
            if target not in by_original:
                raise ValueError(f"merge_into target not in the source: {target}")
            return final_name(department_id, by_original[target])
        return name

    units, spellings = {}, {}
    for claim in claims:
        department_id = claim["department_id"]
        name = " ".join(final_name(department_id, claim["name"]).split())
        key = _key(department_id, name)
        spellings.setdefault(key, {}).setdefault(name.casefold(), name)
        unit = units.setdefault(key, {
            "unit_key": key, "department_id": department_id, "name": name,
            "parent_keys": [], "role_titles": [], "role_urls": [],
            **meta.get(department_id, {})})
        if claim["parent"]:
            parent = _key(department_id, final_name(department_id, claim["parent"]))
            if parent != key and parent not in unit["parent_keys"]:
                unit["parent_keys"].append(parent)
        for field, value in (("role_titles", claim["title"]), ("role_urls", claim["role_url"])):
            if value and value not in unit[field]:
                unit[field].append(value)

    for key, names in spellings.items():
        if len(names) > 1:
            unit = units.pop(key)
            errors.append(_error("slug_collision", "different names give one identifier; rename one in override.json",
                                 public_body_id=unit["department_id"], unit_key=key,
                                 names=sorted(names.values()), role_urls=unit["role_urls"]))
    collided = {e["context"]["unit_key"] for e in errors if e["error_type"] == "slug_collision"}
    for key, unit in units.items():
        for parent in unit["parent_keys"]:
            if parent not in units and parent not in collided:
                raise ValueError(f"{key}: parent {parent} is not a unit")
        unit["parent_keys"] = [p for p in unit["parent_keys"] if p in units]
        if len(unit["parent_keys"]) > 1 and not decisions.get(key, {}).get("multi_parent_confirmed"):
            errors.append(_error("multiple_parents", "listed under more than one division; confirm it is one unit",
                                 public_body_id=unit["department_id"], unit_key=key,
                                 parents=unit["parent_keys"]))
    result = list(units.values())
    by_url = {}
    for unit in result:
        for url in unit["role_urls"]:
            by_url.setdefault(url, []).append(unit)
    reported = set()
    for url, holders in by_url.items():
        keys = tuple(sorted(u["unit_key"] for u in holders))
        if len(keys) > 1 and keys not in reported:
            reported.add(keys)
            errors.append(_error("role_in_two_units", "one role page is listed for two units; merge them "
                                 "in override.json if they are one unit",
                                 public_body_id=holders[0]["department_id"], unit_keys=list(keys), role_url=url))
    _check_cycles(result)
    return result, errors


def main():
    parser = argparse.ArgumentParser(description="Merge parsed roles into department units")
    parser.add_argument("--input", required=True, help="parse_unit_roles output.json")
    parser.add_argument("--output", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--public-body", type=int, default=None, dest="public_body")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    if not args.force and output_path.exists():
        print(f"Output exists at {output_path}, skipping (use --force to re-run)")
        return

    try:
        data = read_json(args.input)
        overrides = read_json(step_dir / "override.json")
        if args.public_body is not None:
            # Keep only the decisions this body's rows can answer.
            keys = {f"{r['role_url']}|{r['title']}" for r in data["roles"]}
            keys |= {f"{e['context'].get('role_url')}|{e['context'].get('title')}" for e in data["unresolved"]}
            overrides = {
                "roles": {k: v for k, v in overrides["roles"].items() if k in keys},
                "units": {k: v for k, v in overrides["units"].items()
                          if k.startswith(f"{args.public_body}/")},
            }
        units, errors = resolve(data["roles"], data["sections"], data["unresolved"], overrides)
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
    })
    write_status(step_dir, len(units))
    print(f"{len(units)} units; {len(errors)} items for review")


if __name__ == "__main__":
    main()
