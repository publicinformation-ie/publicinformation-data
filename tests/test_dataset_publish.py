import datetime as dt
import types
import zipfile
from pathlib import Path

import pytest

from src.lib import dataset_publish as dp
from src.lib.dataset_publish import render_jsonld, render_csv, stamp_if_changed


def _set_openpyxl_clock(monkeypatch, moment):
    class FakeDatetime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return moment

    fake = types.SimpleNamespace(datetime=FakeDatetime, timezone=dt.timezone)
    import openpyxl.packaging.core
    import openpyxl.writer.excel
    monkeypatch.setattr(openpyxl.packaging.core, "datetime", fake)
    monkeypatch.setattr(openpyxl.writer.excel, "datetime", fake)


def test_write_xlsx_is_reproducible_across_clock_changes(tmp_path, monkeypatch):
    import openpyxl

    fieldnames = ["id", "name", "formula"]
    rows = [
        {"id": 1, "name": "Áras an Uachtaráin", "formula": "=1+1"},
        {"id": 2, "name": "Bord Bia", "formula": "plain"},
    ]
    first = tmp_path / "first.xlsx"
    second = tmp_path / "second.xlsx"

    _set_openpyxl_clock(monkeypatch, dt.datetime(2030, 1, 2, 3, 4, 5))
    dp.write_xlsx(first, fieldnames, rows)
    _set_openpyxl_clock(monkeypatch, dt.datetime(2035, 6, 7, 8, 9, 10))
    dp.write_xlsx(second, fieldnames, rows)

    assert first.read_bytes() == second.read_bytes()

    wb = openpyxl.load_workbook(first)
    ws = wb.active
    assert ws.title == "foi-disclosures"
    assert list(ws.iter_rows(values_only=True)) == [tuple(fieldnames), (1, "Áras an Uachtaráin", "=1+1"), (2, "Bord Bia", "plain")]
    assert ws["C2"].value == "=1+1"
    assert ws["C2"].data_type == "s"
    assert wb.properties.created == dt.datetime(1980, 1, 1)
    assert wb.properties.modified == dt.datetime(1980, 1, 1)

    with zipfile.ZipFile(first) as zf:
        assert zf.infolist()
        assert all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in zf.infolist())


def test_write_xlsx_leaves_no_temp_file_on_failure(tmp_path, monkeypatch):
    def fail_replace(src, dst):
        raise OSError("replace failed")

    monkeypatch.setattr(dp.os, "replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        dp.write_xlsx(tmp_path / "out.xlsx", ["name"], [{"name": "x"}])
    assert list(tmp_path.iterdir()) == []


def test_render_jsonld_produces_utf8_indented_bytes():
    data = {"@graph": [{"name": "Áras an Uachtaráin"}]}
    result = render_jsonld(data)
    assert isinstance(result, bytes)
    assert result.decode("utf-8") == (
        '{\n  "@graph": [\n    {\n      "name": "Áras an Uachtaráin"\n    }\n  ]\n}'
    )


def test_render_csv_produces_header_and_rows():
    result = render_csv(["id", "name"], [{"id": "1", "name": "A"}, {"id": "2", "name": "B"}])
    assert result == b"id,name\r\n1,A\r\n2,B\r\n"


def test_render_csv_empty_rows_still_writes_header():
    result = render_csv(["id", "name"], [])
    assert result == b"id,name\r\n"


def _write_ttl(path, modified_date):
    path.write_text(
        "@prefix dct: <http://purl.org/dc/terms/> .\n"
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
        "<https://example.ie/dataset/x>\n"
        "    a dcat:Dataset ;\n"
        f'    dct:modified "{modified_date}"^^xsd:date ;\n'
        '    owl:versionInfo "1.0.0" ;\n'
        "    .\n"
    )


def test_stamp_if_changed_writes_files_and_updates_ttl_when_content_differs(tmp_path):
    ttl_path = tmp_path / "dataset.ttl"
    _write_ttl(ttl_path, "2020-01-01")
    jsonld_path = tmp_path / "out.jsonld"
    csv_path = tmp_path / "out.csv"
    jsonld_path.write_bytes(b'{"old": true}')
    csv_path.write_bytes(b"old,csv\r\n")

    generated = {jsonld_path: b'{"new": true}', csv_path: b"new,csv\r\n"}
    changed = stamp_if_changed(ttl_path, [jsonld_path, csv_path], generated)

    assert changed is True
    assert jsonld_path.read_bytes() == b'{"new": true}'
    assert csv_path.read_bytes() == b"new,csv\r\n"
    ttl_text = ttl_path.read_text()
    assert '"2020-01-01"' not in ttl_text
    assert 'owl:versionInfo "1.0.0"' in ttl_text  # untouched


def test_stamp_if_changed_is_noop_when_content_identical(tmp_path):
    ttl_path = tmp_path / "dataset.ttl"
    _write_ttl(ttl_path, "2020-01-01")
    jsonld_path = tmp_path / "out.jsonld"
    csv_path = tmp_path / "out.csv"
    jsonld_path.write_bytes(b'{"same": true}')
    csv_path.write_bytes(b"same,csv\r\n")

    generated = {jsonld_path: b'{"same": true}', csv_path: b"same,csv\r\n"}
    changed = stamp_if_changed(ttl_path, [jsonld_path, csv_path], generated)

    assert changed is False
    assert jsonld_path.read_bytes() == b'{"same": true}'
    assert csv_path.read_bytes() == b"same,csv\r\n"
    assert '"2020-01-01"' in ttl_path.read_text()


def test_stamp_if_changed_treats_missing_payload_file_as_changed(tmp_path):
    ttl_path = tmp_path / "dataset.ttl"
    _write_ttl(ttl_path, "2020-01-01")
    jsonld_path = tmp_path / "out.jsonld"  # does not exist yet
    csv_path = tmp_path / "out.csv"
    csv_path.write_bytes(b"a,b\r\n")

    generated = {jsonld_path: b'{"first": true}', csv_path: b"a,b\r\n"}
    changed = stamp_if_changed(ttl_path, [jsonld_path, csv_path], generated)

    assert changed is True
    assert jsonld_path.read_bytes() == b'{"first": true}'
    assert '"2020-01-01"' not in ttl_path.read_text()
