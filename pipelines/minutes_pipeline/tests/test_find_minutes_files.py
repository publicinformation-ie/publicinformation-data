import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from bs4 import BeautifulSoup

from steps.find_minutes_files.process import (
    STEP_NAME,
    _collect_pdf_link,
    _exclusion_reason,
    _looks_like_minutes,
    collect_minutes_links,
    parse_meeting_date,
    pending_sources,
    process,
)
from lib.file_utils import read_json


def test_parse_meeting_date_iso_from_link_text():
    assert parse_meeting_date("Meeting Minutes 08 July 2024", "https://x.ie/minutes") == "2024-07-08"
    assert parse_meeting_date("", "https://x.ie/meeting-2024-07-08.pdf") == "2024-07-08"


def test_parse_meeting_date_null_when_undeterminable():
    assert parse_meeting_date("Ordinary Meeting", "https://x.ie/minutes.pdf") is None


def test_collect_minutes_links_collects_pdfs_and_follows_year_links():
    page = (
        '<html><body>'
        '<a href="/minutes/2024">2024</a>'
        '<a href="/minutes/2025">2025</a>'
        '<a href="/documents/agenda.pdf">Agenda</a>'
        '</body></html>'
    )
    year_page = (
        '<html><body>'
        '<a href="/files/meeting-2024-07-08.pdf">Meeting 08 July 2024</a>'
        '<a href="/files/meeting-2024-08-12.pdf">Meeting 12 August 2024</a>'
        '<a href="/files/some-report.pdf">Annual Report</a>'
        '</body></html>'
    )
    html_by_url = {
        "https://www.meath.ie/minutes": page,
        "https://www.meath.ie/minutes/2024": year_page,
        "https://www.meath.ie/minutes/2025": "<html><body></body></html>",
    }

    def fake_fetch(method, url, allow_redirects=True):
        return SimpleNamespace(text=html_by_url[url], url=url, headers={})

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(
            {"public_body_id": 1511, "municipal_district": "Navan",
             "minutes_page_url": "https://www.meath.ie/minutes"},
            "https://www.meath.ie/minutes",
        )
    assert len(records) == 2
    assert records[0]["file_url"] == "https://www.meath.ie/files/meeting-2024-07-08.pdf"
    assert records[0]["meeting_date"] == "2024-07-08"
    assert records[0]["municipal_district"] == "Navan"


def test_collect_minutes_links_follows_descriptive_year_links():
    """Real Meath pages link year listings with descriptive text (e.g. '2024
    Navan Municipal District Meetings'), not bare years — these must be
    followed one level deep to reach the PDFs."""
    page = (
        '<html><body>'
        '<a href="/minutes/2024-navan">2024 Navan Municipal District Meetings</a>'
        '<a href="/agenda.pdf">Agenda</a>'
        '</body></html>'
    )
    year_page = (
        '<html><body>'
        '<a href="/files/06-2024 Minutes Navan MD.pdf">Minutes - June 2024</a>'
        '<a href="/files/07-2024 Public Notice Navan MD.pdf">Public Notice - July 2024</a>'
        '</body></html>'
    )
    html_by_url = {
        "https://www.meath.ie/minutes": page,
        "https://www.meath.ie/minutes/2024-navan": year_page,
    }

    def fake_fetch(method, url, allow_redirects=True):
        return SimpleNamespace(text=html_by_url[url], url=url, headers={})

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(
            {"public_body_id": 1511, "municipal_district": "Navan",
             "minutes_page_url": "https://www.meath.ie/minutes"},
            "https://www.meath.ie/minutes",
        )
    # The minutes PDF is kept; the public-notice PDF is excluded.
    assert len(records) == 1
    assert records[0]["file_url"] == "https://www.meath.ie/files/06-2024 Minutes Navan MD.pdf"


def test_collect_minutes_links_follows_year_suffix_descriptive_links():
    """Some councils (e.g. Kildare) link year listings with the year after the
    descriptor ('Minutes 2021'), not leading ('2024 Navan Municipal District
    Meetings'). These must be followed one level deep too."""
    page = (
        '<html><body>'
        '<a href="/minutes/2021">Minutes 2021</a>'
        '<a href="/agenda.pdf">Agenda</a>'
        '</body></html>'
    )
    year_page = (
        '<html><body>'
        '<a href="/files/2021-12-20-minutes.pdf">Minutes for Kildare County Council '
        'Meeting held on 20 December 2021</a>'
        '</body></html>'
    )
    html_by_url = {
        "https://www.kildarecoco.ie/minutes": page,
        "https://www.kildarecoco.ie/minutes/2021": year_page,
    }

    def fake_fetch(method, url, allow_redirects=True):
        return SimpleNamespace(text=html_by_url[url], url=url, headers={})

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(
            {"public_body_id": 1456, "municipal_district": None,
             "minutes_page_url": "https://www.kildarecoco.ie/minutes"},
            "https://www.kildarecoco.ie/minutes",
        )
    assert len(records) == 1
    assert records[0]["file_url"] == "https://www.kildarecoco.ie/files/2021-12-20-minutes.pdf"
    assert records[0]["meeting_date"] == "2021-12-20"
    assert records[0]["public_body_id"] == 1456


