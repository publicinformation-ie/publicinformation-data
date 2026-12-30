import pytest

from steps.extract_disclosures_split_combined_columns.process import split_file


@pytest.mark.parametrize("cell, parts", [
    ("Full disclosure, 20/11/2024", ["Full disclosure", "20/11/2024"]),
    ("Not Granted, informed 08/12/2025", ["Not Granted", "08/12/2025"]),
    ("Full disclosure,", ["Full disclosure", None]),
    ("Suspected spam - not responded", ["Suspected spam - not responded", None]),
    (None, ["", None]),
])
def test_decision_and_response_date_are_split_and_no_row_is_lost(cell, parts):
    item = {"file_url": "https://x/y.pdf", "file_type": "pdf", "header_row_idx": 0,
            "rows": [["no.", "Information Sought", "Decision & Response date"],
                     ["1", "Exam results", cell]]}
    out, errors = split_file(item)
    assert out["rows"] == [["no.", "Information Sought", "Decision", "Decision Date"],
                           ["1", "Exam results", *parts]]
    assert errors == []


def test_an_unknown_requester_is_not_a_misplaced_decision():
    from lib.value_kinds import foreign_kind

    assert foreign_kind("Unknown", "requester_type") is None
    assert foreign_kind("Unknown", "decision_date") is not None
