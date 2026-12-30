"""HTML disclosure logs: page discovery, change detection, page records and verification."""
import json
import re
from pathlib import Path

import pytest
import requests as req

from lib.file_utils import IncrementalWriter
from lib.html_log_tables import (
    linked_log_pages,
    load_pipeline_html_logs,
    log_table_text,
    normalise_page_url,
    page_cache_path,
)
from steps.find_disclosure_files.process import process as find_process
from steps.fingerprint_disclosure_pages.process import process as fingerprint
from steps.verify_disclosure_files.process import process as verify

FIXTURES = Path(__file__).parent / "fixtures" / "html_logs"
STEPS = Path(__file__).parent.parent / "steps"


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def entry(page_url, **extra):
    return {"action": "extract", "page_url": page_url, "identity": "content", **extra}


# 3.1 ---------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "http://dataprotection.ie/en/log#2022", "https://DataProtection.ie/en/log",
    "/en/log", "http://www.dataprotection.ie/en/log",
])
def test_scheme_www_and_fragment_give_one_url(url):
    page = "https://www.dataprotection.ie/en/index"
    assert normalise_page_url(url, page) == "https://www.dataprotection.ie/en/log"


def test_other_site_is_left_alone():
    assert normalise_page_url("http://other.ie/a#b", "https://www.a.ie/") == "http://other.ie/a"


@pytest.mark.parametrize("name,url", [
    ("dcu.html", "https://www.dcu.ie/foi/freedom-information-disclosure-logs"),
    ("gni.html", "https://www.gasnetworks.ie/about/model-publication-scheme/disclosure-log"),
])
def test_fragment_links_are_the_same_page(name, url):
    assert linked_log_pages(read(name), entry(url, year_page_pattern="disclosure-log|#")) == []


DPC_URL = ("https://www.dataprotection.ie/en/about/corporate-governance/"
           "freedom-information/freedom-information-disclosure-log")
CCPC_URL = ("https://www.ccpc.ie/about-us/corporate-information/governance/"
            "freedom-of-information")


def test_dpc_index_gives_9_pages_in_one_url_form():
    pages = linked_log_pages(read("dpc_index.html"),
                             entry(DPC_URL, year_page_pattern="freedom-information-disclosure-log[-/]20"))
    assert len(pages) == 9
    assert all(url.startswith("https://www.dataprotection.ie/en/") for url, _ in pages)


def test_ccpc_index_gives_11_pages():
    pages = linked_log_pages(read("ccpc_index.html"),
                             entry(CCPC_URL, year_page_pattern="/foi-disclosure-log-"))
    assert len(pages) == 11


def test_retired_page_is_not_followed():
    old = f"{CCPC_URL}/foi-disclosure-log-2016"
    pages = linked_log_pages(read("ccpc_index.html"), entry(
        CCPC_URL, year_page_pattern="/foi-disclosure-log-", retired_pages=[old]))
    assert len(pages) == 10 and old not in [url for url, _ in pages]


# 3.2 ---------------------------------------------------------------------

LOG = ("<table><tr><td>Ref No</td><td>Date Received</td><td>Description</td></tr>"
       "<tr><td>F1</td><td>01/02/2024</td><td>Minutes</td></tr>{extra}</table>")
NEW_ROW = "<tr><td>F2</td><td>02/02/2024</td><td>Invoices</td></tr>"
URL = "https://a.ie/log"
ITEM = {"public_body_id": 1, "name": "A", "disclosure_page_url": URL}
INPUT = {"results": [ITEM]}
LISTED = {1: entry(URL)}


def page(extra="", script="1"):
    return f"<html><script>var t={script};</script><body>{LOG.format(extra=extra)}</body></html>"


def hash_of(requests_mock, tmp_path, html, html_logs):
    requests_mock.get(URL, text=html)
    return fingerprint(INPUT, tmp_path, {}, html_logs=html_logs)[0][0]["page_hash"]


def test_table_text_ignores_scripts_and_unrelated_tables():
    other = "<table><tr><td>Supplier</td><td>Amount</td></tr></table>"
    assert log_table_text(page(script="1"), LISTED[1]) == log_table_text(other + page(script="2"), LISTED[1])
    assert log_table_text(page(), LISTED[1]) != log_table_text(page(NEW_ROW), LISTED[1])