def test_looks_like_minutes_rejects_public_notices():
    assert _looks_like_minutes(
        "Public Notice - Navan Municipal District Meeting December 2024",
        "https://x.ie/12-2024%20Public%20Notice.pdf") is False
    assert _looks_like_minutes(
        "Minutes - Navan Municipal District Meeting December 2024",
        "https://x.ie/12-2024%20Minutes.pdf") is True


def test_looks_like_minutes_ignores_folder_names_for_exclusion():
    # Longford files 2026 minutes under ".../2026-meeting-agendas-and-minutes/":
    # a folder name describes the folder, not the file.
    folder = "/council-meetings/2026-meeting-agendas-and-minutes/2026-council-meetings/"
    assert _looks_like_minutes("Minutes June Meeting of Longford County Council",
                               folder + "minutes-june-meeting.pdf")
    assert not _looks_like_minutes("Agenda June Meeting of Longford County Council",
                                   folder + "agenda-june-meeting.pdf")
    assert not _looks_like_minutes("June meeting", "/minutes/2026/agenda-june.pdf")
    # Inside such a folder a neutral name (Wicklow files agendas and
    # transcripts as "Ordinary Meeting 11 January 2021") must say minutes itself.
    assert not _looks_like_minutes("Ordinary Meeting 11 January 2021",
                                   "/Minutes-Agendas/2021/Ordinary Meeting 11 January 2021.pdf")


def test_looks_like_minutes_rejects_transcripts():
    # Wicklow publishes verbatim transcripts beside the minutes of the same
    # meetings; keeping both would double-count every motion downstream.
    assert not _looks_like_minutes("Transcript Ordinary meeting 1st March 2021",
                                   "/Minutes-Agendas/2021/Transcript Ordinary meeting 1st March 2021.pdf")


def test_pending_sources_skips_already_collected_pages(make_writer):
    writer = make_writer(STEP_NAME)
    writer.results = [
        {"public_body_id": 1511, "minutes_page_url": "https://x.ie/navan"},
    ]
    items = [
        {"public_body_id": 1511, "minutes_page_url": "https://x.ie/navan"},
        {"public_body_id": 1511, "minutes_page_url": "https://x.ie/trim"},
    ]
    assert pending_sources(writer, items) == [items[1]]


ARCHIVE_URL = ("https://www.wicklow.ie/Portals/0/Documents/Arts Heritage & Archives/Archives/"
               "Collections/Digitised Collections/Arklow-Town-Commissioners-Urban-District-"
               "Council-Minute-Books-1878-1947/1889 - 1894.pdf")


def test_exclusion_reason_archive_path():
    kind, _ = _exclusion_reason("1889 - 1894File type .pdf", ARCHIVE_URL)
    assert kind == "ArchivedDocument"


def test_exclusion_reason_historical_year():
    kind, _ = _exclusion_reason("1878 - 1889File type .pdf",
                                "https://www.x.ie/files/1878-1889-minutes.pdf")
    assert kind == "HistoricalDocument"


def test_exclusion_reason_year_rule_fails_open():
    """DDMM-YYYY ('1909-2021' = 19 Sep 2021) and filesize fragments
    ('1016KB' next to 2019) contain old-looking numbers alongside a modern
    year — a modern year anywhere keeps the link."""
    assert _exclusion_reason("council meeting",
                             "https://x.ie/media/xx/cork-city-lcdc-minutes-of-meeting-1909-2021.pdf") is None
    assert _exclusion_reason("Minutes_LCDC_Meeting_December_2019.pdf(PDF,1016.89KB)",
                             "https://x.ie/files/2023-06/Minutes_LCDC_Meeting_December_2019.pdf") is None


def test_exclusion_reason_keeps_modern_minutes():
    assert _exclusion_reason("Minutes - June 2024",
                             "https://x.ie/files/06-2024 Minutes.pdf") is None
    assert _exclusion_reason("Ordinary Meeting", "https://x.ie/minutes.pdf") is None


def test_exclusion_reason_keeps_archived_meetings_folders():
    """Kildare/Longford file current minutes under 'ArchivedMeetings' /
    'meetings archive' folders — 'archiv*' alone must not exclude them."""
    assert _exclusion_reason(
        "Minutes December Monthly Meeting Full Council",
        "https://kildarecoco.ie/YourCouncil/FullCouncil/ArchivedMeetings/2025/Minutes/15122025 Minutes.pdf",
    ) is None
    assert _exclusion_reason(
        "Minutes December meeting",
        "https://www.longfordcoco.ie/your-council/council-meetings/council%20meetings%20archive/2025/minutes-december-meeting.pdf",
    ) is None


