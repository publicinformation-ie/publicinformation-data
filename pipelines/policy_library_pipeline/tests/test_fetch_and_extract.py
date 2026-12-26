from pathlib import Path

import pytest

from steps.enumerate_sources.process import enumerate_sources, validate_sources
from steps.extract_candidates.process import extract_candidates, extract_from_html
from steps.fetch_listings.process import default_fetch, fetch_sources

FIXTURES = Path(__file__).parent / "fixtures"
CANDIDATES = [
    (1213, "Department of Transport", "department of transport"),
    (1234, "Department of Agriculture, Food and the Marine",
     "department of agriculture, food and the marine"),
]


def _source(**overrides):
    row = {
        "source_id": "transport-publications",
        "public_body_name": "Department of Transport",
        "listing_url": "https://www.gov.ie/en/department-of-transport/publications/",
        "domain_hint": "transport",
        "public_body_id": 1213,
    }
    row.update(overrides)
    return row


def test_validate_sources_accepts_schema_and_rejects_malformed():
    raw = {k: v for k, v in _source().items() if k != "public_body_id"}
    rows = validate_sources({"sources": [raw]})
    assert rows[0]["source_id"] == "transport-publications"
    with pytest.raises(ValueError):
        validate_sources({"sources": [{"source_id": "Bad Slug", "public_body_name": "X",
                                       "listing_url": "https://x.ie", "domain_hint": None}]})
    with pytest.raises(ValueError):
        validate_sources({"sources": [{"source_id": "dup", "public_body_name": "X",
                                       "listing_url": "https://x.ie", "domain_hint": None},
                                      {"source_id": "dup", "public_body_name": "Y",
                                       "listing_url": "https://y.ie", "domain_hint": None}]})
    with pytest.raises(ValueError):
        validate_sources({"sources": [{"source_id": "missing-url"}]})


def test_committed_sources_json_validates():
    import json
    pipeline_dir = Path(__file__).parent.parent
    rows = validate_sources(json.loads((pipeline_dir / "sources.json").read_text()))
    assert len(rows) == 13
    assert all(row["listing_url"].startswith("http") for row in rows)


def test_enumerate_sources_resolves_body_and_records_unresolved_error():
    sources = [
        _source(),
        _source(source_id="unknown-body", public_body_name="Completely Unrelated Widgets Office",
                listing_url="https://widgets.example/listing/"),
    ]
    rows, errors = enumerate_sources(sources, CANDIDATES)
    assert rows[0]["public_body_id"] == 1213
    assert rows[0]["public_body_match"] == "exact"
    assert rows[1]["public_body_id"] is None
    assert rows[1]["public_body_match"] is None
    assert len(errors) == 1
    assert errors[0]["error_type"] == "UnresolvedPublisher"
    assert errors[0]["context"]["source_id"] == "unknown-body"


def test_real_gov_ie_page_fixture_yields_exactly_expected_candidates():
    html = (FIXTURES / "gov_ie_transport_publications.html").read_text()
    source = _source()
    candidates = extract_from_html(html, source, accessed_on="2026-12-14")
    assert len(candidates) == 3
    assert [c["title_as_listed"] for c in candidates] == [
        "Notice under section 39A Railway Order - Environmental Impact Assessment "
        "Report for proposed railway works, Dart+ Depot, Kilcock, County Kildare",
        "Department of Transport Gender Pay Gap Report 2026",
        "Dublin Airport (Passenger Capacity) Act 2026",
    ]
    assert [c["published_date"] for c in candidates] == [
        "2026-12-01", "2026-11-19", "2026-11-17",
    ]
    assert all(c["date_evidence"] == "listing" for c in candidates)
    assert all(c["lifecycle_stage"] is None for c in candidates)
    assert all(c["document_type"] is None for c in candidates)
    assert all(c["geographic_scope"] is None for c in candidates)
    assert all(c["publisher_name"] == "Department of Transport" for c in candidates)
    assert all(c["domain_hint"] == "transport" for c in candidates)
    assert all(c["source_kind"] == "listing" for c in candidates)
    assert all(c["origins"] == [{
        "source_url": source["listing_url"],
        "accessed_on": "2026-12-14",
        "note": None,
    }] for c in candidates)
    assert all(c["candidate_id"] for c in candidates)
    assert "press-releases" not in {c["url"].split("/en/")[-1].split("/")[0] for c in candidates}


