#!/usr/bin/env python3
"""Per department: units, bodies under its aegis, links and what has no link.

Reads departmentunits_pipeline's apply_links output and the published
public-bodies CSV. A body counts as covered when a unit oversees it or is it;
a 'names' link does not say who is responsible.

Usage: uv run python scripts/report_department_units.py [--department <slug>] [--json]
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.lib.body_refs import build_body_slug_lookup

_COVERING = ("oversees", "same_as")


def summarise(units: list, links: list, bodies: list) -> list[dict]:
    names = {b["id"]: b["name"] for b in bodies}
    department_of_unit = {u["unit_key"]: u["department_id"] for u in units}
    covered = {x["public_body_id"] for x in links if x["link_type"] in _COVERING}
    result = []
    for department in sorted({u["department_id"] for u in units}):
        mine = [u for u in units if u["department_id"] == department]
        aegis = [b for b in bodies if b["department_id"] == department and b["id"] != department]
        own = [b for b in aegis if b["parent_id"] is None]
        result.append({
            "department": names[department],
            "units": len(mine),
            "aegis_bodies": len(own),
            "child_bodies": len(aegis) - len(own),
            "links_by_type": dict(Counter(
                x["link_type"] for x in links if department_of_unit[x["unit_key"]] == department)),
            "units_general_remit": sum(u["body_link_status"] == "general_remit" for u in mine),
            "units_none_found": sum(u["body_link_status"] == "none_found" for u in mine),
            "bodies_without_unit": sorted(b["name"] for b in own if b["id"] not in covered),
        })
    return result


def _load_bodies():
    with open(REPO_ROOT / "pipelines/foi_pipeline/steps/find_public_bodies/output.json") as f:
        public_bodies = json.load(f)["public_bodies"]
    with open(REPO_ROOT / "pipelines/foi_pipeline/steps/db_upload/slug_seed.json") as f:
        seed = {int(k): v for k, v in json.load(f).items()}
    ids = {slug: body_id for body_id, slug in build_body_slug_lookup(public_bodies, seed).items()}

    def resolve(uri):
        slug = uri.rsplit("/", 1)[-1]
        return ids.get(slug, slug) if slug else None

    with open(REPO_ROOT / "public/latest/public-bodies/public-bodies.csv", encoding="utf-8") as f:
        return [{"id": resolve(row["id"]), "name": row["name"],
                 "department_id": resolve(row["government_department_id"]),
                 "parent_id": resolve(row["parent_id"])} for row in csv.DictReader(f)], ids


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--department", help="department slug, e.g. department-of-finance")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with open(REPO_ROOT / "pipelines/departmentunits_pipeline/steps/apply_links/output.json") as f:
        data = json.load(f)
    bodies, ids = _load_bodies()
    units = data["units"]
    if args.department:
        if args.department not in ids:
            sys.exit(f"Unknown department slug: {args.department}")
        units = [u for u in units if u["department_id"] == ids[args.department]]
    keys = {u["unit_key"] for u in units}
    rows = summarise(units, [x for x in data["links"] if x["unit_key"] in keys], bodies)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    for row in rows:
        print(f"{row['department']}\n  units {row['units']} (general remit {row['units_general_remit']}, "
              f"no link {row['units_none_found']}); links {row['links_by_type'] or 'none'}\n"
              f"  aegis bodies {row['aegis_bodies']} (plus {row['child_bodies']} child bodies); "
              f"{len(row['bodies_without_unit'])} with no unit")
        if args.department:
            for name in row["bodies_without_unit"]:
                print(f"    - {name}")


if __name__ == "__main__":
    main()
