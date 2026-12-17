import json
from pathlib import Path

import pytest
import requests

from steps.check_companions import process as step
from steps.check_companions.process import (
    TIMEOUT_SECONDS, extract_document_links, fingerprint, process)

FIXTURE = Path(__file__).parent / "fixtures" / "check_companions" / "landing_page.html"
LANDING = ("https://www.gov.ie/en/department-of-climate-energy-and-the-environment/"
           "publications/climate-action-plan-20262027/")
PLAN_PDF = ("https://assets.gov.ie/static/documents/9ea4ee83/"
            "Climate_Action_Plan_2026-2027_Publication.pdf")
ANNEX_PDF = "https://assets.gov.ie/static/documents/0a1b2c3d/Annex_of_Actions_2026-2027.pdf"
T1 = "2026-12-17T09:00:00+00:00"
T2 = "2026-12-18T09:00:00+00:00"


# --- 2.1 pure functions ------------------------------------------------------

def test_extract_document_links_keeps_documents_absolute_and_drops_navigation():
    links = extract_document_links(FIXTURE.read_text(encoding="utf-8"), LANDING)
    assert links == sorted([
        PLAN_PDF,
        # Root-relative, upper-case extension, fragment dropped.
        "https://www.gov.ie/static/documents/abc123/Technical_Annex.PDF",
        # An assets.gov.ie document path with no extension.
        "https://assets.gov.ie/static/documents/def456/summary",
        # Page-relative .xlsx, query kept (it names the file version).
        LANDING + "data/Emissions_Workbook.xlsx?v=3",
    ])


def test_extract_document_links_deduplicates():
    html = f'<a href="{PLAN_PDF}">a</a><a href="{PLAN_PDF}#p=2">b</a>'
    assert extract_document_links(html, LANDING) == [PLAN_PDF]


@pytest.mark.parametrize("href", [
    "/en/", "#top", "mailto:x@example.ie", "https://www.example.org/news.html",
    "/en/collections/climate-action-plans/", "javascript:void(0)", "",
])
def test_extract_document_links_ignores_non_documents(href):
    assert extract_document_links(f'<a href="{href}">x</a>', LANDING) == []


@pytest.mark.parametrize("ext", [".pdf", ".xlsx", ".xls", ".docx", ".zip"])
def test_extract_document_links_recognises_each_document_extension(ext):
    assert extract_document_links(f'<a href="/f/file{ext}">x</a>', LANDING) == [
        f"https://www.gov.ie/f/file{ext}"]


def test_fingerprint_is_stable_for_the_same_set_in_a_different_order():
    a = fingerprint([PLAN_PDF, ANNEX_PDF])
    assert a == fingerprint([ANNEX_PDF, PLAN_PDF])
    assert len(a) == 64
    assert a != fingerprint([PLAN_PDF])


# --- 2.2 outcomes with a stubbed fetcher -----------------------------------

def _doc(slug="cap", status="pending", landing_url=LANDING, kind="annex-of-actions"):
    return {"doc_slug": slug, "companions": [{
        "kind": kind, "title": "Annex of Actions", "landing_url": landing_url,
        "status": status, "doc_slug": "the-annex" if status == "published" else None,
        "evidence": "(Actions in bold appear in the Annex)", "checked_on": "2026-12-17",
        "expected_fields": [],
    }]}


def _page(*links):
    return "<main>" + "".join(f'<a href="{u}">doc</a>' for u in links) + "</main>"


class Fetcher:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def _run(tmp_path, docs, fetcher, now, doc_slug=None):
    process(docs, tmp_path, tmp_path / "output.json", fetch_page=fetcher, now=now,
            doc_slug=doc_slug)
    out = json.loads((tmp_path / "output.json").read_text())["results"]
    errors = json.loads((tmp_path / "errors.json").read_text())
    return out, errors


def _only(out, slug="cap"):
    (record,) = [r for r in out if r["doc_slug"] == slug]
    (companion,) = record["companions"]
    return companion


def test_first_success_is_unchanged_and_stores_the_baseline(tmp_path):
    out, errors = _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    c = _only(out)
    assert c["check_outcome"] == "unchanged"
    assert c["links"] == [PLAN_PDF]
    assert c["fingerprint"] == fingerprint([PLAN_PDF])
    assert c["last_checked_at"] == T1
    assert c["last_success_at"] == T1
    assert c["new_links"] == []
    assert (c["kind"], c["landing_url"]) == ("annex-of-actions", LANDING)
    assert errors == []


