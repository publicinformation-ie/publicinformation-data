import csv
import json
import re
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from src.lib.public_links import absolutize_data_links

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "pipelines" / "document_pipeline"))
sys.path.insert(0, str(REPO_ROOT / "src"))
V1 = REPO_ROOT / "public" / "v1.0.0" / "transport-policies"
LATEST = REPO_ROOT / "public" / "latest" / "transport-policies"
SCHEMA = REPO_ROOT / "public" / "schemas" / "transport-policies.schema.json"
TTL = REPO_ROOT / "public" / "catalog" / "dataset-transport-policies.ttl"
SEP = "|"


def _rows():
    with (V1 / "transport-policies.csv").open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _record(row):
    """Apply the CSVW parsing the descriptor declares (separator, boolean)."""
    return {
        **row,
        "source_urls": [u for u in row["source_urls"].split(SEP) if u],
        "doc_slugs": [s for s in row["doc_slugs"].split(SEP) if s],
        "has_document": row["has_document"] == "true",
    }


def test_schema_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(json.loads(SCHEMA.read_text(encoding="utf-8")))


def test_every_row_validates_against_the_schema():
    validator = Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    rows = _rows()
    assert rows
    for row in rows:
        validator.validate(_record(row))


def test_csvw_columns_match_the_csv_header():
    csvw = json.loads((V1 / "transport-policies.csv-metadata.json").read_text(encoding="utf-8"))
    names = [c["name"] for c in csvw["tableSchema"]["columns"]]
    header = next(csv.reader((V1 / "transport-policies.csv").open(newline="", encoding="utf-8")))
    assert names == header
    assert csvw["tableSchema"]["primaryKey"] == "policy_id"


def test_policy_ids_are_unique_and_match_the_inventory():
    from policies import load_policies
    transport = [p for p in load_policies() if p["domain"] == "transport"]
    assert [r["policy_id"] for r in _rows()] == [p["policy_id"] for p in transport]


def test_a_non_transport_policy_is_not_published():
    from policies import load_policies
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from transform_transport_policies import build_rows

    policies = load_policies()
    other = [p for p in policies if p["domain"] != "transport"]
    assert other, "the merged inventory should contain at least one non-transport policy"
    other_ids = {p["policy_id"] for p in other}
    # a document curated under a non-transport policy must not break or leak into the dataset
    docs = [{"doc_slug": "some-climate-doc", "policy_id": other[0]["policy_id"]}]
    rows = build_rows(policies, docs)
    assert not other_ids & {r["policy_id"] for r in rows}
    assert not any("some-climate-doc" in r["doc_slugs"] for r in rows)
    assert not other_ids & {r["policy_id"] for r in _rows()}      # and the published CSV


def test_doc_slugs_exist_in_documents_yml():
    """The dataset's doc_slugs cover exactly the documents curated under
    transport policies — not the whole (multi-domain) curated corpus."""
    from documents import load_documents
    from policies import load_policies
    transport_ids = {p["policy_id"] for p in load_policies() if p["domain"] == "transport"}
    curated = {d["doc_slug"]: d["policy_id"] for d in load_documents()}
    for row in _rows():
        for slug in _record(row)["doc_slugs"]:
            assert curated[slug] == row["policy_id"], slug
    transport_docs = {s for s, pid in curated.items() if pid in transport_ids}
    assert {s for r in _rows() for s in _record(r)["doc_slugs"]} == transport_docs


def test_latest_is_v1_with_absolute_readme_links():
    """latest/ is the v1.0.0 release, byte for byte, except the README's links.

    The README's data links are absolute so they resolve on GitHub, where the
    data files themselves are Git LFS pointers (see src/lib/public_links.py).
    """
    for name in ("transport-policies.csv", "transport-policies.csv-metadata.json"):
        assert (LATEST / name).read_bytes() == (V1 / name).read_bytes(), name
    assert (LATEST / "README.md").read_text(encoding="utf-8") == absolutize_data_links(
        (V1 / "README.md").read_text(encoding="utf-8"), "latest/transport-policies"
    )


def test_ttl_has_the_stampable_modified_line_and_the_csv_distribution():
    text = TTL.read_text(encoding="utf-8")
    assert len(re.findall(r'^    dct:modified "\d{4}-\d{2}-\d{2}"\^\^xsd:date ;$', text, re.M)) == 1
    assert "/latest/transport-policies/transport-policies.csv" in text
    assert "transport-policies.csv-metadata.json" in text


PINNED_POLICY_IDS = [
    "national-investment-framework-for-transport-in-ireland-nifti",
    "national-sustainable-mobility-policy-nsmp",
    "ndp-sectoral-investment-plan-for-transport",
    "national-demand-management-strategy-moving-together",
    "all-island-strategic-rail-review-aisrr",
    "national-roads-2040-nr2040",
    "national-cycle-network-ncn-plan",
    "electric-vehicle-charging-infrastructure-strategy",
    "nta-statement-of-strategy",
    "tii-sustainability-implementation-plan-sip",
    "greater-dublin-area-transport-strategy",
    "busconnects-programme-strategies",
    "connecting-ireland-rural-mobility-plan",
    "cycleconnects-plan",
    "gda-cycle-network-plan",
    "regional-spatial-economic-strategies-rses",
    "local-transport-plans-ltp-frameworks",
    "national-ports-policy",
    "maritime-safety-strategy",
    "code-of-practice-for-small-fishing-vessels-15m",
    "code-of-practice-for-safe-operation-of-recreational-craft",
    "cycle-design-manual",
    "permeability-best-practice-guide",
    "guidance-on-bus-stop-locations-in-rural-areas",
    "rural-cycleway-design-offline-greenway",
    "rapid-build-active-travel-facilities",
    "national-safety-camera-strategy",
    "irelands-road-haulage-strategy-20222031",
    "national-policy-framework-for-unmanned-aircraft-systems-implementation-action-plan-2026",
    "road-safety-strategy-2021-2030",
    "growing-the-tfi-network-expanding-services-in-2027",
    "capital-project-and-grant-application-approval-procedures",
]


def test_published_policy_ids_are_pinned():
    # A title edit must not silently change a published, citable id.
    ids = [r["policy_id"] for r in _rows()]
    assert ids == PINNED_POLICY_IDS