def test_new_row_changes_the_hash_of_a_listed_body(requests_mock, tmp_path):
    before = hash_of(requests_mock, tmp_path, page(), LISTED)
    assert hash_of(requests_mock, tmp_path, page(script="2"), LISTED) == before
    assert hash_of(requests_mock, tmp_path, page(NEW_ROW), LISTED) != before


def test_hash_of_an_unlisted_body_is_unchanged(requests_mock, tmp_path):
    old = hash_of(requests_mock, tmp_path, page(), None)
    for html_logs in ({}, {1: {"action": "ignore", "reason": "x"}}, {2: entry(URL)}):
        assert hash_of(requests_mock, tmp_path, page(NEW_ROW), html_logs) == old


def test_listed_page_that_cannot_be_read_keeps_the_hash(requests_mock, tmp_path):
    requests_mock.get(URL, status_code=500, text="<html>error</html>")
    results, dirty = fingerprint(INPUT, tmp_path, {1: "sha256-old"}, html_logs=LISTED)
    assert results[0]["page_hash"] == "sha256-old" and dirty == set()
    assert len(json.loads((tmp_path / "errors.json").read_text())) == 1


YEARS = {1: entry(URL, year_page_pattern="/log-20")}
INDEX = '<html><body><a href="/log-2024">2024</a><a href="/log-2025">2025</a></body></html>'


def test_year_page_rows_are_in_the_hash_and_a_failed_year_page_is_logged(requests_mock, tmp_path):
    requests_mock.get("https://a.ie/log-2024", text=page())
    requests_mock.get("https://a.ie/log-2025", text=page())
    before = hash_of(requests_mock, tmp_path, INDEX, YEARS)
    requests_mock.get("https://a.ie/log-2025", text=page(NEW_ROW))
    assert hash_of(requests_mock, tmp_path, INDEX, YEARS) != before
    requests_mock.get("https://a.ie/log-2025", status_code=404)
    hash_of(requests_mock, tmp_path, INDEX, YEARS)
    errors = json.loads((tmp_path / "errors.json").read_text())
    assert errors[-1]["context"]["page_url"] == "https://a.ie/log-2025"


# 3.3 ---------------------------------------------------------------------

def find(requests_mock, tmp_path, make_writer, html_logs, previous=(), items=(ITEM,)):
    writer = make_writer("find_disclosure_files")
    find_process({"results": list(items)}, tmp_path, writer, html_logs=html_logs,
                 previous=list(previous), cache_dir=tmp_path / "cache")
    writer.finalize()  # errors.json is complete only now
    errors = json.loads((tmp_path / "errors.json").read_text())
    return writer.results, [e["error_type"] for e in errors]


def record(url, text=""):
    return {"public_body_id": 1, "name": "A", "disclosure_page_url": URL,
            "file_url": url, "file_type": "html", "link_text": text}


def test_listed_page_is_one_record_and_is_cached(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=page())
    results, errors = find(requests_mock, tmp_path, make_writer, LISTED)
    assert results == [record(URL)] and errors == []
    assert page_cache_path(tmp_path / "cache", URL).read_text(encoding="utf-8") == page()
    assert requests_mock.call_count == 1


def test_page_record_passes_the_output_schema(requests_mock, tmp_path, make_writer):
    jsonschema = pytest.importorskip("jsonschema")
    for step, extra in (("find_disclosure_files", {}),
                        ("verify_disclosure_files", {"verification_status": "verified",
                                                     "verification_signal": "html_listed"})):
        schema = json.loads((STEPS / step / "output_schema.json").read_text())
        jsonschema.validate({**record(URL), **extra}, schema["properties"]["results"]["items"])


@pytest.mark.parametrize("response", [
    {"exc": req.exceptions.ConnectionError("down")},
    {"status_code": 503, "text": "<html>down</html>"},
    {"text": "%PDF", "headers": {"Content-Type": "application/pdf"}},
    {"text": ""},
])
def test_failed_fetch_keeps_the_record_and_the_cached_copy(requests_mock, tmp_path, make_writer, response):
    cached = page_cache_path(tmp_path / "cache", URL)
    cached.parent.mkdir(parents=True)
    cached.write_text("earlier")
    requests_mock.get(URL, **response)
    results, errors = find(requests_mock, tmp_path, make_writer, LISTED, [record(URL)])
    assert results == [record(URL)] and errors
    assert cached.read_text() == "earlier"


