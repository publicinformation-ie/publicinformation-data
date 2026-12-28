"""Log links vetoed only because their URL contains "scheme"."""
import json

import pytest

from steps.find_disclosure_pages.process import (
    STEP_NAME, _score_link, find_scheme_log_links, process,
)

FOI = "https://body.ie/foi/"
LOG = "https://body.ie/publication-scheme/foi-disclosure-log/"
SCHEME_LINK = '<a href="/publication-scheme/foi-disclosure-log/">Disclosure log</a>'
LOG_PDF = '<a href="/files/foi-disclosure-log-2024.pdf">FOI Disclosure Log 2024</a>'
JUNK_PDF = '<a href="/files/rental-rules-overview.pdf">Rental rules</a>'


@pytest.fixture
def run(tmp_path, make_writer):
    def _run():
        writer = make_writer(STEP_NAME)
        process({"results": [{"public_body_id": 1, "name": "Body", "foi_page_url": FOI}]},
                tmp_path, writer)
        writer.finalize()
        errors = json.loads((tmp_path / "errors.json").read_text())
        return next(r for r in writer.results if r["public_body_id"] == 1), errors
    return _run


def test_accepts_scheme_link_when_destination_has_log_files(requests_mock, run):
    requests_mock.get(FOI, text=SCHEME_LINK)
    requests_mock.get(LOG, text=LOG_PDF)
    result, errors = run()
    assert result["disclosure_page_url"] == LOG
    assert (result["source_method"], result["confidence"]) == ("crawl", "high")
    assert errors == []


def test_junk_files_on_foi_page_do_not_block_the_log_page(requests_mock, run):
    requests_mock.get(FOI, text=SCHEME_LINK + JUNK_PDF)
    requests_mock.get(LOG, text=JUNK_PDF + LOG_PDF)
    assert run()[0]["disclosure_page_url"] == LOG


def test_foi_page_with_its_own_logs_is_never_replaced(requests_mock, run):
    requests_mock.get(FOI, text=SCHEME_LINK + LOG_PDF)
    destination = requests_mock.get(LOG, text=LOG_PDF)
    assert run()[0]["disclosure_page_url"] == FOI
    assert not destination.called


def test_high_confidence_match_is_never_replaced(requests_mock, run):
    requests_mock.get(FOI, text=SCHEME_LINK + '<a href="/foi-logs/">FOI logs</a>')
    destination = requests_mock.get(LOG, text=LOG_PDF)
    assert run()[0]["disclosure_page_url"] == "https://body.ie/foi-logs/"
    assert not destination.called


@pytest.mark.parametrize("weak_page, expected", [
    ("<p>Donations</p>", LOG),
    (LOG_PDF, "https://body.ie/disclosure-of-donations/"),
])
def test_medium_match_is_replaced_only_if_it_has_no_logs(requests_mock, run, weak_page, expected):
    requests_mock.get(FOI, text=SCHEME_LINK + '<a href="/disclosure-of-donations/">Donations</a>')
    requests_mock.get("https://body.ie/disclosure-of-donations/", text=weak_page)
    requests_mock.get(LOG, text=LOG_PDF)
    assert run()[0]["disclosure_page_url"] == expected


@pytest.mark.parametrize("destination", [
    {"text": "<table><tr><td>FOI-1</td></tr></table>"},
    {"text": JUNK_PDF},
    {"text": LOG_PDF, "status_code": 404},
])
def test_destination_without_log_files_keeps_fallback(requests_mock, run, destination):
    requests_mock.get(FOI, text=SCHEME_LINK)
    requests_mock.get(LOG, **destination)
    result, _ = run()
    assert result["disclosure_page_url"] == FOI
    assert result["confidence"] == "none"


def test_unreachable_destination_keeps_fallback_and_logs_error(requests_mock, run):
    requests_mock.get(FOI, text=SCHEME_LINK)
    requests_mock.get(LOG, exc=ConnectionError("down"))
    result, errors = run()
    assert result["disclosure_page_url"] == FOI
    assert len(errors) == 1


def test_other_negative_tokens_and_plain_scheme_links_are_not_candidates():
    html = """
      <a href="/publication-scheme/">Publication scheme</a>
      <a href="/scheme/protected-disclosures-log/">Protected disclosures log</a>
      <a href="/scheme/disclosure-log-report/">Disclosure log</a>
      <a href="/ga/scheme/disclosure-log/">Disclosure log</a>
      <a href="/scheme/disclosure-log.pdf">Disclosure log</a>
      <a href="#scheme-disclosure-log">Disclosure log</a>"""
    assert find_scheme_log_links(html, FOI) == []


def test_existing_scorer_still_vetoes_scheme():
    assert _score_link({"foi", "disclosure", "log", "scheme"}) == 0
