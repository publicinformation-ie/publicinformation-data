"""scripts/check_foi_coverage.py. No network: every fetch is faked."""
import json

import pytest

import check_foi_coverage as cov
from lib.http_utils import BotChallengeError

PAGE = "https://x.ie/foi/log"
FILLER = "<p>" + "Freedom of information disclosure log page. " * 10 + "</p>"


class Response:
    def __init__(self, text="", status=200, content_type="text/html; charset=utf-8", content=None):
        self.status_code = status
        self.headers = {"Content-Type": content_type}
        self.content = text.encode() if content is None else content
        self.text = text
        self.ok = status < 400


def fake_fetch(pages):
    calls = []

    def fetch(method, url, **kwargs):
        calls.append(url)
        value = pages.get(url, Response("gone", status=404))
        if isinstance(value, list):
            value = value.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    fetch.calls = calls
    return fetch


def html(*links):
    return FILLER + "".join(f'<a href="{href}">{text}</a>' for href, text in links)


def log(url, rows=1, dates=(), status="verified", text=""):
    return {"file_url": url, "link_text": text, "status": status, "rows": rows,
            "row_dates": list(dates)}


def body(*files, row_dates=None, **extra):
    dates = [d for f in files for d in f["row_dates"]] if row_dates is None else row_dates
    return {"id": 1, "name": "Body", "page_url": PAGE, "files": list(files), "row_dates": dates,
            "known": {cov.url_key(f["file_url"]) for f in files}, **extra}


def read(b, html_text, **pages):
    fetch = fake_fetch({PAGE: Response(html_text), **pages})
    return cov.read_bodies([b], fetch=fetch)[b["id"]]


def check(b, html_text):
    return cov.classify(b, read(b, html_text), 2026)


OLD = "https://x.ie/f/foi-log-Q4-2025.pdf"
NEW = "https://x.ie/f/foi-log-Q1-2026.pdf"


def test_new_link_is_unprocessed():
    b = body(log(OLD), manual=True)
    result = check(b, html((OLD, "Q4 2025"), (NEW, "Q1 2026")))
    assert result["state"] == "unprocessed"
    assert result["new_links"] == [NEW]


def test_bot_page_is_unreadable():
    b = body(log(OLD))
    fetch = fake_fetch({PAGE: BotChallengeError("Cloudflare")})
    result = cov.classify(b, cov.read_bodies([b], fetch=fetch)[1], 2026)
    assert result["state"] == "unreadable"
    assert fetch.calls == [PAGE, PAGE]  # one retry


def test_page_without_links_is_not_nothing_new():
    assert check(body(log(OLD)), FILLER)["state"] == "unconfirmed"


def test_empty_shell_is_unreadable():
    assert check(body(log(OLD)), "<div id=app></div>")["state"] == "unreadable"


def test_log_in_unread_format_is_reported():
    csv = "https://x.ie/f/Disclosure-Log-2026.csv"
    result = check(body(log(OLD)), html((OLD, ""), (csv, "Download")))
    assert result["state"] == "unprocessed"
    assert result["unsupported_links"] == [csv]


def test_unrelated_unread_format_is_ignored():
    result = check(body(log(OLD)), html((OLD, ""), ("https://x.ie/f/budget.csv", "Budget")))
    assert result["state"] == "nothing_new"


def test_unread_format_with_a_read_copy_of_the_period_is_ignored():
    csv = "https://x.ie/f/Disclosure-Log-Q4-2025.csv"
    result = check(body(log(OLD)), html((OLD, ""), (csv, "")))
    assert result["state"] == "nothing_new"


def test_2026_log_with_late_2025_requests_is_published():
    b = body(log(NEW, dates=["2025-12-03"]))
    result = check(b, html((NEW, "")))
    assert result["state"] == "published"
    assert result["newest_period"] == "2026-Q1"


def test_known_log_with_no_rows_fails():
    result = check(body(log(NEW, rows=0)), html((NEW, "")))
    assert result["state"] == "failed_files"


