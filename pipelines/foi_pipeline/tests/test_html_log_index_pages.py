"""HTML logs behind category pages, whose only reference is in a document link."""
import json

import pytest

from lib.html_log_tables import (
    FIELD_LABELS,
    HtmlLogConfigError,
    extract_page,
    key_rows,
    load_html_logs,
    log_table_text,
    read_log_pages,
)
from steps.transform_disclosure_files.process import process

from tests.test_html_log_transform import BODY, URL, cells, run, types  # noqa: F401

REF, REQUESTER, DECISION, DESC = (FIELD_LABELS[f] for f in (
    "foi_reference_id", "requester_type", "decision_status", "request_description"))

HEAD = ("Requester", "Description Of Request", "Decision", "Decision Details")
ROOT = "https://police.ie/foi/decision-log/"
CAT = ROOT + "finance/"


def table(*rows, head=HEAD):
    lines = [head, *rows] if head else rows
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in lines) + "</table>"


def config(**extra):
    return {"action": "extract", "page_url": URL, "identity": "reference",
            "reference_from": {"headings": ["Decision Details", "Details"],
                               "pattern": r"FOI[\s_-]*\d{4,7}[\s_-]+(?:20)?\d\d(?!\d)"}, **extra}


def column(extract, label):
    return [row[extract.header.index(label)] for row in extract.rows]


class Response:
    headers = {"Content-Type": "text/html; charset=utf-8"}

    def __init__(self, text, status=200):
        self.status_code, self.content = status, text.encode()


def links(*urls):
    return "<html><h1>x</h1>" + "".join(f'<a href="{u}">x</a>' for u in urls) + "</html>"


INDEXED = {"action": "extract", "page_url": ROOT, "identity": "reference",
           "index_pattern": r"/decision-log/(?!aie/)[a-z-]+/$",
           "year_page_pattern": r"-log-20\d\d\.html$"}


def test_year_pages_are_found_through_the_category_pages():
    site = {
        ROOT: links("/foi/decision-log/finance/", "/foi/decision-log/aie/"),
        CAT: links("finance-log-2026.html", "/foi/decision-log/finance/finance-log-2027.html",
                   "/files/letter-2026.pdf"),
        CAT + "finance-log-2026.html": table(),
        CAT + "finance-log-2027.html": table(),
    }
    fetched = []

    def fetch(method, url, **kwargs):
        fetched.append(url)
        return Response(site[url])

    pages = read_log_pages(INDEXED, fetch)
    assert [p.url for p in pages] == [ROOT, CAT + "finance-log-2026.html", CAT + "finance-log-2027.html"]
    assert fetched == [ROOT, CAT, CAT + "finance-log-2026.html", CAT + "finance-log-2027.html"]


def test_unreadable_category_page_is_reported():
    def fetch(method, url, **kwargs):
        return Response(links("/foi/decision-log/finance/") if url == ROOT else "<p>", 200 if url == ROOT else 500)

    pages = read_log_pages(INDEXED, fetch)
    assert [(p.url, p.html is None) for p in pages] == [(ROOT, False), (CAT, True)]


def test_reference_replaces_the_document_links():
    extract = extract_page(table(
        ("Public", "Minutes of meetings", "Grant",
         "Decision_Letter_FOI_000118_2024_x.pdf Records FOI-000118-2024"),
        ("Public", "Contracts", "Grant", "schedule.pdf"),
    ), config())
    assert column(extract, REF) == ["FOI-000118-2024", None]
    assert column(extract, DESC) == ["Minutes of meetings", "Contracts"]
    assert "Decision Details" not in extract.header
    assert not extract.errors


def test_two_references_in_one_cell_give_none():
    extract = extract_page(table(
        ("Public", "Tender documents", "Grant", "FOI-000264-2021 a.pdf FOI-000002-2020.pdf")), config())
    assert column(extract, REF) == [None]
    assert types(extract.errors) == ["AmbiguousReference"]


