import pytest

from lib.log_period import names_year, parse_log_period


@pytest.mark.parametrize("name, text, expected", [
    ("2026_FOI_Disclosure_Log_-_Quarter_1.pdf", "", "2026-Q1"),
    ("FOI_Disclosure_Log_-_2026_Q3.pdf", "", "2026-Q3"),
    ("HRI-FOI-2026-Quarterly-Disclosure-Log-Q3.pdf", "", "2026-Q3"),
    ("Quarter_1_2026.pdf", "View", "2026-Q1"),
    ("FOI-Disclosure-Log-April-2026.pdf", "", "2026-04"),
    ("FOI-Disclosure-Log-2026.pdf", "", "2026"),
    ("20260217_2025_Q2_FOILOG_ENG.pdf", "", "2025-Q2"),
    ("September_checks_02-12-26.pdf", "View", None),
    ("foi-disclosure-log-2019-2025.pdf", "", None),
    ("FOI_Disclosure_Log_Q1_Q2_and_Q3_2026.pdf", "", None),
    ("FOI-Log-Q1-2026.pdf", "Disclosure log Q2 2026", None),
    ("log.pdf", "FOI Disclosure Log Q1 2026", "2026-Q1"),
])
def test_parse_log_period(name, text, expected):
    assert parse_log_period("https://x.ie/uploads/2024/05/" + name, text) == expected


@pytest.mark.parametrize("name, text", [
    ("FOI-Log-Q1-3-2026.pdf", ""),
    ("FOI-Log-Quarter-1-and-2-2026.pdf", ""),
    ("log-2026.pdf", "1st and 2nd Quarter"),
    ("log-January-March-2026.pdf", ""),
    ("foi-log-2025-26.pdf", ""),
    ("foi-log-Q1.pdf", ""),
    ("foi-log-2026.pdf", "Disclosure log 2025"),
    ("foi-log.pdf", None),
])
def test_unclear_period_is_none(name, text):
    assert parse_log_period("https://x.ie/2026/" + name, text) is None


def test_encoded_name_and_query_string():
    url = "https://x.ie/a/FOI%20Log%20Q2%202026.pdf?lang=en-IE"
    assert parse_log_period(url, None) == "2026-Q2"


def test_names_year_ignores_folders_and_ranges():
    assert names_year("https://x.ie/a/Q1_Q2_and_Q3_2026.pdf", "", 2026)
    assert not names_year("https://x.ie/uploads/2026/05/log.pdf", "View", 2026)
    assert not names_year("https://x.ie/log-2019-2026.pdf", "", 2026)
