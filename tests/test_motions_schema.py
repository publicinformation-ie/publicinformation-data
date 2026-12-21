import csv
import json
import re
import shutil
from pathlib import Path

import jsonschema
from jsonschema.validators import validator_for

SCHEMA_PATH = "public/schemas/motions.schema.json"
REPO_ROOT = Path(__file__).resolve().parent.parent
JSONLD_NAME = "motions.jsonld"
CSVW_PATH = "public/v3.1.0/motions/motions.csv-metadata.json"
VOCABULARY_PATH = "public/vocabularies/motion-status.csv"


def _built_graph(tmp_path):
    """Build the combined JSON-LD in a temporary folder from the committed per-council CSVs."""
    from scripts import build_motions_combined as bmc

    root = tmp_path / "repo"
    latest = root / "public/latest/motions"
    latest.mkdir(parents=True)
    (latest / "bodies").symlink_to(
        REPO_ROOT / "public/latest/motions/bodies", target_is_directory=True)
    shutil.copy2(REPO_ROOT / "public/latest/motions/manifest.json",
                 latest / "manifest.json")
    bmc.build(root, output_dir="public/v3.1.0/motions",
              latest_dir="public/latest/motions")
    return json.loads(
        (root / "public/v3.1.0/motions" / JSONLD_NAME).read_text())["@graph"]

REQUIRED = {
    "@id", "@type", "public_body", "public_body_id", "motion_id",
    "meeting_date", "meeting_type", "source_file_url", "motion_text", "status",
}


def _schema():
    with open(SCHEMA_PATH) as f:
        return json.load(f)


def test_schema_is_valid_json_schema():
    jsonschema.Draft202012Validator.check_schema(_schema())


def test_schema_requires_core_fields():
    assert set(_schema()["required"]) == REQUIRED


def test_schema_enums_are_closed():
    schema = _schema()
    assert set(schema["properties"]["meeting_type"]["enum"]) == {
        "council", "municipal_district", "committee",
    }
    assert set(schema["properties"]["status"]["enum"]) == {
        "carried", "carried_as_amended", "not_carried",
        "withdrawn", "deferred", "not_recorded",
    }


def test_every_published_record_validates_against_schema(tmp_path):
    graph = _built_graph(tmp_path)
    schema = _schema()
    assert len(graph) == 53519
    validator = validator_for(schema)(schema)
    for record in graph:
        validator.validate(record)


def test_schema_status_enum_matches_vocabulary():
    schema = _schema()
    with open(VOCABULARY_PATH, newline="", encoding="utf-8") as f:
        terms = {row["notation"] for row in csv.DictReader(f)}
    assert set(schema["properties"]["status"]["enum"]) == terms
    assert len(terms) == 6


def test_schema_declares_optional_councillor_id_fields():
    schema = _schema()
    for field in ("proposer_councillor_id", "seconder_councillor_id"):
        assert schema["properties"][field]["type"] == "string"
        assert field not in schema["required"]


def test_published_councillor_ids_have_authority_slug_shape(tmp_path):
    for record in _built_graph(tmp_path):
        for field in ("proposer_councillor_id", "seconder_councillor_id"):
            if field in record:
                assert re.fullmatch(r"[^/]+/[^/]+", record[field]), record[field]


def test_v3_1_csvw_metadata_has_councillor_id_columns_after_names():
    with open(CSVW_PATH) as f:
        columns = [c["name"] for c in json.load(f)["tableSchema"]["columns"]]
    assert columns[columns.index("proposer") + 1] == "proposer_councillor_id"
    assert columns[columns.index("seconder") + 1] == "seconder_councillor_id"
