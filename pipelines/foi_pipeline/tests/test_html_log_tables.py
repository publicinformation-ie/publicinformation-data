"""lib.html_log_tables: reading disclosure logs published as HTML tables."""
import json
import random
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from lib.column_map import canonicalize_header
from lib.html_log_tables import (
    FIELD_LABELS,
    HtmlLogConfigError,
    extract_page,
    html_row_id,
    key_rows,
    load_html_logs,
)

FIXTURES = Path(__file__).parent / "fixtures" / "html_logs"

GNI_URL = "https://www.gasnetworks.ie/about/model-publication-scheme/disclosure-log"
GNI = {"action": "extract", "page_url": GNI_URL, "identity": "reference",
       "columns": {"Status": None, "Request Outcome": "decision_status", "Date": "decision_date",
                   "Target Completion Date": None, "Clock Started": None, "FOI Type": None}}
LOETB = {"identity": "reference", "columns": {"Granted / Refused": "decision_status"}}
PLAIN = {"identity": "content"}

REF, RECEIVED, DECIDED, REQUESTER, DECISION, DESC = (FIELD_LABELS[f] for f in (
    "foi_reference_id", "date_received", "decision_date", "requester_type",
    "decision_status", "request_description"))


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def column(result, label):
    i = result.header.index(label)
    return [row[i] for row in result.rows]


def error_types(result):
    return [e["error_type"] for e in result.errors]