def test_all_known_is_nothing_new():
    b = body(log(OLD, dates=["2025-11-01"]),
             log("https://x.ie/f/foi-log-Q3-2025.pdf"))
    result = check(b, html((OLD, ""), ("/f/foi-log-Q3-2025.pdf", "")))
    assert result["state"] == "nothing_new"
    assert result["newest_period"] == "2025-Q4"


def test_rejected_and_excluded_files_are_not_failures():
    rejected = "https://x.ie/f/policy.pdf"
    excluded = "https://x.ie/f/form-x.pdf"
    b = body(log(OLD), log(rejected, rows=0, status="rejected"))
    b["known"] |= {cov.url_key(excluded)}
    assert check(b, html((OLD, ""), (rejected, ""), (excluded, "")))["state"] == "nothing_new"


def test_rejected_2026_log_is_not_nothing_new():
    b = body(log(OLD), log(NEW, rows=0, status="rejected"))
    assert check(b, html((OLD, ""), (NEW, "")))["state"] == "unconfirmed"


def test_page_that_links_none_of_our_logs_is_unconfirmed():
    policy = "https://x.ie/f/policy.pdf"
    b = body(log(OLD), log(policy, rows=0, status="rejected"))
    assert check(b, html((policy, "")))["state"] == "unconfirmed"


def test_undeterminable_period_is_unconfirmed():
    url = "https://x.ie/f/log.pdf"
    result = check(body(log(url)), html((url, "View")))
    assert result["state"] == "unconfirmed"
    assert result["newest_period"] is None


def test_newest_period_falls_back_to_row_dates():
    url = "https://x.ie/f/September_checks_02-12-26.pdf"
    result = check(body(log(url, dates=["2026-09-01"])), html((url, "View")))
    assert (result["state"], result["newest_period"]) == ("published", "2026-09")


def test_no_page():
    b = body(page_url=None) if False else {**body(), "page_url": None}
    page = cov.read_bodies([b], fetch=fake_fetch({}))[1]
    assert cov.classify(b, page, 2026)["state"] == "no_page"


def test_failed_year_page_is_unreadable():
    b = body(log(OLD))
    year = "https://x.ie/foi/2026"
    page = read(b, html((OLD, ""), (year, "2026")), **{year: TimeoutError("slow")})
    assert cov.classify(b, page, 2026)["state"] == "unreadable"


def test_dead_year_link_is_not_unreadable_and_year_page_links_are_seen():
    b = body(log(OLD))
    year = "https://x.ie/foi/2026"
    page = read(b, html((OLD, ""), (year, "2026"), ("/gone", "2024")),
                **{year: Response(html((NEW, "")))})
    result = cov.classify(b, page, 2026)
    assert result["state"] == "unprocessed"
    assert result["new_links"] == [NEW]


def test_url_key_ignores_scheme_www_and_double_slashes():
    assert cov.url_key("http://www.x.ie/a//b%20c.pdf#p") == cov.url_key("https://x.ie/a/b c.pdf")
    assert cov.url_key("https://x.ie/a.pdf?id=1") != cov.url_key("https://x.ie/a.pdf?id=2")


TABLE = ("<table><tr><th>Reference</th><th>Date Received</th><th>Request Description</th></tr>"
         "{}</table>")


def table(n):
    return TABLE.format("".join(
        f"<tr><td>{i}</td><td>0{i}/02/2026</td><td>Records {i}</td></tr>" for i in range(1, n + 1)))


def html_body(rows):
    entry = {"action": "extract", "page_url": PAGE, "identity": "reference"}
    return body(log(PAGE, rows=rows, dates=["2026-02-01"]), html_entry=entry,
                html_rows={cov.url_key(PAGE): rows})


def test_html_log_without_file_links_is_published():
    assert check(html_body(2), FILLER + table(2))["state"] == "published"


