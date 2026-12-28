import pytest

from steps.resolve_units.process import resolve, unit_slug

EMPTY = {"roles": {}, "units": {}}


def role(unit, section="", position="report", title=None, url="u"):
    return {"department_id": 1, "title": title or f"Principal Officer, {unit}", "unit_name": unit,
            "section": section, "position": position, "role_url": url, "source_url": "page",
            "source_updated": "2026-11-26", "retrieved": "2026-12-28"}


def section(name):
    return {"department_id": 1, "name": name, "heading": name}


def error(title, url="e", kind="unknown_grade"):
    return {"step": "parse_unit_roles", "error_type": kind, "error_message": "m",
            "context": {"public_body_id": 1, "title": title, "role_url": url, "source_url": "page"}}


def ten_tax_roles():
    roles = [role("Tax Division", "Domestic") for _ in range(6)]
    roles += [role("Tax Division", "Business") for _ in range(4)]
    return roles, [section("Domestic"), section("Business")], []


def test_repeated_roles_make_one_unit():
    units, _ = resolve(*ten_tax_roles(), EMPTY)
    tax = [u for u in units if u["name"] == "Tax Division"]
    assert len(tax) == 1 and tax[0]["parent_keys"] == ["1/domestic", "1/business"]
    assert tax[0]["role_titles"] == ["Principal Officer, Tax Division"] and tax[0]["role_urls"] == ["u"]
    assert tax[0]["unit_key"] == "1/tax-division" and tax[0]["source_url"] == "page"


def test_two_parents_reported_until_confirmed():
    _, errors = resolve(*ten_tax_roles(), EMPTY)
    assert [e["error_type"] for e in errors] == ["multiple_parents"]
    _, errors = resolve(*ten_tax_roles(),
                        {"roles": {}, "units": {"1/tax-division": {"multi_parent_confirmed": True}}})
    assert errors == []


def test_unit_named_as_its_section_is_not_its_own_parent():
    roles = [role("Banking Division", "Banking Division", "head"),
             role("Banking Division", "Banking Division")]
    units, _ = resolve(roles, [section("Banking Division")], [], EMPTY)
    assert [(u["name"], u["parent_keys"]) for u in units] == [("Banking Division", [])]


def test_ampersand_and_and_collide():
    roles = [role("Finance & Facilities"), role("Finance and Facilities")]
    units, errors = resolve(roles, [], [], EMPTY)
    assert [e["error_type"] for e in errors] == ["slug_collision"]
    assert not any("Facilities" in u["name"] for u in units)
    units, errors = resolve(roles, [], [], {"roles": {}, "units": {
        "1/finance-and-facilities": {"rename": "Finance and Facilities"}}})
    assert [u["name"] for u in units] == ["Finance and Facilities"] and errors == []


def test_case_difference_is_one_unit():
    units, errors = resolve([role("Legal Unit"), role("Legal unit")], [], [], EMPTY)
    assert [u["name"] for u in units] == ["Legal Unit"] and errors == []


def test_slug_collapses_punctuation():
    assert unit_slug("Finance - Operations/Legal & Co.") == "finance-operations-legal-and-co"


def test_role_override_names_a_unit():
    units, errors = resolve([], [section("Regions")], [error("NPT/NICC")],
                            {"roles": {"e|NPT/NICC": {"unit_name": "NPT/NICC", "parent": "Regions"}},
                             "units": {}})
    assert errors == []
    assert [(u["name"], u["parent_keys"]) for u in units] == [("Regions", []), ("NPT/NICC", ["1/regions"])]


def test_role_override_replaces_a_parsed_unit():
    units, _ = resolve([role("Wrong")], [], [], {"roles": {
        "u|Principal Officer, Wrong": {"unit_name": "Right", "parent": None}}, "units": {}})
    assert [u["name"] for u in units] == ["Right"]


def test_exclusion_removes_the_error_and_unsettled_errors_stay():
    units, errors = resolve([], [], [error("A"), error("B")],
                            {"roles": {"e|A": {"exclude": "not a unit"}}, "units": {}})
    assert units == [] and [e["context"]["title"] for e in errors] == ["B"]


def test_merge_into():
    units, errors = resolve([role("EU"), role("EU Unit")], [], [],
                            {"roles": {}, "units": {"1/eu": {"merge_into": "1/eu-unit"}}})
    assert [u["name"] for u in units] == ["EU Unit"] and errors == []


def test_parent_cycle_is_fatal():
    roles = [role("A", "B"), role("B", "A")]
    with pytest.raises(ValueError, match="cycle"):
        resolve(roles, [section("A"), section("B")], [], EMPTY)


@pytest.mark.parametrize("overrides", [
    {"roles": {"gone|x": {"exclude": "r"}}, "units": {}},
    {"roles": {}, "units": {"1/gone": {"multi_parent_confirmed": True}}},
])
def test_stale_override_is_fatal(overrides):
    with pytest.raises(ValueError, match="not in the source"):
        resolve([], [], [], overrides)


def test_unknown_override_parent_is_fatal():
    with pytest.raises(ValueError, match="parent"):
        resolve([], [], [error("A")], {"roles": {"e|A": {"unit_name": "A", "parent": "Nope"}}, "units": {}})


def test_accents_are_transliterated_in_identifiers():
    assert unit_slug("Met Éireann") == "met-eireann"


def test_one_role_page_in_two_units_is_reported():
    _, errors = resolve([role("Service Development"), role("Service Development and SWA")], [], [], EMPTY)
    assert [(e["error_type"], e["context"]["unit_keys"]) for e in errors] == [
        ("role_in_two_units", ["1/service-development", "1/service-development-and-swa"])]
