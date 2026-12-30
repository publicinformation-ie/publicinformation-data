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


def test_published_motions_are_already_redacted():
    path = ROOT / "public/latest/motions/bodies/carlow-county-council.csv"
    found = 0
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            text = row["motion_text"]
            assert redact_address(text, 1085, row["meeting_date"]) == (text, True), row["motion_id"]
            found += text.count("[address removed]")
    assert found == 6
