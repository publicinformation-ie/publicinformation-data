"""Errors and logs of the FOI steps survive an interrupted run."""
import json

import pytest

from lib.file_utils import IncrementalWriter, read_json, write_json
from steps.extract_disclosures_normalize_header import process as header_step
from steps.extract_disclosures_split_combined_columns import process as split_step
from steps.find_foi_pages import process as foi_step
from steps.normalize_disclosure_cells import process as cells_step


def _input(*names):
    return {"results": [
        {"file_url": f"https://x.ie/{n}.pdf", "public_body_id": i, "file_type": "pdf",
         "rows": [["Ref"], [" 1 "]], "header_row_idx": 0}
        for i, n in enumerate(names)]}


def _writer(tmp_path):
    return IncrementalWriter(tmp_path / "output.json", "s", key_field="file_url")


def _interrupted_then_resumed(tmp_path, run):
    """Run, dying as the second record is saved, then resume to the end."""
    writer = _writer(tmp_path)
    save, calls = writer.append, []

    def die_on_second(items):
        calls.append(items)
        if len(calls) == 2:
            raise KeyboardInterrupt
        save(items)

    writer.append = die_on_second
    with pytest.raises(KeyboardInterrupt):
        run(writer)
    writer = _writer(tmp_path)
    run(writer)
    writer.finalize()
    return writer


def test_normalize_header_errors_survive_a_crash(tmp_path):
    data = _input("a", "b", "c")
    write_json(tmp_path / "header_overrides.json", {
        item["file_url"]: {"action": "exclude", "reason": "not a log " * 40}
        for item in data["results"]})
    _interrupted_then_resumed(
        tmp_path, lambda w: header_step.process(data, tmp_path, w))
    errors = read_json(tmp_path / "errors.json")
    # Exactly as the step writes them: no step or timestamp, nothing truncated.
    assert errors == [
        {"error_type": "ExcludedFile",
         "error_message": "Not published: " + "not a log " * 40,
         "context": {"file_url": item["file_url"],
                     "public_body_id": item["public_body_id"]}}
        for item in data["results"]]


def test_split_columns_errors_survive_a_crash(tmp_path, monkeypatch):
    data = _input("a", "b", "c")
    monkeypatch.setattr(split_step, "split_file", lambda item: (
        item, [{"error_type": "UnsplittableRow", "context": {"f": item["file_url"]}}]))
    write_json(tmp_path / "errors.json", [{"error_type": "FromTheLastRun"}])
    _interrupted_then_resumed(
        tmp_path, lambda w: split_step.process(data, tmp_path, w))
    assert read_json(tmp_path / "errors.json") == [
        {"error_type": "UnsplittableRow", "context": {"f": item["file_url"]}}
        for item in data["results"]]


def _changes(tmp_path):
    return read_json(tmp_path / "changes.json")


def test_changes_json_is_written_once_at_the_end(tmp_path, monkeypatch):
    data = _input("a", "b", "c")
    writes = []
    real = cells_step.write_json
    monkeypatch.setattr(cells_step, "write_json",
                        lambda p, d: (writes.append(len(d)), real(p, d)))
    writer = _writer(tmp_path)
    cells_step.process(data, tmp_path, writer)
    assert writes == [0, 3]  # emptied at the start, then the whole log
    assert [(c["file_url"], c["before"], c["after"]) for c in _changes(tmp_path)] == [
        (item["file_url"], " 1 ", "1") for item in data["results"]]
    assert not (tmp_path / "changes.partial.ndjson").exists()


@pytest.mark.parametrize("force", [False, True])
def test_changes_survive_a_crash_without_repeats(tmp_path, force):
    data = _input("a", "b", "c")
    write_json(tmp_path / "changes.json", [{"file_url": "old"}])
    forced = [force]
    _interrupted_then_resumed(
        tmp_path,
        lambda w: cells_step.process(data, tmp_path, w, force=forced.pop() if forced else False))
    expected = [] if force else ["old"]
    assert [c["file_url"] for c in _changes(tmp_path)] == expected + [
        item["file_url"] for item in data["results"]]
    assert not (tmp_path / "changes.partial.ndjson").exists()


def test_changes_not_repeated_if_death_follows_the_final_write(tmp_path, monkeypatch):
    from pathlib import Path
    data = _input("a", "b")
    real = Path.unlink

    def die(self, *args, **kwargs):
        if self.name == "changes.partial.ndjson":
            raise KeyboardInterrupt
        real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", die)
    with pytest.raises(KeyboardInterrupt):
        cells_step.process(data, tmp_path, _writer(tmp_path))
    monkeypatch.undo()
    writer = _writer(tmp_path)
    cells_step.process(data, tmp_path, writer)
    writer.finalize()
    assert [c["file_url"] for c in _changes(tmp_path)] == [
        item["file_url"] for item in data["results"]]


def test_retry_leaves_no_partial_files_and_keeps_its_errors(tmp_path, requests_mock):
    body = {"public_body_id": 1, "name": "A", "official_website_url": "https://a.ie/",
            "is_reachable": True}
    write_json(tmp_path / "input.json", {"results": [body]})
    write_json(tmp_path / "output.json", {"metadata": {}, "results": []})
    write_json(tmp_path / "errors.json", [{"context": {"public_body_id": 1}}])
    requests_mock.get("https://a.ie/", text="<html></html>")
    foi_step.retry(tmp_path / "input.json", tmp_path / "output.json", tmp_path)
    assert list(tmp_path.glob("*.ndjson")) == []
    errors = json.loads((tmp_path / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["FoiPageNotFound"]


def test_retry_refuses_while_a_run_is_unfinished(tmp_path, requests_mock):
    write_json(tmp_path / "input.json", {"results": []})
    write_json(tmp_path / "output.json", {"metadata": {}, "results": []})
    write_json(tmp_path / "errors.json", [{"context": {"public_body_id": 1}}])
    (tmp_path / "output.partial.ndjson").write_text("{}\n")
    before = (tmp_path / "output.json").read_bytes()
    with pytest.raises(SystemExit) as stop:
        foi_step.retry(tmp_path / "input.json", tmp_path / "output.json", tmp_path)
    assert stop.value.code != 0
    assert (tmp_path / "output.json").read_bytes() == before
    assert read_json(tmp_path / "errors.json") == [{"context": {"public_body_id": 1}}]
