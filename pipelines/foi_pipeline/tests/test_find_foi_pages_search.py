import json
import pytest
from pathlib import Path
from lib.file_utils import write_json, IncrementalWriter
from steps.find_foi_pages_search.process import process, STEP_NAME

STEP = "find_foi_pages_search"

CRAWL_OUTPUT = {
    "metadata": {"step": "find_foi_pages", "completed_at": "2026-06-01T00:00:00+00:00"},
    "results": [
        {
            "public_body_id": 1001,
            "name": "Dept A",
            "official_website_url": "https://dept-a.ie/",
            "foi_page_url": "https://dept-a.ie/foi/",
            "source_method": "crawl",
        }
    ],
}

CRAWL_ERRORS = [
    {
        "step": "find_foi_pages",
        "error_type": "FoiPageNotFound",
        "error_message": "No FOI page found via crawl for Dept B",
        "context": {"url": "https://dept-b.ie/", "public_body_id": 1002, "name": "Dept B"},
    }
]


def test_crawl_success_is_passed_through(tmp_path, make_writer, monkeypatch):
    monkeypatch.setattr(
        "steps.find_foi_pages_search.process.batch_search",
        lambda queries, api_token=None: {},
    )
    writer = make_writer(STEP)
    process(CRAWL_OUTPUT, tmp_path, writer, crawl_errors=[])
    assert len(writer.results) == 1
    assert writer.results[0]["public_body_id"] == 1001
    assert writer.results[0]["source_method"] == "crawl"
    assert writer.results[0]["foi_page_url"] == "https://dept-a.ie/foi/"


def test_search_finds_foi_url_for_failed_crawl_body(tmp_path, make_writer, monkeypatch):
    monkeypatch.setattr(
        "steps.find_foi_pages_search.process.batch_search",
        lambda queries, api_token=None: {
            "site:dept-b.ie Dept B freedom of information": [
                {"url": "https://dept-b.ie/foi/", "link": "https://dept-b.ie/foi/"}
            ]
        },
    )
    writer = make_writer(STEP)
    process(CRAWL_OUTPUT, tmp_path, writer, crawl_errors=CRAWL_ERRORS)
    ids = {r["public_body_id"] for r in writer.results}
    assert 1002 in ids
    b = next(r for r in writer.results if r["public_body_id"] == 1002)
    assert b["foi_page_url"] == "https://dept-b.ie/foi/"
    assert b["source_method"] == "apify"


def test_body_not_found_goes_to_errors_json(tmp_path, make_writer, monkeypatch):
    monkeypatch.setattr(
        "steps.find_foi_pages_search.process.batch_search",
        lambda queries, api_token=None: {
            "site:dept-b.ie Dept B freedom of information": []
        },
    )
    writer = make_writer(STEP)
    process(CRAWL_OUTPUT, tmp_path, writer, crawl_errors=CRAWL_ERRORS)
    writer.finalize()
    assert all(r["public_body_id"] != 1002 for r in writer.results)
    errors = json.loads((tmp_path / "errors.json").read_text())
    assert any(e["context"]["public_body_id"] == 1002 for e in errors)


def test_result_url_must_contain_foi_keyword(tmp_path, make_writer, monkeypatch):
    monkeypatch.setattr(
        "steps.find_foi_pages_search.process.batch_search",
        lambda queries, api_token=None: {
            "site:dept-b.ie Dept B freedom of information": [
                {"url": "https://dept-b.ie/about/", "link": "https://dept-b.ie/about/"},
                {"url": "https://dept-b.ie/foi/", "link": "https://dept-b.ie/foi/"},
            ]
        },
    )
    writer = make_writer(STEP)
    process(CRAWL_OUTPUT, tmp_path, writer, crawl_errors=CRAWL_ERRORS)
    b = next(r for r in writer.results if r["public_body_id"] == 1002)
    assert b["foi_page_url"] == "https://dept-b.ie/foi/"


def test_gov_ie_results_filtered_to_path_prefix(tmp_path, make_writer, monkeypatch):
    gov_ie_errors = [
        {
            "step": "find_foi_pages",
            "error_type": "FoiPageNotFound",
            "error_message": "No FOI page found",
            "context": {
                "url": "https://www.gov.ie/en/courts-service/",
                "public_body_id": 2001,
                "name": "Courts Service",
            },
        }
    ]
    gov_ie_input = {
        "metadata": CRAWL_OUTPUT["metadata"],
        "results": [],
    }
    monkeypatch.setattr(
        "steps.find_foi_pages_search.process.batch_search",
        lambda queries, api_token=None: {
            "site:www.gov.ie Courts Service freedom of information": [
                {"url": "https://www.gov.ie/en/social-welfare/foi/", "link": "https://www.gov.ie/en/social-welfare/foi/"},
                {"url": "https://www.gov.ie/en/courts-service/foi/", "link": "https://www.gov.ie/en/courts-service/foi/"},
            ]
        },
    )
    writer = make_writer(STEP)
    process(gov_ie_input, tmp_path, writer, crawl_errors=gov_ie_errors)
    assert len(writer.results) == 1
    assert writer.results[0]["foi_page_url"] == "https://www.gov.ie/en/courts-service/foi/"


