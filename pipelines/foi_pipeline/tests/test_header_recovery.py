"""Headers that were missing, unrecognised, or swallowed the first data rows."""
import json
from pathlib import Path

import pytest

from lib.table_utils import normalize_header_row
from steps.extract_disclosures_canonicalize.process import canonicalize_file
from lib.column_map import canonicalize_header, compute_row_id
from steps.extract_disclosures_normalize_header.process import apply_header_override
from steps.extract_disclosures_normalize_rows.process import normalize_date_value, process_file
from steps.extract_disclosures_split_combined_columns.process import split_file
from steps.extract_disclosures_canonicalize_rows.process import _classify_unrecognized, process_records
from steps.extract_disclosures_deduplicate.process import deduplicate_records
from lib.status_map import canonicalize_status

STEP = Path(__file__).parents[1] / "steps/extract_disclosures_normalize_header"


@pytest.mark.parametrize("header,expected", [
    ("Freedom Of Information Request", "request_description"),
    ("Description of the Request", "request_description"),
    ("Summary of Request*", "request_description"),
    ("B\u200b rief Description of Request", "request_description"),
    ("Date FOI Received", "date_received"),
    ("Date Decision Issued", "decision_date"),
    ("Decision Made Date", "decision_date"),
    ("Level of Release", "decision_status"),
    ("Applicant Details", "requester_type"),
    ("Trinity Reference Number", "foi_reference_id"),
    # Not the date a decision was made, and not a request reference.
    ("Decision Due Date", None),
    ("Date Due", None),
    ("Record No", None),
    ("Title", None),
])
def test_header_synonyms(header, expected):
    assert canonicalize_header(header) == expected


def test_sparse_wide_rows_with_a_date_are_data_not_header():
    pad = [None] * 20
    rows = [["Ref", "Date", "Nature of Request", *pad],
            ["22/FOI/01", "2022-01-07T00:00:00", "Audit report", *pad],
            ["22/FOI/02", "24.01.22", "x" * 80, *pad]]
    out, idx = normalize_header_row(rows, 0)
    assert idx == 0
    assert out[0][:3] == ["Ref", "Date", "Nature of Request"]
    assert out[1:] == rows[1:]


def test_split_header_rows_still_merge():
    rows = [["Request", None, "Decision"], [None, "Received", None], ["1", "01/02/2020", "Granted"]]
    out, _ = normalize_header_row(rows, 0)
    assert out[0] == ["Request", "Received", "Decision"]


@pytest.mark.parametrize("value", ["09-May", "04/01", "Jan 2025", "2021", "12", "27.112023"])
def test_incomplete_dates_are_not_completed_from_today(value):
    assert normalize_date_value(value) is None


def test_complete_dates_still_parse():
    assert normalize_date_value("2025.07.02") == "2025-07-02"
    assert normalize_date_value("2 Sept. 2024") == "2024-09-02"
    assert normalize_date_value("2023-01-24T12:22:00") == "2023-01-24"


def _item(rows):
    return {"public_body_id": 1, "name": "B", "file_url": "u", "file_type": "pdf",
            "rows": rows, "header_row_idx": 0}


def test_insert_override_keeps_the_first_request():
    rows = [["R1", "a"], ["R2", "b"]]
    item, error = apply_header_override(_item(rows), {"action": "insert", "headers": ["Reference", "Description"]})
    assert error is None
    assert item["rows"] == [["Reference", "Description"], *rows]
    records, _, _ = canonicalize_file(item)
    assert [r["foi_reference_id"] for r in records] == ["R1", "R2"]


def test_replace_override_swaps_only_the_header():
    item, error = apply_header_override(
        _item([["Title", "x"], ["R1", "a"]]), {"action": "replace", "headers": ["Reference", "Description"]})
    assert error is None
    assert item["rows"] == [["Reference", "Description"], ["R1", "a"]]


def test_override_with_wrong_width_is_rejected_and_logged():
    item, error = apply_header_override(
        _item([["a", "b", "c"]]), {"action": "insert", "headers": ["Reference", "Description"]})
    assert item["rows"] == [["a", "b", "c"]]
    assert error["error_type"] == "HeaderOverrideMismatch"


def test_exclude_override_drops_rows_and_logs_why():
    item, error = apply_header_override(_item([["a"]]), {"action": "exclude", "reason": "form"})
    assert item["rows"] is None
    assert error["error_type"] == "ExcludedFile" and "form" in error["error_message"]


def test_row_index_offset_keeps_published_ids_stable():
    """Rows recovered from the header must not take over ids already published."""
    old = _item([["Reference", "Description"], ["R3", "c"]])
    new = _item([["Reference", "Description"], ["R1", "a"], ["R2", "b"], ["R3", "c"]])
    new, error = apply_header_override(new, {"action": "keep_ids", "recovered_rows": 2})
    assert error is None
    before = canonicalize_file(old)[0]
    after = canonicalize_file(new)[0]
    assert after[2]["row_id"] == before[0]["row_id"] == compute_row_id("u", 1)
    assert len({r["row_id"] for r in after}) == 3


