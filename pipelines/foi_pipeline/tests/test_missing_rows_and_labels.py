"""Fixes from the December 2026 comparison of published records with their source logs."""
import pytest

from lib.column_map import canonicalize_header, compute_row_id
from lib.reference_completeness import missing_references
from lib.status_map import canonicalize_status
from steps.extract_disclosures_canonicalize.process import canonicalize_file
from steps.extract_disclosures_normalize_header.process import apply_header_override, mark_recovered_rows


@pytest.mark.parametrize("raw", [
    "Withdrawn and dealt with outside of FOI", "Withdraw and handle outside FOI",
    "Withdrawn and Handled outside of FOI.", "Withdrawn - dealt with ouside of FOI",
    "Withdrawn & handled out of FOI", "withdrawn/handled", "Withdrawn/ ha",
    "Withdrawn and/or dealt", "Request withdrawn/handled outside",
    "Request withdrawn 2018-10-23 Information released outside FOI",
])
def test_withdrawn_and_handled_outside_is_handled_outside(raw):
    assert canonicalize_status(raw) == "Handled outside of FOI"


@pytest.mark.parametrize("raw,expected", [
    ("Withdrawn", "Withdrawn"),
    ("WITHDRAWN/ OUT", "Withdrawn"),  # Limerick's own label; the log does not explain it
    ("Withdrawn – dealt with in subsequent refined request", "Withdrawn"),
    ("P. Granted", "Part-Granted"),
    ("p grant", "Part-Granted"),
    ("Refused Section 15 – Records already released", "Refused"),
    ("Refused. Section 15(1)(a) – projected cost released.", "Refused"),
    ("Awaiting final report", "Unknown"),
    ("Released", "Granted"),
])
def test_outcome_wordings(raw, expected):
    assert canonicalize_status(raw) == expected


@pytest.mark.parametrize("header,field", [
    ("Decision Issue Date", "decision_date"), ("Date Response", "decision_date"),
    ("Date decision issue", "decision_date"), ("Date decision iss", "decision_date"),
    ("Date decision issu", "decision_date"), ("Request Decision", "decision_status"),
    ("Requester category (Journalist, Business/Interest Groups, Staff, Clients or Other)",
     "requester_type"),
    ("Decision Due Date", None), ("Decision due (statutory)", None),
])
def test_header_wordings(header, field):
    assert canonicalize_header(header) == field


def item(rows, **extra):
    return {"public_body_id": "1", "name": "Body", "file_url": "u", "file_type": "pdf",
            "rows": rows, "header_row_idx": 0, **extra}


HEADER = ["FOI Ref", "Description", "Decision"]


def test_recovered_rows_do_not_change_the_ids_of_existing_rows():
    before = canonicalize_file(item([HEADER, ["1", "a", "Granted"], ["2", "b", "Granted"]]))[0]
    marked = mark_recovered_rows(
        item([HEADER, ["1", "a", "Granted"], ["9", "new", "Granted"], ["2", "b", "Granted"]]), [2])
    after = canonicalize_file(marked)[0]
    ids = {r["foi_reference_id"]: r["row_id"] for r in after}
    assert {r["foi_reference_id"]: r["row_id"] for r in before} == {k: ids[k] for k in ("1", "2")}
    assert len(set(ids.values())) == 3
    assert ids["9"] not in {compute_row_id("u", i) for i in range(5)}


def test_header_override_can_keep_row_ids():
    out, error = apply_header_override(
        {**item([["Title", "", ""], ["x", "y", "z"], ["1", "a", "Granted"]]), "header_row_idx": 1},
        {"action": "replace", "headers": HEADER, "reason": "r", "row_index_offset": -1})
    assert error is None
    assert canonicalize_file(out)[0][0]["row_id"] == compute_row_id("u", 2)


def test_manual_mapping_ignores_a_leading_blank_column_on_some_pages():
    mapping = {"u": {"column_mapping": {
        "0": "foi_reference_id", "1": "request_description", "2": "decision_status"}}}
    rows = [HEADER, [None, "1", "a", "Granted"], ["2", "b", "Refused"], ["3", "c", "Refused"]]
    records = canonicalize_file(item(rows), column_mappings=mapping)[0]
    assert [r["foi_reference_id"] for r in records] == ["1", "2", "3"]
    assert records[0]["decision_status"] == "Granted"


def test_missing_reference_is_reported():
    text = "FOI-01-2024 roads\nFOI-02-2024 water\nFOI-03-2024 parks\nFOI-04-2024 bins"
    rows = [HEADER, ["FOI-01-2024", "roads", ""], ["FOI-02- 2024", "water", ""], ["FOI-04-2024", "bins", ""]]
    assert missing_references(text, rows) == ["FOI-03-2024"]


def test_dates_and_mentions_are_not_missing_references():
    rows = [HEADER] + [[f"{i}.24", "x", ""] for i in range(10, 16)]
    assert missing_references("10.24 11.24 12.24 13.24 14.24 15.24 on 01.02", rows) == []
    rows = [HEADER] + [[f"FOI-0{i}-2024", "x", ""] for i in range(1, 5)]
    text = "\n".join(r[0] for r in rows[1:]) + "\nplease see my earlier request FOI-09-2023 about roads"
    assert missing_references(text, rows) == []