def test_unsafe_url_in_results_is_skipped(tmp_path, make_writer, monkeypatch):
    monkeypatch.setattr(
        "steps.find_foi_pages_search.process.batch_search",
        lambda queries, api_token=None: {
            "site:dept-b.ie Dept B freedom of information": [
                {"url": "javascript:void(0)", "link": "javascript:void(0)"},
                {"url": "https://dept-b.ie/foi/", "link": "https://dept-b.ie/foi/"},
            ]
        },
    )
    writer = make_writer(STEP)
    process(CRAWL_OUTPUT, tmp_path, writer, crawl_errors=CRAWL_ERRORS)
    b = next(r for r in writer.results if r["public_body_id"] == 1002)
    assert b["foi_page_url"] == "https://dept-b.ie/foi/"


def test_override_record_is_preserved(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "steps.find_foi_pages_search.process.batch_search",
        lambda queries, api_token=None: {},
    )
    override_path = tmp_path / "override.json"
    write_json(override_path, [{
        "public_body_id": 1001,
        "name": "Dept A",
        "official_website_url": "https://dept-a.ie/",
        "foi_page_url": "https://dept-a.ie/override-foi/",
        "source_method": "manual",
        "overridden": True,
    }])
    writer = IncrementalWriter(tmp_path / "output.json", STEP, override_path=override_path)
    process(CRAWL_OUTPUT, tmp_path, writer, crawl_errors=[])
    r = next(r for r in writer.results if r["public_body_id"] == 1001)
    assert r["foi_page_url"] == "https://dept-a.ie/override-foi/"
    assert r["source_method"] == "manual"