def test_year_pages_are_records_and_the_index_is_not(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=INDEX)
    requests_mock.get("https://a.ie/log-2024", text=page())
    requests_mock.get("https://a.ie/log-2025", text=page())
    results, errors = find(requests_mock, tmp_path, make_writer, YEARS)
    assert results == [record("https://a.ie/log-2024", "2024"), record("https://a.ie/log-2025", "2025")]
    assert errors == []


def test_year_page_no_longer_linked_is_kept(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=INDEX)
    requests_mock.get("https://a.ie/log-2024", text=page())
    requests_mock.get("https://a.ie/log-2025", text=page())
    old = record("https://a.ie/log-2019", "2019")
    results, errors = find(requests_mock, tmp_path, make_writer, YEARS, [old])
    assert old in results and len(results) == 3
    assert errors == ["HtmlLogPageMissing"]


def test_year_page_that_cannot_be_fetched_is_kept(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=INDEX)
    requests_mock.get("https://a.ie/log-2024", text=page())
    requests_mock.get("https://a.ie/log-2025", status_code=404)
    old = record("https://a.ie/log-2025", "2025")
    results, errors = find(requests_mock, tmp_path, make_writer, YEARS, [old])
    assert old in results and len(results) == 2 and len(errors) == 1
    # Never read before: nothing to keep
    assert find(requests_mock, tmp_path, make_writer, YEARS)[0] == [record("https://a.ie/log-2024", "2024")]


def test_start_page_failure_keeps_every_year_page(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, exc=req.exceptions.ConnectionError("down"))
    old = [record("https://a.ie/log-2024", "2024")]
    results, errors = find(requests_mock, tmp_path, make_writer, YEARS, old)
    assert results == old and errors


def test_retired_page_is_dropped(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=page())
    html_logs = {1: entry(URL, retired_pages=["https://a.ie/old"])}
    results, errors = find(requests_mock, tmp_path, make_writer, html_logs,
                           [record("https://a.ie/old")])
    assert results == [record(URL)] and errors == []


def test_previous_records_of_an_unlisted_body_are_not_kept(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=page())
    results, _ = find(requests_mock, tmp_path, make_writer, {1: {"action": "ignore", "reason": "x"}},
                      [record(URL)])
    assert results == []


def test_main_keeps_a_missing_page_when_forced(requests_mock, tmp_path, monkeypatch):
    """The previous output is read before the writer evicts or ignores it."""
    import steps.find_disclosure_files.process as step
    steps = tmp_path / "steps"
    for name in ("find_disclosure_files", "find_disclosure_pages", "find_public_bodies"):
        (steps / name).mkdir(parents=True)
    (steps / "find_public_bodies" / "output.json").write_text(
        json.dumps({"public_bodies": [{"public_body_id": 1}]}))
    (steps / "find_disclosure_files" / "html_logs.json").write_text(json.dumps({"1": YEARS[1]}))
    source = steps / "find_disclosure_pages" / "output.json"
    source.write_text(json.dumps(INPUT))
    output = steps / "find_disclosure_files" / "output.json"
    old = record("https://a.ie/log-2019", "2019")
    output.write_text(json.dumps({"results": [old]}))
    requests_mock.get(URL, text="<html></html>")
    monkeypatch.setattr(step, "__file__", str(steps / "find_disclosure_files" / "process.py"))
    monkeypatch.setattr("sys.argv", ["x", "--input", str(source), "--output", str(output), "--force"])
    step.main()
    assert json.loads(output.read_text())["results"] == [old]


def test_committed_list_loads_for_the_steps():
    assert isinstance(load_pipeline_html_logs(STEPS), dict)


# A failed page is read again on the next ordinary run ---------------------

