import csv
import json
from pathlib import Path

REPO_ROOT = Path(__file__).parents[1]
VOCAB_DIR = REPO_ROOT / "public" / "vocabularies"
NS = "https://data.publicinformation.ie/ns/action#"


def read_vocabulary(name):
    with (VOCAB_DIR / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_status_vocabulary_matches_the_extractors_map():
    """The CSV is the published contract and the step's map is what fills the
    column. If they drift, the publisher's vocabulary-closure invariant fires
    at release time; this catches it at commit time instead."""
    import sys
    sys.path.insert(0, str(REPO_ROOT / "pipelines" / "document_pipeline"))
    from steps.extract_action_status.process import STATUS_VOCABULARY
    rows = read_vocabulary("action-status.csv")
    assert {r["notation"] for r in rows} == set(STATUS_VOCABULARY.values())


def test_relationship_vocabulary_matches_the_loaders_map():
    import sys
    sys.path.insert(0, str(REPO_ROOT / "pipelines" / "actions_pipeline"))
    from relationships import VOCABULARY
    rows = read_vocabulary("action-relationship.csv")
    assert {r["notation"]: r["family"] for r in rows} == VOCABULARY


def test_every_vocabulary_uri_follows_the_namespace_pattern():
    for name in ("action-status.csv", "action-relationship.csv"):
        for row in read_vocabulary(name):
            assert row["uri"] == f"{NS}{row['notation']}", row


def test_no_vocabulary_row_has_an_empty_description():
    for name in ("action-status.csv", "action-relationship.csv"):
        for row in read_vocabulary(name):
            assert row["description"].strip(), (name, row["notation"])


def test_each_vocabulary_has_a_matching_csvw_descriptor():
    for name in ("action-status.csv", "action-relationship.csv"):
        descriptor = json.loads((VOCAB_DIR / f"{name}-metadata.json").read_text())
        assert descriptor["url"] == name
        declared = [c["name"] for c in descriptor["tableSchema"]["columns"]]
        with (VOCAB_DIR / name).open(newline="", encoding="utf-8") as f:
            assert next(csv.reader(f)) == declared


CSVW_PATH = REPO_ROOT / "public" / "v3.5.0" / "public-body-actions" / "public-body-actions.csv-metadata.json"
SCHEMA_PATH = REPO_ROOT / "public" / "schemas" / "public-body-actions.schema.json"
TTL_PATH = REPO_ROOT / "public" / "catalog" / "dataset-public-body-actions.ttl"


def csvw():
    return json.loads(CSVW_PATH.read_text())


def test_the_csvw_is_one_tablegroup_covering_four_tables():
    assert [t["url"] for t in csvw()["tables"]] == [
        "actions.csv", "action-status-observations.csv", "action-relationships.csv",
        "action-milestones.csv"]


def test_the_csvw_declares_the_foreign_keys_to_actions():
    tables = {t["url"]: t for t in csvw()["tables"]}
    for url, column in (("action-status-observations.csv", "action_id"),
                        ("action-relationships.csv", "from_action_id"),
                        ("action-milestones.csv", "action_id")):
        keys = tables[url]["tableSchema"]["foreignKeys"]
        assert any(k["columnReference"] == column
                   and k["reference"] == {"resource": "actions.csv",
                                          "columnReference": "action_id"}
                   for k in keys), url


def test_the_observation_primary_key_is_the_action_and_report_pair():
    tables = {t["url"]: t for t in csvw()["tables"]}
    assert tables["action-status-observations.csv"]["tableSchema"]["primaryKey"] == [
        "action_id", "report_slug"]


def test_the_schema_status_enum_matches_the_status_vocabulary():
    schema = json.loads(SCHEMA_PATH.read_text())
    enum = schema["$defs"]["ActionStatusObservation"]["properties"]["status"]["enum"]
    assert set(enum) == {r["notation"] for r in read_vocabulary("action-status.csv")}


def test_the_schema_relationship_enum_matches_the_relationship_vocabulary():
    schema = json.loads(SCHEMA_PATH.read_text())
    enum = schema["$defs"]["ActionRelationship"]["properties"]["relationship"]["enum"]
    assert set(enum) == {r["notation"] for r in read_vocabulary("action-relationship.csv")}


def test_the_ttl_has_a_stampable_dct_modified():
    import re
    text = TTL_PATH.read_text()
    assert len(re.findall(r'(dct:modified\s+")[^"]*("\^\^xsd:date\s*;)', text)) == 1


def test_the_ttl_declares_version_3_5_0_and_points_at_the_v3_5_0_files():
    ttl = TTL_PATH.read_text()
    assert 'owl:versionInfo "3.5.0"' in ttl
    assert "v2.0.0/public-body-actions" not in ttl
    assert "v3.3.0/public-body-actions" not in ttl
    assert "v3.4.0/public-body-actions" not in ttl
    assert "v3.5.0/public-body-actions/actions.csv" in ttl


def test_the_schema_action_properties_include_the_display_columns():
    schema = json.loads(SCHEMA_PATH.read_text())
    props = schema["$defs"]["Action"]["properties"]
    for name in ("action_text_clean", "original_deadline_milestones"):
        assert props[name]["type"] == "string", name
    # D10: null where the plan prints no deadline
    assert props["original_deadline_label"]["type"] == ["string", "null"]
    obs = schema["$defs"]["ActionStatusObservation"]["properties"]
    assert obs["progress_text_clean"]["type"] == "string"
    for p in (props["original_deadline_precision"],
              obs["reported_deadline_precision"]):
        assert {"annual", "ongoing"} <= set(p["enum"])


def test_the_schema_declares_the_milestone_def_with_a_closed_precision():
    schema = json.loads(SCHEMA_PATH.read_text())
    ref = {"$ref": "#/$defs/ActionMilestone"}
    assert ref in schema["properties"]["@graph"]["items"]["oneOf"]
    props = schema["$defs"]["ActionMilestone"]["properties"]
    assert props["due_precision"]["enum"] == ["quarter", "year", None]
    assert props["@type"]["const"] == "act:ActionMilestone"


def test_the_observation_table_declares_the_stated_deadline_columns():
    tables = {t["url"]: t for t in csvw()["tables"]}
    names = [c["name"] for c in tables["action-status-observations.csv"]["tableSchema"]["columns"]]
    assert names[-4:] == [
        "stated_deadline_start",
        "stated_deadline_end",
        "stated_deadline_precision",
        "stated_deadline_quote",
    ]


def test_the_schema_defines_the_stated_deadline_properties():
    schema = json.loads(SCHEMA_PATH.read_text())
    props = schema["$defs"]["ActionStatusObservation"]["properties"]
    assert props["stated_deadline_start"]["type"] == ["string", "null"]
    assert props["stated_deadline_start"]["format"] == "date"
    assert props["stated_deadline_end"]["type"] == ["string", "null"]
    assert props["stated_deadline_end"]["format"] == "date"
    assert props["stated_deadline_precision"]["enum"] == ["day", "month", "quarter", "year", "range", None]
    assert props["stated_deadline_quote"]["type"] == ["string", "null"]


NEW_ACTION_COLUMNS = ["in_annex", "in_annex_source", "chapter_slug", "section_slug",
                      "sector", "recurring"]


def test_the_action_table_ends_with_the_six_new_columns_in_order():
    tables = {t["url"]: t for t in csvw()["tables"]}
    names = [c["name"] for c in tables["actions.csv"]["tableSchema"]["columns"]]
    assert names[-6:] == NEW_ACTION_COLUMNS


def test_the_csvw_matches_the_transform_column_order():
    import transform_public_body_actions as transform
    tables = {t["url"]: t for t in csvw()["tables"]}
    names = [c["name"] for c in tables["actions.csv"]["tableSchema"]["columns"]]
    assert names == transform.ACTION_FIELDS


def test_the_boolean_columns_are_declared_boolean_and_nullable():
    tables = {t["url"]: t for t in csvw()["tables"]}
    columns = {c["name"]: c for c in tables["actions.csv"]["tableSchema"]["columns"]}
    for name in ("in_annex", "recurring"):
        assert columns[name]["datatype"] == "boolean", name
        assert columns[name].get("required") is False, name
    assert columns["in_annex_source"]["datatype"] == "string"


def test_the_schema_declares_the_new_action_properties():
    schema = json.loads(SCHEMA_PATH.read_text())
    props = schema["$defs"]["Action"]["properties"]
    for name in NEW_ACTION_COLUMNS:
        assert name in props, name
    assert props["in_annex"]["type"] == ["boolean", "null"]
    assert props["recurring"]["type"] == ["boolean", "null"]
    assert set(props["in_annex_source"]["enum"]) == {
        "annex-document", "bold-marker", "not-applicable", None}
    for name in ("chapter_slug", "section_slug", "sector"):
        assert props[name]["type"] == ["string", "null"], name


def test_the_schema_sector_codes_equal_the_sector_vocabulary():
    schema = json.loads(SCHEMA_PATH.read_text())
    props = schema["$defs"]["Action"]["properties"]
    codes = {r["notation"] for r in read_vocabulary("cap-sectors.csv")}
    assert set(props["sector"]["enum"]) == codes | {None}


def test_the_sector_vocabulary_is_generated_from_the_curated_file():
    import subprocess
    import sys
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "build_cap_sectors_vocabulary.py"),
         "--check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_the_sector_vocabulary_has_a_descriptor_and_a_description_for_every_term():
    descriptor = json.loads((VOCAB_DIR / "cap-sectors.csv-metadata.json").read_text())
    declared = [c["name"] for c in descriptor["tableSchema"]["columns"]]
    with (VOCAB_DIR / "cap-sectors.csv").open(newline="", encoding="utf-8") as f:
        assert next(csv.reader(f)) == declared
    for row in read_vocabulary("cap-sectors.csv"):
        assert row["description"].strip(), row["notation"]