def test_default_fetch_uses_browser_compatible_descriptive_user_agent(monkeypatch):
    import urllib.request

    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"ok"

    def fake_urlopen(request, timeout=None):
        captured["ua"] = request.get_header("User-agent") or request.headers.get("User-agent")
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert default_fetch("https://example.ie/listing/") == b"ok"
    assert captured["ua"].startswith("Mozilla/5.0")
    assert "PublicInformationPolicyLibrary" in captured["ua"]
    assert captured["timeout"] == 30


def test_extraction_handles_multiple_main_regions_and_no_main_article_listing():
    multi_main = (
        "<html><body>"
        "<main><a href='https://example.ie/about/'>About</a></main>"
        "<main><a href='https://example.ie/reports/annual.pdf'>Annual Report</a></main>"
        "</body></html>"
    )
    candidates = extract_from_html(multi_main, _source(), accessed_on="2026-12-14")
    assert [c["title_as_listed"] for c in candidates] == ["Annual Report"]

    no_main = (
        "<html><body><article>"
        "<a href='https://example.ie/publications/regional-plan/'>Regional Plan</a>"
        "</article></body></html>"
    )
    candidates = extract_from_html(no_main, _source(), accessed_on="2026-12-14")
    assert [c["title_as_listed"] for c in candidates] == ["Regional Plan"]


def test_extraction_falls_back_to_body_pdfs_when_main_has_no_document_links():
    html = (
        "<html><body>"
        "<main><a href='https://example.ie/about/'>About</a></main>"
        "<section><a href='https://example.ie/uploads/wordpress-report.pdf'>"
        "Regional Report</a></section>"
        "</body></html>"
    )
    candidates = extract_from_html(html, _source(), accessed_on="2026-12-14")
    assert [c["title_as_listed"] for c in candidates] == ["Regional Report"]
    assert candidates[0]["url"] == "https://example.ie/uploads/wordpress-report.pdf"


def test_heritage_council_real_page_excludes_year_facets_and_uses_headings_for_image_links():
    html = (FIXTURES / "heritage_council_publications.html").read_text()
    source = _source(source_id="heritage", public_body_name="Heritage Council",
                     listing_url="https://www.heritagecouncil.ie/publications")
    candidates = extract_from_html(html, source, accessed_on="2026-12-14")
    assert len(candidates) >= 5
    assert all(c["url"].lower().endswith(".pdf") for c in candidates)
    assert not any("/publications/year/" in c["url"] for c in candidates)
    assert all(not c["title_as_listed"].isdigit() for c in candidates)
    assert "Climate Action Roadmap 2025" in {c["title_as_listed"] for c in candidates}
    assert all("Download" not in c["title_as_listed"] for c in candidates)


def test_generic_download_link_uses_nearby_heading_and_unlabelled_generic_is_skipped():
    html = (
        "<html><body><main>"
        "<h2>Regional Economic Profile</h2>"
        "<div class='button'><a href='https://www.nwra.ie/files/profile.pdf'>"
        "Download PDF</a></div>"
        "<div class='button'><a href='https://www.nwra.ie/files/orphan.pdf'>"
        "Download 42 KB</a></div>"
        "<a href='https://example.ie/publications/categories/angling'>Angling (69)</a>"
        "<a href='https://about.hse.ie/publications/national-report-2025/'>National Report 2025</a>"
        "</main></body></html>"
    )
    candidates = extract_from_html(html, _source(), accessed_on="2026-12-14")
    by_url = {c["url"]: c for c in candidates}
    assert by_url["https://www.nwra.ie/files/profile.pdf"]["title_as_listed"] == \
        "Regional Economic Profile"
    assert "https://www.nwra.ie/files/orphan.pdf" not in by_url
    assert "https://example.ie/publications/categories/angling" not in by_url
    assert by_url["https://about.hse.ie/publications/national-report-2025/"] \
        ["title_as_listed"] == "National Report 2025"


