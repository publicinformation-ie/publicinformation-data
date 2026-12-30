"""All names and addresses below are invented."""
import csv
from pathlib import Path

import pytest

from steps.canonicalize_motions.address_rules import redact_address
from steps.canonicalize_motions.process import canonicalize_records

ROOT = Path(__file__).resolve().parents[3]
AUTHORITIES = {"1085": {"slug": "carlow", "name": "Carlow County Council"}}
END = "in consideration of the sum of €5"
LAND = "the disposal of a site, registered under Folio {} to "
SETTLED = ("the disposal of House No’s 90 and {0} Invented Way to Ms. Jo Bloggs of {1} "
           + END + " as part of the Terms of a Settlement Agreement")

CASES = [
    ("2026-02-09", LAND.format("CW11257F") + "Jo Bloggs, {}, in accordance with the notice",
     ["7 Elm Street, Sometown"]),
    ("2026-04-13", LAND.format("CW33125F") + "Al One, Bo Two & Cy Three, {} " + END,
     ["Farland, Sometown"]),
    ("2026-04-13", LAND.format("CW32778F") + "Jo Bloggs, {}, " + END,
     ["Oak House,\nSomewhere, Sometown"]),
    ("2026-04-13", LAND.format("CW32830F") + "Jo Bloggs, {} " + END,
     ["Farland, Sometown"]),
    ("2026-04-13", SETTLED, ["41", "7 Elm Street, Sometown"]),
]


@pytest.mark.parametrize("date, template, private", CASES)
def test_redacts_the_address_between_the_public_text(date, template, private):
    marks = ["[address removed]"] * len(private)
    expected = (template.format(*marks), True)
    assert redact_address(template.format(*private), 1085, date) == expected
    assert redact_address(expected[0], 1085, date) == expected


@pytest.mark.parametrize("body, date", [(1511, "2026-04-13"), (1085, "2025-04-13")])
def test_other_bodies_and_dates_are_not_touched(body, date):
    text = LAND.format("CW32778F") + "Jo Bloggs, 7 Elm Street, " + END
    assert redact_address(text, body, date) == (text, True)


def _canonical(text):
    record = {"public_body_id": 1085, "file_url": "https://x.ie/m.pdf",
              "meeting_date": "2026-04-13",
              "motions": [{"motion_text": text, "status_label": "carried"}]}
    return canonicalize_records([record], AUTHORITIES, "1085")


def test_a_rerun_redacts_the_new_extraction():
    canonical, errors = _canonical(SETTLED.format("41", "7 Elm Street, Sometown"))
    assert [m["motion_text"] for m in canonical] == [
        SETTLED.format("[address removed]", "[address removed]")]
    assert errors == []


def test_a_rerun_leaves_out_a_motion_it_cannot_redact():
    canonical, errors = _canonical(LAND.format("CW32778F") + "Jo Bloggs of 7 Elm Street")
    assert canonical == []
    assert [e["error_type"] for e in errors] == ["AddressRuleNotApplied"]


@pytest.mark.parametrize("buyer", [
    "Jo Bloggs of 7 Elm Street, Sometown",
    "Jo Bloggs of Farland, Sometown",
    "Jo Bloggs residing at 7 Elm Street, Sometown",
])
@pytest.mark.parametrize("folio", ["CW32778F", "CW33125F"])
def test_a_reworded_buyer_clause_is_left_out(folio, buyer):
    text = LAND.format(folio) + f"{buyer}, {END}, subject to Al One & Bo Two, Farland, {END}"
    assert redact_address(text, 1085, "2026-04-13") == (text, False)
    canonical, errors = _canonical(text)
    assert canonical == []
    assert [e["error_type"] for e in errors] == ["AddressRuleNotApplied"]


LAOIS = ("the disposal of freehold comprising {} hectares of land at {} in the townland of {} "
         "for a consideration of €5")
KERRY = ("the disposal of land measuring {} hectares, at {} in the townland of {}{} "
         "District Electoral Division of Somewhere")
MARK = "[address removed]"
FREEHOLDS = [("2026-05-25", a) for a in ("0.0300", "0.0203", "0.0215", "0.0254")] + [
    ("2026-09-28", a) for a in ("0.0090", "0.1178", "0.446", "0.3980", "0.0137")] + [
    ("2026-11-30", a) for a in ("0.1301", "0.0592")]


@pytest.mark.parametrize("date, area", FREEHOLDS)
@pytest.mark.parametrize("lead", ["", "the garden of "])
def test_redacts_the_address_and_townland_of_a_laois_disposal(date, area, lead):
    text = LAOIS.format(area, lead + "7 Elm Street,\nSometown, A00 B111", "Farland")
    expected = LAOIS.format(area, lead + MARK, MARK), True
    assert redact_address(text, 1470, date) == expected
    assert redact_address(expected[0], 1470, date) == expected


@pytest.mark.parametrize("date, area", [
    ("2026-02-16", "0.01"), ("2026-03-23", "0.10"), ("2026-09-21", "0.02"), ("2026-10-19", ".02")])
@pytest.mark.parametrize("tail", [",", " in the"])
def test_redacts_the_address_and_townland_of_a_kerry_disposal(date, area, tail):
    text = KERRY.format(area, "7 Elm Street, Sometown", "Farland", tail)
    expected = KERRY.format(area, MARK, MARK, tail), True
    assert redact_address(text, 1449, date) == expected
    assert redact_address(expected[0], 1449, date) == expected


def test_redacts_the_folio_beside_an_address():
    text = ("the disposal of land measuring 0.10 hectares in part of Folio {} at {} "
            "in the townland of {} in the District Electoral Division of Somewhere")
    expected = text.format(MARK, MARK, MARK), True
    private = text.format("XX1F and XX2F", "7 Elm Street, Sometown", "Farland")
    assert redact_address(private, 1449, "2026-03-23") == expected
    assert redact_address(expected[0], 1449, "2026-03-23") == expected
    reworded = private.replace("in part of Folio", "comprised in Folio")
    assert redact_address(reworded, 1449, "2026-03-23")[1] is False


@pytest.mark.parametrize("date, template", [
    ("2026-09-16", "Fix surface water runoff impacting the location at {}, and note the works"),
    ("2026-10-21", "Carry out Drainage Works outside House at {}"),
])
def test_redacts_the_place_in_a_works_motion(date, template):
    expected = template.format(MARK), True
    assert redact_address(template.format("Farland A00B111"), 1470, date) == expected
    assert redact_address(expected[0], 1470, date) == expected


@pytest.mark.parametrize("date, area", [("2026-09-28", "0.0900"), ("2026-06-29", "0.0592")])
def test_other_disposals_are_not_touched(date, area):
    text = LAOIS.format(area, "7 Elm Street", "Farland")
    assert redact_address(text, 1470, date) == (text, True)


def test_a_reworded_disposal_is_left_out():
    text = "the disposal of 0.0137 hectares at 7 Elm Street, Sometown, for €5"
    assert redact_address(text, 1470, "2026-09-28") == (text, False)


@pytest.mark.parametrize("slug, body, marks", [
    ("carlow", 1085, 6), ("laois", 1470, 24), ("kerry", 1449, 9)])
def test_published_motions_are_already_redacted(slug, body, marks):
    path = ROOT / f"public/latest/motions/bodies/{slug}-county-council.csv"
    found = 0
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            text = row["motion_text"]
            assert redact_address(text, body, row["meeting_date"]) == (text, True), row["motion_id"]
            found += text.count("[address removed]")
    assert found == marks
