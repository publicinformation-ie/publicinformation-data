import unicodedata

import pytest

from steps.canonicalize_roster.canonical import (
    CAVEAT,
    canonicalize,
    councillor_id,
    name_key,
)


def raw(first, last, authority="cavan", pid=1):
    return {
        "authority_slug": authority,
        "public_body_id": pid,
        "council_slug": f"{authority}-county-council",
        "lea_name": "Ballyjamesduff",
        "lea_slug": "ballyjamesduff",
        "first_name": first,
        "last_name": last,
        "party_code": "FG",
        "source_url": "https://www.contactyourtd.ie/councillors/district/lea/ballyjamesduff",
        "council_last_update": "2026-09-03",
        "fetched_at": "2026-12-15T00:00:00+00:00",
    }


EMPTY_OVERRIDES = {"pin": [], "add": [], "remove": []}


@pytest.mark.parametrize("printed,key", [
    ("Shane P O’Reilly", "shane p oreilly"),
    ("TP O'Reilly", "tp oreilly"),
    ("Winston J. Bennett", "winston j bennett"),
    ("Seán Ó Fearghaíl", "sean ofearghail"),
    ("Pádraig Mac Lochlainn", "padraig maclochlainn"),
    ("Aisling O' Neill", "aisling oneill"),
    (unicodedata.normalize("NFD", "Seán Ó Fearghaíl"), "sean ofearghail"),
])
def test_name_key(printed, key):
    assert name_key(printed) == key


def test_id():
    assert councillor_id("cavan", "Shane P O’Reilly") == "cavan/shane-p-oreilly"


def test_mike_bray_not_rewritten():
    assert councillor_id("meath", "Mike Bray") == "meath/mike-bray"


def test_record_shape_and_caveat():
    records, errors = canonicalize([raw("Philip", "Brady")], EMPTY_OVERRIDES, {})
    assert errors == []
    assert len(records) == 1
    r = records[0]
    assert r["councillor_id"] == "cavan/philip-brady"
    assert r["name"] == "Philip Brady"
    assert r["first_name"] == "Philip" and r["last_name"] == "Brady"
    assert r["authority_slug"] == "cavan" and r["public_body_id"] == 1
    assert r["lea_name"] == "Ballyjamesduff" and r["party_code"] == "FG"
    prov = r["provenance"]
    assert prov["source"] == "contactyourtd.ie"
    assert prov["official"] is False
    assert prov["caveat"] == CAVEAT
    assert prov["council_last_update"] == "2026-09-03"
    assert "overridden" not in r


def test_duplicate_id_is_error():
    records, errors = canonicalize(
        [raw("John", "Kelly"), raw("John", "Kelly")], EMPTY_OVERRIDES, {})
    assert records == []
    assert [e["error_type"] for e in errors] == ["DuplicateCouncillorId"]


def test_existing_id_missing_reported():
    records, errors = canonicalize(
        [raw("Mike", "Bray", authority="meath", pid=1511)],
        EMPTY_OVERRIDES, {"meath/michael-bray": "Michael Bray"})
    assert len(records) == 1
    assert [e["error_type"] for e in errors] == ["ExistingIdMissing"]
    assert errors[0]["context"]["councillor_id"] == "meath/michael-bray"


def test_existing_name_differs_reported():
    records, errors = canonicalize(
        [raw("Philip", "Brady")], EMPTY_OVERRIDES,
        {"cavan/philip-brady": "P. Brady"})
    assert len(records) == 1
    assert [e["error_type"] for e in errors] == ["ExistingNameDiffers"]


def test_pin_add_remove():
    overrides = {
        "pin": [{"authority_slug": "meath", "printed_name": "Mike Bray",
                 "councillor_id": "meath/michael-bray", "name": "Michael Bray",
                 "reason": "keep existing Meath id"}],
        "add": [{"authority_slug": "meath", "public_body_id": 1511,
                 "first_name": "Co", "last_name": "Opted", "lea_name": "Navan",
                 "party_code": None,
                 "source_url": "https://example.invalid/co-opted",
                 "reason": "co-opted, missing from site"}],
        "remove": [{"authority_slug": "meath", "printed_name": "Wrong Person",
                    "reason": "site lists a former councillor"}],
    }
    raws = [raw("Mike", "Bray", authority="meath", pid=1511),
            raw("Wrong", "Person", authority="meath", pid=1511)]
    records, errors = canonicalize(raws, overrides,
                                   {"meath/michael-bray": "Michael Bray"})
    assert errors == []
    by_id = {r["councillor_id"]: r for r in records}
    assert set(by_id) == {"meath/michael-bray", "meath/co-opted"}
    assert by_id["meath/michael-bray"]["name"] == "Michael Bray"
    assert by_id["meath/michael-bray"]["overridden"] is True
    assert by_id["meath/michael-bray"]["source_method"] == "manual"
    assert by_id["meath/co-opted"]["overridden"] is True
    assert by_id["meath/co-opted"]["provenance"]["source_url"] == \
        "https://example.invalid/co-opted"


def test_override_target_missing():
    overrides = {
        "pin": [{"authority_slug": "meath", "printed_name": "Ghost Person",
                 "councillor_id": "meath/ghost-person", "name": "Ghost Person",
                 "reason": "stale pin"}],
        "add": [],
        "remove": [{"authority_slug": "meath", "printed_name": "Also Ghost",
                    "reason": "stale remove"}],
    }
    records, errors = canonicalize(
        [raw("Mike", "Bray", authority="meath", pid=1511)], overrides, {})
    assert len(records) == 1
    assert [e["error_type"] for e in errors] == [
        "OverrideTargetMissing", "OverrideTargetMissing"]


def test_existing_ignored_for_councils_absent_from_roster():
    records, errors = canonicalize(
        [raw("Philip", "Brady")], EMPTY_OVERRIDES,
        {"meath/michael-bray": "Michael Bray"})
    assert len(records) == 1 and errors == []