def test_collect_minutes_links_excludes_archive_and_historical():
    page = (
        '<html><body>'
        '<a href="/files/06-2024 Minutes.pdf">Minutes - June 2024</a>'
        f'<a href="{ARCHIVE_URL}">1889 - 1894File type .pdf</a>'
        '<a href="/files/1878-1889-minutes.pdf">1878 - 1889File type .pdf</a>'
        '</body></html>'
    )

    def fake_fetch(method, url, allow_redirects=True):
        return SimpleNamespace(text=page, url=url, headers={})

    excluded = []
    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(
            {"public_body_id": 1876, "municipal_district": None,
             "minutes_page_url": "https://www.wicklow.ie/minutes"},
            "https://www.wicklow.ie/minutes",
            excluded_out=excluded,
        )
    assert [r["file_url"] for r in records] == ["https://www.wicklow.ie/files/06-2024 Minutes.pdf"]
    assert sorted(e["error_type"] for e in excluded) == ["ArchivedDocument", "HistoricalDocument"]
    assert all(e["context"]["public_body_id"] == 1876 for e in excluded)


def test_process_logs_exclusions_to_errors_json(tmp_path, make_writer):
    page = (
        '<html><body>'
        f'<a href="{ARCHIVE_URL}">1889 - 1894File type .pdf</a>'
        '</body></html>'
    )

    def fake_fetch(method, url, allow_redirects=True):
        return SimpleNamespace(text=page, url=url, headers={})

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        writer = make_writer(STEP_NAME)
        process({"results": [{
            "public_body_id": 1876, "municipal_district": None,
            "minutes_page_url": "https://www.wicklow.ie/minutes",
            "source_method": "crawl"}]}, tmp_path, writer)
        writer.finalize()
    assert writer.results == []
    errors = json.loads((tmp_path / "errors.json").read_text())
    assert len(errors) == 1
    assert errors[0]["error_type"] == "ArchivedDocument"
    assert errors[0]["context"]["file_url"] == ARCHIVE_URL

def _b64(s):
    import base64
    return base64.b64encode(s.encode()).decode()


def test_collect_minutes_links_skips_non_html_responses():
    # A year-looking link that serves a binary file (no .pdf suffix) must not
    # be parsed as HTML — html.parser raises ValueError on binary charrefs.
    page = ('<html><body>'
            '<a href="/download?id=7">Council Meetings 2024</a>'
            '</body></html>')
    responses = {
        "https://www.example.ie/minutes": SimpleNamespace(
            text=page, url="https://www.example.ie/minutes",
            headers={"Content-Type": "text/html; charset=utf-8"}),
        "https://www.example.ie/download?id=7": SimpleNamespace(
            text="&#0C\x00\xff binary", url="https://www.example.ie/download?id=7",
            headers={"Content-Type": "application/pdf"}),
    }

    def fake_fetch(method, url, allow_redirects=True):
        return responses[url]

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(
            {"public_body_id": 1, "minutes_page_url": "https://www.example.ie/minutes"},
            "https://www.example.ie/minutes",
        )
    assert records == []


def test_collect_minutes_links_pdf_name_in_base64_query_param():
    # Galway City's file manager: ?r=/download&path=<base64 of the file path>.
    # The URL path has no .pdf suffix; the filename lives in the query.
    minutes = _b64("/2025/6. June/Adopted Minutes June Plenary Meeting 9 June 2025.pdf")
    agenda = _b64("/2025/6. June/Agenda June Plenary Meeting 9th June 2025.pdf")
    base = "https://files.example.ie/gccfiles/?r=/download&path="
    page = ('<html><body>'
            f'<a href="{base}{minutes}">09-06-2025 Adopted Minutes June Meeting</a>'
            f'<a href="{base}{agenda}">09-06-2025 Agenda - Plenary Meeting June Meeting</a>'
            '</body></html>')

    def fake_fetch(method, url, allow_redirects=True):
        assert url == "https://www.example.ie/minutes", f"should not fetch {url}"
        return SimpleNamespace(text=page, url=url, headers={})

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(
            {"public_body_id": 1340, "minutes_page_url": "https://www.example.ie/minutes"},
            "https://www.example.ie/minutes",
        )
    assert [r["file_url"] for r in records] == [base + minutes]
    assert records[0]["meeting_date"] == "2025-06-09"