def test_the_registry_lists_the_sector_vocabulary():
    registry = json.loads((VOCAB_DIR / "registry.json").read_text())
    ids = {v["id"] for v in registry["vocabularies"]}
    assert "cap-sectors" in ids


# --- dataset 3.4.0: new columns, count pins and corrections ------------------

PUBLISHED_DIR = REPO_ROOT / "public" / "v3.4.0" / "public-body-actions"
PREVIOUS_DIR = REPO_ROOT / "public" / "v3.3.0" / "public-body-actions"


def _read_dir(directory, name):
    with (directory / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_the_actions_table_has_the_six_new_columns_at_the_end():
    with (PUBLISHED_DIR / "actions.csv").open(newline="", encoding="utf-8") as f:
        header = next(csv.reader(f))
    assert header[-6:] == NEW_ACTION_COLUMNS
    assert len(header) == 29


def test_jsonld_actions_carry_the_new_columns_with_typed_values():
    data = json.loads((PUBLISHED_DIR / "public-body-actions.jsonld").read_text(encoding="utf-8"))
    actions = [node for node in data["@graph"] if node.get("@type") == "act:Action"]
    assert len(actions) == 1169
    codes = {row["notation"] for row in read_vocabulary("cap-sectors.csv")}
    for node in actions:
        for name in NEW_ACTION_COLUMNS:
            assert name in node, (node.get("action_id"), name)
        assert node["in_annex"] in (True, False, None)
        assert node["recurring"] in (True, False, None)
        assert node["sector"] in codes | {None}
        assert node["in_annex_source"] in (
            "annex-document", "bold-marker", "not-applicable", None)


def test_every_3_3_0_row_keeps_its_existing_columns_apart_from_the_listed_corrections():
    old = {r["action_id"]: r for r in _read_dir(PREVIOUS_DIR, "actions.csv")}
    new = {r["action_id"]: r for r in _read_dir(PUBLISHED_DIR, "actions.csv")}
    assert len(old) == 839
    assert set(old) <= set(new)
    corrections = {
        "climate-action-plan-2023-annex-of-actions#PS/23/5": {
            "original_deadline_precision": "annual",
            "original_deadline_confidence": "stated"},
        "climate-action-plan-2023-annex-of-actions#CP/23/6/A": {
            "original_deadline_precision": "annual",
            "original_deadline_confidence": "stated"},
        "climate-action-plan-2024-annex-of-actions#PS/24/5": {
            "original_deadline_precision": "annual",
            "original_deadline_confidence": "stated"},
        "climate-action-plan-2024-annex-of-actions#JM/24/1": {
            "original_deadline_start": "2024-10-01",
            "original_deadline_precision": "quarter",
            "original_deadline_label": "Q 4 2024",
            "original_deadline_milestones": ""},
    }
    changed = set()
    for action_id, old_row in old.items():
        new_row = new[action_id]
        expected_changes = corrections.get(action_id, {})
        if expected_changes:
            changed.add(action_id)
        for column in old_row:
            expected = expected_changes.get(column, old_row[column])
            assert new_row[column] == expected, (
                action_id, column, old_row[column], new_row[column])


def test_the_action_source_and_total_count_pins_hold():
    rows = _read_dir(PUBLISHED_DIR, "actions.csv")
    counts = {}
    for row in rows:
        counts[row["plan_slug"]] = counts.get(row["plan_slug"], 0) + 1
    assert len(rows) == 1169
    assert counts["climate-action-plan-2025-annex-of-actions"] == 82
    assert counts["climate-action-plan-2025"] == 85
    assert counts["climate-action-plan-2024-annex-of-actions"] == 126
    assert counts["climate-action-plan-2024"] == 109
    assert counts["climate-action-plan-2026-2027"] == 107
    cap_slugs = [slug for slug in counts if slug.startswith("climate-action-plan")]
    assert sum(counts[slug] for slug in cap_slugs) == 954
    assert counts["sustainable-mobility-policy-action-plan-2022-2025"] == 91
    assert counts["sustainable-mobility-policy-action-plan-2026-2030"] == 95
    assert (counts["sustainable-mobility-policy-action-plan-2022-2025"]
            + counts["sustainable-mobility-policy-action-plan-2026-2030"]) == 186
    assert counts["road-safety-strategy-phase-2-action-plan-2025-2027"] == 29


def test_the_two_recovered_sub_action_observations_are_the_only_observation_additions():
    old = {(r["action_id"], r["report_slug"]): r
           for r in _read_dir(PREVIOUS_DIR, "action-status-observations.csv")}
    new = {(r["action_id"], r["report_slug"]): r
           for r in _read_dir(PUBLISHED_DIR, "action-status-observations.csv")}
    assert len(old) == 1189 and len(new) == 1191
    assert set(old) <= set(new)
    recovered_stated = {
        ("climate-action-plan-2023-annex-of-actions#BE/23/15/A",
         "climate-action-plan-2023-q4-progress-report"): {
            "stated_deadline_start": "2024-07-01",
            "stated_deadline_end": "2024-12-31",
            "stated_deadline_precision": "range",
            "stated_deadline_quote": "Postponed until H2 2024 due to priority being given to processing a high demand for construction products certification.",
        },
        ("climate-action-plan-2023-annex-of-actions#EL/23/6/B",
         "climate-action-plan-2023-q4-progress-report"): {
            "stated_deadline_start": "2024-01-01",
            "stated_deadline_end": "2024-06-30",
            "stated_deadline_precision": "range",
            "stated_deadline_quote": "The CRU detailed consultation on Electricity Generation and System Services Connection Policy was published on 20 December 2023 with a target for decision in H1 2024.",
        },
        ("climate-action-plan-2023-annex-of-actions#MA/23/8",
         "climate-action-plan-2023-q4-progress-report"): {
            "stated_deadline_start": "2024-01-01",
            "stated_deadline_end": "2024-06-30",
            "stated_deadline_precision": "range",
            "stated_deadline_quote": "It is planned to complete this work in the first six months of 2024.",
        },
        ("climate-action-plan-2025-annex-of-actions#JT/25/4",
         "climate-action-plan-2026-q1-q2-legacy-progress-report"): {
            "stated_deadline_start": "2026-07-01",
            "stated_deadline_end": "2026-12-31",
            "stated_deadline_precision": "range",
            "stated_deadline_quote": "with a view to course delivery commencing in Q3 and Q4 2026",
        },
        ("climate-action-plan-2025-annex-of-actions#CP/25/1",
         "climate-action-plan-2026-q1-q2-legacy-progress-report"): {
            "stated_deadline_start": "2026-07-01",
            "stated_deadline_end": "2026-12-31",
            "stated_deadline_precision": "range",
            "stated_deadline_quote": "To facilitate this level of engagement, the Plan will be submitted to the Commission, for approval, in H2 2026.",
        },
    }
    for key, row in old.items():
        expected = recovered_stated.get(key, {})
        for column, value in row.items():
            assert new[key][column] == expected.get(column, value), (key, column)
    assert sorted(set(new) - set(old)) == [
        ("climate-action-plan-2023-annex-of-actions#EL/23/10/A",
         "climate-action-plan-2023-q3-progress-report"),
        ("climate-action-plan-2023-annex-of-actions#EL/23/10/B",
         "climate-action-plan-2023-q2-progress-report"),
    ]


def test_relationships_replace_automatic_lineage_with_reference_family_edges():
    old = _read_dir(PREVIOUS_DIR, "action-relationships.csv")
    new = _read_dir(PUBLISHED_DIR, "action-relationships.csv")
    assert len(old) == 156 and len(new) == 189
    old_carried = [r for r in old if r["relationship"] == "carried_forward_to"]
    assert len(old_carried) == 7
    assert all(r["method"] == "extracted" for r in old_carried)
    new_lineage = [r for r in new if r["family"] == "lineage"]
    assert len(new_lineage) == 20
    assert all(r["method"] == "curated" and r["evidence"].strip() for r in new_lineage)
    assert sum(1 for r in new_lineage if r["relationship"] == "carried_forward_to") == 9
    assert (
        "climate-action-plan-2023-annex-of-actions#LU/25/1",
        "climate-action-plan-2025-annex-of-actions#LU/25/1", "curated") in [
        (r["from_action_id"], r["to_action_id"], r["method"]) for r in new_lineage]
    assert not [r for r in new if r["family"] == "lineage" and r["method"] != "curated"]
    shares = [r for r in new if r["relationship"] == "shares_reference_with"]
    assert len(shares) == 14
    assert all(r["family"] == "reference" for r in shares)
    assert {r["to_action_id"].split("#")[1] for r in shares} == {
        "AD/25/1", "AD/25/2", "AG/24/1", "AG/24/2", "LU/25/1", "MA/24/1",
        "RE/24/1", "RE/24/2", "RE/24/3", "RE/25/1"}
    old_other = {tuple(r.items()) for r in old
                 if r["method"] == "extracted"
                 and r["relationship"] not in ("carried_forward_to", "shares_reference_with")}
    new_other = {tuple(r.items()) for r in new
                 if r["method"] == "extracted"
                 and r["relationship"] not in ("carried_forward_to", "shares_reference_with")}
    assert old_other == new_other


def test_the_sector_and_annex_membership_columns_are_populated_as_pinned():
    rows = _read_dir(PUBLISHED_DIR, "actions.csv")
    codes = {row["notation"] for row in read_vocabulary("cap-sectors.csv")}
    cap = [r for r in rows if r["plan_slug"].startswith("climate-action-plan")]
    other = [r for r in rows if not r["plan_slug"].startswith("climate-action-plan")]
    assert len(cap) == 954 and len(other) == 215
    assert all(r["sector"] in codes for r in cap)
    assert all(r["sector"] == "" and r["in_annex"] == ""
               and r["in_annex_source"] == "not-applicable" for r in other)
    membership = {}
    for row in cap:
        key = (row["in_annex"], row["in_annex_source"])
        membership[key] = membership.get(key, 0) + 1
    assert membership == {
        ("true", "annex-document"): 653,
        ("false", "annex-document"): 194,
        ("true", "bold-marker"): 103,
        ("false", "bold-marker"): 4,
    }
    recurring = {r["action_id"] for r in rows if r["recurring"] == "true"}
    assert recurring == {
        "sustainable-mobility-policy-action-plan-2026-2030#40",
        "sustainable-mobility-policy-action-plan-2026-2030#64",
        "sustainable-mobility-policy-action-plan-2022-2025#2",
        "sustainable-mobility-policy-action-plan-2022-2025#62",
        "climate-action-plan-2023-annex-of-actions#PS/23/5",
        "climate-action-plan-2023-annex-of-actions#CP/23/6/A",
        "climate-action-plan-2023-annex-of-actions#CE/23/10",
        "climate-action-plan-2024-annex-of-actions#PS/24/5",
    }
    assert all(r["recurring"] in ("true", "false") for r in rows)


def test_published_action_files_match_the_document_bundles_and_release():
    documents = REPO_ROOT / "public" / "documents"
    index = json.loads((documents / "index.json").read_text(encoding="utf-8"))
    published = {d["doc_slug"] for d in index["documents"]}
    with_files = {p.parent.name for p in documents.glob("*/actions.json")}
    assert with_files == {
        "climate-action-plan-2024", "climate-action-plan-2024-annex-of-actions",
        "climate-action-plan-2025", "climate-action-plan-2025-annex-of-actions",
        "climate-action-plan-2026-2027",
        "road-safety-strategy-phase-2-action-plan-2025-2027",
        "sustainable-mobility-policy-action-plan-2022-2025",
        "sustainable-mobility-policy-action-plan-2026-2030"}
    assert with_files <= published
    toc = json.loads((documents / "climate-action-plan-2025" / "toc.json").read_text(encoding="utf-8"))
    agriculture = next(c for c in toc["chapters"] if c["slug"] == "chapter-15-agriculture")
    assert agriculture["action_count"] == 21
    assert agriculture["action_count_by_theme"] == {"agriculture": 21}
    cap25 = json.loads((documents / "climate-action-plan-2025" / "actions.json").read_text(encoding="utf-8"))
    assert len(cap25["actions"]) == 167
    annex = json.loads((documents / "climate-action-plan-2025-annex-of-actions" / "actions.json").read_text(encoding="utf-8"))
    lu = next(a for a in annex["actions"] if a["id"] == "LU/25/1")
    assert lu["replaces"] == ["climate-action-plan-2023-annex-of-actions#LU/25/1"]
    ad = next(a for a in annex["actions"] if a["id"] == "AD/25/1")
    assert ad["replaces"] == []
