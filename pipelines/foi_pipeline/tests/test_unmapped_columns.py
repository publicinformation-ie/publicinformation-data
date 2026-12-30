import pytest

from steps.extract_disclosures_canonicalize.column_map import canonicalize_header
from steps.extract_disclosures_canonicalize.process import canonicalize_file
from steps.extract_disclosures_split_combined_columns.process import split_file


@pytest.mark.parametrize("header, field", [
    ("Response Issue Date", "decision_date"),
    ("Response\nIssueDate", "decision_date"),
    ("Date of Request\nQuarter 1 - 2016", "date_received"),
    ("Date of Request Quarter 1 - 2024 - (January - March) None Quarter 2 -", "date_received"),
    ("Category of Requester1", "requester_type"),
    ("Requeste r Type", "requester_type"),
    ("Request er Type", "requester_type"),
    ("Category of FOI requestor", "requester_type"),
    ("Requet Category", "requester_type"),
    ("DECSION MADE", "decision_status"),
    ("Internal Review decision (if applicable)", "review_status"),
    ("Breith ar Athbhreithniú Inmheánach/IR Decision", "review_status"),
])
def test_headings_seen_in_published_logs_are_mapped(header, field):
    assert canonicalize_header(header) == field


@pytest.mark.parametrize("header", [
    "Due Date", "Decision Due Date", "CATEGORY DECISION", "OIC Decision", "Quarter 1 - 2016",
    "Response Quarter 1", "Type of Information Sought",
    # A second review column beside "IR": which one is the review status is unclear
    "Review Outcome", "Internal Review",
])
def test_ambiguous_headings_stay_unmapped(header):
    assert canonicalize_header(header) is None


def _item(rows):
    return {"public_body_id": 1, "name": "B", "file_url": "u", "file_type": "pdf",
            "header_row_idx": 0, "rows": rows}


def test_an_unmapped_heading_with_values_is_logged_and_the_rows_are_kept():
    results, errors, _ = canonicalize_file(_item([
        ["Reference", "Description", "Mystery", "Empty heading"],
        ["A1", "Records", "x", ""],
        ["A2", "More records", None, None],
    ]))
    assert len(results) == 2
    assert errors == [{
        "error_type": "UnmappedColumn",
        "error_message": "Heading 'Mystery' maps to no field; its values are not published",
        "context": {"file_url": "u", "public_body_id": 1, "header": "Mystery", "values": 1},
    }]


def test_decision_and_date_in_one_column_are_split():
    updated, errors = split_file(_item([
        ["Date of Request", "Decision & Date"],
        ["1/1/2018", "Refused 10/04/2018. No Records Exist."],
        ["2/1/2018", "Partially Granted on 30/04/2019."],
        ["3/1/2018", "Withdrawn"],
    ]))
    assert updated["rows"][0] == ["Date of Request", "Decision", "Decision Date"]
    assert [r[1:] for r in updated["rows"][1:]] == [
        ["Refused", "10/04/2018"], ["Partially Granted", "30/04/2019"], ["Withdrawn", None]]
    assert errors == []


@pytest.mark.parametrize("header, field", [
    ("Grant / Refuse / Part Grant", "decision_status"),
    ("Ref nr", "foi_reference_id"),
])
def test_further_headings_found_by_the_report(header, field):
    from lib.column_map import canonicalize_header
    assert canonicalize_header(header) == field
