import pytest

from cap_sectors import InvalidSectors, SectorMap, load_sectors, normalise_heading

ALL_PREFIXES = {"AD", "AG", "BE", "CE", "CN", "CP", "CZ", "EL", "EN", "GV", "IC", "IN",
                "JM", "JT", "LG", "LU", "MA", "PD", "PS", "PW", "RE", "TR"}


def test_the_vocabulary_maps_all_22_prefixes_from_the_cap_editions():
    mapped = {p for sector in load_sectors() for p in sector["prefixes"]}
    assert mapped == ALL_PREFIXES


def test_cap23_prefixes_en_cn_and_pd_have_a_sector():
    sectors = SectorMap()
    assert sectors.for_prefix("EN") == "industry"
    assert sectors.for_prefix("IN") == "industry"
    assert sectors.for_prefix("CN") == "critical-nature-of-the-challenge"
    assert sectors.for_prefix("PD") == "policy-to-date"


def test_the_cap24_box_drawing_heading_maps_to_transport():
    sectors = SectorMap()
    assert sectors.for_heading("TR │Transport") == "transport"
    assert sectors.for_heading("TR | Transport") == "transport"
    assert sectors.for_heading("  TR  │ Transport ") == "transport"


def test_the_box_drawing_heading_is_a_listed_alias_in_the_vocabulary():
    transport = next(s for s in load_sectors() if s["code"] == "transport")
    assert "TR │Transport" in transport["headings"]


def test_an_unknown_prefix_or_heading_has_no_sector():
    sectors = SectorMap()
    assert sectors.for_prefix("ZZ") is None
    assert sectors.for_heading("Quantum Policy") is None
    assert sectors.for_reference("ZZ/24/1") == (None, "ZZ")


def test_a_reference_resolves_through_its_prefix_and_an_ordinal_has_none():
    sectors = SectorMap()
    assert sectors.for_reference("AG/25/6") == ("agriculture", "AG")
    assert sectors.for_reference("12") == (None, None)


def test_the_four_cap_editions_resolve_their_agriculture_headings_to_one_code():
    sectors = SectorMap()
    assert {sectors.for_heading(h) for h in
            ("Agriculture", "AG │Agriculture", "Agriculture and the Marine")} == {"agriculture"}


def test_headings_fold_bell_characters_and_case():
    assert normalise_heading("\x07The Circular Economy") == normalise_heading("the circular  economy")


@pytest.mark.parametrize("body,message", [
    ("sectors: []", "non-empty"),
    ("sectors:\n  - {code: A b, name: X, prefixes: [AA]}", "slug"),
    ("sectors:\n  - {code: a, name: X, prefixes: [aa]}", "two-letter"),
    ("sectors:\n  - {code: a, name: X, prefixes: [AA]}\n  - {code: a, name: Y, prefixes: [BB]}", "repeats"),
    ("sectors:\n  - {code: a, name: X, prefixes: [AA]}\n  - {code: b, name: Y, prefixes: [AA]}", "already mapped"),
    ("sectors:\n  - {code: a, name: X, prefixes: [AA], headings: [H]}\n"
     "  - {code: b, name: Y, prefixes: [BB], headings: [h]}", "already mapped"),
])
def test_a_malformed_file_is_fatal(tmp_path, body, message):
    path = tmp_path / "cap_sectors.yml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(InvalidSectors, match=message):
        load_sectors(path)
