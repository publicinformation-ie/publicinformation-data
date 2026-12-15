import json

import pytest

from steps.normalize_person_names.process import normalize_records, run
from steps.normalize_person_names.generate_persons import (
    build_entries,
    initial_full_candidates,
    surname_only_candidates,
    surname_spelling_candidates,
)
from steps.normalize_person_names.person_names import (
    build_lookup,
    normalize_person,
    person_key,
    tidy_display,
)


@pytest.mark.parametrize("raw", [
    "Councillor D. Bree",
    "Cllr D. Bree",
    "Cllr. D.Bree",
    "D Bree",
    "Comhairleoir D. Bree",
])
def test_person_key_coalesces_title_and_punctuation_variants(raw):
    assert person_key(raw) == "d bree"


@pytest.mark.parametrize("raw", [
    "Councillor R. O’Grady",
    "R. O'Grady",
    "Cllr R. O’ Grady",
])
def test_person_key_rejoins_split_surname_prefixes(raw):
    assert person_key(raw) == "r ogrady"


def test_person_key_mac_spacing_variants():
    assert person_key("S. MacManus") == person_key("S. Mac Manus") == "s macmanus"


def test_person_key_keeps_accent_on_single_letter_initial():
    # Á. Smith and A. Smith can be different people in one body; the accent
    # on a one-letter initial is the only thing telling them apart.
    assert person_key("Councillor Á. Smith") != person_key("Councillor A. Smith")
    # Longer tokens de-accent, so dropped-accent variants still coalesce.
    assert person_key("Cllr. Breandán Fitzgerald") == person_key("Breandan Fitzgerald")


def test_tidy_display():
    assert tidy_display("Councillor D Bree") == "D. Bree"
    assert tidy_display("Cllr.  D.Bree") == "D. Bree"
    assert tidy_display("Comhairleoir K. O’Flynn") == "K. O’Flynn"
    assert tidy_display("Cathaoirleach Breandán Fitzgerald") == "Breandán Fitzgerald"
    assert tidy_display("Cllr R. O’ Grady") == "R. O’Grady"
    assert tidy_display(None) is None
    assert tidy_display("") is None
    assert tidy_display("Mayor") is None


REGISTRY_ENTRIES = [
    {"public_body_slug": "carlow", "key": "d pender", "display": "D. Pender",
     "merged_from": ["daniel pender"], "count": 13},
    {"public_body_slug": "sligo", "key": "d bree", "display": "D. Bree",
     "merged_from": [], "count": 1617},
]


def test_build_lookup_redirects_merged_keys():
    lookup = build_lookup(REGISTRY_ENTRIES)
    assert lookup[("carlow", "d pender")] == "D. Pender"
    assert lookup[("carlow", "daniel pender")] == "D. Pender"
    assert ("sligo", "d pender") not in lookup


def test_build_lookup_rejects_malformed_entries():
    with pytest.raises(ValueError):
        build_lookup([{"public_body_slug": "x", "key": "a b"}])  # no display
    with pytest.raises(ValueError):
        build_lookup(REGISTRY_ENTRIES + [
            {"public_body_slug": "carlow", "key": "d pender",
             "display": "Other Pender", "merged_from": [], "count": 1},
        ])


def test_normalize_person_registry_hit_merge_and_fallback():
    lookup = build_lookup(REGISTRY_ENTRIES)
    assert normalize_person("Cllr. Daniel Pender", "carlow", lookup) == "D. Pender"
    assert normalize_person("Daniel Pender", "carlow", lookup) == "D. Pender"
    assert normalize_person("Councillor D. Bree", "sligo", lookup) == "D. Bree"
    # Same name, different body: no entry -> tidy fallback only.
    assert normalize_person("Cllr. D. Bree", "carlow", lookup) == "D. Bree"
    # Unknown person: tidy fallback.
    assert normalize_person("Cllr. Z. Unknown", "carlow", lookup) == "Z. Unknown"
    assert normalize_person(None, "carlow", lookup) is None


def test_normalize_person_idempotent():
    lookup = build_lookup(REGISTRY_ENTRIES)
    for raw in ["Cllr. Daniel Pender", "Councillor D. Bree", "Cllr. Z. Unknown",
                "Comhairleoir K. O’Flynn", "Cllr R. O’ Grady"]:
        once = normalize_person(raw, "carlow", lookup)
        assert normalize_person(once, "carlow", lookup) == once