def test_collect_minutes_links_pdf_name_in_plain_query_param():
    page = ('<html><body>'
            '<a href="/getfile.aspx?file=Minutes%20of%20Meeting%2012%20May%202025.pdf">'
            'May meeting</a>'
            '</body></html>')

    def fake_fetch(method, url, allow_redirects=True):
        return SimpleNamespace(text=page, url=url, headers={})

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(
            {"public_body_id": 1, "minutes_page_url": "https://www.example.ie/minutes"},
            "https://www.example.ie/minutes",
        )
    assert len(records) == 1
    assert records[0]["meeting_date"] == "2025-05-12"


# --- opt-in listing walk (override "walk" config) ---------------------------

_LISTING = "https://www.limerick.ie/council/meetings"
_WALK = {
    "detail_url": r"/whats-on/",
    "detail_text": r"^(?!PRIVATE).*Meeting of Limerick City and County Council",
    "paginate": "prev",
    "max_listing_pages": 10,
}


def _html(*anchors):
    return "<html><body>" + "".join(anchors) + "</body></html>"


def _walk_source(walk=_WALK):
    return {"public_body_id": 1486, "municipal_district": None,
            "minutes_page_url": _LISTING, "walk": walk}


def _run_walk(html_by_url, source):
    fetched = []

    def fake_fetch(method, url, allow_redirects=True):
        fetched.append(url)
        return SimpleNamespace(text=html_by_url[url], url=url, headers={})

    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake_fetch):
        records = collect_minutes_links(source, source["minutes_page_url"],
                                        excluded_out=[])
    return records, fetched


def test_walk_collects_minutes_from_matching_detail_pages_only():
    # The MD detail page is absent from the map: fetching it would KeyError.
    html = {
        _LISTING: _html(
            '<a href="/whats-on/full-meeting-1">Full Meeting of Limerick City and County Council</a>',
            '<a href="/whats-on/md-meeting-1">Monthly Meeting of Municipal District of Adare</a>',
            '<a href="/whats-on/private-1">PRIVATE: Briefing for the Elected Members of Limerick City and County Council</a>',
            '<a href="/about/meeting-of-limerick-city-and-county-council">Meeting of Limerick City and County Council</a>',
        ),
        "https://www.limerick.ie/whats-on/full-meeting-1": _html(
            '<a href="/files/draft-minutes-full.pdf">Draft Minutes - Ordinary Meeting of Limerick City and County Council - 12 May 2026</a>',
            '<a href="/files/replies.pdf">Replies to Questions - Full Meeting of Limerick City and County Council</a>',
            '<a href="/files/agenda.pdf">Agenda - Full Meeting</a>',
        ),
    }
    records, fetched = _run_walk(html, _walk_source())
    assert [r["file_url"] for r in records] == [
        "https://www.limerick.ie/files/draft-minutes-full.pdf"]
    assert records[0]["meeting_date"] == "2026-05-12"
    assert records[0]["minutes_page_url"] == _LISTING
    assert fetched == [_LISTING, "https://www.limerick.ie/whats-on/full-meeting-1"]


def test_walk_follows_pagination_in_configured_direction_only():
    # "next" leads into future months (absent from the map); only "prev" is followed.
    html = {
        _LISTING: _html('<a rel="prev" href="/council/meetings/202605">Previous</a>',
                        '<a rel="next" href="/council/meetings/202607">Next</a>'),
        "https://www.limerick.ie/council/meetings/202605": _html(
            '<a href="/whats-on/full-meeting-may">Meeting of Limerick City and County Council</a>'),
        "https://www.limerick.ie/whats-on/full-meeting-may": _html(
            '<a href="/files/minutes-may.pdf">Minutes - Meeting of Limerick City and County Council</a>'),
    }
    records, _ = _run_walk(html, _walk_source())
    assert [r["file_url"] for r in records] == ["https://www.limerick.ie/files/minutes-may.pdf"]


def test_walk_stops_after_max_listing_pages():
    class EndlessListings(dict):
        def __missing__(self, url):
            n = int(url.rsplit("/", 1)[1])
            return _html(f'<a rel="prev" href="/council/meetings/{n + 1}">Previous</a>')

    html = EndlessListings({_LISTING: _html('<a rel="prev" href="/council/meetings/1">Previous</a>')})
    _, fetched = _run_walk(html, _walk_source({**_WALK, "max_listing_pages": 3}))
    assert len(fetched) == 3


def test_walk_ignores_detail_links_on_other_hosts():
    html = {_LISTING: _html(
        '<a href="https://evil.example.com/whats-on/x">Meeting of Limerick City and County Council</a>')}
    records, fetched = _run_walk(html, _walk_source())
    assert records == [] and fetched == [_LISTING]


