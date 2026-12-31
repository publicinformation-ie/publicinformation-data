import json
from pathlib import Path

import jsonschema
import pytest

from lib import apify_search
from steps.find_spc_pages.discovery import GENERAL_COMMITTEES, SPC_LANDING, make_record
from steps.find_spc_pages_search import process as search
from spc_page_helpers import (
    BODY, LANDING, NAME, OTHER, SECTION, SITE, TODAY, Site, html)

PIPELINE = Path(__file__).resolve().parents[1]
CRAWLED = make_record(OTHER, "https://www.meath.ie/spcs", SPC_LANDING, "SPCs", "crawl")


def crawl_error(error_type="SpcPageNotFound", bid=1):
    return {"step": "find_spc_pages", "error_type": error_type, "error_message": "crawl said no",
            "context": {"public_body_id": bid, "name": NAME}}


class Search:
    """A stub search returning the same result URLs for every query."""

    def __init__(self, *urls):
        self.urls, self.queries = urls, []

    def __call__(self, queries):
        self.queries.extend(queries)
        item = {"organicResults": [{"url": u} for u in self.urls]}
        return {q: item for q in queries}, len(queries)


def run(urls, pages, errors=None, **kwargs):
    stub, site = Search(*urls), Site(pages)
    records, found_errors, _ = search.run(
        [BODY], [], [crawl_error()] if errors is None else errors,
        search=stub, fetcher=site, today=TODAY, **kwargs)
    return records, found_errors, stub, site


def types(errors):
    return [e["error_type"] for e in errors]


def test_only_unresolved_councils_are_searched():
    stub = Search(SITE + "spcs")
    records, errors, paid = search.run(
        [OTHER, BODY], [CRAWLED], [crawl_error("SpcLinkUnreadable", 2), crawl_error()],
        search=stub, fetcher=Site({SITE + "spcs": LANDING}), today=TODAY)
    assert stub.queries == ['site:cork.ie "strategic policy committees"'] and paid == 1
    assert records[0] == CRAWLED and records[1]["source_method"] == "apify"
    assert errors == []
    schema = json.loads(
        (PIPELINE / "steps/find_spc_pages_search/output_schema.json").read_text())
    jsonschema.validate({"metadata": {}, "results": records}, schema)


def test_manual_record_passes_through_unchanged():
    manual = {**CRAWLED, "source_method": "manual", "overridden": True}
    stub = Search()
    assert search.run([OTHER], [manual], [], search=stub)[0] == [manual]
    assert stub.queries == []


def test_landing_page_is_preferred():
    records, _, _, _ = run([SITE + "c", SITE + "spcs"], {
        SITE + "c": html("Committees", SECTION), SITE + "spcs": LANDING})
    assert records[0]["spc_page_url"] == SITE + "spcs"
    records, _, _, _ = run([SITE + "c"], {SITE + "c": html("Committees", SECTION)})
    assert records[0]["page_type"] == GENERAL_COMMITTEES


def test_off_host_result():
    records, errors, _, site = run(["https://other.ie/spcs", "https://notcork.ie/spcs"], {})
    assert records == [] and types(errors) == ["OffHostResult"] and site.requested == []
    assert errors[0]["context"]["urls"] == ["https://other.ie/spcs", "https://notcork.ie/spcs"]
    _, errors, _, _ = run([SITE + "x"], {SITE + "x": ("https://other.ie/spcs", LANDING)})
    assert types(errors) == ["OffHostResult"]


def test_unreadable_result_gives_the_url_to_check():
    records, errors, _, _ = run([SITE + "spcs"], {SITE + "spcs": 403})
    assert records == [] and types(errors) == ["SpcPageUnverified"]
    assert errors[0]["context"]["url"] == SITE + "spcs"


def test_two_landing_pages_are_ambiguous():
    records, errors, _, _ = run([SITE + "a", SITE + "b"], {SITE + "a": LANDING, SITE + "b": LANDING})
    assert records == [] and types(errors) == ["AmbiguousSpcPage"]


def test_nothing_found_reads_five_results_and_no_documents():
    urls = [SITE + "spcs.pdf"] + [f"{SITE}p{i}" for i in range(8)]
    records, errors, _, site = run(urls, {u: html("Housing") for u in urls})
    assert records == [] and types(errors) == ["SpcPageNotFound"]
    assert site.requested == urls[1:6]
    assert "crawl said no" in errors[0]["error_message"]


