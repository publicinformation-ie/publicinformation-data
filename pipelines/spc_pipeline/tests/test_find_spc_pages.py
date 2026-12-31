import json
import re
from pathlib import Path

import jsonschema
import pytest
import requests

from lib import http_utils
from steps.find_spc_pages import process as crawl
from steps.find_spc_pages.discovery import (
    GENERAL_COMMITTEES, SPC_LANDING, OffSite, PageUnreadable, classify_page, load_page,
    on_own_site, page_key)
from spc_page_helpers import (
    BODY, LANDING, NAME, OTHER, SECTION, SITE, TODAY, Site, html, links)

STEP = Path(__file__).resolve().parents[1] / "steps" / "find_spc_pages"

def crawl_site(pages):
    site = Site(pages)
    record, errors = crawl.crawl_body(BODY, site, TODAY)
    return record, errors, site


def kind(page_html):
    return classify_page(page_html, NAME, TODAY).page_type


# --- confirmation -----------------------------------------------------------

@pytest.mark.parametrize("heading", [
    "Strategic Policy Committees", "Strategic Policy Committee Support",
    "Strategic Policy Committees (SPCs)", "Strategic Policy Groups and Committees (SPCs)",
    "Cork City Council's SPCs", "Strategic Policy Committees 2024-2029",
])
def test_landing_headings(heading):
    assert kind(html(heading)) == SPC_LANDING


@pytest.mark.parametrize("heading", [
    "Strategic Policy Committee Scheme", "SPC Climate Action Sub-Committee",
    "Draft Scheme for Strategic Policy Committees 2019-2024",
    # Sub-pages of a landing page, seen in Cavan and Leitrim.
    "SPC Meetings 2024-2029", "SPC Membership 2024-2029",
    "Local Community Development Committee", "Housing", "",
])
def test_other_headings_are_not_confirmed(heading):
    assert kind(html(heading, SECTION)) is None


def test_ended_term_is_rejected_with_the_reason():
    verdict = classify_page(html("Strategic Policy Committees 2019-2024"), NAME, TODAY)
    assert verdict.page_type is None
    assert "term that has ended (2019-2024)" in verdict.reason


def test_title_is_used_when_there_is_no_h1():
    page = "<title>Strategic Policy Committees | corkcity.ie</title><p>x</p>"
    assert kind(page) == SPC_LANDING


def test_generic_h1_needs_title_and_content_heading_to_agree():
    title = "Strategic Policy Committees - Cork City Council"
    verdict = classify_page(html("Committees", SECTION, title), NAME, TODAY)
    assert (verdict.page_type, verdict.heading) == (SPC_LANDING, "Strategic Policy Committees")
    assert kind(html("Your Council", "<p>Text</p>", title)) is None
    assert kind(html("Your Council", SECTION, "Your Council")) is None


@pytest.mark.parametrize("body", [
    SECTION,
    "<h3><a href='/x'>Strategic Policy Committees</a></h3><ul><li>Housing</li></ul>",
    "<button aria-expanded='false'>Strategic Policy Committee (SPC)</button><p>Six.</p>",
    "<ul><li>Housing SPC</li><li>Transport SPC</li></ul>",
    "<table><tr><td>Housing SPC</td></tr><tr><td>Transport SPC</td></tr></table>",
])
def test_general_page_with_spc_content(body):
    assert kind(html("Committees of Cork City Council", body)) == GENERAL_COMMITTEES


@pytest.mark.parametrize("body", [
    "<p>The work of the Strategic Policy Committees is linked by this group.</p>",
    "<nav><a href='/a'>Housing SPC</a><a href='/b'>Transport SPC</a></nav>",
    "<div class='main-menu'><li>Housing SPC</li><li>Transport SPC</li></div>",
    "<aside><h2>Strategic Policy Committees</h2><p>x</p></aside>",
    "<h2>Strategic Policy Committees</h2><h2>Audit Committee</h2><p>x</p>",
    "<ul><li>Housing SPC</li><li><a href='/h'>Housing SPC</a></li></ul>",
    "<ul><li>Housing SPC minutes</li><li>Transport SPC minutes</li></ul>",
])
def test_general_page_without_spc_content(body):
    assert kind(html("Policy groups and committees", body)) is None


def test_own_site():
    assert on_own_site("https://cork.ie/a", SITE)
    assert on_own_site("https://meetings.cork.ie/a", SITE)
    assert not on_own_site("https://notcork.ie/a", SITE)
    assert not on_own_site("https://cork.ie.example.com/a", SITE)


def test_same_page_under_two_addresses():
    assert len({page_key(u) for u in (
        "https://www.cork.ie/SPCs", "http://cork.ie/spcs/", "https://cork.ie/spcs#top")}) == 1
    assert page_key("https://cork.ie/a?id=1") != page_key("https://cork.ie/a?id=2")


