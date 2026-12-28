#!/usr/bin/env python3
"""Publish the department-units dataset from departmentunits_pipeline.

Reads pipelines/departmentunits_pipeline/steps/apply_links/output.json and
writes units.csv, unit-body-links.csv and department-units.jsonld to
public/v1.0.0/department-units/, mirroring to public/latest/department-units/
only when the content changed.

A unit is part of its department. A link says a unit relates to a public body;
it never means the unit owns or contains that body.
Usage: uv run python scripts/transform_department_units.py
"""
import json
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.lib.body_refs import BASE_URI, body_uri, build_body_slug_lookup
from src.lib.dataset_publish import render_csv, render_jsonld, stamp_if_changed
from src.lib.public_links import absolutize_readme

APPLY_LINKS_OUTPUT_PATH = "pipelines/departmentunits_pipeline/steps/apply_links/output.json"
FIND_PUBLIC_BODIES_PATH = "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
SLUG_SEED_PATH = "pipelines/foi_pipeline/steps/db_upload/slug_seed.json"
OUTPUT_DIR = "public/v1.0.0/department-units"
LATEST_DIR = "public/latest/department-units"
PUBLIC_DIR = REPO_ROOT / "public"
TTL_PATH = "public/catalog/dataset-department-units.ttl"
UNIT_FIELDS = ["id", "name", "department", "parent_units", "body_link_status", "general_remit_evidence",
               "general_remit_source_url", "source_url", "source_updated", "retrieved"]
LINK_FIELDS = ["id", "unit", "public_body", "link_type", "evidence", "evidence_url", "retrieved"]


def _body(lookup, body_id):
    if body_id not in lookup:
        raise ValueError(f"Unknown public_body_id: {body_id!r}")
    return lookup[body_id]


def _unique(records):
    seen = set()
    for record in records:
        if record["@id"] in seen:
            raise ValueError(f"Duplicate @id {record['@id']!r}")
        seen.add(record["@id"])
        if "/biographies/" in json.dumps(record):
            raise ValueError(f"biography link in {record['@id']}")
    return sorted(records, key=lambda r: r["@id"])


def _unit_uri(lookup, unit_key):
    department_id, slug = unit_key.split("/", 1)
    return f"{BASE_URI}/department-unit/{_body(lookup, int(department_id))}/{slug}"


def build_units(units: list, body_slug_lookup: dict) -> list[dict]:
    keys = {u["unit_key"] for u in units}
    records = []
    for unit in units:
        unknown = [p for p in unit["parent_keys"] if p not in keys]
        if unknown:
            raise ValueError(f"Unknown parent of {unit['unit_key']}: {unknown}")
        department = _body(body_slug_lookup, unit["department_id"])
        remit = unit["body_link_status"] == "general_remit"
        fields = (unit["general_remit_evidence"], unit["general_remit_source_url"])
        if not (all(fields) if remit else not any(fields)):
            raise ValueError(f"general_remit evidence contradicts the status of {unit['unit_key']}")
        records.append({
            "@id": _unit_uri(body_slug_lookup, unit["unit_key"]),
            "@type": "org:OrganizationalUnit",
            "name": unit["name"],
            "department": body_uri(department),
            "parent_units": [_unit_uri(body_slug_lookup, p) for p in unit["parent_keys"]],
            "body_link_status": unit["body_link_status"],
            "general_remit_evidence": unit["general_remit_evidence"],
            "general_remit_source_url": unit["general_remit_source_url"],
            "source_url": unit["source_url"],
            "source_updated": unit["source_updated"],
            "retrieved": unit["retrieved"],
        })
    return _unique(records)


def build_links(links: list, units: list, body_slug_lookup: dict) -> list[dict]:
    """units: the records from build_units, whose statuses must agree."""
    status = {u["@id"]: u["body_link_status"] for u in units}
    records = []
    for link in links:
        unit_uri = _unit_uri(body_slug_lookup, link["unit_key"])
        if unit_uri not in status:
            raise ValueError(f"Unknown unit in link: {link['unit_key']}")
        body = _body(body_slug_lookup, link["public_body_id"])
        path = unit_uri.removeprefix(f"{BASE_URI}/department-unit/")
        records.append({
            "@id": f"{BASE_URI}/department-unit-link/{path}/{body}/{link['link_type'].replace('_', '-')}",
            "@type": "du:UnitBodyLink",
            "unit": unit_uri,
            "public_body": body_uri(body),
            "link_type": link["link_type"],
            "evidence": link["evidence"],
            "evidence_url": link["evidence_url"],
            "retrieved": link["retrieved"],
        })
    linked = {r["unit"] for r in records}
    wrong = sorted(u for u, s in status.items() if (s == "linked") != (u in linked))
    if wrong:
        raise ValueError(f"body_link_status disagrees with the links: {wrong}")
    return _unique(records)


def transform_to_jsonld(units, links):
    return {
        "@context": {
            "@vocab": "https://schema.org/",
            "du": f"{BASE_URI}/ns/du#",
            "org": "http://www.w3.org/ns/org#",
            "dct": "http://purl.org/dc/terms/",
            "department": {"@id": "du:department", "@type": "@id"},
            "parent_units": {"@id": "org:unitOf", "@type": "@id"},
            "body_link_status": "du:bodyLinkStatus",
            "general_remit_evidence": "du:generalRemitEvidence",
            "general_remit_source_url": {"@id": "du:generalRemitSource", "@type": "@id"},
            "unit": {"@id": "du:unit", "@type": "@id"},
            "public_body": {"@id": "du:publicBody", "@type": "@id"},
            "link_type": "du:linkType",
        },
        "@graph": units + links,
    }


def csv_rows(records, fields):
    def cell(value):
        return "|".join(value) if isinstance(value, list) else value
    return fields, [{"id": r["@id"], **{k: cell(r[k]) for k in fields[1:]}} for r in records]


def load_slug_seed(path=SLUG_SEED_PATH):
    with open(path) as f:
        return {int(k): v for k, v in json.load(f).items()}


def copy_to_latest():
    shutil.copytree(OUTPUT_DIR, LATEST_DIR, dirs_exist_ok=True)
    absolutize_readme(Path(LATEST_DIR) / "README.md", PUBLIC_DIR)


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(APPLY_LINKS_OUTPUT_PATH) as f:
        data = json.load(f)
    with open(FIND_PUBLIC_BODIES_PATH) as f:
        public_bodies = json.load(f)["public_bodies"]
    lookup = build_body_slug_lookup(public_bodies, load_slug_seed())
    units = build_units(data["units"], lookup)
    links = build_links(data["links"], units, lookup)
    out = Path(OUTPUT_DIR)
    generated = {
        out / "department-units.jsonld": render_jsonld(transform_to_jsonld(units, links)),
        out / "units.csv": render_csv(*csv_rows(units, UNIT_FIELDS)),
        out / "unit-body-links.csv": render_csv(*csv_rows(links, LINK_FIELDS)),
    }
    changed = stamp_if_changed(Path(TTL_PATH), list(generated), generated)
    if changed:
        copy_to_latest()
    note = "content changed, dct:modified updated" if changed else "no content change"
    print(f"Published {len(units)} units and {len(links)} unit-body links ({note})")


if __name__ == "__main__":
    main()
    from scripts.build_status import refresh_status

    refresh_status()