def test_empty_response_is_not_found():
    stub = lambda queries: ({q: None for q in queries}, 1)
    _, errors, _ = search.run([BODY], [], [crawl_error()], search=stub, fetcher=Site({}))
    assert types(errors) == ["SpcPageNotFound"]


@pytest.mark.parametrize("error_type", ["AmbiguousSpcPage", "MissingWebsiteUrl"])
def test_outcomes_a_search_cannot_settle_are_carried_forward(error_type):
    records, errors, stub, _ = run([SITE + "spcs"], {SITE + "spcs": LANDING},
                                   [crawl_error(error_type)])
    assert records == [] and stub.queries == [] and types(errors) == [error_type]
    assert errors[0]["step"] == "find_spc_pages_search"


def test_council_never_crawled_is_not_paid_for():
    _, errors, stub, _ = run([], {}, [])
    assert stub.queries == [] and types(errors) == ["CrawlMissing"]


def test_earlier_search_record_is_kept_until_the_site_changes():
    earlier = make_record(BODY, SITE + "spcs", SPC_LANDING, "SPCs", "apify")
    records, _, stub, _ = run([], {}, existing=[earlier])
    assert records == [earlier] and stub.queries == []
    moved = {**earlier, "official_website_url": "https://old.ie/"}
    records, _, stub, _ = run([], {}, existing=[moved])
    assert records == [] and len(stub.queries) == 1


# --- cost control, through the real cached_search ---------------------------

@pytest.fixture
def step(tmp_path, monkeypatch):
    """Run main() in a temporary step folder with no real request possible."""
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    folder, crawl_folder = tmp_path / "search", tmp_path / "crawl"
    folder.mkdir(), crawl_folder.mkdir()
    (crawl_folder / "output.json").write_text(json.dumps({"results": [CRAWLED]}))
    (crawl_folder / "errors.json").write_text(json.dumps([crawl_error()]))
    (tmp_path / "bodies.json").write_text(json.dumps({"results": [BODY, OTHER]}))
    monkeypatch.setattr(search, "BODIES_PATH", tmp_path / "bodies.json")
    monkeypatch.setattr(search, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(search, "__file__", str(folder / "process.py"))
    monkeypatch.setattr(search, "confirm_results", lambda body, item, *a: (
        make_record(body, item["organicResults"][0]["url"], SPC_LANDING, "SPCs", "apify"), []))

    def main(*args):
        monkeypatch.setattr("sys.argv", [
            "x", "--input", str(crawl_folder / "output.json"),
            "--output", str(folder / "output.json"), *args])
        search.main()
        return (json.loads((folder / "output.json").read_text())["results"],
                json.loads((folder / "errors.json").read_text()))
    return main


def _paid(monkeypatch, budget):
    calls = []

    def raw(queries, api_token=None):
        calls.append(queries)
        return {q: {"organicResults": [{"url": SITE + "spcs"}]} for q in queries}
    monkeypatch.setattr(apify_search, "batch_search_raw", raw)
    monkeypatch.setattr(apify_search, "remaining_budget_usd", lambda: budget)
    return calls


def test_forced_rerun_is_free_and_needs_no_token(step, monkeypatch):
    calls = _paid(monkeypatch, 5.0)
    first = step()
    assert len(calls) == 1 and len(first[0]) == 2

    def no_budget_check():
        raise AssertionError("a cached run must not contact Apify")
    monkeypatch.setattr(apify_search, "remaining_budget_usd", no_budget_check)
    assert step("--force") == first
    assert len(calls) == 1


def test_scoped_run_keeps_other_councils(step, monkeypatch):
    calls = _paid(monkeypatch, 5.0)
    first = step()
    assert step("--public-body", "2") == first
    assert len(calls) == 1


def test_low_budget_stops_before_any_search(step, monkeypatch):
    calls = _paid(monkeypatch, 0.5)
    with pytest.raises(SystemExit, match="ApifyBudgetExceeded"):
        step()
    assert calls == []


def test_missing_token_is_named(step):
    with pytest.raises(SystemExit, match="APIFY_TOKEN"):
        step()


# --- pipeline wiring --------------------------------------------------------

def test_minutes_discovery_still_reads_the_local_authority_list():
    config = json.loads((PIPELINE / "pipeline.json").read_text())
    authorities = "/pipelines/minutes_pipeline/steps/find_local_authorities"
    assert config["steps"][:4] == [
        authorities, "find_spc_pages", "find_spc_pages_search", "find_spc_minutes_files"]
    assert config["input_steps"]["find_spc_minutes_files"] == authorities
    assert config["paid_steps"]["find_spc_pages_search"] == ["apify"]
