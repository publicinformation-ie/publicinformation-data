import pytest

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


def test_person_key_none_and_empty():
    assert person_key(None) == ""
    assert person_key("") == ""
    assert person_key("Councillor") == ""