def test_walk_dedupes_file_urls_across_detail_pages():
    minutes = '<a href="/files/minutes-jan.pdf">Minutes - Meeting of Limerick City and County Council</a>'
    html = {
        _LISTING: _html(
            '<a href="/whats-on/a">Meeting of Limerick City and County Council</a>',
            '<a href="/whats-on/b">Special Meeting of Limerick City and County Council</a>'),
        "https://www.limerick.ie/whats-on/a": _html(minutes),
        "https://www.limerick.ie/whats-on/b": _html(minutes),
    }
    records, _ = _run_walk(html, _walk_source())
    assert len(records) == 1


def test_walk_file_text_keeps_only_matching_pdf_links():
    html = {
        _LISTING: _html(
            '<a href="/whats-on/a">Meeting of Limerick City and County Council</a>'),
        "https://www.limerick.ie/whats-on/a": _html(
            '<a href="/files/council.pdf">Signed Minutes of May Monthly Meeting</a>',
            '<a href="/files/district.pdf">Signed Minutes MDAM Monthly Meeting May 2026</a>',
            '<a href="/files/cpg.pdf">Signed Minutes of CPG Meeting May 2026</a>'),
    }
    walk = {**_WALK, "file_text": r"^(?!.*\bMDAM\b).*monthly meeting"}
    records, _ = _run_walk(html, _walk_source(walk))
    assert [r["file_url"] for r in records] == [
        "https://www.limerick.ie/files/council.pdf"]


_HTML_WALK = {
    "detail_url": r"/council/meetings/minutes/minutes-",
    "detail_text": r".",
    "paginate": "next",
    "max_listing_pages": 1,
    "html_selector": ".field--name-body",
}


def test_walk_html_selector_emits_one_html_record_per_detail_page():
    html = {
        _LISTING: _html(
            '<a href="/council/meetings/minutes/minutes-march-2026-monthly-meeting-clare-county-council">'
            'Minutes of March 2026 Monthly Meeting</a>',
            '<a href="/council/meetings/minutes/minutes-march-2026-monthly-meeting-clare-county-council">'
            'Minutes of March 2026 Monthly Meeting</a>',
            '<a href="/about">About</a>'),
    }
    # The detail page is absent from the map: with html_selector the crawler
    # must NOT fetch it (transform does that) and must NOT look for PDFs.
    records, fetched = _run_walk(html, _walk_source(_HTML_WALK))
    assert records == [{
        "public_body_id": 1486,
        "municipal_district": None,
        "minutes_page_url": _LISTING,
        "file_url": "https://www.limerick.ie/council/meetings/minutes/minutes-march-2026-monthly-meeting-clare-county-council",
        "meeting_date": None,
        "link_text": "Minutes of March 2026 Monthly Meeting",
        "file_kind": "html",
        "text_selector": ".field--name-body",
    }]
    assert fetched == [_LISTING]


def test_walk_without_html_selector_still_emits_pdf_records_only():
    html = {
        _LISTING: _html('<a href="/whats-on/a">Meeting of Limerick City and County Council</a>'),
        "https://www.limerick.ie/whats-on/a": _html(
            '<a href="/files/m.pdf">Minutes - Meeting of Limerick City and County Council</a>'),
    }
    records, _ = _run_walk(html, _walk_source())
    assert records and all("file_kind" not in r for r in records)


# --- South Dublin: rel-less pager, row-matched agendas, suffix-less documents --

_SDCC = "https://meetings.southdublin.ie/"
_SDCC_WALK = {
    "detail_url": r"/Home/Agenda/\d+",
    "detail_text": r"\bCounty Council\b",
    "detail_row": True,
    "paginate_text": r"^Next$",
    "max_listing_pages": 5,
    "document_url": r"/Home/ViewReply/\d+",
    "file_text": r"^(?!.*\b(Committee|SPC)\b)(?=.*\bMinutes\b)(?=.*\b(Council|Annual Meeting)\b)",
}


def _sdcc_row(name, meeting_type, agenda_id):
    return (f'<tr><td headers="MeetingName">{name}</td>'
            f'<td headers="MeetingType">{meeting_type}</td>'
            f'<td headers="AgendaLink"><a href="/Home/Agenda/{agenda_id}">View</a></td></tr>')


