"""CSV disclosure logs, listed in find_disclosure_files/override.json."""
import json

import pytest

from lib.tabular_files import read_csv
from steps.transform_disclosure_files.process import DisclosureFileCache, _process_single_file
from steps.verify_disclosure_files.process import _verify_one

HEADER = "FOI reference,Requester Type,Request Details,Decision Taken,Decision Date\r\n"
URL = "https://x.ie/log.csv"


@pytest.mark.parametrize("data, encoding", [
    ("a,€\r\n".encode("utf-8"), "utf-8"),
    ("a,€\r\n".encode("utf-8-sig"), "utf-8-sig"),
    ("a,€\r\n".encode("cp1252"), "cp1252"),
])
def test_encodings(data, encoding):
    assert read_csv(data) == ([["a", "€"]], encoding)


def test_blank_cells_and_trailing_blank_rows():
    assert read_csv(b'a,,"b\nc"\r\n,,\r\n')[0] == [["a", None, "b\nc"]]


@pytest.mark.parametrize("data", [b"a\x00b", b"\x81\x8d", b'a,"b'])
def test_unreadable_is_an_error(data):
    with pytest.raises(ValueError):
        read_csv(data)


def _run(tmp_path, text, layouts=None):
    cache = DisclosureFileCache(tmp_path / "cache")
    cache._get_cache_path(URL).write_bytes(text.encode("utf-8"))
    item = {"public_body_id": 1, "file_url": URL, "file_type": "csv"}
    results, done = _process_single_file(item, cache, tmp_path, csv_layouts=layouts or {})
    errors = tmp_path / "errors.partial.ndjson"
    errors = errors if errors.exists() else tmp_path / "errors.json"
    return results, errors.read_text() if errors.exists() else ""


def test_csv_rows(tmp_path):
    results, errors = _run(tmp_path, HEADER + "R1,Journalist,Fees,Grant,21/02/2025\r\n")
    assert results[0]["rows"][1] == ["R1", "Journalist", "Fees", "Grant", "21/02/2025"]
    assert results[0]["csv_encoding"] == "utf-8"
    assert not errors


SHIFTED = HEADER + ("R1,Journalist,Fees,Grant,21/02/2025\r\n"
                    "R2,02/01/2026,Journalist,Vacancies,20/01/2026\r\n")


def test_row_in_another_layout_is_left_out_with_an_error(tmp_path):
    results, errors = _run(tmp_path, SHIFTED)
    assert len(results[0]["rows"]) == 2
    assert "CsvRowsNotInHeaderLayout" in errors and "Vacancies" not in errors


LAYOUT = {URL: {"reason": "x", "second_layout": [
    "FOI reference", "Date Received", "Requester Type", "Request Details", "Decision Date"]}}


def test_listed_second_layout_is_placed_by_name(tmp_path):
    results, errors = _run(tmp_path, SHIFTED, LAYOUT)
    assert results[0]["rows"] == [
        ["FOI reference", "Requester Type", "Request Details", "Decision Taken",
         "Decision Date", "Date Received"],
        ["R1", "Journalist", "Fees", "Grant", "21/02/2025", None],
        ["R2", "Journalist", "Vacancies", None, "20/01/2026", "02/01/2026"],
    ]
    assert not errors


def test_row_that_does_not_fit_the_listed_layout_is_left_out(tmp_path):
    text = SHIFTED + "R3,02/01/2026,Somebody,Text,20/01/2026\r\n"
    results, errors = _run(tmp_path, text, LAYOUT)
    assert len(results[0]["rows"]) == 3
    assert "CsvRowsNotInHeaderLayout" in errors


def test_verify_scores_csv(tmp_path):
    cache = DisclosureFileCache(tmp_path / "cache")
    cache._get_cache_path(URL).write_bytes(b"FOI reference,Decision Taken\r\n")
    item = {"public_body_id": 1, "file_url": URL, "file_type": "csv", "link_text": ""}
    assert _verify_one(item, cache, tmp_path)["verification_status"] == "verified"
