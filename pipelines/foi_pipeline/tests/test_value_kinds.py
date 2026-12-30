import pytest

from lib.value_kinds import cell_kinds, foreign_kind, is_full_date, strip_value_punctuation


@pytest.mark.parametrize("raw,expected", [
    ("Journalist.", "journalist"), ("Member of the \npublic.", "member of the public"),
    (".Journalist.", "journalist"), ("  Refused; ", "refused"),
])
def test_strip_value_punctuation(raw, expected):
    assert strip_value_punctuation(raw) == expected


def test_date_kinds():
    assert "date" in cell_kinds("17/07/2023")
    assert "date" in cell_kinds("04/01/2024  FOI/2024/0001")  # leading date in a merged cell (Fingal 2024 camelot_stream)


@pytest.mark.parametrize("ref", ["FOI/2016/0009", "001-25", "FOI 1020 - 2026", "97."])
def test_reference_not_date(ref):
    assert "date" not in cell_kinds(ref)
    assert foreign_kind(ref, "foi_reference_id") is None


def test_status_requester_header_kinds():
    assert "status" in cell_kinds("Part Grant")
    assert "requester" in cell_kinds("Journalist")
    assert "header" in cell_kinds("Decision")


def test_own_kind_wins():
    # any value recognised as its own role's kind is never foreign
    for role, value in [("requester_type", "Other"), ("decision_status", "Refused. Section 15(1)(a)."),
                        ("decision_date", "30/01/2024")]:
        assert foreign_kind(value, role) is None


def test_foreign_kinds_fingal_2023():
    assert foreign_kind("Journalist", "foi_reference_id") == "requester"
    assert foreign_kind("17/07/2023", "decision_status") == "date"


def test_unknown_value_not_foreign():
    assert foreign_kind("J ournalist.", "requester_type") is None
    assert foreign_kind("Interested business group", "requester_type") is None


@pytest.mark.parametrize("value", ["04-Apr", "4-Apr", "27-JUN"])
def test_day_and_month_without_year_belongs_in_a_date_column(value):
    """Department of Transport Q2 2018 prints 'Date of Request' with no year."""
    assert foreign_kind(value, "date_received") is None
    assert not is_full_date(value)


@pytest.mark.parametrize("value", ["04-Foo", "123-Apr", "FOI-Apr"])
def test_other_hyphenated_codes_are_not_dates(value):
    assert "date" not in cell_kinds(value)


@pytest.mark.parametrize("value", [
    "2/28/2019",                     # Galway County Council 2019 prints month first
    "Sent 23/01/2023",               # Bord Bia
    "Issued\n11/10/2022",            # City of Dublin ETB
    "31st January 2024\nRequesting records",  # CRU: date and details in one cell
])
def test_dates_printed_in_other_ways_belong_in_a_date_column(value):
    assert foreign_kind(value, "decision_date") is None


@pytest.mark.parametrize("value", ["13/13/2019", "32/01/2019"])
def test_impossible_dates_are_not_dates(value):
    assert "date" not in cell_kinds(value)


def test_ongoing_is_not_a_date():
    assert foreign_kind("Ongoing", "decision_status") is None


def test_grant_applicant_is_not_a_decision():
    """City of Dublin ETB runs student grants, so its requesters include grant applicants."""
    assert foreign_kind("Grant\nApplicant", "requester_type") is None


def test_sept_is_september():
    """Mayo County Council prints 02-Sept-25."""
    from lib.value_kinds import cell_kinds
    assert "date" in cell_kinds("02-Sept-25")
    assert "date" in cell_kinds("02-Sept")


def test_a_non_personal_label_under_a_reference_is_still_a_reference():
    for cell in ("FOI-017-2023\nNon-Personal", "FOI-018-2023 Non-personal"):
        assert cell_kinds(cell) == {"reference"}
        assert foreign_kind(cell, "foi_reference_id") is None
    # A label after anything else is left as it was.
    assert "reference" not in cell_kinds("Refused Non-Personal")