def test_same_links_again_is_unchanged(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    out, errors = _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T2)
    c = _only(out)
    assert c["check_outcome"] == "unchanged"
    assert c["last_checked_at"] == T2
    assert errors == []


def test_an_added_link_is_changed_with_new_links_and_alerts(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    out, errors = _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF, ANNEX_PDF)), T2)
    c = _only(out)
    assert c["check_outcome"] == "changed"
    assert c["new_links"] == [ANNEX_PDF]
    assert c["links"] == sorted([PLAN_PDF, ANNEX_PDF])
    assert c["fingerprint"] == fingerprint([PLAN_PDF, ANNEX_PDF])
    assert c["last_success_at"] == T2
    (alert,) = errors
    assert alert["error_type"] == "CompanionLandingChanged"
    assert alert["context"]["doc_slug"] == "cap"
    assert alert["context"]["title"] == "Annex of Actions"
    assert alert["context"]["new_links"] == [ANNEX_PDF]
    assert "cap" in alert["error_message"] and ANNEX_PDF in alert["error_message"]


def test_a_removed_link_is_changed_with_no_new_links(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF, ANNEX_PDF)), T1)
    out, errors = _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T2)
    c = _only(out)
    assert c["check_outcome"] == "changed"
    assert c["new_links"] == []
    assert [e["error_type"] for e in errors] == ["CompanionLandingChanged"]


@pytest.mark.parametrize("failure", [
    requests.HTTPError("403 Client Error: Forbidden for url"),
    requests.Timeout("Read timed out. (read timeout=20)"),
    requests.ConnectionError("Failed to resolve 'www.gov.ie' (nodename nor servname provided)"),
])
def test_failures_are_unreachable_and_keep_the_baseline(tmp_path, failure):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    out, errors = _run(tmp_path, [_doc()], Fetcher(failure), T2)
    c = _only(out)
    assert c["check_outcome"] == "unreachable"
    assert c["fingerprint"] == fingerprint([PLAN_PDF])
    assert c["links"] == [PLAN_PDF]
    assert c["last_success_at"] == T1
    assert c["last_checked_at"] == T2
    assert c["new_links"] == []
    (info,) = errors
    assert info["error_type"] == "CompanionUnreachable"
    assert info["context"]["doc_slug"] == "cap"
    assert str(failure) in info["error_message"]


def test_unreachable_after_a_baseline_then_a_change_is_still_detected(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    _run(tmp_path, [_doc()], Fetcher(requests.HTTPError("403")), T2)
    out, _ = _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF, ANNEX_PDF)),
                  "2026-12-19T09:00:00+00:00")
    assert _only(out)["check_outcome"] == "changed"
    assert _only(out)["new_links"] == [ANNEX_PDF]


def test_first_check_unreachable_has_no_baseline(tmp_path):
    out, errors = _run(tmp_path, [_doc()], Fetcher(requests.HTTPError("403")), T1)
    c = _only(out)
    assert c["check_outcome"] == "unreachable"
    assert c["fingerprint"] is None
    assert c["links"] == []
    assert c["last_success_at"] is None
    assert c["last_checked_at"] == T1
    assert [e["error_type"] for e in errors] == ["CompanionUnreachable"]


def test_unreachable_after_a_change_does_not_repeat_the_alert(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF, ANNEX_PDF)), T2)
    _, errors = _run(tmp_path, [_doc()], Fetcher(requests.HTTPError("403")),
                     "2026-12-19T09:00:00+00:00")
    assert [e["error_type"] for e in errors] == ["CompanionUnreachable"]


def test_a_published_companion_is_not_fetched(tmp_path):
    fetcher = Fetcher(_page(PLAN_PDF))
    out, errors = _run(tmp_path, [_doc(status="published")], fetcher, T1)
    assert fetcher.calls == []
    assert out == []
    assert errors == []


