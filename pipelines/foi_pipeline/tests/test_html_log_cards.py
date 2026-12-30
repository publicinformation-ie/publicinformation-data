"""Logs published as a paginated list of cards (ESB Networks)."""
from types import SimpleNamespace

from lib.html_log_tables import extract_page, log_table_text, read_log_pages

URL = "https://x.ie/log"
ENTRY = {"action": "extract", "page_url": URL, "identity": "reference",
         "layout": "disclosure-cards", "page_pattern": r"/log/([2-9]|[1-9][0-9])$",
         "columns": {"Status": "decision_status"}}


def card(ref, received="1 May 2026", extra="", description="<p>Line one</p><p>Line two</p>"):
    items = "".join(
        f'<div class="disclosure-body-item"><strong>{k}</strong><span> {v}</span></div>'
        for k, v in (("Status", "Granted"), ("Date received", received),
                     ("Date of decision", "2 Jun 2026"), ("Category of requester", "Journalist")))
    return (f'<div class="disclosure-wrapper"><div class="disclosure-header"><h2>{ref}</h2></div>'
            f'<div class="disclosure-body">{items}{extra}</div>'
            '<details class="disclosure-detail"><summary><strong>Details of request</strong></summary>'
            f'<div class="disclosure-detail-body">{description}</div></details></div>')


def test_cards_become_rows():
    result = extract_page(card("F1") + card("F2", description="One<br/>Two"), ENTRY)
    assert not result.held and not result.errors
    rows = [dict(zip(result.header, r)) for r in result.rows]
    assert rows[0] == {"Reference Number": "F1", "Date Received": "1 May 2026",
                       "Decision Date": "2 Jun 2026", "Requester Category": "Journalist",
                       "Decision": "Granted", "Request Description": "Line one Line two"}
    assert rows[1]["Request Description"] == "One Two"


def test_card_with_unexpected_content_holds_the_page():
    result = extract_page(card("F1") + card("F2", extra="<p>new</p>"), ENTRY)
    assert result.held and not result.rows
    assert result.errors[0]["error_type"] == "MalformedCards"


def test_page_without_cards_is_held():
    assert extract_page("<p>nothing</p>", ENTRY).held


def test_change_detection_sees_card_text():
    assert log_table_text(card("F1"), ENTRY) != log_table_text(card("F2"), ENTRY)


def _fetch(pages):
    def fetch(method, url, **kwargs):
        if url not in pages:
            return SimpleNamespace(status_code=500, headers={}, content=b"")
        return SimpleNamespace(status_code=200, headers={}, content=pages[url].encode())
    return fetch


def test_pages_are_followed_and_joined_as_one():
    pages = {URL: card("F1") + f'<a href="{URL}/1">1</a><a href="{URL}/2">2</a>',
             f"{URL}/2": card("F2") + f'<a href="{URL}/3">3</a>',
             f"{URL}/3": card("F3")}
    [page] = read_log_pages(ENTRY, _fetch(pages))
    assert page.url == URL
    assert [r[0] for r in extract_page(page.html, ENTRY).rows] == ["F1", "F2", "F3"]


def test_one_unreadable_page_fails_the_log():
    pages = {URL: card("F1") + f'<a href="{URL}/2">2</a>'}
    [page] = read_log_pages(ENTRY, _fetch(pages))
    assert page.html is None and page.error