def test_normalize_person_never_merges_comma_lists():
    lookup = build_lookup(REGISTRY_ENTRIES)
    assert normalize_person(
        "Cllrs. A. Baker Bashua, M. Howard", "clare", lookup
    ) == "A. Baker Bashua, M. Howard"


def test_normalize_person_keeps_role_only_strings():
    # Role-only values are recorded text, not names; tidying must not delete
    # them (the person holding the role that day is not recorded here).
    assert normalize_person("Mayor", "x", {}) == "Mayor"
    assert normalize_person("Cathaoirleach", "x", {}) == "Cathaoirleach"
    assert normalize_person("the Mayor", "x", {}) == "the Mayor"


def _rec(slug, date, proposer=None, seconder=None):
    return {"public_body_slug": slug, "meeting_date": date,
            "proposer": proposer, "seconder": seconder}


def test_build_entries_display_frequency_and_tiebreak():
    records = [
        _rec("sligo", "2020-01-01", proposer="Councillor D. Bree"),
        _rec("sligo", "2020-02-01", proposer="D Bree"),
        _rec("sligo", "2020-03-01", seconder="Cllr D. Bree"),
        # Equal counts, different tidy lengths -> shortest wins.
        _rec("mayo", "2020-01-01", proposer="S. MacManus"),
        _rec("mayo", "2020-02-01", proposer="S. Mac Manus"),
        # Comma lists and role-only values produce no entries.
        _rec("mayo", "2020-03-01", proposer="Cllrs. A. One, B. Two"),
        _rec("mayo", "2020-04-01", proposer="Mayor"),
    ]
    entries = {(e["public_body_slug"], e["key"]): e for e in build_entries(records)}
    assert entries[("sligo", "d bree")] == {
        "public_body_slug": "sligo", "key": "d bree", "display": "D. Bree",
        "merged_from": [], "count": 3,
    }
    assert entries[("mayo", "s macmanus")]["display"] == "S. MacManus"
    assert len(entries) == 2


def test_initial_full_candidates_split_ambiguous():
    records = [
        _rec("x", "2020-01-01", proposer="D. Pender"),
        _rec("x", "2020-02-01", proposer="Cllr Daniel Pender"),
        _rec("x", "2020-03-01", proposer="B. Connolly"),
        _rec("x", "2020-04-01", proposer="Bernie Connolly"),
        _rec("x", "2020-05-01", proposer="Bernadette Connolly"),
    ]
    candidates, ambiguous = initial_full_candidates(records)
    assert [(c["initial_key"], c["full_key"]) for c in candidates] == [
        ("d pender", "daniel pender")]
    assert candidates[0]["initial_count"] == 1
    assert candidates[0]["initial_range"] == ["2020-01-01", "2020-01-01"]
    assert [(a["initial_key"], a["compatible_full_keys"]) for a in ambiguous] == [
        ("b connolly", ["bernadette connolly", "bernie connolly"])]


def test_surname_only_candidates_date_range_gate():
    records = [
        _rec("y", "2020-01-01", proposer="J. Smith"),
        _rec("y", "2020-12-31", proposer="J. Smith"),
        _rec("y", "2020-06-01", proposer="Cllr. Smith"),
        _rec("z", "2021-01-01", proposer="K. Jones"),
        _rec("z", "2021-12-31", proposer="K. Jones"),
        _rec("z", "2023-01-01", proposer="Jones"),
        _rec("w", "2020-01-01", proposer="A. Brown"),
        _rec("w", "2020-02-01", proposer="B. Brown"),
        _rec("w", "2020-03-01", proposer="Brown"),
    ]
    candidates, ambiguous = surname_only_candidates(records)
    assert [(c["public_body_slug"], c["surname_key"], c["target_key"])
            for c in candidates] == [("y", "smith", "j smith")]
    by_slug = {a["public_body_slug"]: a for a in ambiguous}
    assert by_slug["z"]["reason"] == "out_of_range"
    assert by_slug["w"]["reason"] == "multiple_persons"
    assert by_slug["w"]["person_keys"] == ["a brown", "b brown"]


