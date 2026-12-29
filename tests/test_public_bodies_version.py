"""The public-bodies 2.1.0 contract: files, catalog and schema agree with the code."""
import json
from pathlib import Path

from lib.publish_public_bodies import CSV_FIELDNAMES, OUTPUT_DIR

REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_DIR = REPO_ROOT / "public/v2.1.0/public-bodies"


def test_output_goes_to_the_new_version():
    assert REPO_ROOT / OUTPUT_DIR == VERSION_DIR
    assert (VERSION_DIR / "README.md").exists()


def test_csv_metadata_lists_the_columns_in_order():
    metadata = json.loads((VERSION_DIR / "public-bodies.csv-metadata.json").read_text())
    assert [c["name"] for c in metadata["tableSchema"]["columns"]] == CSV_FIELDNAMES


def test_catalog_states_the_new_version():
    ttl = (REPO_ROOT / "public/catalog/dataset-public-bodies.ttl").read_text()
    assert 'owl:versionInfo "2.1.0"' in ttl
    assert "v2.1.0/public-bodies/public-bodies.csv-metadata.json" in ttl
    assert "v2.0.0" not in ttl


def test_schema_lists_the_email_source_url():
    schema = json.loads((REPO_ROOT / "public/schemas/public-bodies.schema.json").read_text())
    assert schema["properties"]["foi_email"]["properties"]["source_url"]["format"] == "uri"