def test_off_site_redirect():
    with pytest.raises(OffSite):
        load_page(SITE + "x", SITE, Site({SITE + "x": ("https://other.ie/x", html())}))


# --- unreadable pages -------------------------------------------------------

def _response(status, text="", headers=None):
    response = requests.Response()
    response.status_code, response._content, response.url = status, text.encode(), SITE
    response.headers.update({"Content-Type": "text/html", **(headers or {})})
    return response


@pytest.mark.parametrize("outcome", [
    _response(403), _response(404), _response(200, "<title>Just a moment...</title>"),
    _response(200, "%PDF", {"Content-Type": "application/pdf"}),
    requests.exceptions.SSLError("bad chain"),
])
def test_blocked_or_unreadable_homepage(monkeypatch, outcome):
    def request(*args, **kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    monkeypatch.setattr(http_utils.requests, "request", request)
    with pytest.raises(PageUnreadable):
        load_page(SITE, SITE)
    record, errors = crawl.crawl_body(BODY)
    assert record is None
    assert [e["error_type"] for e in errors] == ["HomepageFetchFailed"]


# --- crawl ------------------------------------------------------------------

SPC_LINK = ("/spcs", "Strategic Policy Committees")


def test_page_linked_from_the_homepage():
    record, errors, _ = crawl_site({SITE: html("Home", links(SPC_LINK)), SITE + "spcs": LANDING})
    assert errors == []
    assert record == {
        "public_body_id": 1, "name": NAME, "official_website_url": SITE,
        "spc_page_url": SITE + "spcs", "page_type": SPC_LANDING,
        "page_heading": "Strategic Policy Committees", "source_method": "crawl"}


def test_page_three_levels_down_is_preferred_to_the_general_page():
    record, errors, _ = crawl_site({
        SITE: html("Home", links(("/council", "Your Council"))),
        SITE + "council": html("Council", links(("/groups", "Committees and Groups"))),
        SITE + "groups": html("Committees and Groups", SECTION + links(SPC_LINK)),
        SITE + "spcs": LANDING})
    assert (record["spc_page_url"], record["page_type"], errors) == (
        SITE + "spcs", SPC_LANDING, [])


def test_nothing_is_read_below_level_three():
    names = ["a", "b", "c", "d"]
    pages = {SITE: html("Home", links(("/a", "Your Council")))}
    for name, below in zip(names, names[1:] + ["e"]):
        pages[SITE + name] = html(name, links((f"/{below}", "Your Council")))
    _, _, site = crawl_site(pages)
    assert site.requested == [SITE, SITE + "a", SITE + "b", SITE + "c"]


def test_general_page_alone():
    record, errors, _ = crawl_site({
        SITE: html("Home", links(("/committees", "Committees"))),
        SITE + "committees": html("Committees", SECTION)})
    assert (record["page_type"], errors) == (GENERAL_COMMITTEES, [])


def test_two_landing_pages_are_ambiguous():
    record, errors, _ = crawl_site({
        SITE: html("Home", links(SPC_LINK, ("/old", "SPCs"))),
        SITE + "spcs": LANDING, SITE + "old": html("SPCs")})
    assert record is None
    assert errors[0]["error_type"] == "AmbiguousSpcPage"
    assert set(errors[0]["context"]["urls"]) == {SITE + "spcs", SITE + "old"}


def test_two_links_redirecting_to_one_page_are_not_ambiguous():
    record, _, _ = crawl_site({
        SITE: html("Home", links(SPC_LINK, ("/old", "SPCs"))),
        SITE + "spcs": LANDING, SITE + "old": ("https://cork.ie/spcs/", LANDING)})
    assert record["spc_page_url"] == SITE + "spcs"


def test_page_limit():
    many = links(*[(f"/c{i}", f"Committee {i}") for i in range(50)])
    record, errors, site = crawl_site(
        {SITE: html("Home", many), **{f"{SITE}c{i}": html("x") for i in range(50)}})
    assert record is None and len(site.requested) == 30
    assert "limit of 30 pages was reached" in errors[0]["error_message"]


def test_large_menu_does_not_use_up_the_limit():
    menu = [(f"/your-council/service-{i}", f"Service {i}") for i in range(50)]
    menu += [(f"/m{i}", "Council") for i in range(50)]
    _, _, site = crawl_site({SITE: html("Home", links(*menu))})
    assert len(site.requested) == 11


def test_links_that_are_never_followed():
    _, errors, site = crawl_site({SITE: html("Home", links(
        ("/spc.pdf", "Strategic Policy Committees"), ("/ga/spcs", "SPCs"),
        ("/news/spcs", "SPCs"), ("https://other.ie/spcs", "SPCs")))})
    assert site.requested == [SITE]
    assert [e["error_type"] for e in errors] == ["SpcPageNotFound"]


def test_unreadable_spc_link_gives_no_record():
    record, errors, _ = crawl_site({SITE: html("Home", links(SPC_LINK)), SITE + "spcs": 403})
    assert record is None
    assert [e["error_type"] for e in errors] == ["SpcLinkUnreadable", "SpcPageNotFound"]


def test_ended_term_is_reported():
    _, errors, _ = crawl_site({SITE: html("Home", links(SPC_LINK)),
                               SITE + "spcs": html("SPCs 2019-2024")})
    assert "term that has ended" in errors[0]["error_message"]


def test_missing_website():
    record, errors = crawl.crawl_body({**BODY, "official_website_url": None}, Site({}))
    assert record is None and errors[0]["error_type"] == "MissingWebsiteUrl"


# --- overrides, reruns and output -------------------------------------------

OVERRIDE = {"public_body_id": 1, "spc_page_url": SITE + "manual", "page_type": SPC_LANDING,
            "source_method": "manual", "overridden": True}


def _load(tmp_path, *entries):
    path = tmp_path / "override.json"
    path.write_text(json.dumps(entries))
    return crawl.load_overrides(path, {1: BODY, 2: OTHER})


def test_override_makes_no_request(tmp_path):
    site = Site({})
    records, errors = crawl.run([BODY], _load(tmp_path, OVERRIDE), fetcher=site)
    assert site.requested == [] and errors == []
    assert records[0]["source_method"] == "manual" and records[0]["overridden"] is True
    _validate(records)


@pytest.mark.parametrize("change", [
    {"page_type": None}, {"public_body_id": 9}, {"source_method": "crawl"},
    {"overridden": False}, {"spc_page_url": "https://other.ie/x"}])
def test_bad_override_is_rejected(tmp_path, change):
    with pytest.raises(crawl.OverrideError):
        _load(tmp_path, {**OVERRIDE, **change})


def test_two_overrides_for_one_council_are_rejected(tmp_path):
    with pytest.raises(crawl.OverrideError):
        _load(tmp_path, OVERRIDE, OVERRIDE)


def _validate(records, step=STEP):
    schema = json.loads((step / "output_schema.json").read_text())
    jsonschema.validate({"metadata": {}, "results": records}, schema)


def _main(monkeypatch, tmp_path, *args):
    step = tmp_path / "step"
    step.mkdir(exist_ok=True)
    (step / "override.json").write_text("[]")
    (tmp_path / "in.json").write_text(json.dumps({"results": [BODY, OTHER]}))
    monkeypatch.setattr(crawl, "__file__", str(step / "process.py"))
    monkeypatch.setattr("sys.argv", ["x", "--input", str(tmp_path / "in.json"),
                                     "--output", str(step / "output.json"), *args])
    crawl.main()
    return (json.loads((step / "output.json").read_text())["results"],
            json.loads((step / "errors.json").read_text()))


def test_reruns_keep_force_and_scope(monkeypatch, tmp_path):
    calls = []

    def fake_crawl(body, fetcher=None, today=None):
        calls.append(body["public_body_id"])
        if body is BODY or body["public_body_id"] == 1:
            return crawl.make_record(body, SITE + "spcs", SPC_LANDING, "SPCs", "crawl"), []
        return None, [crawl.error("s", "SpcPageNotFound", f"try {len(calls)}",
                                  public_body_id=2, url="https://www.meath.ie/a/b")]
    monkeypatch.setattr(crawl, "crawl_body", fake_crawl)

    records, errors = _main(monkeypatch, tmp_path)
    _validate(records)
    assert sorted(calls) == [1, 2]
    assert errors[0]["context"]["url"] == "https://www.meath.ie/a/b"  # not cut to the domain

    calls.clear()
    assert _main(monkeypatch, tmp_path, "--public-body", "1") == (records, errors)
    assert calls == [1]

    calls.clear()
    _main(monkeypatch, tmp_path)
    assert calls == [2]  # the confirmed record is kept, the failure is retried

    calls.clear()
    _main(monkeypatch, tmp_path, "--force")
    assert sorted(calls) == [1, 2]


@pytest.mark.parametrize("step", ["find_spc_pages", "find_spc_pages_search"])
def test_readme_lists_every_error_type(step):
    folder = STEP.parent / step
    types = set(re.findall(r'error\(\s*STEP_NAME, "(\w+)"', (folder / "process.py").read_text()))
    assert types
    assert not {t for t in types if f"`{t}`" not in (folder / "README.md").read_text()}
