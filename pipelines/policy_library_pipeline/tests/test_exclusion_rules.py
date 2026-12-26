import pytest

from steps.apply_exclusion_rules.process import apply_exclusion_rules


def _row(title="Some Plan", url="https://www.gov.ie/en/dept/publications/some-plan/",
         match_status="new"):
    return {"candidate_id": url, "title_as_listed": title, "url": url,
            "match_status": match_status}


def _page(body):
    return f"<html><body><main>{body}</main><footer>" \
           "<a href='/unrelated.pdf'>x</a></footer></body></html>".encode()


def _no_fetch(url):
    raise AssertionError(f"unexpected fetch of {url}")


def _rule(row):
    return (row["auto_exclusion"] or {}).get("rule")


@pytest.mark.parametrize("title", [
    "Clara Bog SAC – Determination on Screening for Appropriate Assessment",
    "Appropriate Assessment Screening Report",
    "Appropriate Assessment Determination: County Plan",
])
def test_appropriate_assessment_records_are_excluded_for_any_source(title):
    rows, errors = apply_exclusion_rules(
        [_row(title, "https://www.example.ie/publications/x/")], _no_fetch)
    assert _rule(rows[0]) == "appropriate_assessment"
    assert rows[0]["auto_exclusion"]["reason"]
    assert errors == []


@pytest.mark.parametrize("title", [
    "Guidance on Appropriate Assessment Screening",
    "Appropriate Assessment Guidelines for Planning Authorities",
    "National Screening Service Strategy",
])
def test_guidance_and_unrelated_screening_titles_are_kept(title):
    rows, _ = apply_exclusion_rules(
        [_row(title, "https://www.example.ie/publications/x/")], _no_fetch)
    assert rows[0]["auto_exclusion"] is None


def test_gov_ie_page_without_pdf_is_excluded_and_with_pdf_is_kept():
    pages = {
        "https://www.gov.ie/a/": _page("<a href='/news/'>News</a>"),
        "https://www.gov.ie/b/": _page("<a href='//assets.gov.ie/s/Plan.PDF?v=1'>Plan</a>"),
        "https://www.gov.ie/c/": _page("<a href='/data.xlsx'>Data</a>"),
    }
    rows, errors = apply_exclusion_rules([_row(url=u) for u in pages], pages.__getitem__)
    assert [_rule(r) for r in rows] == ["gov_ie_no_pdf", None, "gov_ie_no_pdf"]
    assert errors == []


@pytest.mark.parametrize("url", [
    "https://www.teagasc.ie/publications/outlook-2027/",
    "https://notgov.ie/page/",
    "http://www.pcs.agriculture.gov.ie/sud/",
    "https://assets.gov.ie/static/documents/plan.pdf",
    "https://www.gov.ie/files/plan.pdf",
])
def test_pdf_rule_only_opens_www_gov_ie_pages(url):
    rows, errors = apply_exclusion_rules([_row(url=url)], _no_fetch)
    assert rows[0]["auto_exclusion"] is None
    assert errors == []


def test_uncheckable_page_is_kept_and_logged():
    def fetch(url):
        if url.endswith("/down/"):
            raise OSError("503")
        return b"<html><body><p>Challenge page</p></body></html>"

    rows, errors = apply_exclusion_rules(
        [_row(url="https://www.gov.ie/down/"), _row(url="https://www.gov.ie/odd/")], fetch)
    assert [r["auto_exclusion"] for r in rows] == [None, None]
    assert [e["error_type"] for e in errors] == ["DocumentCheckFailed"] * 2
    assert errors[0]["context"]["url"] == "https://www.gov.ie/down/"


def test_rows_already_out_of_the_queue_are_not_checked():
    rows, _ = apply_exclusion_rules([_row(match_status="existing_document")], _no_fetch)
    assert rows[0]["auto_exclusion"] is None