def test_undated_listing_row_is_not_stated():
    html = (FIXTURES / "gov_ie_transport_undated.html").read_text()
    candidates = extract_from_html(html, _source(), accessed_on="2026-12-14")
    assert len(candidates) == 1
    assert candidates[0]["published_date"] is None
    assert candidates[0]["date_evidence"] == "not_stated"
    assert candidates[0]["lifecycle_stage"] is None


def test_unreachable_source_logs_error_while_second_source_yields_candidates(tmp_path):
    good_html = (FIXTURES / "gov_ie_transport_publications.html").read_text()
    sources = [
        _source(),
        _source(source_id="unreachable", public_body_name="Department of Transport",
                listing_url="http://127.0.0.1:1/unreachable-listing/"),
    ]

    def fake_fetch(url):
        if "127.0.0.1" in url:
            raise OSError("connection refused")
        return good_html

    cache_dir = tmp_path / "cache"
    fetch_rows, fetch_errors = fetch_sources(
        sources, cache_dir, fetch_fn=fake_fetch, accessed_on="2026-12-14")
    assert len(fetch_rows) == 2
    good, bad = fetch_rows
    assert good["fetch_ok"] is True
    assert good["cache_path"] == "cache/transport-publications.html"
    assert (cache_dir / "transport-publications.html").exists()
    assert bad["fetch_ok"] is False
    assert bad["cache_path"] is None
    assert len(fetch_errors) == 1
    assert fetch_errors[0]["error_type"] == "FetchFailed"
    assert fetch_errors[0]["context"]["source_id"] == "unreachable"

    candidates, extract_errors = extract_candidates(fetch_rows, [], tmp_path)
    assert extract_errors == []
    assert len(candidates) == 3
    assert all(c["publisher_name"] == "Department of Transport" for c in candidates)


def test_restructured_page_logs_parse_error_and_other_source_still_yields(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "broken.html").write_text("<html><body><p>no listing region</p></body></html>")
    (cache / "good.html").write_text(
        (FIXTURES / "gov_ie_transport_publications.html").read_text())
    fetch_rows = [
        {**_source(source_id="broken"), "fetch_ok": True,
         "cache_path": "cache/broken.html", "accessed_on": "2026-12-14"},
        {**_source(source_id="good"), "fetch_ok": True,
         "cache_path": "cache/good.html", "accessed_on": "2026-12-14"},
    ]
    candidates, errors = extract_candidates(fetch_rows, [], tmp_path)
    assert len(candidates) == 3
    assert len(errors) == 1
    assert errors[0]["error_type"] == "ListingParseFailed"
    assert errors[0]["context"]["source_id"] == "broken"


def test_extract_candidates_carries_seed_candidates_forward(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "good.html").write_text(
        (FIXTURES / "gov_ie_transport_undated.html").read_text())
    fetch_rows = [
        {**_source(source_id="good"), "fetch_ok": True,
         "cache_path": "cache/good.html", "accessed_on": "2026-12-14"},
    ]
    seed_candidates = [{"candidate_id": "seed-1", "source_kind": "research_seed"}]
    candidates, errors = extract_candidates(fetch_rows, seed_candidates, tmp_path)
    assert errors == []
    assert len(candidates) == 2
    assert any(c["source_kind"] == "research_seed" for c in candidates)


_HERITAGE_FILES = "https://www.heritagecouncil.ie/content/files/"


