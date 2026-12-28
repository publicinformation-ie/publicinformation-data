import json
from pathlib import Path

import jsonschema
import pytest

from scripts.transform_department_units import (
    LINK_FIELDS, UNIT_FIELDS, build_links, build_units, csv_rows, transform_to_jsonld,
)
from src.lib.body_refs import BASE_URI

SCHEMA = json.loads((Path(__file__).parents[1] / "public/schemas/department-units.schema.json").read_text())
LOOKUP = {1: "department-of-finance", 10: "tusla"}


def unit(name="Finance & Facilities Division", parents=(), status="none_found", **kw):
    slug = kw.pop("slug", "finance-and-facilities-division")
    return {"unit_key": f"1/{slug}", "department_id": 1, "name": name, "parent_keys": list(parents),
            "body_link_status": status, "general_remit_evidence": "", "general_remit_source_url": "",
            "source_url": "https://www.gov.ie/en/x/", "source_updated": "2026-11-26",
            "retrieved": "2026-12-28", **kw}


def link(slug="finance-and-facilities-division", body_id=10, link_type="same_as"):
    return {"unit_key": f"1/{slug}", "public_body_id": body_id, "link_type": link_type, "evidence": "q",
            "evidence_url": "https://www.gov.ie/en/x/", "retrieved": "2026-12-28"}


def built(units, links=()):
    unit_records = build_units(units, LOOKUP)
    return unit_records, build_links(list(links), unit_records, LOOKUP)


def test_persistent_uris():
    units, links = built([unit(status="linked")], [link()])
    assert units[0]["@id"] == f"{BASE_URI}/department-unit/department-of-finance/finance-and-facilities-division"
    assert units[0]["department"] == f"{BASE_URI}/body/department-of-finance"
    assert links[0]["@id"] == (f"{BASE_URI}/department-unit-link/department-of-finance/"
                               "finance-and-facilities-division/tusla/same-as")
    assert links[0]["unit"] == units[0]["@id"] and links[0]["public_body"] == f"{BASE_URI}/body/tusla"


def test_two_parents():
    records, _ = built([unit("A", slug="a"), unit("B", slug="b"), unit("C", ["1/a", "1/b"], slug="c")])
    child = next(r for r in records if r["name"] == "C")
    parents = [f"{BASE_URI}/department-unit/department-of-finance/{s}" for s in ("a", "b")]
    assert child["parent_units"] == parents
    _, rows = csv_rows(records, UNIT_FIELDS)
    assert next(r for r in rows if r["name"] == "C")["parent_units"] == "|".join(parents)
    assert next(r for r in rows if r["name"] == "A")["parent_units"] == ""
    graph = transform_to_jsonld(records, [])["@graph"]
    assert next(r for r in graph if r["name"] == "C")["parent_units"] == parents


def test_fields_and_schema():
    units, links = built([unit(status="linked"), unit("R", slug="r", status="general_remit",
                                                      general_remit_evidence="agencies",
                                                      general_remit_source_url="https://www.gov.ie/en/x/")], [link()])
    assert list(units[0])[2:] == UNIT_FIELDS[1:] and list(links[0])[2:] == LINK_FIELDS[1:]
    for record in units + links:
        jsonschema.validate(record, SCHEMA)
    jsonld = transform_to_jsonld(units, links)
    assert jsonld["@context"]["parent_units"]["@id"] == "org:unitOf"
    assert jsonld["@context"]["department"] == {"@id": "org:unitOf", "@type": "@id"}
    assert "subOrganizationOf" not in json.dumps(jsonld)


@pytest.mark.parametrize("units,links,match", [
    ([unit(department_id=99)], [], "Unknown public_body_id"),
    ([unit(status="linked")], [link(body_id=99)], "Unknown public_body_id"),
    ([unit(parents=["1/gone"])], [], "Unknown parent"),
    ([unit(), unit()], [], "Duplicate"),
    ([unit(status="linked")], [link(), link()], "Duplicate"),
    ([unit(status="linked")], [link("gone")], "Unknown unit"),
    ([unit(status="linked")], [], "body_link_status"),
    ([unit(status="none_found")], [link()], "body_link_status"),
    ([unit(status="general_remit")], [], "general_remit"),
    ([unit(general_remit_evidence="q")], [], "general_remit"),
    ([unit(source_url="https://www.gov.ie/en/x/biographies/someone/")], [], "biograph"),
])
def test_bad_input_aborts(units, links, match):
    with pytest.raises(ValueError, match=match):
        built(units, links)