def test_html_log_with_more_rows_than_we_read_is_unprocessed():
    result = check(html_body(2), FILLER + table(3))
    assert result["state"] == "unprocessed"
    assert result["new_links"] == [PAGE]


def test_unlisted_table_log_is_unprocessed():
    result = check(body(log(OLD)), html((OLD, "")) + table(2))
    assert result["state"] == "unprocessed"
    assert result["unsupported_links"] == [PAGE]


def claim(finding="no_log_online", quote="We publish no log", **extra):
    return {"public_body_id": 1, "finding": finding, "evidence_url": "https://x.ie/about",
            "evidence_quote": quote, "files": [], **extra}


def verify(c, **pages):
    about = Response("<p>We   publish <b>no</b> log &amp; nothing</p><script>hidden</script>")
    return cov.verify_claim(c, fake_fetch({"https://x.ie/about": about, **pages}))


def test_claim_quote_is_checked_on_visible_text():
    assert verify(claim(quote="we publish no LOG & nothing"))["verified"]
    assert not verify(claim(quote="hidden"))["verified"]
    assert not verify(claim(quote="  "))["verified"]


def test_claim_file_must_download_and_not_be_html():
    c = claim("log_found", files=[{"file_url": NEW}])
    pdf = Response(content=b"%PDF-1.4", content_type="application/pdf")
    assert verify(c, **{NEW: pdf})["verified"]
    assert not verify(c, **{NEW: Response("<html></html>")})["verified"]
    assert not verify(c)["verified"]
    assert not verify(claim("log_found"))["verified"]


def result(state):
    return {"state": state, "new_links": [], "unsupported_links": [], "newest_period": None,
            "failed_files": [], "older_failed": [],
            "reason": "live"}


def apply(c, live, verified=True, b=None):
    return cov.apply_claim(result(live), c, {"verified": verified, "problem": "bad"},
                           b or body(), 2026)


def test_verified_claim_gives_its_state():
    assert apply(claim(), "unconfirmed")["state"] == "no_log_online"
    assert apply(claim("nothing_new"), "unreadable")["state"] == "nothing_new"


def test_claim_never_overrides_unprocessed_or_failed():
    assert apply(claim(), "unprocessed")["state"] == "unprocessed"
    assert apply(claim("nothing_new"), "failed_files")["state"] == "failed_files"


def test_log_found_with_missing_files_is_unprocessed():
    c = claim("log_found", files=[{"file_url": NEW}])
    out = apply(c, "no_page")
    assert (out["state"], out["new_links"]) == ("unprocessed", [NEW])


def test_log_found_with_all_files_in_our_data():
    c = claim("log_found", files=[{"file_url": NEW}])
    assert apply(c, "unreadable", b=body(log(NEW, dates=["2026-01-05"])))["state"] == "published"


@pytest.mark.parametrize("finding, verified", [
    ("blocked", True), ("unsure", True), ("no_log_online", False),
])
def test_blocked_unsure_and_failed_claims_need_the_user(finding, verified):
    assert apply(claim(finding), "unconfirmed", verified)["state"] == "needs_user"


def test_nothing_new_claim_naming_the_year_needs_the_user():
    c = claim("nothing_new", newest_period="2026-Q1")
    assert apply(c, "unconfirmed")["state"] == "needs_user"


def test_load_claims_file_and_directory(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps([claim()]))
    assert cov.load_claims([tmp_path]) == {1: claim()}
    (tmp_path / "b.json").write_text(json.dumps([claim("made_up")]))
    with pytest.raises(ValueError):
        cov.load_claims([tmp_path])


