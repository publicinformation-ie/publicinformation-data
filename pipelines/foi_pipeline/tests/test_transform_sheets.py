"""Excel logs kept on several sheets (one per year, say)."""
import io
import json

import openpyxl
import pytest
import xlwt

from steps.extract_disclosures_deduplicate.process import deduplicate_records
from steps.transform_disclosure_files.process import (
    STEP_NAME,
    _extract_xls,
    _extract_xlsx,
    process,
)

HEADER = ["Ref No", "Date of Request", "Description", "Released/Withheld"]
FIRST = [HEADER, ["25/1", "2025-01-02", "Board minutes", "Granted"], [None, None, None, None],
         ["25/2", "2025-02-02", "Travel expenses", "Refused"]]
ROW_24 = ["24/1", "2024-01-02", "Consultancy spend", "Granted"]
ROW_23 = ["23/1", "2023-01-02", "Fleet costs", "Granted"]


def _xlsx(sheets):
    """sheets: [(name, rows) or (name, rows, state)]"""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows, *state in sheets:
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
        if state:
            ws.sheet_state = state[0]
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _xls(sheets):
    wb = xlwt.Workbook()
    for name, rows, *state in sheets:
        ws = wb.add_sheet(name)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                if value is not None:
                    ws.write(r, c, value)
        if state:
            ws.visibility = {"hidden": 1, "veryHidden": 2}[state[0]]
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


FORMATS = [(_xlsx, _extract_xlsx), (_xls, _extract_xls)]


@pytest.fixture(params=FORMATS, ids=["xlsx", "xls"])
def read(request):
    make, extract = request.param

    def _read(sheets):
        not_read = []
        sheet_name, rows, _, multiple = extract(make(sheets), not_read)
        assert multiple is bool(not_read)
        return sheet_name, rows, [name for name, _ in not_read]

    return _read


def _first_only(read):
    return read([("2025", FIRST)])[1]


def test_same_header_is_appended_after_first_sheet(read):
    sheet_name, rows, not_read = read(
        [("2025", FIRST), ("2024", [HEADER, ROW_24]), ("2023", [HEADER, [None] * 4, ROW_23])])
    assert rows == _first_only(read) + [ROW_24, ROW_23]
    assert sheet_name == "2025, 2024, 2023"
    assert not_read == []


def test_title_lines_and_repeated_headers_are_dropped(read):
    first = [["Disclosure Log - 2025"], [None], *FIRST]
    second = [["Disclosure Log"], [None], [None, 2024], HEADER, ROW_24, HEADER, ROW_23]
    _, rows, not_read = read([("2025", first), ("2024", second)])
    assert rows == read([("2025", first)])[1] + [ROW_24, ROW_23]
    assert not_read == []


def test_header_case_spacing_and_punctuation_are_ignored(read):
    header = ["ref. no.", "DATE OF  REQUEST ", "Description:", "Released/ Withheld"]
    _, rows, not_read = read([("2025", FIRST), ("2024", [header, ROW_24])])
    assert rows[-1] == ROW_24
    assert not_read == []


def test_reordered_columns_are_put_in_first_sheet_order(read):
    order = [3, 0, 2, 1]
    second = [[HEADER[i] for i in order], [ROW_24[i] for i in order]]
    _, rows, not_read = read([("2025", FIRST), ("2024", second)])
    assert rows[-1] == ROW_24
    assert not_read == []


@pytest.mark.parametrize("second", [
    pytest.param([["Ref No", "Date of Request", "Details", "Released/Withheld"], ROW_24], id="renamed"),
    pytest.param([HEADER[:3], ROW_24[:3]], id="column-missing"),
    pytest.param([HEADER + ["Appeal"], ROW_24 + ["Upheld"]], id="extra-column-with-data"),
    pytest.param([HEADER, ROW_24 + ["stray note"]], id="value-outside-header"),
    pytest.param([HEADER[:3] + ["Description"], ROW_24], id="repeated-name"),
    pytest.param([["2024/2", "More on the request above"], [None, "Part 2"]], id="no-header"),
    pytest.param([["Note", "see 2024"], HEADER, ROW_24], id="other-table-above"),
])
def test_sheet_that_does_not_match_is_not_read(read, second):
    sheet_name, rows, not_read = read([("2025", FIRST), ("2024", second)])
    assert rows == _first_only(read)
    assert sheet_name == "2025"
    assert not_read == ["2024"]


def test_empty_extra_column_does_not_stop_a_sheet(read):
    second = [HEADER + ["Appeal/Review"], ROW_24 + [None]]
    _, rows, not_read = read([("2025", FIRST), ("2024", second)])
    assert rows == _first_only(read) + [ROW_24]
    assert not_read == []


@pytest.mark.parametrize("state", ["hidden", "veryHidden"])
def test_hidden_sheet_is_not_published(read, state):
    _, rows, not_read = read([("2025", FIRST), ("old", [HEADER, ROW_24], state)])
    assert rows == _first_only(read)
    assert not_read == ["old"]


@pytest.mark.parametrize("other", [
    pytest.param([["Journalist"], ["Staff"], ["Oireachtas"]], id="lookup-list"),
    pytest.param([], id="blank"),
    pytest.param([["  "]], id="spaces"),
])
def test_lookup_list_or_blank_sheet_is_no_alarm(read, other):
    _, rows, not_read = read([("2025", FIRST), ("Sheet2", other)])
    assert rows == _first_only(read)
    assert not_read == []


def test_single_column_with_numbers_is_reported(read):
    _, _, not_read = read([("2025", FIRST), ("Sheet2", [["25/1 see file"]])])
    assert not_read == ["Sheet2"]


def test_first_sheet_that_is_not_the_log_keeps_old_behaviour(read):
    cover = [["Disclosure log"], ["See the next sheets"]]
    sheet_name, rows, not_read = read([("Cover", cover), ("2024", [HEADER, ROW_24])])
    assert rows == cover
    assert sheet_name == "Cover"
    assert not_read == ["2024"]


def test_repeated_subset_sheet_adds_no_published_row(read):
    _, rows, not_read = read([("all", FIRST), ("Quarter 1", [HEADER, FIRST[1]])])
    assert not_read == []
    records = [{"public_body_id": 1, "file_url": "u", "foi_reference_id": r[0],
                "date_received": r[1], "request_description": r[2], "decision_status": r[3]}
               for r in rows[1:] if r[0]]
    kept, duplicates, _ = deduplicate_records(records)
    assert [r["foi_reference_id"] for r in kept] == ["25/1", "25/2"]
    assert duplicates == 1


def test_process_logs_the_sheets_not_read(requests_mock, tmp_path, make_writer):
    url = "https://assets.gov.ie/log.xlsx"
    requests_mock.get(url, content=_xlsx(
        [("2025", FIRST), ("2024", [HEADER, ROW_24]), ("notes", [["a", "b"]])]))
    writer = make_writer(STEP_NAME, key_field="file_url")
    process({"results": [{"public_body_id": 1, "file_url": url, "file_type": "xlsx"}]},
            tmp_path, writer)
    writer.flush_errors()
    record = writer.results[0]
    assert record["rows"][-1] == ROW_24
    assert record["multiple_sheets"] is True
    [error] = json.loads((tmp_path / "errors.json").read_text())
    assert error["error_type"] == "SheetsNotRead"
    assert error["context"]["file_url"] == url
    assert [s["sheet"] for s in error["context"]["sheets"]] == ["notes"]
