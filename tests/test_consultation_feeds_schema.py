import json

import jsonschema
from jsonschema.validators import validator_for

SCHEMA_PATH = "public/schemas/consultation-feeds.schema.json"
JSONLD_PATH = "public/v1.0.0/consultation-feeds/consultation-feeds.jsonld"


def test_schema_is_valid_json_schema():
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    jsonschema.Draft202012Validator.check_schema(schema)


def test_schema_requires_core_fields():
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    assert set(schema["required"]) == {
        "@id", "@type", "public_body", "consultation_url", "feed_url", "platform", "checked_on",
    }
    assert set(schema["properties"]["platform"]["enum"]) == {"civiq", "wordpress"}


def test_all_published_records_validate_against_schema():
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    with open(JSONLD_PATH) as f:
        doc = json.load(f)
    records = doc["@graph"]
    assert len(records) == 26
    assert len({r["@id"] for r in records}) == 26
    assert len({r["feed_url"] for r in records}) == 26
    validator = validator_for(schema)(schema)
    for record in records:
        validator.validate(record)