@pytest.mark.parametrize("states, code", [
    (["published", "nothing_new", "no_log_online"], 0),
    (["published", "needs_user"], 1),
    (["unconfirmed"], 1),
])
def test_ledger_and_exit_code(tmp_path, states, code):
    records = [{"id": i, "name": f"B|{i}", "page_url": PAGE, "checked_at": "2026-12-29",
                "claim": None, **result(s)} for i, s in enumerate(states)]
    assert cov.write_ledger(records, tmp_path, 2026) == code
    assert len(json.loads((tmp_path / "ledger.json").read_text())["bodies"]) == len(states)
    assert f"| {states[0]} | 1 |" in (tmp_path / "ledger.md").read_text()


def test_html_table_naming_the_year_without_dated_rows_is_not_nothing_new():
    entry = {"action": "extract", "page_url": PAGE, "identity": "reference"}
    b = body(log(PAGE, rows=2, dates=["2024-03-01"]), html_entry=entry,
             html_rows={cov.url_key(PAGE): 2})
    undated = TABLE.format(
        "<tr><td>FOI_2026_001</td><td></td><td>Records</td></tr>"
        "<tr><td>FOI_2024_001</td><td>01/03/2024</td><td>Other</td></tr>")
    result = check(b, FILLER + undated)
    assert result["state"] == "unconfirmed"
    assert "2026" in result["reason"]


def test_newest_log_without_a_date_in_its_name_is_not_nothing_new():
    url = "https://x.ie/f/FOI-Disclosure-Log.pdf"
    result = check(body(log(url, dates=["2025-02-01"]), log(OLD.replace("2025", "2024"))),
                   html((url, ""), (OLD.replace("2025", "2024"), "")))
    assert result["state"] == "unconfirmed"
    assert "updated in place" in result["reason"]


def test_older_undated_file_beside_a_newer_labelled_log_is_nothing_new():
    url = "https://x.ie/f/archive.pdf"
    result = check(body(log(OLD), log(url, dates=["2023-02-01"])), html((OLD, ""), (url, "")))
    assert result["state"] == "nothing_new"


def test_a_format_the_pipeline_starts_reading_becomes_a_new_link(monkeypatch):
    monkeypatch.setitem(cov.FILE_EXTENSIONS, ".docx", "docx")
    doc = "https://x.ie/f/Disclosure-Log-2026.docx"
    result = check(body(log(OLD)), html((OLD, ""), (doc, "2026")))
    assert (result["state"], result["new_links"], result["unsupported_links"]) == (
        "unprocessed", [doc], [])


def test_an_html_log_that_cannot_be_checked_is_unreadable():
    entry = {"action": "extract", "page_url": PAGE, "identity": "reference"}
    year_page = "https://x.ie/foi/log-2025"
    b = body(log(OLD), log(year_page, rows=1, dates=["2025-01-01"]), html_entry=entry,
             html_rows={cov.url_key(year_page): 1}, html_pages=[year_page])
    page = read(b, html((OLD, "")), **{year_page: TimeoutError("slow")})
    assert cov.classify(b, page, 2026)["state"] == "unreadable"


@pytest.mark.parametrize("name", ["foi-log-Q4-2024.pdf", "Disclosure-Log-2021-2023.pdf"])
def test_failed_file_of_an_earlier_year_does_not_decide_the_state(name):
    old = f"https://x.ie/f/{name}"
    result = check(body(log(OLD), log(old, rows=0)), html((OLD, ""), (old, "")))
    assert result["state"] == "nothing_new"
    assert (result["older_failed"], result["failed_files"]) == ([old], [])
    assert old in result["reason"]


@pytest.mark.parametrize("name", [
    "foi-log.pdf", "foi-log-2026.pdf", "foi-log-2027.pdf", "foi-log-2025-2026.pdf",
    "foi-log-2025-26.pdf", "foi-log-from-2019.pdf", "foi-log-2019-onwards.pdf",
])
def test_failed_file_that_could_hold_the_year_fails(name):
    url = f"https://x.ie/f/{name}"
    result = check(body(log(OLD), log(url, rows=0)), html((OLD, ""), (url, "")))
    assert result["state"] == "failed_files"
    assert (result["failed_files"], result["older_failed"]) == ([url], [])