def ordinary_run(tmp_path, html_logs, items):
    """find_disclosure_files as the runner runs it: not forced, after fingerprint."""
    steps = tmp_path / "steps"
    output = steps / "find" / "output.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    previous = json.loads(output.read_text())["results"] if output.exists() else []
    writer = IncrementalWriter(output, "find_disclosure_files",
                               upstream_dirty_path=steps / "fingerprint" / "dirty_ids.json")
    find_process({"results": items}, output.parent, writer, html_logs=html_logs,
                 previous=previous, cache_dir=tmp_path / "cache")
    writer.finalize()
    errors = json.loads((output.parent / "errors.json").read_text())
    pending = json.loads((steps / "fingerprint" / "dirty_ids.json").read_text())
    return writer.results, [e["context"]["public_body_id"] for e in errors], pending


@pytest.mark.parametrize("failing", [URL, "https://a.ie/log-2025"])
def test_listed_body_with_a_failed_page_stays_pending_until_read(requests_mock, tmp_path, failing):
    other = {"public_body_id": 2, "name": "B", "disclosure_page_url": "https://b.ie/"}
    dirty = tmp_path / "steps" / "fingerprint" / "dirty_ids.json"
    dirty.parent.mkdir(parents=True)
    dirty.write_text("[1, 2]")
    requests_mock.get(URL, text=INDEX)
    requests_mock.get("https://a.ie/log-2024", text=page())
    requests_mock.get("https://a.ie/log-2025", text=page())
    requests_mock.get("https://b.ie/", status_code=500)
    requests_mock.get(failing, status_code=500)

    for _ in range(2):
        results, errors, pending = ordinary_run(tmp_path, YEARS, [ITEM, other])
        assert pending == [1, 2] and 1 in errors

    # A scoped run of another body keeps the error
    ordinary_run(tmp_path, YEARS, [other])
    assert 1 in [e["context"]["public_body_id"] for e in
                 json.loads((tmp_path / "steps" / "find" / "errors.json").read_text())]

    requests_mock.get(URL, text=INDEX)
    requests_mock.get("https://a.ie/log-2025", text=page())
    results, errors, pending = ordinary_run(tmp_path, YEARS, [ITEM, other])
    assert pending == [2] and errors == [2]  # B still cannot be read
    assert [r["file_url"] for r in results] == ["https://a.ie/log-2024", "https://a.ie/log-2025"]


# 3.4 ---------------------------------------------------------------------

def candidates(tmp_path):
    return json.loads((tmp_path / "html_candidates.json").read_text())


def test_unlisted_log_page_is_a_candidate_without_a_file_record(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=page())
    results, _ = find(requests_mock, tmp_path, make_writer, {})
    assert results == []
    assert candidates(tmp_path) == [{"public_body_id": 1, "name": "A", "url": URL, "tables": 1}]
    assert requests_mock.call_count == 1


def test_ignored_body_is_not_a_candidate(requests_mock, tmp_path, make_writer):
    requests_mock.get(URL, text=page())
    find(requests_mock, tmp_path, make_writer, {1: {"action": "ignore", "reason": "x"}})
    assert candidates(tmp_path) == []


def test_candidates_of_bodies_not_read_again_are_kept(requests_mock, tmp_path, make_writer):
    other = {"public_body_id": 2, "name": "B", "url": "https://b.ie/", "tables": 1}
    stale = {"public_body_id": 1, "name": "A", "url": URL, "tables": 1}
    (tmp_path / "html_candidates.json").write_text(json.dumps([stale, other]))
    requests_mock.get(URL, text="<html></html>")
    find(requests_mock, tmp_path, make_writer, {})
    assert candidates(tmp_path) == [other]


class Crash(Exception):
    pass


def crash_after_first_append(tmp_path, html_logs, items, monkeypatch):
    """An ordinary run that stops once the first body is saved."""
    real = IncrementalWriter.append

    def append(self, records):
        real(self, records)
        raise Crash

    with monkeypatch.context() as patch:
        patch.setattr(IncrementalWriter, "append", append)
        with pytest.raises(Crash):
            ordinary_run(tmp_path, html_logs, items)


