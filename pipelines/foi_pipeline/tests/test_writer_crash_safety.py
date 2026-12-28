"""Interrupted writes, scopes, replaced files and dirty IDs."""
import errno
import json
import shutil

import pytest

from lib.file_utils import IncrementalWriter, append_error, read_json, write_json


def _results(folder):
    return read_json(folder / "output.json")["results"]


def _writer(folder, **kwargs):
    return IncrementalWriter(folder / "output.json", "s", **kwargs)


def _output(folder, records, completed_at="t"):
    write_json(folder / "output.json",
               {"metadata": {"step": "s", "completed_at": completed_at}, "results": records})


# 1. A cut-short append

def test_an_append_cut_at_any_byte_is_all_or_nothing(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    w = _writer(source)
    partial = source / "output.partial.ndjson"
    start = partial.stat().st_size
    w.append([{"public_body_id": 1, "n": n, "text": "é"} for n in range(3)])
    data = partial.read_bytes()
    for cut in range(start, len(data) + 1):
        folder = tmp_path / str(cut)
        folder.mkdir()
        (folder / "output.partial.ndjson").write_bytes(data[:cut])
        resumed = _writer(folder)
        assert len(resumed.results) in (0, 3), cut
        assert resumed.is_processed(1) == (len(resumed.results) == 3), cut


class _DiskFull:
    """Writes half of the next write, then fails."""

    def __init__(self, file):
        self.file = file

    def write(self, data):
        self.file.write(data[:len(data) // 2])
        self.file.flush()
        raise OSError(errno.ENOSPC, "disk full")

    def __getattr__(self, name):
        return getattr(self.file, name)


def test_a_failed_write_leaves_no_torn_line(tmp_path):
    from lib.step_journal import Journal, read_journal
    journal = Journal.create(tmp_path / "j.ndjson", {"version": 1})
    journal.append([{"n": 1}])
    real = journal._file
    journal._file = _DiskFull(real)
    with pytest.raises(OSError):
        journal.append([{"n": 2}])
    journal._file = real
    journal.append([{"n": 3}])
    journal.close()
    assert read_journal(tmp_path / "j.ndjson")[1] == [{"n": 1}, {"n": 3}]


# 2. Scope

def _interrupted(tmp_path, **kwargs):
    _output(tmp_path, [{"public_body_id": 1}, {"public_body_id": 2}])
    _writer(tmp_path, **kwargs).append([{"public_body_id": 3}])
    return (tmp_path / "output.partial.ndjson").read_bytes()


@pytest.mark.parametrize("earlier,later", [
    ({"force": True}, {"force": True, "target_public_body": 1}),
    ({}, {"force": True, "target_public_body": 1}),
    ({"target_public_body": 1}, {"force": True, "target_public_body": 2}),
    ({}, {"force": True, "target_key": "a"}),
    ({"target_public_body": 1}, {}),
])
def test_another_scope_is_refused_and_keeps_the_partial_file(tmp_path, earlier, later):
    before = _interrupted(tmp_path, **earlier)
    with pytest.raises(ValueError) as error:
        _writer(tmp_path, **later)
    assert (tmp_path / "output.partial.ndjson").read_bytes() == before
    message = str(error.value)
    flag = "--public-body 1" if earlier.get("target_public_body") else "without --public-body"
    assert flag in message
    assert "--force without --public-body/--doc" in message


def test_scoped_force_of_the_same_scope_starts_again(tmp_path):
    _interrupted(tmp_path, target_public_body=1)
    w = _writer(tmp_path, force=True, target_public_body=1)
    assert [r["public_body_id"] for r in w.results] == [2]


def test_unscoped_force_sets_partials_aside_until_it_succeeds(tmp_path):
    _interrupted(tmp_path, target_public_body=1)
    _writer(tmp_path, force=True).append([{"public_body_id": 4}])
    w = _writer(tmp_path, force=True)
    stale = sorted(p.name for p in tmp_path.glob("*.stale-*"))
    assert stale == ["output.partial.stale-1.ndjson", "output.partial.stale-2.ndjson"]
    w.finalize()
    assert list(tmp_path.glob("*.stale-*")) == []


def test_a_resumed_forced_run_also_removes_stale_files(tmp_path):
    _interrupted(tmp_path)
    _writer(tmp_path, force=True)
    _writer(tmp_path).finalize()
    assert list(tmp_path.glob("*.stale-*")) == []


def test_an_ordinary_run_keeps_stale_files(tmp_path):
    source = tmp_path / "input.json"
    source.write_text("one")
    _writer(tmp_path, input_path=source).append([{"public_body_id": 1}])
    source.write_text("two")
    w = _writer(tmp_path, input_path=source)
    w.append([{"public_body_id": 2}])
    source.write_text("three")
    w = _writer(tmp_path, input_path=source)
    w.finalize()
    assert len(list(tmp_path.glob("*.stale-*"))) == 2


# 3. output.json replaced between crash and resume

def test_output_replaced_after_a_crash_stops_the_run(tmp_path):
    _interrupted(tmp_path)
    _output(tmp_path, [{"public_body_id": 9}])
    before = (tmp_path / "output.partial.ndjson").read_bytes()
    with pytest.raises(ValueError, match="(?s)output.json.*output.partial.ndjson.*--force"):
        _writer(tmp_path)
    assert (tmp_path / "output.partial.ndjson").read_bytes() == before


def test_output_removed_after_a_crash_stops_the_run(tmp_path):
    _interrupted(tmp_path)
    (tmp_path / "output.json").unlink()
    with pytest.raises(ValueError, match="output.json"):
        _writer(tmp_path)


def test_output_touched_but_unchanged_resumes(tmp_path):
    _interrupted(tmp_path)
    path = tmp_path / "output.json"
    path.write_bytes(path.read_bytes())
    assert _writer(tmp_path).processed_keys == {1, 2, 3}


def test_a_forced_run_ignores_a_replaced_output(tmp_path):
    _interrupted(tmp_path, force=True)
    _output(tmp_path, [{"public_body_id": 9}])
    assert _writer(tmp_path).processed_keys == {3}


def test_finalize_writes_the_same_bytes_as_write_json(tmp_path):
    record = {"public_body_id": 1, "t": "é \u2028 \"q\" \n", "f": 1.5e-7, "n": None,
              "nested": [{}, []], 2: True}
    w = _writer(tmp_path, record_completed_at=False)
    w.append([record])
    w.finalize()
    write_json(tmp_path / "expected.json", {"metadata": {"step": "s"}, "results": [record]})
    assert (tmp_path / "output.json").read_bytes() == (tmp_path / "expected.json").read_bytes()


# 4. Input fingerprint and new upstream dirty IDs

def _input(path, records, completed_at="t1"):
    write_json(path, {"metadata": {"step": "up", "completed_at": completed_at},
                      "results": records})


def _with_input(tmp_path, records, **kwargs):
    source = tmp_path / "input.json"
    _input(source, records)
    _writer(tmp_path, input_path=source, **kwargs).append([{"public_body_id": 1}])
    return source


def test_an_identical_upstream_rerun_keeps_the_progress(tmp_path):
    records = [{"completed_at": "a"}]
    source = _with_input(tmp_path, records)
    _input(source, records, completed_at="t2")
    assert _writer(tmp_path, input_path=source).processed_keys == {1}


@pytest.mark.parametrize("records,metadata_time", [
    ([{"completed_at": "b"}], "t1"),       # a record's own field
    ([{"completed_at": "a"}, {}], "t2"),
])
def test_a_changed_input_starts_again(tmp_path, records, metadata_time):
    source = _with_input(tmp_path, [{"completed_at": "a"}])
    _input(source, records, completed_at=metadata_time)
    assert _writer(tmp_path, input_path=source).processed_keys == set()


def test_completed_at_is_only_ignored_in_the_leading_metadata(tmp_path):
    source = tmp_path / "input.json"
    text = '{\n  "results": [],\n  "metadata": {\n    "completed_at": "%s"\n  }\n}'
    source.write_text(text % "t1")
    _writer(tmp_path, input_path=source).append([{"public_body_id": 1}])
    source.write_text(text % "t2")
    assert _writer(tmp_path, input_path=source).processed_keys == set()


def test_dirty_ids_added_upstream_after_the_crash_stay_pending(tmp_path):
    _output(tmp_path, [{"public_body_id": 1}, {"public_body_id": 2}])
    (tmp_path / "up").mkdir()
    up = tmp_path / "up" / "dirty_ids.json"
    write_json(up, [1])
    _writer(tmp_path, upstream_dirty_path=up).append([{"public_body_id": 1}])
    write_json(up, [1, 2])
    w = _writer(tmp_path, upstream_dirty_path=up)
    assert w.is_processed(2)
    w.finalize()
    assert read_json(up) == [2]
    assert read_json(tmp_path / "dirty_ids.json") == [1]


# 7. Dirty IDs added by the step

def test_dirty_ids_added_by_the_step_survive_a_crash(tmp_path):
    w = _writer(tmp_path)
    w.dirty_body_ids.add(5)
    w.append([{"public_body_id": 1}])
    w.dirty_body_ids.add(6)
    w.append([])
    _writer(tmp_path).finalize()
    assert read_json(tmp_path / "dirty_ids.json") == [5, 6]


# keep_pending()

def _pending_run(tmp_path, dirty=(1, 2)):
    """A step folder and an upstream dirty file, and a writer factory for them."""
    folder = tmp_path / "step"
    folder.mkdir()
    upstream = tmp_path / "dirty_ids.json"
    write_json(upstream, list(dirty))
    return folder, upstream, lambda: _writer(folder, upstream_dirty_path=upstream)


def test_a_pending_id_survives_a_crash(tmp_path):
    folder, upstream, open_writer = _pending_run(tmp_path)
    w = open_writer()
    w.keep_pending(1)
    w.append([{"public_body_id": 1}])

    resumed = open_writer()  # no finalize(): the first run crashed
    assert resumed.is_processed(1)
    resumed.append([{"public_body_id": 2}])
    resumed.finalize()
    assert read_json(upstream) == [1]


def test_a_pending_id_survives_two_crashes_and_an_empty_append(tmp_path):
    folder, upstream, open_writer = _pending_run(tmp_path, dirty=())
    w = open_writer()
    w.keep_pending(3)
    w.append([])
    open_writer().append([{"public_body_id": 2}])
    open_writer().finalize()
    assert read_json(upstream) == [3]


@pytest.mark.parametrize("fail_on", ["output.json", "dirty_ids.json"])
def test_a_pending_id_survives_a_crash_inside_finalize(tmp_path, monkeypatch, fail_on):
    """Including an ID added after the last append()."""
    from lib import file_utils
    folder, upstream, open_writer = _pending_run(tmp_path)
    w = open_writer()
    w.append([{"public_body_id": 1}])
    w.keep_pending(1)
    real = file_utils.write_json

    def crash(path, data):
        if path == folder / fail_on:
            raise KeyboardInterrupt
        real(path, data)

    monkeypatch.setattr(file_utils, "write_json", crash)
    with pytest.raises(KeyboardInterrupt):
        w.finalize()
    monkeypatch.setattr(file_utils, "write_json", real)
    open_writer()  # interrupted again, straight after resuming
    open_writer().finalize()
    assert read_json(upstream) == [1]


def test_an_id_added_after_the_last_append_is_lost_in_a_crash(tmp_path):
    """Why a step must call keep_pending() before it appends the body's records."""
    folder, upstream, open_writer = _pending_run(tmp_path)
    w = open_writer()
    w.append([{"public_body_id": 1}])
    w.keep_pending(1)
    open_writer().finalize()
    assert read_json(upstream) == []
