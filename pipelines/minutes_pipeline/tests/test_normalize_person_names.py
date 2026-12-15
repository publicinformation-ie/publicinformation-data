import pytest

from steps.normalize_person_names.person_names import person_key, tidy_display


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


def test_person_key_none_and_empty():
    assert person_key(None) == ""
    assert person_key("") == ""
    assert person_key("Councillor") == ""