def test_candidate_found_before_a_crash_is_kept(requests_mock, tmp_path, monkeypatch):
    dirty = tmp_path / "steps" / "fingerprint" / "dirty_ids.json"
    dirty.parent.mkdir(parents=True)
    dirty.write_text("[]")
    # The start page links a file, so the body has a record and is not read again
    requests_mock.get(URL, text=page() + '<a href="/foi-log.pdf">FOI log</a>')
    crash_after_first_append(tmp_path, {}, [ITEM], monkeypatch)
    ordinary_run(tmp_path, {}, [ITEM])
    assert requests_mock.call_count == 1
    assert [c["public_body_id"] for c in candidates(tmp_path / "steps" / "find")] == [1]


def test_failed_page_is_still_pending_after_a_crash(requests_mock, tmp_path, monkeypatch):
    dirty = tmp_path / "steps" / "fingerprint" / "dirty_ids.json"
    dirty.parent.mkdir(parents=True)
    dirty.write_text("[1]")
    requests_mock.get(URL, text=INDEX)
    requests_mock.get("https://a.ie/log-2024", text=page())
    requests_mock.get("https://a.ie/log-2025", status_code=500)
    crash_after_first_append(tmp_path, YEARS, [ITEM], monkeypatch)
    calls = requests_mock.call_count
    _, errors, pending = ordinary_run(tmp_path, YEARS, [ITEM])
    assert requests_mock.call_count == calls  # resumed, not read again
    assert pending == [1] and errors == [1]

    requests_mock.get("https://a.ie/log-2025", text=page())
    results, errors, pending = ordinary_run(tmp_path, YEARS, [ITEM])
    assert pending == [] and errors == [] and len(results) == 2


# 3.6 ---------------------------------------------------------------------

SHEET = "https://a.ie/foi-log.xlsx"


def linked(url=SHEET):
    return {**record(url), "file_type": "xlsx"}


class Writer:
    def __init__(self):
        self.results, self.processed_keys, self.dirty_body_ids = [], set(), set()

    def is_processed(self, key):
        return key in self.processed_keys

    def append(self, items):
        self.results.extend(items)


def run_verify(tmp_path, items, html_logs, previous=()):
    writer = Writer()
    verify({"results": items}, tmp_path, writer, html_logs=html_logs, previous=list(previous))
    status = {r["file_url"]: (r["verification_status"], r["verification_signal"]) for r in writer.results}
    errors = json.loads((tmp_path / "errors.json").read_text())
    return status, [e["error_type"] for e in errors]


def test_listed_page_is_verified_without_a_download(requests_mock, tmp_path):
    status, errors = run_verify(tmp_path, [record(URL)], LISTED)
    assert status == {URL: ("verified", "html_listed")} and errors == []
    assert requests_mock.call_count == 0


def test_new_linked_file_of_a_listed_body_is_not_extracted(requests_mock, tmp_path):
    status, errors = run_verify(tmp_path, [record(URL), linked()], LISTED)
    assert status[SHEET] == ("unverified", "html_log_listed")
    assert errors == ["HtmlLogLinkedFile"] and requests_mock.call_count == 0


def test_rejected_linked_file_stays_rejected(requests_mock, tmp_path):
    before = {**linked(), "verification_status": "rejected", "verification_signal": None}
    status, errors = run_verify(tmp_path, [linked()], LISTED, [before])
    assert status[SHEET] == ("rejected", None) and errors == []


def test_linked_file_allowed_by_the_list_is_verified_as_usual(requests_mock, tmp_path):
    requests_mock.get(SHEET, content=b"not a workbook")
    status, _ = run_verify(tmp_path, [linked()], {1: entry(URL, linked_files="extract")})
    assert status[SHEET][1] != "html_log_listed" and requests_mock.call_count == 1


def test_page_record_of_a_body_no_longer_listed_is_not_extracted(requests_mock, tmp_path):
    status, errors = run_verify(tmp_path, [record(URL)], {})
    assert status[URL] == ("unverified", "html_log_not_listed")
    assert errors == ["HtmlLogNotListed"] and requests_mock.call_count == 0


def test_listed_body_keeps_linked_files_when_start_page_cannot_be_read(
        requests_mock, tmp_path, make_writer):
    linked_file = {**record("https://a.ie/q1.pdf", "Q1"), "file_type": "pdf"}
    requests_mock.get(URL, status_code=500)
    results, errors = find(requests_mock, tmp_path, make_writer, LISTED,
                           [record(URL), linked_file])
    assert results == [record(URL), linked_file] and len(errors) == 1