def test_walk_south_dublin_listing_collects_council_minutes_only():
    html = {
        _SDCC: _html(
            '<table>' + _sdcc_row("Clondalkin Area Committee Meeting 16th September 2026",
                                  "Clondalkin, Newcastle Area Committee", 2793)
            + _sdcc_row("September 2026 County Council Meeting", "County Council", 2802)
            + '</table>',
            '<a href="/?p=2">Next</a>'),
        "https://meetings.southdublin.ie/?p=2": _html(
            '<a href="/?p=1">Previous</a>'),
        "https://meetings.southdublin.ie/Home/Agenda/2802": _html(
            '<a href="/Home/ViewReply/91068">H-I (1) Minutes of South Dublin County Council '
            'Clondalkin Area Committee Meeting Wed, 17 June 2026</a>',
            '<a href="/Home/ViewReply/90985">Q1 Knockmitten Sep-2026</a>',
            '<a href="/Home/ViewReply/89912">HI 5 (a)(ii) Approved Minutes from Social, Community, '
            'Equality &amp; Integration SPC February 2026</a>',
            '<a href="/Home/ViewReply/91050">Minutes of South Dublin County Council Meeting '
            'Wed, 15 July 2026</a>'),
    }
    records, fetched = _run_walk(html, _walk_source(_SDCC_WALK) | {"minutes_page_url": _SDCC})
    assert [r["file_url"] for r in records] == [
        "https://meetings.southdublin.ie/Home/ViewReply/91050"]
    assert records[0]["meeting_date"] == "2026-07-15"
    # Both listing pages are read via the text-matched "Next"; the Area
    # Committee agenda (2793) never matches detail_text, so it isn't fetched.
    assert fetched == [_SDCC, "https://meetings.southdublin.ie/?p=2",
                       "https://meetings.southdublin.ie/Home/Agenda/2802"]


def test_walk_suffixless_document_links_need_document_url():
    html = {
        _SDCC: _html('<table>' + _sdcc_row("County Council Meeting", "County Council", 2802)
                     + '</table>'),
        "https://meetings.southdublin.ie/Home/Agenda/2802": _html(
            '<a href="/Home/ViewReply/91050">Minutes of South Dublin County Council Meeting</a>'),
    }
    walk = {k: v for k, v in _SDCC_WALK.items() if k != "document_url"}
    records, _ = _run_walk(html, _walk_source(walk) | {"minutes_page_url": _SDCC})
    assert records == []


def test_walk_paginate_text_matches_nested_and_padded_pager_anchor():
    html = {
        _SDCC: _html('<a href="/?p=2"> <span class="icon"></span> Next </a>'),
        "https://meetings.southdublin.ie/?p=2": _html(),
    }
    _, fetched = _run_walk(html, _walk_source(_SDCC_WALK) | {"minutes_page_url": _SDCC})
    assert fetched == [_SDCC, "https://meetings.southdublin.ie/?p=2"]


def test_walk_stops_when_pager_points_back_at_a_visited_page():
    html = {
        _SDCC: _html('<a href="/">Next</a>'),
    }
    _, fetched = _run_walk(html, _walk_source(_SDCC_WALK) | {"minutes_page_url": _SDCC})
    assert fetched == [_SDCC]


def test_walk_paginate_text_is_case_insensitive():
    html = {
        _SDCC: _html('<a href="/?p=2">next</a>'),
        "https://meetings.southdublin.ie/?p=2": _html(),
    }
    _, fetched = _run_walk(html, _walk_source(_SDCC_WALK) | {"minutes_page_url": _SDCC})
    assert fetched == [_SDCC, "https://meetings.southdublin.ie/?p=2"]


def test_walk_stops_when_pager_points_at_visited_page_with_fragment():
    html = {_SDCC: _html('<a href="/#top">Next</a>')}
    _, fetched = _run_walk(html, _walk_source(_SDCC_WALK) | {"minutes_page_url": _SDCC})
    assert fetched == [_SDCC]


# --- opt-in ASP.NET postback driver (override "postback" config) ------------

_EAGENDA = "https://eagenda.mayo.ie/"
_POSTBACK = {
    "entry_button": "btn_County_Council",
    "date_select": "ddlSelectCouncilDate",
    "type_select": "ddlSelectCouncilType",
    "document_url": r"\.docx$",
    "file_text": r"^(?!.*\b(Municipal|District|MD|Area|SPC)\b)(?=.*\bMinutes\b)",
    "max_meetings": 50,
}
_DATES = ["10/12/2026 12:00:00 AM", "9/14/2026 12:00:00 AM"]


def _hidden(token):
    return "".join(f'<input type="hidden" name="{n}" value="{n}-{token}"/>'
                   for n in ("__VIEWSTATE", "__EVENTVALIDATION"))


def _eagenda_page(token, dates=(), meeting_links=""):
    options = "".join(f'<option value="{d}">{d}</option>' for d in dates)
    select = (f'<select name="ddlSelectCouncilDate">'
              f'<option value="Select">Select</option>{options}</select>' if dates else "")
    return (f"<html><body><form>{_hidden(token)}{select}{meeting_links}"
            f"</form></body></html>")


def _link(href, text):
    return f'<a href="{href}">{text}</a>'