def test_committed_overrides_are_well_formed():
    overrides = json.loads((STEP / "header_overrides.json").read_text())
    for url, o in overrides.items():
        assert o["reason"], url
        assert o["action"] in {"insert", "replace", "exclude", "keep_ids"}, url
        if o["action"] in {"insert", "replace"}:
            assert len({canonicalize_header(h) for h in o["headers"]} - {None}) >= 2, url
        if o["action"] == "insert":
            mapped = [c for h in o["headers"] if (c := canonicalize_header(h))]
            assert len(mapped) == len(set(mapped)), url


def test_misaligned_row_keeps_values_that_sit_under_a_date_header():
    """Normalizing before realignment used to erase the decision in shifted rows."""
    item = _item([["Reference", "Description", "Date Received", "Decision", "Decision Date"],
                  ["R1", "a", None, None, "01/02/2023", "Refused", "03/03/2023"]])
    item, _ = process_file(item, Path("."))
    records, errors, _ = canonicalize_file(item)
    assert errors == []
    assert (records[0]["date_received"], records[0]["decision_status"], records[0]["decision_date"]) == (
        "2023-02-01", "Refused", "2023-03-03")


def test_status_that_slid_into_the_date_column_is_put_back():
    item = _item([["Reference", "Decision", "Date Received"], ["R1", None, "Withdrawn 06/06/2024"]])
    item, _ = process_file(item, Path("."))
    assert item["rows"][1] == ["R1", "Withdrawn", "2024-06-06"]


def test_date_and_reference_in_one_cell_are_split_and_torn_rows_logged():
    item = _item([["Date and Reference", "Description", "Requester Type", "Decision"],
                  ["05/01/2016 FOI/2016/0001", "a", "Other", "Granted"],
                  ["Records relating to 08/02/2016 FOI/2016/0002", "Business", "Granted", "x"]])
    item, errors = split_file(item)
    assert item["rows"][1][:2] == ["05/01/2016", "FOI/2016/0001"]
    assert item["rows"][2] == []
    assert [e["error_type"] for e in errors] == ["UnsplittableRow"]


def test_requester_and_description_in_one_cell_are_split():
    item = _item([["Reference and Requester Type", "Description", "Decision"],
                  ["FOI 001 Member of the Public Number of Fines", None, "Grant"]])
    item, _ = split_file(item)
    assert item["rows"][1] == ["FOI 001", "Member of the Public", "Number of Fines", "Grant"]


def _request(url, ref, received, text):
    return {"public_body_id": 1, "file_url": url, "foi_reference_id": ref,
            "date_received": received, "request_description": text}


@pytest.mark.parametrize("a,b,kept", [
    # Numbering restarts each year
    (("u1", "FOI-027", "2024-02-01", "Parks"), ("u2", "FOI-027", "2025-02-26", "Sites"), 2),
    (("u1", "FOI-027", "2024-02-01", "Planning"), ("u2", "FOI-027", "2025-02-26", "Planning"), 2),
    (("u1", "R002", None, None), ("u2", "R002", None, "Safety"), 2),
    (("u1", "24.22", "2022-02-01", "Parks"), ("u2", "24.22", "2024-02-26", "Sites"), 2),
    # Misnumbered: nothing in common, even within one log
    (("u1", "R/1", "2024-02-01", "Copies of all planning files for Main Street"),
     ("u1", "R/1", "2024-02-01", "Number of dog licences issued by county since 2010"), 2),
    # Republished, once with a mistyped year
    (("u1", "2024/12", "2024-02-01", "Parks"), ("u2", "2024/12", "2024-02-01", "Parks"), 1),
    (("u1", "2024/12", "2024-02-01", "Parks"), ("u2", "2024/12", "2023-02-01", "Parks"), 1),
])
def test_same_reference_in_two_logs(a, b, kept):
    assert len(deduplicate_records([_request(*a), _request(*b)])[0]) == kept


@pytest.mark.parametrize("value,expected", [
    ("Search & retrieval 17/7/19", "UnrecognizedDecisionStatus"),
    ("30/31/36", "UnrecognizedDecisionStatus"),
    ("25/09/2017", "StatusValueIsDate"),
])
def test_only_a_bare_date_counts_as_a_date_in_the_status_column(value, expected):
    assert _classify_unrecognized(value) == expected


@pytest.mark.parametrize("code,expected", [("FG", "Granted"), ("R", "Refused"), ("S, R", None)])
def test_letter_codes_match_whole_cells_only(code, expected):
    assert canonicalize_status(code) == expected