def test_duplicate_file_is_not_a_failure():
    url = "https://x.ie/f/copy.pdf"
    b = body(log(OLD), log(url, rows=0, status="duplicate"), dedup_checked=True)
    result = check(b, html((OLD, ""), (url, "")))
    assert (result["state"], result["failed_files"]) == ("nothing_new", [])


def test_duplicate_log_of_the_year_is_still_year_evidence():
    b = body(log(OLD), log(NEW, rows=0, status="duplicate"))
    assert check(b, html((OLD, ""), (NEW, "")))["state"] == "published"


def test_reason_says_when_duplicates_could_not_be_checked():
    b = body(log(NEW, rows=0), dedup_checked=False)
    assert "de-duplication" in check(b, html((NEW, "")))["reason"]


def repo(tmp_path, canonical=None):
    steps = tmp_path / "pipelines" / "foi_pipeline" / "steps"

    def put(path, data):
        (steps / path).parent.mkdir(parents=True, exist_ok=True)
        (steps / path).write_text(json.dumps(data))

    def item(url, body_id=1):
        return {"public_body_id": body_id, "file_url": url, "file_type": "pdf",
                "verification_status": "verified"}

    put("export_status/output.json", {"public_bodies": [{
        "public_body_id": 1, "public_body_name": "Body",
        "status": {"disclosures_page": {"url": PAGE}}}]})
    for name in ("find_disclosure_pages", "find_disclosure_files", "transform_disclosure_files"):
        put(f"{name}/output.json", {"results": []})
    put("find_disclosure_pages/override.json", [])
    put("find_disclosure_files/override.json", [])
    put("find_disclosure_files/html_logs.json", {})
    put("verify_disclosure_files/output.json", {"results": [item(OLD), item(NEW)]})
    put("verify_disclosure_files/excluded_files.json", {})
    if canonical is not None:
        put("extract_disclosures_canonicalize_rows/output.json",
            {"results": [{"public_body_id": b, "file_url": u} for b, u in canonical]})
    return tmp_path


@pytest.mark.parametrize("canonical, statuses, checked", [
    (None, ["verified", "verified"], False),
    ([(1, OLD), (2, NEW)], ["duplicate", "verified"], True),
])
def test_load_bodies_marks_files_emptied_by_deduplication(tmp_path, canonical, statuses, checked):
    [loaded] = cov.load_bodies(repo(tmp_path, canonical))
    assert [f["status"] for f in loaded["files"]] == statuses
    assert loaded["dedup_checked"] is checked


def test_ledger_counts_failed_files(tmp_path):
    record = {"id": 1, "name": "B", "page_url": PAGE, "claim": None, **result("failed_files"),
              "failed_files": ["a"], "older_failed": ["b", "c"]}
    cov.write_ledger([record], tmp_path, 2026)
    md = (tmp_path / "ledger.md").read_text()
    assert "1 file(s) in 1 bodies" in md and "2 file(s) in 1 bodies" in md


def nil(url, text=""):
    return {**log(url, rows=0, text=text), "nil_log": True}


def test_nil_log_is_read_and_publishes_its_period():
    result = check(body(log(OLD), nil(NEW)), html((OLD, ""), (NEW, "")))
    assert (result["state"], result["failed_files"]) == ("published", [])
    assert result["newest_period"] == "2026-Q1"
    assert "no requests" in result["reason"]


def test_verified_claim_of_a_nil_log_is_in_our_data():
    c = claim("log_found", files=[{"file_url": NEW}])
    assert apply(c, "unreadable", b=body(nil(NEW)))["new_links"] == []


@pytest.mark.parametrize("status", ["rejected", "excluded"])
def test_claim_file_that_verify_refused_is_not_new(status):
    url = "https://x.ie/f/foi-log-2026.pdf"
    c = claim("log_found", files=[{"file_url": url}])
    assert apply(c, "unconfirmed", b=body(log(url, rows=0, status=status)))["new_links"] == []
    listed = body(excluded={cov.url_key(url)})
    assert apply(c, "unconfirmed", b=listed)["new_links"] == []