class _FakeEagenda:
    """Stateless WebForms stand-in: each POST must echo the hidden fields of
    the page it follows (token `landing` -> `county` -> `date:<d>`)."""

    def __init__(self, meetings, fail_dates=()):
        # date -> html of links (agenda type "Monthly") or {type: html}
        self.meetings = {d: v if isinstance(v, dict) else {"Monthly": v}
                         for d, v in meetings.items()}
        self.fail_dates = set(fail_dates)
        self.posts = []

    def __call__(self, method, url, allow_redirects=True, data=None, **kw):
        if method == "GET":
            return SimpleNamespace(text=_eagenda_page("landing"), url=url,
                                   headers={"content-type": "text/html"})
        self.posts.append(dict(data))
        prev = data["__VIEWSTATE"].split("-", 1)[1]
        if "btn_County_Council" in data:
            assert prev == "landing"
            body = _eagenda_page("county", dates=self.meetings)
        elif data.get("__EVENTTARGET") == "ddlSelectCouncilDate":
            assert prev == "county", prev
            date = data["ddlSelectCouncilDate"]
            if date in self.fail_dates:
                raise RuntimeError("boom")
            types = "".join(f'<option value="{t}">{t}</option>' for t in
                            ("Select an Agenda Type", *self.meetings[date]))
            body = _eagenda_page(f"date:{date}", dates=self.meetings).replace(
                "</form>", f'<select name="ddlSelectCouncilType">{types}</select></form>')
        else:
            date = data["ddlSelectCouncilDate"]
            assert prev == f"date:{date}", prev
            body = _eagenda_page("final", dates=self.meetings,
                                 meeting_links=self.meetings[date][data["ddlSelectCouncilType"]])
        return SimpleNamespace(text=body, url=url, headers={"content-type": "text/html"})


def _postback_source(postback=_POSTBACK):
    return {"public_body_id": 1508, "municipal_district": None,
            "minutes_page_url": _EAGENDA, "postback": postback}


def _run_postback(fake, source=None):
    source = source or _postback_source()
    with mock.patch("steps.find_minutes_files.process.fetch", side_effect=fake):
        return collect_minutes_links(source, _EAGENDA, excluded_out=[])


def test_postback_posts_each_meeting_through_the_three_step_flow():
    fake = _FakeEagenda({
        _DATES[0]: _link("FilesUpLoaded/1Item01_Minutes_Monthly_14092026.pdf",
                         "Minutes of Mayo County Council Meeting 14th September 2026"),
        _DATES[1]: "",
    })
    records = _run_postback(fake)
    assert [r["file_url"] for r in records] == [
        "https://eagenda.mayo.ie/FilesUpLoaded/1Item01_Minutes_Monthly_14092026.pdf"]
    assert records[0]["public_body_id"] == 1508
    assert records[0]["meeting_date"] == "2026-09-14"
    assert len(fake.posts) == 1 + 2 * len(_DATES)  # entry + (date, type) per meeting


def test_postback_keeps_county_minutes_only():
    fake = _FakeEagenda({_DATES[0]: (
        _link("F/a_Minutes_Monthly_11052026.pdf", "Minutes of Mayo County Council Meeting 11th May 2026")
        + _link("F/b_Minutes_CSMD_01042026.pdf", "Minutes Claremorris Swinford MD Meeting 1st April 2026")
        + _link("F/c_Minutes_BallinaMD.pdf", "Minutes of Ballina Municipal District Monthly Meeting")
        + _link("F/d_Report.pdf", "Chief Executive Report")), _DATES[1]: ""})
    records = _run_postback(fake)
    assert [r["file_url"].rsplit("/", 1)[-1] for r in records] == ["a_Minutes_Monthly_11052026.pdf"]


def test_postback_dedupes_file_urls_and_caps_meetings():
    link = _link("F/a_Minutes_Monthly_11052026.pdf", "Minutes of Mayo County Council 11th May 2026")
    fake = _FakeEagenda({_DATES[0]: link, _DATES[1]: link})
    assert len(_run_postback(fake)) == 1
    fake = _FakeEagenda({_DATES[0]: link, _DATES[1]: ""})
    _run_postback(fake, _postback_source({**_POSTBACK, "max_meetings": 1}))
    assert len(fake.posts) == 1 + 2


def test_postback_survives_a_failing_meeting():
    fake = _FakeEagenda({
        _DATES[0]: "",
        _DATES[1]: _link("F/a_Minutes_Monthly_11052026.pdf", "Minutes of Mayo County Council 11th May 2026"),
    }, fail_dates=[_DATES[0]])
    assert len(_run_postback(fake)) == 1


def test_parse_meeting_date_reads_ordinals_and_ddmmyyyy_filenames():
    assert parse_meeting_date("Minutes 14th September 2026", "x.pdf") == "2026-09-14"
    assert parse_meeting_date("Minutes", "F/2026641520Item01_Minutes_Monthly_11052026.pdf") == "2026-05-11"
    assert parse_meeting_date("Minutes", "F/2026641520Item01_Minutes.pdf") is None


