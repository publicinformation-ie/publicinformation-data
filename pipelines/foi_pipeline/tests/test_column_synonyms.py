from lib.column_map import canonicalize_header


def test_request_for_and_result_headings_are_known():
    assert canonicalize_header("Request for") == "request_description"
    assert canonicalize_header("Result") == "decision_status"


def test_headings_of_newly_listed_logs_are_known():
    expected = {
        "request_description": ["Details Requested", "Specific", "Specifics",
                                "Requested Material", "Information Sought", "SummaryofRequest"],
        "date_received": ["Received", "Date of Receipt of Request"],
        "decision_status": ["Granted / Not granted", "Summaryof Decision"],
        "requester_type": ["RequesterCategory"],
        "decision_date": ["Date Granted / Refused"],
    }
    for column, headings in expected.items():
        assert {canonicalize_header(h) for h in headings} == {column}
    assert canonicalize_header("Response Deadline") is None
