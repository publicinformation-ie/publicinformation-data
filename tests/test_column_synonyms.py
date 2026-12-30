

def test_headings_of_the_hand_downloaded_logs_are_known():
    from lib.column_map import canonicalize_header

    assert canonicalize_header("Material Requested") == "request_description"
    assert canonicalize_header("Summary for publication") == "request_description"
    assert canonicalize_header("Closed date") == "decision_date"