def test_postback_reads_every_agenda_type_of_a_meeting():
    fake = _FakeEagenda({_DATES[0]: {
        "Monthly": _link("F/a_Minutes_Monthly_14092026.pdf", "Minutes of Mayo County Council 14th September 2026"),
        "Budget": _link("F/b_Minutes_Budget_01122025.pdf", "Minutes Budget Meeting 1st December 2025"),
    }, _DATES[1]: ""})
    names = sorted(r["file_url"].rsplit("/", 1)[-1] for r in _run_postback(fake))
    assert names == ["a_Minutes_Monthly_14092026.pdf", "b_Minutes_Budget_01122025.pdf"]


def test_postback_document_url_admits_docx_minutes_but_not_legacy_doc():
    fake = _FakeEagenda({_DATES[0]: (
        _link("F/0Minutes%2014th%20January%2C%202019%20(Monthly).docx", "Minutes 14th January, 2019 (Monthly)")
        + _link("F/0Minutes%20-%2014th%20May%2C%202007.doc", "Minutes - 14th May, 2007")
        + _link("F/0Report.docx", "Report on Rent Scheme")), _DATES[1]: ""})
    records = _run_postback(fake)
    assert [r["file_url"].rsplit("/", 1)[-1] for r in records] == [
        "0Minutes%2014th%20January%2C%202019%20(Monthly).docx"]
    assert records[0]["meeting_date"] == "2019-01-14"


@pytest.mark.parametrize("text,href", [
    ("Minutes - Navan Municipal District Annual Meeting June 2025",
     "/files/06-2025%20Minutes%20Navan%20MD%20Annual%20Meeting.pdf"),
    ("Minutes - Navan Municipal District Annual Meeting 2016",
     "/files/06-2016%20Minutes%20June%20Navan%20Municipal%20District%20Annual.pdf"),
])
def test_looks_like_minutes_keeps_annual_meeting_minutes(text, href):
    assert _looks_like_minutes(text, href)


@pytest.mark.parametrize("text,href", [
    ("Annual Report 2024", "/files/annual-report-2024.pdf"),
    ("Annual Service Delivery Plan", "/meetings/annual-plan.pdf"),
    ("Agenda - Annual Meeting June 2025", "/files/agenda.pdf"),
])
def test_looks_like_minutes_still_rejects_annual_non_minutes(text, href):
    assert not _looks_like_minutes(text, href)


def _collect_one(text, href):
    soup = BeautifulSoup(f'<a href="{href}">{text}</a>', "html.parser")
    records, excluded = [], []
    source = {"public_body_id": 1511, "municipal_district": "Navan",
              "minutes_page_url": "https://example.ie/md"}
    _collect_pdf_link(soup.a, "https://example.ie" + href, source, records, excluded)
    return records, excluded


@pytest.mark.parametrize("text,href", [
    ("Minutes and Agenda June 2025", "/files/june.pdf"),
    ("Annual Meeting June 2025", "/files/june-annual-meeting.pdf"),
])
def test_a_rejected_link_that_may_be_minutes_is_logged(text, href):
    records, excluded = _collect_one(text, href)
    assert records == []
    assert [e["error_type"] for e in excluded] == ["RejectedMinutesLink"]
    assert excluded[0]["context"]["link_text"] == text
    assert excluded[0]["context"]["public_body_id"] == 1511


@pytest.mark.parametrize("text,href", [
    ("Agenda - Annual Meeting June 2025", "/files/agenda.pdf"),
    ("Public Notice - Meeting June 2025", "/files/notice.pdf"),
    ("Annual Report 2024", "/files/annual-report-2024.pdf"),
])
def test_a_clear_non_minutes_link_is_not_logged(text, href):
    assert _collect_one(text, href) == ([], [])


@pytest.mark.parametrize("text,href", [
    ("Public Notice - Kells Municipal District Minutes July 2014",
     "/files/07-2014%20-%20July%20Kells%20Public%20Notice.pdf"),
    ("Agenda - Kells Municipal District Minutes July 2014",
     "/files/07-2014%20-%20July%20Kells%20Agenda.pdf"),
    ("Annual Report 2023 - Meeting of Limerick Council", "/files/04-e-annual-report.pdf"),
    ("Draft Annual Service Delivery Plan - Meeting of Council", "/files/plan.pdf"),
    ("Annual Financial Statement 2022 - Meeting of Council", "/files/afs.pdf"),
])
def test_a_link_that_is_plainly_something_else_is_not_logged(text, href):
    assert _collect_one(text, href) == ([], [])


def test_an_agenda_label_on_a_minutes_file_is_logged_for_review():
    records, excluded = _collect_one("Agenda", "/files/Minutes-April-2016.pdf")
    assert records == []
    assert [e["error_type"] for e in excluded] == ["RejectedMinutesLink"]
