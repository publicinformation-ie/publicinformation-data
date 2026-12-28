"""The comparisons behind scripts/replay_foi_rows.py and replay_foi_discovery.py."""
import pytest

from scripts.foi_replay_common import diff_files, diff_records
from scripts.replay_foi_discovery import CachedPages


def test_diff_files_reports_changed_added_and_missing(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(), new.mkdir()
    for folder, files in ((old, {"a": "1", "b": "2", "c": "3"}), (new, {"a": "1", "b": "x", "d": "4"})):
        for name, text in files.items():
            (folder / name).write_text(text)
    assert diff_files(old, new) == ["b: changed", "c: only in old", "d: only in new"]
    assert diff_files(old, old) == []


def rec(body, value):
    return {"public_body_id": body, "file_url": value}


def test_diff_records_ignores_the_order_of_bodies_only():
    assert diff_records([rec(1, "a"), rec(2, "b")], [rec(2, "b"), rec(1, "a")], set()) == []
    assert diff_records([rec(1, "a"), rec(1, "b")], [rec(1, "b"), rec(1, "a")], set()) == [1]


def test_diff_records_skips_listed_bodies():
    assert diff_records([rec(1, "a"), rec(2, "b")], [rec(1, "a"), rec(2, "c"), rec(3, "d")], {2}) == [3]


class Response:
    status_code, url, encoding, content = 200, "https://a.ie/", "utf-8", "é".encode()
    headers = {"Content-Type": "text/html"}
    text = "é"


def test_saved_pages_replay_the_same_response_and_error(tmp_path):
    calls = []

    def real(method, url, **kwargs):
        calls.append(url)
        if url.endswith("bad"):
            raise TimeoutError("slow")
        return Response()

    record = CachedPages(tmp_path, real)
    assert record("GET", "https://a.ie/").text == "é"
    with pytest.raises(Exception, match="slow"):
        record("GET", "https://a.ie/bad")

    replay = CachedPages(tmp_path, None)
    assert replay("GET", "https://a.ie/", allow_redirects=True).content == "é".encode()
    with pytest.raises(Exception, match="slow") as error:
        replay("GET", "https://a.ie/bad")
    assert type(error.value).__name__ == "TimeoutError"
    assert len(calls) == 2
    with pytest.raises(LookupError):
        replay("GET", "https://a.ie/never-saved")
    assert replay.misses() == ["GET https://a.ie/never-saved"]