@pytest.mark.parametrize("name, text", [
    ("Plean-Straiteiseach-2023-2027.pdf", "Available here"),
    ("FOI%20Request%20Form.pdf", "FOI Request Form"),
    ("Final%20Accounts%20311224.pdf", ""),
    ("Payments%20over%2020000%20-%20Q2%202026.pdf", "Payments over 20,000"),
    ("patient_handbook.pdf", "Handbook"),
    ("download", "Download or View"),
])
def test_file_that_is_plainly_not_a_log_does_not_fail_the_body(name, text):
    url = f"https://x.ie/f/{name}"
    result = check(body(log(OLD), log(url, rows=0, text=text)), html((OLD, ""), (url, text)))
    assert (result["state"], result["failed_files"]) == ("nothing_new", [])
    assert result["other_files_without_rows"] == [url]


@pytest.mark.parametrize("name, text", [
    ("2026Q2_DisclosureLog.pdf", "View"),
    ("Freedom_of_Information_Quarter_1_Requests_2026.docx", "Download"),
    ("foi-summary-of-non-personal-requests-submitted.pdf", "View"),
    ("x.pdf", "Q2 2026"),
    ("loga_nochta.pdf", "Logs of the applications received"),
    ("x.pdf", "Loga Iarratas um Shaoráil Faisnéise"),
])
def test_file_that_looks_like_a_log_fails_the_body(name, text):
    url = f"https://x.ie/f/{name}"
    result = check(body(log(OLD), log(url, rows=0, text=text)), html((OLD, ""), (url, text)))
    assert (result["state"], result["failed_files"]) == ("failed_files", [url])


def test_file_on_the_manual_override_list_fails_whatever_its_name():
    url = "https://x.ie/f/scan.pdf"
    b = body(log(OLD), {**log(url, rows=0), "manual": True})
    assert check(b, html((OLD, ""), (url, "")))["failed_files"] == [url]


def test_download_that_failed_is_listed_apart_unless_it_looks_like_a_log():
    other, lost = "https://x.ie/f/annex.pdf", "https://x.ie/f/foi-log-2026.pdf"
    b = body(log(OLD), {**log(other, rows=0), "download_404": True})
    result = check(b, html((OLD, ""), (other, "")))
    assert (result["state"], result["download_failed"]) == ("nothing_new", [other])
    b = body(log(OLD), {**log(lost, rows=0), "download_404": True})
    result = check(b, html((OLD, ""), (lost, "")))
    assert (result["state"], result["failed_files"]) == ("failed_files", [lost])
    assert "404" in result["reason"]


@pytest.mark.parametrize("csv_name, pdf_name", [
    ("20250529-Disclosure-Log-January-March-2025-csv_1.csv",
     "20250624_Disclosure_Log_January_-_March.pdf"),
    ("20250930-Disclosure-Log-April-June-csv_1.csv",
     "20250930_Disclosure_Log_April-_June.pdf"),
    ("20260507-Disclosure-Log-October-December-2025-csv_1.csv",
     "20260507_Disclosure_Log_October_-_December_2025_1.pdf"),
])
def test_csv_of_a_quarter_named_by_its_months_that_we_read_is_ignored(csv_name, pdf_name):
    pdf, csv = f"https://x.ie/f/{pdf_name}", f"https://x.ie/f/{csv_name}"
    result = check(body(log(pdf)), html((pdf, "View"), (csv, "View")))
    assert result["unsupported_links"] == []


def test_csv_of_another_year_than_the_read_quarter_is_reported():
    pdf = "https://x.ie/f/20250624_Disclosure_Log_January_-_March.pdf"
    csv = "https://x.ie/f/20260524-Disclosure-Log-January-March-csv.csv"
    assert check(body(log(pdf)), html((pdf, ""), (csv, "")))["unsupported_links"] == [csv]