def test_surname_spelling_candidates():
    records = (
        [_rec("k", f"2020-01-0{i}", proposer="J. McGuinness") for i in (1, 2, 3)]
        + [_rec("k", "2020-02-01", proposer="J. McGuiness") for _ in range(3)]
        + [_rec("k", "2020-03-01", proposer="J. McGuiness")]
    )
    pairs = surname_spelling_candidates(records)
    assert [(p["surname_a"], p["surname_b"], p["count_a"], p["count_b"])
            for p in pairs] == [("mcguiness", "mcguinness", 4, 3)]


def test_normalize_records_rewrites_only_person_fields_and_counts():
    lookup = build_lookup(REGISTRY_ENTRIES)
    records = [
        {"motion_id": "carlow/2024-01-01/m001", "public_body_id": 1085,
         "public_body_slug": "carlow", "motion_text": "That…",
         "status": "carried", "meeting_date": "2024-01-01",
         "proposer": "Cllr. Daniel Pender", "seconder": "Cllr. Z. Unknown"},
        {"motion_id": "carlow/2024-02-01/m001", "public_body_id": 1085,
         "public_body_slug": "carlow", "motion_text": "That…",
         "status": "carried", "meeting_date": "2024-02-01",
         "proposer": "Cllrs. A. One, B. Two", "seconder": None},
        {"motion_id": "clare/2024-03-01/m001", "public_body_id": 9999,
         "public_body_slug": "clare", "motion_text": "That…",
         "status": "carried", "meeting_date": "2024-03-01",
         "proposer": "Cllr. D. Bree", "seconder": "Mayor"},
    ]
    original = [dict(r) for r in records]
    out, notes = normalize_records(records, lookup)
    assert records == original                        # input not mutated
    by_id = {r["motion_id"]: r for r in out}
    m1 = by_id["carlow/2024-01-01/m001"]
    assert m1["proposer"] == "D. Pender"              # merged key redirects
    assert m1["seconder"] == "Z. Unknown"             # unregistered tidied
    assert {k: v for k, v in m1.items() if k not in ("proposer", "seconder")} == \
        {k: v for k, v in original[0].items() if k not in ("proposer", "seconder")}
    m2 = by_id["carlow/2024-02-01/m001"]
    assert m2["proposer"] == "A. One, B. Two"         # comma list tidied only
    assert m2["seconder"] is None
    m3 = by_id["clare/2024-03-01/m001"]
    assert m3["proposer"] == "D. Bree"                # tidy fallback, other body
    assert m3["seconder"] == "Mayor"                  # role-only preserved
    assert notes["changed"] == 3
    assert notes["registry_hits"] == 1
    assert notes["tier1_merges_applied"] == 1
    assert notes["unregistered_keys"] == {
        "carlow": {"z unknown": 1}, "clare": {"d bree": 1}}


def test_run_scoped_merges_back_other_bodies(tmp_path):
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    (step_dir / "persons.json").write_text(json.dumps(REGISTRY_ENTRIES))
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "output.json"
    regenerate = {"motion_id": "meath/2024-01-01/m001", "public_body_id": 1511,
                  "public_body_slug": "meath", "proposer": "X. Kept",
                  "seconder": None, "status": "carried"}
    output_path.write_text(json.dumps({"metadata": {}, "results": [regenerate]}))
    input_path.write_text(json.dumps({"metadata": {}, "results": [
        {"motion_id": "carlow/2024-01-01/m001", "public_body_id": 1085,
         "public_body_slug": "carlow", "proposer": "Cllr. Daniel Pender",
         "seconder": None, "status": "carried"},
        {"motion_id": "meath/2024-02-01/m001", "public_body_id": 1511,
         "public_body_slug": "meath", "proposer": "Cllr. Someone Else",
         "seconder": None, "status": "carried"},
    ]}))
    count, notes = run(str(input_path), str(output_path), step_dir,
                       public_body=1085, force=False)
    out = json.loads(output_path.read_text())
    by_id = {r["motion_id"]: r for r in out["results"]}
    assert set(by_id) == {"meath/2024-01-01/m001", "carlow/2024-01-01/m001"}
    assert by_id["meath/2024-01-01/m001"]["proposer"] == "X. Kept"
    assert by_id["carlow/2024-01-01/m001"]["proposer"] == "D. Pender"
    assert count == len(out["results"]) == 2
    assert json.loads((step_dir / "errors.json").read_text()) == []


def test_person_key_none_and_empty():
    assert person_key(None) == ""
    assert person_key("") == ""
    assert person_key("Councillor") == ""