def table(*rows, tag="td"):
    body = "".join("<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in row) + "</tr>" for row in rows)
    return f"<table>{body}</table>"


HEAD = ("Ref No", "Date Received", "Description", "Decision")
ROW = ("F1", "01/02/2024", "Minutes of meetings", "Granted")


# 2.1 ---------------------------------------------------------------------

KNOWN = {1349, 1497}
GOOD = {"action": "extract", "page_url": "https://a.ie/log", "identity": "reference"}


def load(tmp_path, data):
    path = tmp_path / "html_logs.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return load_html_logs(path, KNOWN)


def test_empty_list_loads(tmp_path):
    assert load(tmp_path, {}) == {}


def test_valid_entries_load_keyed_by_int(tmp_path):
    data = {"1349": GNI, "1497": {"action": "ignore", "reason": "Same as the PDFs."}}
    assert load(tmp_path, data) == {1349: GNI, 1497: data["1497"]}


@pytest.mark.parametrize("entry, message", [
    ({"action": "extract", "page_url": "https://a.ie/log"}, "identity"),
    ({**GOOD, "identity": "position"}, "identity"),
    ({"action": "extract", "identity": "content"}, "page_url"),
    ({**GOOD, "page_url": "https://a.ie/log#x"}, "page_url"),
    ({**GOOD, "columns": {"Date": "date_of_decision"}}, "date_of_decision"),
    ({**GOOD, "colums": {}}, "colums"),
    ({"action": "ignore"}, "reason"),
    ({"action": "ignore", "reason": " "}, "reason"),
    ({"action": "read"}, "action"),
    ({**GOOD, "linked_files": "drop"}, "linked_files"),
    ({**GOOD, "removed_rows": "ref:1"}, "removed_rows"),
    ({**GOOD, "row_aliases": ["ref:1"]}, "row_aliases"),
    ({**GOOD, "year_page_pattern": "("}, "year_page_pattern"),
])
def test_invalid_entry_names_the_entry(tmp_path, entry, message):
    with pytest.raises(HtmlLogConfigError, match=message) as error:
        load(tmp_path, {"1349": entry})
    assert "1349" in str(error.value)


@pytest.mark.parametrize("key", ["9999", "gni"])
def test_unknown_body_id_is_an_error(tmp_path, key):
    with pytest.raises(HtmlLogConfigError, match=key):
        load(tmp_path, {key: GOOD})


def test_repeated_body_id_is_an_error(tmp_path):
    entry = json.dumps(GOOD)
    with pytest.raises(HtmlLogConfigError, match="1349"):
        load(tmp_path, f'{{"1349": {entry}, "1349": {entry}}}')


def test_the_committed_list_is_valid():
    steps = Path(__file__).parent.parent / "steps"
    bodies = json.loads((steps / "find_public_bodies" / "output.json").read_text())
    load_html_logs(steps / "find_disclosure_files" / "html_logs.json",
                   {b["public_body_id"] for b in bodies["public_bodies"]})


# 2.2 ---------------------------------------------------------------------

def test_gni_gives_34_tables_and_143_rows():
    result = extract_page(read("gni.html"), GNI)
    assert not result.held
    assert (result.tables, len(result.rows)) == (34, 143)


def test_phecc_reads_one_of_twelve_tables():
    html = read("phecc.html")
    assert len(BeautifulSoup(html, "html.parser").find_all("table")) == 12
    result = extract_page(html, PLAIN)
    assert not result.held
    assert (result.tables, len(result.rows)) == (1, 19)
    assert result.errors == []


def test_dpc_2023_nested_table_stays_in_one_cell():
    result = extract_page(read("dpc_2023.html"), PLAIN)
    assert not result.held
    assert len(result.rows) == 10
    nested = "Copy of selection of records disclosed in 2022"
    assert sum(nested in str(d) for d in column(result, DESC)) == 1
    assert sum(str(row).count(nested) for row in result.rows) == 1


def test_dpc_2022_blank_columns_and_rows_are_dropped():
    result = extract_page(read("dpc_2022.html"), PLAIN)
    assert not result.held
    assert result.header == [RECEIVED, DECIDED, REQUESTER, DECISION, DESC]
    assert result.rows and all(any(row) for row in result.rows)
    assert "RowLengthMismatch" not in error_types(result)


@pytest.mark.parametrize("tag", ["td", "th"])
def test_header_cells_make_no_difference(tag):
    result = extract_page(table(HEAD, ROW, tag=tag), PLAIN)
    assert result.header == [REF, RECEIVED, DECISION, DESC]
    assert result.rows == [["F1", "01/02/2024", "Granted", "Minutes of meetings"]]


def test_leading_blank_row_is_not_the_header():
    result = extract_page(table(("", "", "", ""), HEAD, ROW), PLAIN)
    assert len(result.rows) == 1


def test_near_log_table_is_left_out_with_an_error():
    html = table(HEAD, ROW) + table(("Date Received", "Description", "Cost"), ("1/1/24", "x", "2"))
    result = extract_page(html, PLAIN)
    assert not result.held
    assert len(result.rows) == 1
    [error] = result.errors
    assert error["error_type"] == "NearLogTable"
    assert error["context"]["header"] == ["Date Received", "Description", "Cost"]


def test_page_without_a_log_table_is_held():
    result = extract_page(table(("Grade", "No. of Staff"), ("IV", "2")), PLAIN)
    assert result.held
    assert result.rows == []
    assert error_types(result) == ["NoLogTable"]


def test_layout_table_is_skipped_and_the_inner_log_is_read():
    result = extract_page(f"<table><tr><td>{table(HEAD, ROW)}</td></tr></table>", PLAIN)
    assert (result.tables, len(result.rows)) == (1, 1)


# 2.3 ---------------------------------------------------------------------

@pytest.mark.parametrize("span", ['rowspan="2"', 'colspan="2"', 'rowspan="0"'])
def test_merged_cells_hold_the_page(span):
    html = table(HEAD, ROW).replace("<td>F1</td>", f"<td {span}>F1</td>")
    result = extract_page(html + table(HEAD, ROW), PLAIN)
    assert result.held
    assert result.rows == []
    [error] = [e for e in result.errors if e["error_type"] == "MergedCells"]
    assert error["context"]["table"] == 1


def test_span_of_one_is_not_merged():
    html = table(HEAD, ROW).replace("<td>F1</td>", '<td colspan="1" rowspan="1">F1</td>')
    assert not extract_page(html, PLAIN).held


def test_two_columns_claiming_one_field_hold_the_page():
    html = table(("Description", "Date Received", "Status", "Outcome"), ("x", "1/1/24", "Open", "Granted"))
    result = extract_page(html, PLAIN)
    assert result.held
    assert result.rows == []
    assert error_types(result) == ["ConflictingColumns"]


def test_row_of_the_wrong_length_is_left_out():
    result = extract_page(table(HEAD, ROW, ("F2", "Short row")), PLAIN)
    assert not result.held
    assert column(result, REF) == ["F1"]
    [error] = result.errors
    assert error["error_type"] == "RowLengthMismatch"
    assert error["context"]["cells"] == ["F2", "Short row"]


def test_unclosed_cell_that_swallows_rows_holds_the_page():
    html = ("<table><tr><td>Ref No</td><td>Date Received</td><td>Description</td></tr>"
            "<tr><td>F1</td><td>1/1/24</td><td>one<tr><td>F2</td><td>2/1/24</td><td>two</td></tr></table>")
    result = extract_page(html, PLAIN)
    assert result.held
    assert error_types(result) == ["MalformedTable"]


# 2.4 ---------------------------------------------------------------------

def test_dcu_headers_combine_without_losing_a_value():
    result = extract_page(read("dcu.html"), {"identity": "reference"})
    assert not result.held
    assert result.header.count(RECEIVED) == 1
    assert (result.tables, len(result.rows)) == (6, 248)
    soup = BeautifulSoup(read("dcu.html"), "html.parser")
    source = []
    for t in soup.find_all("table"):
        for tr in t.find_all("tr")[1:]:
            cells = [" ".join(c.get_text().split()) for c in tr.find_all(["td", "th"])]
            if any(cells):
                source.append("".join(cells[1].split()))
    received = ["".join((v or "").split()) for v in column(result, RECEIVED)]
    assert sorted(received) == sorted(source)


@pytest.mark.parametrize("field, label", FIELD_LABELS.items())
def test_every_mapped_label_resolves_to_its_field(field, label):
    assert canonicalize_header(label) == field


@pytest.mark.parametrize("name, entry", [
    ("gni.html", GNI), ("dcu.html", PLAIN), ("loetb.html", LOETB), ("fiosru.html", PLAIN),
    ("ccpc_2025.html", PLAIN), ("crr.html", PLAIN),
])
def test_unmapped_columns_stay_unmapped(name, entry):
    result = extract_page(read(name), entry)
    assert not result.held
    mapped = [canonicalize_header(h) for h in result.header]
    fields = [f for f in mapped if f]
    assert len(fields) == len(set(fields))
    assert [h for h, f in zip(result.header, mapped) if f] == [
        h for h in result.header if h in FIELD_LABELS.values()]


def test_gni_decision_is_always_the_request_outcome():
    result = extract_page(read("gni.html"), GNI)
    soup = BeautifulSoup(read("gni.html"), "html.parser")
    outcomes = {}
    for t in soup.find_all("table"):
        rows = [[" ".join(c.get_text().split()) for c in tr.find_all(["td", "th"])]
                for tr in t.find_all("tr")]
        at = rows[0].index("Request Outcome")
        outcomes.update({"".join(r[0].split()): "".join(r[at].split()) for r in rows[1:] if any(r)})
    published = {"".join(r.split()): "".join((d or "").split())
                 for r, d in zip(column(result, REF), column(result, DECISION))}
    assert published == outcomes
    assert "Not used: Status" in result.header


def test_loetb_listed_column_gives_the_decision():
    result = extract_page(read("loetb.html"), LOETB)
    assert len(result.rows) == 62
    assert any(column(result, DECISION))


# 2.5 ---------------------------------------------------------------------

def test_first_column_date_is_the_date_received():
    result = extract_page(table(("Date", "Description", "Decision"), ("1/1/24", "x", "Granted")), PLAIN)
    assert result.header == [RECEIVED, DECISION, DESC]
    assert result.errors == []


def test_later_date_is_ambiguous_and_logged_once_per_page():
    one = table(("Ref No", "Description", "Date", "Decision"), ("F1", "x", "1/1/24", "Granted"))
    result = extract_page(one + one.replace("F1", "F2"), PLAIN)
    assert error_types(result) == ["AmbiguousDateColumn"]
    assert RECEIVED not in result.header and DECIDED not in result.header
    label = "Date (received or decided not stated)"
    assert column(result, label) == ["1/1/24", "1/1/24"]
    assert canonicalize_header(label) is None


def test_gni_date_is_the_decision_date_and_other_dates_are_not_published():
    result = extract_page(read("gni.html"), GNI)
    assert RECEIVED not in result.header
    assert "AmbiguousDateColumn" not in error_types(result)
    decided = result.header.index(DECIDED)
    other = [result.header.index(h) for h in ("Target Completion Date", "Clock Started")]
    dated_elsewhere = [row for row in result.rows if any(row[i] for i in other)]
    assert len(dated_elsewhere) > 40
    assert all(row[decided] is None for row in dated_elsewhere)
    assert any(row[decided] for row in result.rows)


# 2.6 ---------------------------------------------------------------------

def keyed(html, entry):
    result = extract_page(html, entry)
    assert not result.held
    rows, keys, errors = key_rows(result.header, result.rows, entry["identity"])
    assert len(rows) == len(keys) == len(set(keys))
    assert keys == sorted(keys)
    return result.header, rows, keys, errors


def shuffled(html, seed=1):
    rng = random.Random(seed)
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table")
    for t in tables:
        head, *body = t.find_all("tr")
        rng.shuffle(body)
        for tr in body:
            head.parent.append(tr.extract())
    rng.shuffle(tables)
    return "".join(str(t) for t in tables)


@pytest.mark.parametrize("identity", ["reference", "content"])
def test_shuffling_tables_and_rows_changes_nothing(identity):
    entry = {**GNI, "identity": identity}
    before = keyed(read("gni.html"), entry)[:3]
    assert keyed(shuffled(read("gni.html")), entry)[:3] == before


def test_loetb_zero_width_edit_changes_no_key():
    html = read("loetb.html")
    _, rows, keys, _ = keyed(html, LOETB)
    soup = BeautifulSoup(html, "html.parser")
    for tr in soup.find_all("tr")[1:]:
        cell = tr.find("td")
        text = cell.get_text()
        cell.string = "\u200b".join((text[:3], text[3:])) + "\u200b "
    _, rows_after, keys_after, _ = keyed(str(soup), LOETB)
    assert (keys_after, rows_after) == (keys, rows)


@pytest.mark.parametrize("identity", ["reference", "content"])
def test_adding_a_decision_changes_no_key(identity):
    pending = table(HEAD, ("F1", "01/02/2024", "Minutes of meetings", ""))
    entry = {"identity": identity}
    assert keyed(pending, entry)[2] == keyed(table(HEAD, ROW), entry)[2]


def test_case_and_spacing_change_no_key():
    edited = table(HEAD, ("f1", "01/02/2024", "Minutes  of\u00a0MEETINGS", "Granted"))
    assert keyed(edited, PLAIN)[2] == keyed(table(HEAD, ROW), PLAIN)[2]


def test_repeated_reference_gets_separate_keys_that_ignore_order():
    other = ("F1", "03/02/2024", "Another request", "Refused")
    _, _, keys, errors = keyed(table(HEAD, ROW, other), {"identity": "reference"})
    assert len(keys) == 2 and errors == []
    assert keyed(table(HEAD, other, ROW), {"identity": "reference"})[2] == keys


@pytest.mark.parametrize("identity", ["reference", "content"])
def test_shared_reference_row_gaining_a_decision_keeps_its_key(identity):
    review = ("F1", "03/02/2024", "Internal review", "")
    pending = table(HEAD, ("F1", "01/02/2024", "Minutes of meetings", ""), review)
    decided = table(HEAD, ("F1", "03/02/2024", "Internal review", "Refused"), ROW)
    entry = {"identity": identity}
    assert keyed(decided, entry)[2] == keyed(pending, entry)[2]


@pytest.mark.parametrize("identity", ["reference", "content"])
def test_rows_alike_in_date_and_description_are_told_apart_by_the_whole_row(identity):
    refused = (*ROW[:3], "Refused")
    third = ("F1", "03/02/2024", "Another request", "")
    entry = {"identity": identity}
    keys = keyed(table(HEAD, ROW, refused, third), entry)[2]
    assert len(keys) == 3
    assert keyed(table(HEAD, third, refused, ROW), entry)[2] == keys


def test_identical_rows_collapse_with_an_error():
    single = keyed(table(HEAD, ROW), {"identity": "reference"})
    _, rows, keys, errors = keyed(table(HEAD, ROW, ROW), {"identity": "reference"})
    assert (rows, keys) == (single[1], single[2])
    assert [e["error_type"] for e in errors] == ["DuplicateHtmlRow"]


def test_missing_reference_uses_the_content_key_and_logs():
    blank = ("", *ROW[1:])
    _, _, keys, errors = keyed(table(HEAD, blank), {"identity": "reference"})
    assert keys == keyed(table(HEAD, blank), PLAIN)[2]
    assert [e["error_type"] for e in errors] == ["MissingReference"]


def test_row_id_depends_on_page_and_key_only():
    assert html_row_id("https://a.ie/1", "ref:f1") == html_row_id("https://a.ie/1", "ref:f1")
    assert html_row_id("https://a.ie/1", "ref:f1") != html_row_id("https://a.ie/2", "ref:f1")
    assert len(html_row_id("https://a.ie/1", "ref:f1")) == 12


# 2.7 ---------------------------------------------------------------------

def test_gni_row_ids_survive_later_versions():
    ids = []
    for name in ("gni_20250715111046.html", "gni_20260714225755.html", "gni.html"):
        _, rows, keys, errors = keyed(read(name), GNI)
        assert errors == []
        ids.append([html_row_id(GNI_URL, k) for k in keys])
    assert [len(i) for i in ids] == [103, 126, 143]
    assert all(len(set(i)) == len(i) for i in ids)
    assert set(ids[0]) <= set(ids[1])
    assert set(ids[1]) <= set(ids[2])
