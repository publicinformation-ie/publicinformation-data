import io
from pathlib import Path

import pytest

from lib.step_journal import Journal, Progress, fingerprint, partial_path, read_journal

HEADER = {"version": 1, "step": "s"}


def test_partial_path():
    assert partial_path(Path("/x/output.json")) == Path("/x/output.partial.ndjson")


def test_fingerprint(tmp_path):
    f = tmp_path / "in.json"
    f.write_text("abc")
    assert fingerprint(f) == [3, f.stat().st_mtime_ns]
    assert fingerprint(None) is None
    assert fingerprint(tmp_path / "missing") is None
    # A directory's mtime changes whenever a step creates a file in it.
    assert fingerprint(tmp_path) is None


def test_records_are_readable_before_close(tmp_path):
    path = tmp_path / "output.partial.ndjson"
    journal = Journal.create(path, HEADER)
    journal.append([{"n": 1}, {"n": 2}])
    journal.append([{"n": 3}])
    assert read_journal(path) == (HEADER, [{"n": 1}, {"n": 2}, {"n": 3}])
    journal.close()


def test_truncated_last_line_is_dropped(tmp_path):
    path = tmp_path / "output.partial.ndjson"
    journal = Journal.create(path, HEADER)
    journal.append([{"n": 1}, {"name": "é" * 5}])
    journal.close()
    path.write_bytes(path.read_bytes()[:-5])  # cuts inside a UTF-8 character
    assert read_journal(path)[1] == [{"n": 1}]

    journal = Journal.reopen(path)
    journal.append([{"n": 3}])
    journal.close()
    assert read_journal(path)[1] == [{"n": 1}, {"n": 3}]


def test_corrupt_middle_line_names_file_and_line(tmp_path):
    path = tmp_path / "output.partial.ndjson"
    path.write_text('{"version": 1}\n{"n": 1}\nnot json\n{"n": 2}\n')
    with pytest.raises(ValueError, match=r"output\.partial\.ndjson.*line 3"):
        read_journal(path)


def test_awkward_strings_round_trip(tmp_path):
    path = tmp_path / "output.partial.ndjson"
    record = {"text": "a\nb\r\nc é \u2028 \u2029"}
    journal = Journal.create(path, HEADER)
    journal.append([record])
    journal.close()
    assert read_journal(path)[1] == [record]


def test_progress_limits_errors_and_omits_context():
    stream = io.StringIO()
    progress = Progress(stream)
    for i in range(7):
        progress.error({"error_type": "Boom", "error_message": f"message-{i}",
                        "context": {"name": "SECRET"}})
    lines = stream.getvalue().splitlines()
    assert [line for line in lines if "message-" in line] == [
        f"Boom: message-{i}" for i in range(5)]
    assert len([line for line in lines if "errors.partial.ndjson" in line]) == 1
    assert "SECRET" not in stream.getvalue()