def test_missing_apify_token_raises(tmp_path, make_writer, monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    writer = make_writer(STEP)
    with pytest.raises(RuntimeError, match="APIFY_TOKEN"):
        process(CRAWL_OUTPUT, tmp_path, writer, crawl_errors=CRAWL_ERRORS)


def _error(url, *, website_url=None, error_type="FoiPageNotFound", name="Dept B"):
    context = {"url": url, "public_body_id": 1002, "name": name}
    if website_url is not None:
        context["website_url"] = website_url
    return {"step": "find_foi_pages", "error_type": error_type, "error_message": "x", "context": context}


def _search(tmp_path, make_writer, monkeypatch, errors, links=(), input_data=None):
    queries = []

    def fake(q, api_token=None):
        queries.extend(q)
        return {query: [{"link": link} for link in links] for query in q}

    monkeypatch.setattr("steps.find_foi_pages_search.process.batch_search", fake)
    writer = make_writer(STEP)
    process(input_data or {"results": []}, tmp_path, writer, crawl_errors=errors)
    writer.finalize()
    logged = json.loads((tmp_path / "errors.json").read_text())
    return writer.results, queries, [e["error_type"] for e in logged]


def test_body_without_website_is_not_searched(tmp_path, make_writer, monkeypatch):
    errors = [_error("[invalid-url]", error_type="WebsiteMissing")]
    assert _search(tmp_path, make_writer, monkeypatch, errors) == ([], [], [])


def test_sanitised_domain_only_url_still_searches_that_domain(tmp_path, make_writer, monkeypatch):
    _, queries, _ = _search(tmp_path, make_writer, monkeypatch, [_error("dept-b.ie")])
    assert queries == ["site:dept-b.ie Dept B freedom of information"]


@pytest.mark.parametrize("url", ["[invalid-url]", "a-very-long-host-name-that-was-cut...", "www.gov.ie"])
def test_url_that_cannot_identify_the_site_is_an_error_not_a_search(url, tmp_path, make_writer, monkeypatch):
    results, queries, errors = _search(tmp_path, make_writer, monkeypatch, [_error(url)])
    assert (results, queries, errors) == ([], [], ["UnusableWebsiteUrl"])


@pytest.mark.parametrize("site, link", [
    ("https://dept-b.ie/", "https://www.dept-b.ie/foi/"),
    ("https://www.dept-b.ie/", "https://dept-b.ie/foi/"),
    ("https://dept-b.ie/", "https://foi.dept-b.ie/foi/"),
    ("https://www.sub.dept-b.ie/", "https://dept-b.ie/foi/"),
    ("https://www.gov.ie/en/dept-b", "https://gov.ie/en/dept-b/foi/"),
])
def test_result_on_own_host_is_accepted(site, link, tmp_path, make_writer, monkeypatch):
    results, _, errors = _search(
        tmp_path, make_writer, monkeypatch, [_error("x", website_url=site)], [link])
    assert ([r["foi_page_url"] for r in results], errors) == ([link], [])


@pytest.mark.parametrize("site, link", [
    ("https://dept-b.ie/", "https://electoralcommission.ie/foi/"),
    ("https://dept-b.ie/", "https://notdept-b.ie/foi/"),
    ("https://x.gov.ie/", "https://gov.ie/en/other/foi/"),
    ("https://www.gov.ie/en/dept-b", "https://www.gov.ie/en/dept-b-other/foi/"),
])
def test_off_host_result_is_an_error(site, link, tmp_path, make_writer, monkeypatch):
    results, _, errors = _search(
        tmp_path, make_writer, monkeypatch, [_error("x", website_url=site)], [link])
    assert results == [] and errors in (["OffHostResult"], ["FoiPageNotFound"])


def test_cached_off_host_search_result_is_dropped(tmp_path, monkeypatch, make_writer):
    cached = {"public_body_id": 1002, "name": "Dept B", "official_website_url": "dept-b.ie",
              "foi_page_url": "https://other.ie/foi/", "source_method": "apify"}
    write_json(tmp_path / "output.json", {"results": [cached]})
    monkeypatch.setattr("steps.find_foi_pages_search.process.batch_search",
                        lambda q, api_token=None: {})
    writer = make_writer(STEP, force=False)
    process({"results": []}, tmp_path, writer, crawl_errors=[])
    writer.finalize()
    assert writer.results == []
    errors = json.loads((tmp_path / "errors.json").read_text())
    assert errors[0]["error_type"] == "OffHostResult"


def _cached_run(tmp_path, monkeypatch, make_writer, cached, current_sites):
    write_json(tmp_path / "output.json", {"results": [cached]})
    monkeypatch.setattr("steps.find_foi_pages_search.process.batch_search",
                        lambda q, api_token=None: {})
    writer = make_writer(STEP, force=False)
    process({"results": []}, tmp_path, writer, crawl_errors=[], current_sites=current_sites)
    writer.finalize()
    return writer.results


AUDIT = {"public_body_id": 1157, "name": "C&AG", "official_website_url": "www.cao.ie",
         "foi_page_url": "https://www.audit.gov.ie/en/foi/", "source_method": "apify"}


def test_cached_result_is_judged_against_the_current_website(tmp_path, monkeypatch, make_writer):
    got = _cached_run(tmp_path, monkeypatch, make_writer, AUDIT, {1157: "https://audit.gov.ie"})
    assert [r["official_website_url"] for r in got] == ["https://audit.gov.ie"]


def test_cached_result_off_the_current_website_is_dropped(tmp_path, monkeypatch, make_writer):
    cached = {**AUDIT, "official_website_url": "https://audit.gov.ie"}
    assert _cached_run(tmp_path, monkeypatch, make_writer, cached, {1157: "https://new.ie/"}) == []


@pytest.mark.parametrize("sites", [{}, {1157: None}])
def test_cached_website_is_the_fallback(sites, tmp_path, monkeypatch, make_writer):
    cached = {**AUDIT, "official_website_url": "audit.gov.ie"}
    assert _cached_run(tmp_path, monkeypatch, make_writer, cached, sites) == [cached]


def test_current_sites_prefers_manual_then_body_list_then_validated():
    from steps.find_foi_pages_search.process import current_sites
    validated = [{"public_body_id": 1, "official_website_url": "https://old.ie/"},
                 {"public_body_id": 2, "official_website_url": "https://manual.ie/", "overridden": True},
                 {"public_body_id": 3, "official_website_url": "https://only.ie/"}]
    bodies = [{"public_body_id": 1, "official_website_url": "https://new.ie/"},
              {"public_body_id": 2, "official_website_url": "https://listed.ie/"},
              {"public_body_id": 3, "official_website_url": None}]
    assert current_sites(bodies, validated) == {
        1: "https://new.ie/", 2: "https://manual.ie/", 3: "https://only.ie/"}