def test_editing_the_landing_url_starts_a_new_baseline(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    other = "https://www.gov.ie/en/publication/other/"
    out, errors = _run(tmp_path, [_doc(landing_url=other)],
                       Fetcher(_page(PLAN_PDF, ANNEX_PDF)), T2)
    c = _only(out)
    assert c["landing_url"] == other
    assert c["check_outcome"] == "unchanged"
    assert c["last_success_at"] == T2
    assert errors == []


def test_documents_without_companions_write_no_record(tmp_path):
    fetcher = Fetcher(_page(PLAN_PDF))
    out, _ = _run(tmp_path, [{"doc_slug": "plain", "companions": None}], fetcher, T1)
    assert out == [] and fetcher.calls == []


def test_a_doc_scoped_run_keeps_other_documents_records(tmp_path):
    docs = [_doc("cap"), _doc("other")]
    _run(tmp_path, docs, Fetcher(_page(PLAN_PDF)), T1)
    fetcher = Fetcher(_page(PLAN_PDF))
    out, _ = _run(tmp_path, docs, fetcher, T2, doc_slug="cap")
    assert fetcher.calls == [LANDING]
    assert _only(out, "cap")["last_checked_at"] == T2
    assert _only(out, "other")["last_checked_at"] == T1


def test_records_are_dropped_when_a_document_loses_its_companions(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    out, _ = _run(tmp_path, [{"doc_slug": "cap", "companions": None}],
                  Fetcher(_page(PLAN_PDF)), T2)
    assert out == []


def test_a_check_never_edits_documents_yml(tmp_path, monkeypatch):
    import documents
    registry = Path(documents.DOCUMENTS_PATH)
    before = registry.read_bytes()
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF, ANNEX_PDF)), T2)
    assert registry.read_bytes() == before


# --- the real fetch seam -------------------------------------------------------

class _Response:
    def __init__(self, status, text="<html></html>"):
        self.status_code = status
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Client Error")


def test_fetch_page_makes_one_polite_request(monkeypatch):
    calls = []

    def fake_fetch(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return _Response(200, "<a href='/a.pdf'>a</a>")

    monkeypatch.setattr(step, "fetch", fake_fetch)
    assert step.fetch_page(LANDING) == "<a href='/a.pdf'>a</a>"
    ((method, url, kwargs),) = calls
    assert (method, url) == ("GET", LANDING)
    assert kwargs["timeout"] == TIMEOUT_SECONDS == 20
    agent = kwargs["headers"]["User-Agent"]
    assert "Mozilla" not in agent and "Chrome" not in agent and "Safari" not in agent


def test_fetch_page_raises_on_403_without_retrying(monkeypatch):
    calls = []

    def fake_fetch(method, url, **kwargs):
        calls.append(url)
        return _Response(403)

    monkeypatch.setattr(step, "fetch", fake_fetch)
    with pytest.raises(requests.HTTPError):
        step.fetch_page(LANDING)
    assert len(calls) == 1


# --- 2.4 registration -------------------------------------------------------------

def test_step_is_registered_to_run_on_every_invocation_before_publishing():
    config = json.loads((Path(__file__).parent.parent / "pipeline.json").read_text())
    steps = config["steps"]
    assert steps.index("check_companions") < steps.index("publish_bundles")
    assert steps.index("fetch_pdfs") < steps.index("check_companions")
    assert config["input_steps"]["check_companions"] == "fetch_pdfs"
    assert "check_companions" in config["always_run"]


# --- 2.5 README matches the output ----------------------------------------------

def test_readme_fields_match_a_produced_record(tmp_path):
    import re
    readme = (Path(__file__).parent.parent / "steps" / "check_companions"
              / "README.md").read_text(encoding="utf-8")
    table = re.search(r"\| Field \| Meaning \|\n\|---\|---\|\n(.*?)\n\n", readme, re.S).group(1)
    documented = {name for row in table.splitlines()
                  for name in re.findall(r"`([a-z_]+)`", row.split("|")[1])}
    example = json.loads(re.search(r"```json\n(.*?)```", readme, re.S).group(1))

    out, _ = _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    (record,) = out
    produced = set(record) | set(record["companions"][0])
    assert documented == produced
    assert set(example) == set(record)
    assert set(example["companions"][0]) == set(record["companions"][0])


def test_readme_alert_context_fields_match_a_produced_alert(tmp_path):
    _run(tmp_path, [_doc()], Fetcher(_page(PLAN_PDF)), T1)
    _, errors = _run(tmp_path, [_doc()], Fetcher(_page(ANNEX_PDF)), T2)
    (alert,) = errors
    assert set(alert["context"]) == {"doc_slug", "kind", "title", "landing_url",
                                     "new_links", "removed_links"}
    assert alert["context"]["removed_links"] == [PLAN_PDF]
