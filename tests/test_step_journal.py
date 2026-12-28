import hashlib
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
    assert fingerprint(f) == hashlib.sha256(b"abc").hexdigest()
    assert fingerprint(None) is None
    assert fingerprint(tmp_path / "missing") is None
    # A directory has no content to hash.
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


def test_progress_shows_error_types_and_counts_only():
    stream = io.StringIO()
    progress = Progress(stream, interval=0)
    for i in range(7):
        progress.error({"error_type": "Boom", "error_message": f"CELL-TEXT-{i}",
                        "context": {"name": "SECRET"}})
    progress.error({"error_type": "Bang", "error_message": "CELL-TEXT"})
    lines = stream.getvalue().splitlines()
    assert [line for line in lines if line.startswith(("Boom", "Bang"))] == [
        "Boom: see errors.partial.ndjson, then errors.json",
        "Bang: see errors.partial.ndjson, then errors.json"]
    assert "8 error(s)" in lines[-1]
    assert "CELL-TEXT" not in stream.getvalue() and "SECRET" not in stream.getvalue()