def test_heritage_council_real_page_titles_each_url_from_its_own_card():
    html = (FIXTURES / "heritage_council_publications.html").read_text()
    source = _source(source_id="heritage", public_body_name="Heritage Council",
                     listing_url="https://www.heritagecouncil.ie/publications")
    candidates = extract_from_html(html, source, accessed_on="2026-12-14")
    expected = {
        "HC-Climate-Action-Roadmap-2025_Final.pdf": "Climate Action Roadmap 2025",
        "Sustainability-Strategy.pdf": "Sustainability Strategy 2026-2030",
        "Archival-Collections-Guide-FINAL.pdf":
            "Guide to Caring for Family and Estate Archival Collections in "
            "Irish Historic Houses",
        "Heritage-AR-25-design-Draft-Eng-and-Irish-NEW2.pdf":
            "2025 Annual Report of The Heritage Council",
        "DEI.pdf": "Diversity, Equity and Inclusion (DEI) Policy",
        "County-Biodiversity-Areas-FAQ_2026-07-17-145521_dlnz.pdf":
            "County Biodiversity Areas FAQs",
        "Heritage-Council-2024-Annual-Report.pdf":
            "2024 Annual Report of The Heritage Council",
        "Best-Practice-in-Community-Management-of-Heritage-Rich-Landscapes.pdf":
            "Best Practice in Community Management of Heritage-Rich Landscapes",
        "TY-Adopt-a-Monument-Guide_2026-03-27-091246_bhmd.pdf":
            "TY Adopt a Monument",
        "Havens-for-Nature_Supporting-Biodiversity-in-Faith-Grounds.pdf":
            "Havens for Nature: Supporting Biodiversity in Faith Grounds",
    }
    assert {c["url"]: c["title_as_listed"] for c in candidates} == {
        _HERITAGE_FILES + name: title for name, title in expected.items()
    }


def test_image_link_takes_title_from_same_url_text_link_in_its_own_card():
    titles = {
        "national-farm-survey-sustainability-report-2025":
            "National Farm Survey – Sustainability Report 2025",
        "outlook-2027": "Outlook 2027",
        "water-quality-conference-2026": "Water Quality Conference 2026",
    }
    cards = "".join(
        f"<article class='publication'>"
        f"<a class='article-image' href='/publications/{slug}/'>"
        f"<img src='cover.jpg' alt='Cover image'></a>"
        # relative and absolute forms of one URL must be treated as the same
        f"<a href='https://teagasc.ie/publications/{slug}'>{title}</a>"
        f"</article>"
        for slug, title in titles.items()
    )
    html = (
        "<html><body><main><div class='content-primary'>"
        "<h2>TResearch Autumn/Winter 2026</h2><h2>Publications</h2>"
        f"{cards}</div></main></body></html>"
    )
    source = _source(listing_url="https://teagasc.ie/publications/")
    candidates = extract_from_html(html, source, accessed_on="2026-12-14")
    assert [(c["url"], c["title_as_listed"]) for c in candidates] == [
        (f"https://teagasc.ie/publications/{slug}/", title)
        for slug, title in titles.items()
    ]


def test_link_in_card_without_title_does_not_take_previous_heading():
    html = (
        "<html><body><main>"
        "<article><h2>First Report</h2>"
        "<a href='https://example.ie/first.pdf'>Download PDF</a></article>"
        "<article><a href='https://example.ie/untitled.pdf'></a></article>"
        "<article><a href='https://example.ie/alt.pdf'></a>"
        "<img alt='Card Image Title'></article>"
        "<article><a href='https://example.ie/own-alt.pdf'>"
        "<img alt='Anchor Image Title'></a><img alt='Other Image'></article>"
        "</main></body></html>"
    )
    candidates = extract_from_html(html, _source(), accessed_on="2026-12-14")
    assert {c["url"]: c["title_as_listed"] for c in candidates} == {
        "https://example.ie/first.pdf": "First Report",
        "https://example.ie/alt.pdf": "Card Image Title",
        "https://example.ie/own-alt.pdf": "Anchor Image Title",
    }