def test_same_request_listed_with_two_documents_is_one_row():
    extract = extract_page(table(
        ("Public", "Minutes", "Grant", "FOI-000101-2023 part 1"),
        ("Public", "Minutes", "Grant", "FOI-000101-2023 part 2")), config())
    rows, keys, errors = key_rows(extract.header, extract.rows, "reference")
    assert keys == ["ref:foi-000101-2023"]
    assert types(errors) == ["DuplicateHtmlRow"]


def test_rows_of_further_documents_are_not_requests():
    extract = extract_page(table(
        ("Public", "Staffing", "Part Grant", "FOI-000322-2017 Decision"),
        ("", "", "Part Grant", "FOI-000322-2017 1.0 Records"),
        ("", "", "", "Staffing 2009"),
        ("", "", "Refused", "Another decision"),
        ("", "", "", "FOI-000999-2017 Decision"),
    ), config(continuation_rows=True))
    assert column(extract, DESC) == ["Staffing"]
    assert types(extract.errors) == ["RowWithoutDescription", "RowWithoutDescription"]


def test_headerless_table_takes_the_listed_header():
    html = table(("Public", "Minutes", "Grant", "FOI-000001-2023")) + table(
        ("Journalist", "Fines", "Grant", "FOI-000002-2023"), head=None)
    extract = extract_page(html, config(headerless_columns=list(HEAD)))
    assert column(extract, REF) == ["FOI-000001-2023", "FOI-000002-2023"]
    assert "Fines" in log_table_text(html, config(headerless_columns=list(HEAD)))


def test_table_wrapping_other_tables_is_not_a_headerless_table():
    inner = table(("Public", "Minutes", "Grant", "FOI-000001-2021"))
    html = table((inner, "", "", ""), head=None)
    extract = extract_page(html, config(headerless_columns=list(HEAD)))
    assert column(extract, DESC) == ["Minutes"] and not extract.held


def test_listed_rows_are_left_out_and_counted():
    extract = extract_page(table(
        ("Public", "Fleet", "Grant", "Decision Letter AIE-004-2022.pdf"),
        ("Public", "Minutes", "Grant", "FOI-000001-2022")),
        config(exclude_rows={"headings": ["Decision Details"], "pattern": r"(?<![A-Za-z])AIE[\s_-]*\d"}))
    assert column(extract, DESC) == ["Minutes"]
    assert types(extract.errors) == ["ExcludedRows"]


def test_reviewed_repeat_is_left_out(run):  # noqa: F811
    html = table(("Public", "Overtime 2010 to 2016", "Grant", "FOI-000006-2017"),
                 ("Public", "Overtime, 2010 - 2016", "Grant", "FOI-000006-2017"))
    published, _ = run({URL: html}, config())
    keys = published[URL]["row_keys"][1:]
    assert len(keys) == 2
    drop = keys[cells(published[URL], DESC).index("Overtime, 2010 - 2016")]
    repeat = {"page_url": URL, "row_key": drop, "reason": "same request reworded"}
    again, errors = run({URL: html}, config(repeat_rows=[repeat]), previous=published.values())
    assert cells(again[URL], DESC) == ["Overtime 2010 to 2016"]
    assert not again[URL].get("held")
    assert "HtmlRepeatRowUnmatched" not in types(errors)

    _, errors = run({URL: html}, config(repeat_rows=[{**repeat, "row_key": "ref:none"}]))
    assert "HtmlRepeatRowUnmatched" in types(errors)


@pytest.mark.parametrize("bad", [
    {"index_pattern": "x"},
    {"reference_from": {"headings": ["a"]}},
    {"exclude_rows": {"headings": "a", "pattern": "x"}},
    {"continuation_rows": "yes"},
    {"headerless_columns": "a"},
    {"repeat_rows": [{"page_url": URL}]},
])
def test_bad_settings_stop_the_run(tmp_path, bad):
    path = tmp_path / "html_logs.json"
    path.write_text(json.dumps({"1": {"action": "extract", "page_url": URL,
                                      "identity": "reference", **bad}}))
    with pytest.raises(HtmlLogConfigError):
        load_html_logs(path, {1})
