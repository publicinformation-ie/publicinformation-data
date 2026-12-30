"""header_overrides 'replace' with fragment_rows: a header printed over several lines."""
from steps.extract_disclosures_normalize_header.process import apply_header_override

HEADERS = ["Reference Number", "Date Received", "Decision"]
OVERRIDE = {"action": "replace", "headers": HEADERS, "fragment_rows": 2, "reason": "r"}


def _item(rows):
    return {"file_url": "u", "public_body_id": 1, "header_row_idx": 0, "rows": rows}


def test_rest_of_a_split_header_is_dropped():
    rows = [["", "Date", ""], ["Ref No.", None, "Decision"], [None, "Received", None],
            ["FOI 1", "01.02.2025", "Granted"]]
    out, error = apply_header_override(_item(rows), OVERRIDE)
    assert error is None
    assert out["rows"] == [HEADERS, ["FOI 1", "01.02.2025", "Granted"]]


def test_a_row_with_a_digit_is_never_dropped():
    rows = [["", "Date", ""], ["Ref No.", None, "Decision"], ["FOI 1", "01.02.2025", "Granted"],
            ["FOI 2", "02.02.2025", "Refused"]]
    out, error = apply_header_override(_item(rows), OVERRIDE)
    assert error["error_type"] == "HeaderOverrideMismatch"
    assert out["rows"] == rows