@pytest.mark.parametrize("name", [
    "Minister_Moran_Q4_2026.pdf",
    "Procurement_with_a_value_of_more_than_25000.pdf",
])
def test_new_file_that_is_not_about_foi_is_not_unprocessed(name):
    url = f"https://x.ie/f/{name}"
    result = check(body(log(OLD)), html((OLD, ""), (url, "")))
    assert (result["state"], result["new_links"], result["other_new_links"]) == (
        "nothing_new", [], [url])


def test_new_file_with_an_opaque_name_is_still_unprocessed():
    url = "https://x.ie/f/7dcec4_c61a883a.pdf"
    assert check(body(log(OLD)), html((OLD, ""), (url, "")))["new_links"] == [url]


@pytest.mark.parametrize("name", [
    "AIE_Requests_2026.pdf", "Access-to-Information-on-the-Environment.pdf",
])
def test_aie_log_is_reported_apart(name):
    url = f"https://x.ie/f/{name}"
    result = check(body(log(OLD)), html((OLD, ""), (url, "")))
    assert (result["state"], result["new_links"], result["aie_links"]) == (
        "nothing_new", [], [url])
    result = check(body(log(OLD), log(url, rows=0)), html((OLD, ""), (url, "")))
    assert (result["failed_files"], result["aie_links"]) == ([], [url])


def test_combined_foi_and_aie_log_is_an_foi_log():
    url = "https://x.ie/f/FOI-and-AIE-disclosure-log-Q1-2026.pdf"
    assert check(body(log(OLD)), html((OLD, ""), (url, "")))["new_links"] == [url]


def test_listed_html_body_is_covered_by_its_page_rows():
    b = {**html_body(2), "page_url": "https://x.ie/foi"}
    page = read(b, "", **{"https://x.ie/foi": Response(FILLER + table(2)),
                          PAGE: Response(FILLER + table(2))})
    result = cov.classify(b, page, 2026)
    assert (result["state"], result["unsupported_links"]) == ("published", [])


def unquoted(**extra):
    return claim(quote=None, notes="The site has no FOI page", **extra)


def test_claim_without_a_quote_needs_a_note_and_a_page_that_loads():
    assert verify(unquoted()) == {"verified": True, "problem": None, "unquoted": True}
    assert not verify({**unquoted(), "notes": " "})["verified"]
    assert not verify({**unquoted(), "evidence_url": "https://x.ie/gone"})["verified"]
    assert not verify({**unquoted(), "evidence_url": ""})["verified"]
    assert not verify({**unquoted(), "finding": "nothing_new"})["verified"]


def test_unquoted_claim_has_its_own_done_state():
    out = cov.apply_claim(result("no_page"), unquoted(),
                          {"verified": True, "problem": None, "unquoted": True}, body(), 2026)
    assert out["state"] == "no_log_online_unquoted"
    assert out["state"] in cov.DONE


def test_load_bodies_reads_nil_logs_manual_files_and_404s(tmp_path):
    root = repo(tmp_path)
    steps = root / "pipelines" / "foi_pipeline" / "steps"
    (steps / "assess_table_structure").mkdir()
    (steps / "assess_table_structure" / "output.json").write_text(json.dumps(
        {"results": [{"public_body_id": 1, "file_url": NEW, "nil_log": True}]}))
    (steps / "find_disclosure_files" / "override.json").write_text(json.dumps(
        [{"public_body_id": 1, "file_url": NEW}]))
    (steps / "verify_disclosure_files" / "errors.json").write_text(json.dumps(
        [{"error_message": f"HTTP 404 for {OLD}", "context": {"file_url": OLD}}]))
    [loaded] = cov.load_bodies(root)
    old, new = loaded["files"]
    assert new["nil_log"] and new["manual"] and not new["download_404"]
    assert old["download_404"] and not old["nil_log"]