def test_description_broken_over_two_cells_is_rejoined():
    item = _item([["Reference", "Description", "Requester Type", "Decision"],
                  ["R/1", "I seek prices", ". Per tonne", "Other", "Granted"]])
    record = canonicalize_file(item)[0][0]
    assert (record["request_description"], record["requester_type"], record["decision_status"]) == (
        "I seek prices . Per tonne", "Other", "Granted")


def test_numeric_status_is_flagged():
    out, errors = [], []
    process_records({"results": [{"decision_status": 36}]}, out, errors)
    assert out[0]["decision_status"] == "36"
    assert out[0]["known_issues"][0]["issue_type"] == errors[0]["error_type"] == "UnrecognizedDecisionStatus"


def test_personal_request_spread_over_columns_is_kept():
    item = _item([["Reference", "Description", "Requester Type", "Decision", "Decision Date"],
                  ["16/109", "Request", "For", "Personal", "Information"]])
    item, _ = process_file(item, Path("."))
    record = canonicalize_file(item)[0][0]
    assert (record["foi_reference_id"], record["request_description"], record["requester_type"]) == (
        "16/109", "Request for Personal Information", None)


def test_listed_name_is_redacted(monkeypatch):
    from steps.extract_disclosures_canonicalize import process as step
    item = _item([["Reference", "Description", "Requester Type"], ["R/1", "a", "A Name"]])
    row_id = canonicalize_file(item)[0][0]["row_id"]
    monkeypatch.setattr(step, "_REDACTIONS", {row_id: {"field": "requester_type"}})
    record = canonicalize_file(item)[0][0]
    assert record["requester_type"] is None
    assert "A Name" not in str(record)


@pytest.mark.parametrize("raw,expected", [
    ("Part/Granted", "Part-Granted"),
    ("Part\u2010granted s37", "Part-Granted"),
    ("Granted in part. Section 37(1).", "Part-Granted"),
    ("Partly Released", "Part-Granted"),
    ("Part Granted Part Refused under Section 15 (1) (a) of the Act", "Part-Granted"),
    ("Refused Schedule 1, Part 1(q)", "Refused"),
    ("Refused (insufficient particulars)", "Refused"),
    ("Granted in full", "Granted"),
])
def test_partial_grants_are_not_published_as_full_grants(raw, expected):
    assert canonicalize_status(raw) == expected


def _named(headers):
    from steps.extract_disclosures_normalize_header.process import name_bare_date
    item, error = name_bare_date(_item([headers, ["x"] * len(headers)]))
    return item["rows"][0], error and error["error_type"]


def test_a_column_headed_date_is_named_from_its_neighbours():
    assert _named(["Ref", "Date", "Decision", "Date of Decision"])[0][1] == "Date Received"
    assert _named(["Date of Request", "Decision", "Date"]) == (["Date of Request", "Decision", "Date"], None)
    assert _named(["Ref", "Decision", "Date"]) == (["Ref", "Decision", "Date"], None)
    assert _named(["Date", "Case ID", "Request", "Decision"]) == (["Date Received", "Case ID", "Request", "Decision"], None)
    assert _named([None, "Date", "Reference", "Decision"])[0][1] == "Date Received"
    header, error = _named(["Case ID", "Request", "Date", "Decision"])
    assert canonicalize_header(header[2]) is None and error == "AmbiguousDateColumn"


def test_due_date_is_never_a_decision_date():
    assert canonicalize_header("Due Date") is None
    assert canonicalize_header("Decision due") is None


@pytest.mark.parametrize("cell,expected", [("29/06/2026", "decision_date"), ("Refused", "decision_status")])
def test_date_decision_is_named_from_its_values(cell, expected):
    from steps.extract_disclosures_normalize_header.process import name_bare_date
    item, _ = name_bare_date(_item([["Ref", "Date Decision"], ["R/1", cell]]))
    assert canonicalize_header(item["rows"][0][1]) == expected


def test_requester_category_beats_personal_or_non_personal():
    item = _item([["Reference", "Description", "TYPE", "CATEGORY"],
                  ["R/1", "a", "NON PERS", "OTHERS"], ["R/2", "b", "PERS", "OTHERS"]])
    assert canonicalize_file(item)[0][0]["requester_type"] == "OTHERS"


@pytest.mark.parametrize("raw,expected", [
    ("Refusal - non personal", "Refused"),
    ("Grant - Personal", "Granted"),
    ("Personal", "Personal"),
    ("Not granted", "Refused"),
    ("Not granted – request handled outside of FOI", "Handled outside of FOI"),
    ("P a r t - G r a n t e d", "Part-Granted"),
    ("P a r t G r a n t e d", "Part-Granted"),
    ("Granted – personal details removed.", "Granted"),
    # Two outcomes in one cell are left for a reviewer
    ("Refused (a) Granted (b)", None),
    ("Part Grant / Part Transferred", None),
])
def test_outcome_words_are_read_in_context(raw, expected):
    assert canonicalize_status(raw) == expected
