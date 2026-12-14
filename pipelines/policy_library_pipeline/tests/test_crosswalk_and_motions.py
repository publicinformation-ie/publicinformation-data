import copy
import json
import sys
from pathlib import Path

import pytest

from steps.build_cofog_nace_crosswalk.process import (
    build_crosswalk,
    load_bodies,
    validate_cofog_groups,
)
from steps.link_motion_topics.process import (
    link_motion_topics,
    load_motions,
)

FIXTURES = Path(__file__).parent / "fixtures"

COFOG_GROUPS = [
    {
        "cofog_code": "04.2",
        "cofog_title": "Agriculture, forestry, fishing and hunting",
        "candidate_nace_classes": ["0210", "8413", "8610"],
        "note": "fixture",
    },
    {
        "cofog_code": "05.4",
        "cofog_title": "Protection of biodiversity and landscape",
        "candidate_nace_classes": ["8411"],
        "note": "fixture",
    },
    {
        "cofog_code": "07.4",
        "cofog_title": "Public health services",
        "candidate_nace_classes": ["8610", "8690"],
        "note": "fixture",
    },
]


def _bodies():
    return load_bodies(FIXTURES / "cofog_bodies.json")


def _motions():
    return json.loads((FIXTURES / "motions_slice.json").read_text())["results"]


def test_validate_cofog_groups_rejects_missing_and_duplicate():
    bad = copy.deepcopy(COFOG_GROUPS)
    del bad[0]["candidate_nace_classes"]
    with pytest.raises(ValueError):
        validate_cofog_groups(bad)
    dup = copy.deepcopy(COFOG_GROUPS)
    dup[1]["cofog_code"] = dup[0]["cofog_code"]
    with pytest.raises(ValueError):
        validate_cofog_groups(dup)


def test_bodies_map_to_right_cofog_group_and_discrimination():
    records = build_crosswalk(COFOG_GROUPS, _bodies())
    by_code = {r["cofog_code"]: r for r in records}
    assert set(by_code) == {"04.2", "05.4", "07.4"}

    agri = by_code["04.2"]
    assert {b["name"] for b in agri["owner_bodies"]} == {
        "Coillte CGA",
        "Department of Agriculture, Food and the Marine",
        "Teagasc (The Agriculture and Food Development Authority of Ireland)",
        "Health Service Executive",
    }
    assert all(set(b) == {"name", "public_body_id", "nace_class"}
               for b in agri["owner_bodies"])
    # No strict majority (>50%) here, but a department (Vote) on 8413 forces coarse.
    assert agri["discrimination"] == "coarse"


def test_all_8411_fixture_group_is_coarse():
    by_code = {r["cofog_code"]: r for r in build_crosswalk(COFOG_GROUPS, _bodies())}
    landscape = by_code["05.4"]
    assert {b["name"] for b in landscape["owner_bodies"]} == {
        "Cork County Council", "Dublin City Council"}
    assert landscape["discrimination"] == "coarse"


def test_mixed_non_majority_agency_group_is_good():
    by_code = {r["cofog_code"]: r for r in build_crosswalk(COFOG_GROUPS, _bodies())}
    health = by_code["07.4"]
    assert {b["name"] for b in health["owner_bodies"]} == {
        "Health Service Executive", "Vhi Health Services DAC"}
    assert health["discrimination"] == "good"


def _register(keywords):
    return [{
        "domain_id": "pesticides-weed-control",
        "title": "Pesticides and weed control",
        "cofog_codes": ["04.2", "05.3", "05.4", "07.4"],
        "owner_public_body_ids": [1196],
        "motion_keywords": keywords,
        "motion_cluster_ids": [],
    }]


def test_keyword_links_glyphosate_motions_and_unrelated_stays_unlinked():
    motions = _motions()
    register, clusters = link_motion_topics(_register(["glyphosat"]), motions)
    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster["domain_id"] == "pesticides-weed-control"
    assert cluster["matched_keyword"] == "glyphosat"
    assert set(cluster["motion_ids"]) == {
        "cork-city/2017-07-10/m015",
        "kildare/2020-11-23/m006",
        "wexford/2019-07-08/m017",
        "limerick/2026-01-26/m011",
    }
    assert "carlow/muinebheag/2026-07-08/m001" not in cluster["motion_ids"]
    assert cluster["count"] == 4
    assert set(cluster["public_body_ids"]) == {1162, 1456, 1873, 1486}
    assert register[0]["motion_cluster_ids"] == [cluster["cluster_id"]]


def test_motion_matching_two_keywords_appears_in_both_clusters():
    motions = _motions()
    register, clusters = link_motion_topics(
        _register(["glyphosat", "herbicide"]), motions)
    by_keyword = {c["matched_keyword"]: c for c in clusters}
    assert set(by_keyword) == {"glyphosat", "herbicide"}
    assert len(by_keyword["glyphosat"]["motion_ids"]) == 4
    assert len(by_keyword["herbicide"]["motion_ids"]) == 3
    assert "cork-city/2017-07-10/m015" in by_keyword["glyphosat"]["motion_ids"]
    assert "cork-city/2017-07-10/m015" in by_keyword["herbicide"]["motion_ids"]
    assert "kildare/2020-11-23/m006" not in by_keyword["herbicide"]["motion_ids"]
    assert register[0]["motion_cluster_ids"] == [
        c["cluster_id"] for c in clusters]


def test_domain_with_no_keywords_gets_no_clusters():
    register, clusters = link_motion_topics(_register([]), _motions())
    assert clusters == []
    assert register[0]["motion_cluster_ids"] == []


def test_load_motions_missing_file_returns_motions_unavailable_error(tmp_path):
    rows, errors = load_motions(tmp_path / "missing.json")
    assert rows == []
    assert len(errors) == 1
    assert errors[0]["error_type"] == "MotionsUnavailable"


def test_absent_motions_file_cli_exits_zero_with_empty_clusters(tmp_path, monkeypatch):
    from steps.link_motion_topics import process as proc

    monkeypatch.setattr(proc, "STEP_DIR", tmp_path)
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({
        "results": [],
        "domain_register": _register(["glyphosat"]),
    }))
    output_path = tmp_path / "output.json"
    monkeypatch.setattr(sys, "argv", [
        "process.py", "--input", str(input_path), "--output", str(output_path),
        "--motions", str(tmp_path / "missing.json"),
    ])
    proc.main()
    output = json.loads(output_path.read_text())
    assert output["motion_clusters"] == []
    assert output["domain_register"][0]["motion_cluster_ids"] == []
    errors = json.loads((tmp_path / "errors.json").read_text())
    assert errors[0]["error_type"] == "MotionsUnavailable"
