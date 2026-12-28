import json
from pathlib import Path

import pytest

from lib.file_utils import (
    append_error,
    read_json,
    sanitize_error_context,
    sanitize_url_for_logging,
    write_json,
    write_status,
)


def test_write_and_read_json(tmp_path):
    data = [{"key": "value", "num": 42}]
    write_json(tmp_path / "out.json", data)
    assert read_json(tmp_path / "out.json") == data


def test_write_json_uses_utf8(tmp_path):
    data = {"name": "Déartment"}
    write_json(tmp_path / "out.json", data)
    raw = (tmp_path / "out.json").read_text(encoding="utf-8")
    assert "Déartment" in raw


def test_read_json_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_json(tmp_path / "missing.json")


def test_append_error_creates_file(tmp_path):
    error = {
        "step": "test_step",
        "timestamp": "2026-01-01T00:00:00+00:00",
        "error_type": "ValueError",
        "error_message": "something broke",
        "context": {"url": "https://example.com"},
    }
    append_error(tmp_path, error)
    errors = read_json(tmp_path / "errors.json")
    assert len(errors) == 1
    assert errors[0]["error_type"] == "ValueError"


def test_append_error_accumulates(tmp_path):
    for i in range(3):
        append_error(tmp_path, {"step": "s", "timestamp": "t", "error_type": f"E{i}", "error_message": "", "context": {}})
    errors = read_json(tmp_path / "errors.json")
    assert len(errors) == 3
    assert errors[2]["error_type"] == "E2"


def test_write_status(tmp_path):
    write_status(tmp_path, 286)
    status = read_json(tmp_path / "pipeline-status.json")
    assert status["record_count"] == 286
    assert "completed_at" in status
    # ISO-8601 with timezone
    assert "T" in status["completed_at"]
    assert "+" in status["completed_at"] or "Z" in status["completed_at"]


class TestSanitizeUrlForLogging:
    """Tests for URL sanitization in logs."""

    def test_full_url_returns_domain_only(self):
        result = sanitize_url_for_logging("https://www.gov.ie/en/department/?param=value")
        assert result == "www.gov.ie"

    def test_http_url(self):
        result = sanitize_url_for_logging("http://health.gov.ie/path/")
        assert result == "health.gov.ie"

    def test_url_with_port(self):
        result = sanitize_url_for_logging("https://example.com:8443/path")
        assert result == "example.com:8443"

    def test_invalid_url(self):
        assert sanitize_url_for_logging(None) == "[invalid-url]"
        assert sanitize_url_for_logging("") == "[invalid-url]"
        assert sanitize_url_for_logging("not a url") == "[invalid-url]"
        assert sanitize_url_for_logging(123) == "[invalid-url]"

    def test_long_domain_truncated(self):
        long_domain = "a" * 60 + ".com"
        result = sanitize_url_for_logging(f"https://{long_domain}/path")
        assert len(result) <= 50
        assert "..." in result


class TestSanitizeErrorContext:
    """Tests for error context sanitization."""

    def test_url_sanitized_in_context(self):
        context = {
            "url": "https://example.com/secret/path?key=value",
            "name": "Test Body"
        }
        result = sanitize_error_context(context)
        assert result["url"] == "example.com"
        assert result["name"] == "Test Body"

    def test_api_key_redacted(self):
        context = {
            "api_key": "secret-key-12345",
            "url": "https://example.com"
        }
        result = sanitize_error_context(context)
        assert result["api_key"] == "[REDACTED]"
        assert result["url"] == "example.com"

    def test_case_insensitive_redaction(self):
        context = {
            "API_KEY": "secret",
            "Token": "token123",
            "PASSWORD": "pass"
        }
        result = sanitize_error_context(context)
        assert result["API_KEY"] == "[REDACTED]"
        assert result["Token"] == "[REDACTED]"
        assert result["PASSWORD"] == "[REDACTED]"

    def test_long_value_truncated(self):
        context = {
            "message": "A" * 300
        }
        result = sanitize_error_context(context)
        assert len(result["message"]) <= 200
        assert result["message"].endswith("...")

    def test_non_dict_returns_empty(self):
        assert sanitize_error_context(None) == {}
        assert sanitize_error_context("string") == {}
        assert sanitize_error_context(123) == {}


import sys
from lib.file_utils import IncrementalWriter


class TestIncrementalWriter:
    def test_fresh_start_empty_results(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        assert w.results == []
        assert w.processed_keys == set()

    def test_resume_loads_existing_results(self, tmp_path):
        existing = {
            "metadata": {"step": "test_step"},
            "results": [
                {"public_body_id": 1, "name": "A"},
                {"public_body_id": 2, "name": "B"},
            ],
        }
        write_json(tmp_path / "output.json", existing)
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        assert len(w.results) == 2
        assert w.processed_keys == {1, 2}

    def test_force_ignores_existing_output(self, tmp_path):
        existing = {
            "metadata": {"step": "test_step"},
            "results": [{"public_body_id": 1}],
        }
        write_json(tmp_path / "output.json", existing)
        w = IncrementalWriter(tmp_path / "output.json", "test_step", force=True)
        assert w.results == []
        assert w.processed_keys == set()

    def test_force_with_target_public_body_preserves_other_bodies(self, tmp_path):
        existing = {
            "metadata": {"step": "test_step"},
            "results": [{"public_body_id": 1}, {"public_body_id": 2}],
        }
        write_json(tmp_path / "output.json", existing)
        w = IncrementalWriter(tmp_path / "output.json", "test_step", force=True,
                              target_public_body=2)
        # body 2 evicted for re-processing; body 1 retained
        assert len(w.results) == 1
        assert w.results[0]["public_body_id"] == 1
        assert 1 in w.processed_keys
        assert 2 not in w.processed_keys

    def test_is_processed_returns_true_for_loaded_key(self, tmp_path):
        existing = {
            "metadata": {"step": "test_step"},
            "results": [{"public_body_id": 42}],
        }
        write_json(tmp_path / "output.json", existing)
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        assert w.is_processed(42) is True
        assert w.is_processed(99) is False

    def test_append_empty_writes_partial_and_prints_dot(self, tmp_path, capsys):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.append([])
        out = capsys.readouterr().out
        assert "." in out
        assert (tmp_path / "output.partial.ndjson").exists()
        assert not (tmp_path / "output.json").exists()

    def test_append_items_extends_results_and_writes(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.append([{"public_body_id": 1, "val": "x"}])
        w.append([{"public_body_id": 2, "val": "y"}, {"public_body_id": 2, "val": "z"}])
        assert len(w.results) == 3
        w.finalize()
        data = read_json(tmp_path / "output.json")
        assert len(data["results"]) == 3

    def test_append_updates_processed_keys(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.append([{"public_body_id": 7}])
        assert 7 in w.processed_keys

    def test_append_empty_does_not_update_processed_keys(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.append([])
        assert w.processed_keys == set()

    def test_finalize_adds_completed_at(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.append([{"public_body_id": 1}])
        w.finalize()
        data = read_json(tmp_path / "output.json")
        assert "completed_at" in data["metadata"]

    def test_finalize_returns_count(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.append([{"public_body_id": 1}, {"public_body_id": 2}])
        assert w.finalize() == 2

    def test_finalize_prints_newline(self, tmp_path, capsys):
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.finalize()
        out = capsys.readouterr().out
        assert "\n" in out

    def test_custom_key_field(self, tmp_path):
        existing = {
            "metadata": {"step": "test_step"},
            "results": [{"file_url": "https://example.com/a.pdf"}],
        }
        write_json(tmp_path / "output.json", existing)
        w = IncrementalWriter(tmp_path / "output.json", "test_step", key_field="file_url")
        assert "https://example.com/a.pdf" in w.processed_keys

    def test_append_writes_atomically_via_tmp(self, tmp_path, monkeypatch):
        # Verify tmp file is used (replaced, not left behind)
        w = IncrementalWriter(tmp_path / "output.json", "test_step")
        w.append([{"public_body_id": 1}])
        w.finalize()
        assert not (tmp_path / "output.tmp").exists()
        assert (tmp_path / "output.json").exists()


class TestIncrementalWriterOverride:
    def test_override_records_preloaded(self, tmp_path):
        override_path = tmp_path / "override.json"
        write_json(override_path, [
            {"public_body_id": 99, "name": "Manual Body", "overridden": True, "source_method": "manual"}
        ])
        w = IncrementalWriter(tmp_path / "output.json", "test_step", override_path=override_path)
        assert 99 in w.processed_keys
        assert w.results[0]["public_body_id"] == 99
        assert w.results[0]["overridden"] is True

    def test_override_survives_force(self, tmp_path):
        override_path = tmp_path / "override.json"
        write_json(override_path, [
            {"public_body_id": 99, "name": "Manual Body", "overridden": True, "source_method": "manual"}
        ])
        w = IncrementalWriter(tmp_path / "output.json", "test_step", force=True, override_path=override_path)
        assert 99 in w.processed_keys
        assert len(w.results) == 1
        assert w.results[0]["public_body_id"] == 99

    def test_override_exact_duplicates_skipped(self, tmp_path):
        # Exact duplicate records in override.json are de-duped; distinct
        # records for the same body (e.g. multiple files) are all loaded.
        override_path = tmp_path / "override.json"
        record = {"public_body_id": 99, "name": "Only One", "overridden": True}
        write_json(override_path, [record, record])  # exact duplicate
        w = IncrementalWriter(tmp_path / "output.json", "test_step", override_path=override_path)
        assert len([r for r in w.results if r["public_body_id"] == 99]) == 1

    def test_override_multiple_records_same_body_all_loaded(self, tmp_path):
        override_path = tmp_path / "override.json"
        write_json(override_path, [
            {"public_body_id": 99, "file_url": "http://example.com/a.pdf", "overridden": True},
            {"public_body_id": 99, "file_url": "http://example.com/b.pdf", "overridden": True},
        ])
        w = IncrementalWriter(tmp_path / "output.json", "test_step", override_path=override_path)
        assert len([r for r in w.results if r["public_body_id"] == 99]) == 2

    def test_override_prints_notice(self, tmp_path, capsys):
        override_path = tmp_path / "override.json"
        write_json(override_path, [{"public_body_id": 99, "name": "Manual Body", "overridden": True}])
        IncrementalWriter(tmp_path / "output.json", "test_step", override_path=override_path)
        out = capsys.readouterr().out
        assert "Override" in out
        assert "99" in out

    def test_override_replaces_existing_output_record(self, tmp_path):
        output_path = tmp_path / "output.json"
        write_json(output_path, {
            "metadata": {"step": "test_step"},
            "results": [
                {"public_body_id": 99, "name": "Stale Name", "foi_page_url": "http://old.example.com", "disclosure_page_url": "http://old.example.com/disclosure"},
            ],
        })
        override_path = tmp_path / "override.json"
        write_json(override_path, [
            {"public_body_id": 99, "name": "Corrected Name", "foi_page_url": "http://new.example.com", "disclosure_page_url": "http://new.example.com/disclosure", "overridden": True},
        ])
        w = IncrementalWriter(output_path, "test_step", override_path=override_path)
        matching = [r for r in w.results if r["public_body_id"] == 99]
        assert len(matching) == 1
        assert matching[0]["name"] == "Corrected Name"
        assert matching[0].get("overridden") is True

    def test_override_missing_file_is_ignored(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "test_step",
                              override_path=tmp_path / "nonexistent.json")
        assert w.results == []
        assert w.processed_keys == set()

    def test_invalid_override_raises_with_body_id(self, tmp_path):
        schema = {
            "type": "object",
            "required": ["metadata", "results"],
            "properties": {
                "metadata": {"type": "object"},
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["public_body_id", "name"],
                        "properties": {
                            "public_body_id": {"type": "integer"},
                            "name": {"type": "string"},
                        },
                    },
                },
            },
        }
        write_json(tmp_path / "output_schema.json", schema)
        override_path = tmp_path / "override.json"
        write_json(override_path, [{"public_body_id": 99}])  # missing required "name"
        with pytest.raises(ValueError, match="99"):
            IncrementalWriter(tmp_path / "output.json", "test_step", override_path=override_path)


class TestIncrementalWriterDirtyPropagation:
    _RECORD = {"public_body_id": 99, "name": "Body", "foi_page_url": "http://x.com", "disclosure_page_url": "http://x.com/d"}

    def _output_with(self, tmp_path, records):
        p = tmp_path / "output.json"
        write_json(p, {"metadata": {"step": "test_step"}, "results": records})
        return p

    def test_evicts_record_matching_dirty_id(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        dirty_path = tmp_path / "dirty_ids.json"
        write_json(dirty_path, [99])
        w = IncrementalWriter(output_path, "test_step", upstream_dirty_path=dirty_path)
        assert 99 not in w.processed_keys
        assert all(r["public_body_id"] != 99 for r in w.results)

    def test_eviction_not_processed_so_step_reruns(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        dirty_path = tmp_path / "dirty_ids.json"
        write_json(dirty_path, [99])
        w = IncrementalWriter(output_path, "test_step", upstream_dirty_path=dirty_path)
        assert not w.is_processed(99)

    def test_evicts_by_public_body_id_when_key_is_file_url(self, tmp_path):
        record = {**self._RECORD, "file_url": "http://x.com/file.pdf", "file_type": "pdf"}
        output_path = self._output_with(tmp_path, [record])
        dirty_path = tmp_path / "dirty_ids.json"
        write_json(dirty_path, [99])
        w = IncrementalWriter(output_path, "test_step", key_field="file_url",
                              upstream_dirty_path=dirty_path)
        assert "http://x.com/file.pdf" not in w.processed_keys
        assert w.results == []

    def test_finalize_writes_dirty_ids_json_after_eviction(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        (tmp_path / "upstream").mkdir()
        dirty_path = tmp_path / "upstream" / "dirty_ids.json"
        write_json(dirty_path, [99])
        w = IncrementalWriter(output_path, "test_step", upstream_dirty_path=dirty_path)
        w.finalize()
        written = read_json(tmp_path / "dirty_ids.json")
        assert 99 in written

    def test_finalize_writes_empty_dirty_ids_when_no_eviction(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        w = IncrementalWriter(output_path, "test_step")
        w.finalize()
        written = read_json(tmp_path / "dirty_ids.json")
        assert written == []

    def test_override_marks_dirty_when_data_changes(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        changed = {**self._RECORD, "disclosure_page_url": "http://x.com/new"}
        override_path = tmp_path / "override.json"
        write_json(override_path, [changed])
        w = IncrementalWriter(output_path, "test_step", override_path=override_path)
        w.finalize()
        assert 99 in read_json(tmp_path / "dirty_ids.json")

    def test_override_does_not_mark_dirty_when_data_unchanged(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        override_path = tmp_path / "override.json"
        write_json(override_path, [self._RECORD])  # identical record
        w = IncrementalWriter(output_path, "test_step", override_path=override_path)
        w.finalize()
        assert read_json(tmp_path / "dirty_ids.json") == []

    def test_empty_upstream_dirty_file_is_ignored(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        dirty_path = tmp_path / "dirty_ids.json"
        write_json(dirty_path, [])
        w = IncrementalWriter(output_path, "test_step", upstream_dirty_path=dirty_path)
        assert 99 in w.processed_keys  # nothing evicted

    def test_nonexistent_upstream_dirty_file_is_ignored(self, tmp_path):
        output_path = self._output_with(tmp_path, [self._RECORD])
        w = IncrementalWriter(output_path, "test_step",
                              upstream_dirty_path=tmp_path / "nonexistent.json")
        assert 99 in w.processed_keys


import threading


def test_append_error_thread_safe(tmp_path):
    """Concurrent appends must not lose entries."""
    from lib.file_utils import append_error, read_json, write_json
    errors_path = tmp_path / "errors.json"
    write_json(errors_path, [])

    def add_error(i):
        append_error(tmp_path, {
            "step": "step",
            "timestamp": "2026-01-01T00:00:00+00:00",
            "error_type": "TestError",
            "error_message": f"error {i}",
            "context": {},
        })

    threads = [threading.Thread(target=add_error, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    errors = read_json(errors_path)
    assert len(errors) == 20, f"Expected 20 errors, got {len(errors)} — some were lost to race"


class TestIncrementalWriterTargetBody:
    def _output_with(self, tmp_path, records):
        p = tmp_path / "output.json"
        write_json(p, {"metadata": {"step": "test_step"}, "results": records})
        return p

    def test_target_body_evicts_only_that_body(self, tmp_path):
        records = [{"public_body_id": 1001}, {"public_body_id": 1002}, {"public_body_id": 1003}]
        output_path = self._output_with(tmp_path, records)
        w = IncrementalWriter(output_path, "test_step", target_public_body=1002)
        assert 1002 not in w.processed_keys
        assert 1001 in w.processed_keys
        assert 1003 in w.processed_keys
        assert all(r["public_body_id"] != 1002 for r in w.results)

    def test_target_body_not_processed_so_step_reruns(self, tmp_path):
        output_path = self._output_with(tmp_path, [{"public_body_id": 1002}])
        w = IncrementalWriter(output_path, "test_step", target_public_body=1002)
        assert not w.is_processed(1002)

    def test_target_body_marked_dirty_in_finalize(self, tmp_path):
        output_path = self._output_with(tmp_path, [{"public_body_id": 1002}])
        w = IncrementalWriter(output_path, "test_step", target_public_body=1002)
        w.finalize()
        assert 1002 in read_json(tmp_path / "dirty_ids.json")

    def test_target_body_none_is_noop(self, tmp_path):
        output_path = self._output_with(tmp_path, [{"public_body_id": 1001}])
        w = IncrementalWriter(output_path, "test_step", target_public_body=None)
        assert 1001 in w.processed_keys

    def test_target_body_evicts_all_file_rows_for_body(self, tmp_path):
        # key_field is file_url, but eviction is by public_body_id
        records = [
            {"public_body_id": 1002, "file_url": "a.pdf"},
            {"public_body_id": 1002, "file_url": "b.pdf"},
            {"public_body_id": 1003, "file_url": "c.pdf"},
        ]
        output_path = self._output_with(tmp_path, records)
        w = IncrementalWriter(output_path, "test_step", key_field="file_url",
                              target_public_body=1002)
        assert "a.pdf" not in w.processed_keys
        assert "b.pdf" not in w.processed_keys
        assert "c.pdf" in w.processed_keys


class TestDirtyIdsValidation:
    def test_read_dirty_ids_accepts_int_list(self, tmp_path):
        from lib.file_utils import read_dirty_ids
        p = tmp_path / "dirty_ids.json"
        write_json(p, [3, 1, 3])
        assert read_dirty_ids(p) == {1, 3}

    @pytest.mark.parametrize("payload", [{"a": 1}, ["1"], [True], 5])
    def test_read_dirty_ids_rejects_dict_strings_bools_scalar(self, tmp_path, payload):
        from lib.file_utils import read_dirty_ids
        p = tmp_path / "dirty_ids.json"
        write_json(p, payload)
        with pytest.raises(ValueError, match="dirty_ids.json"):
            read_dirty_ids(p)

    @pytest.mark.parametrize("payload", [{"a": 1}, ["1"]])
    def test_corrupt_upstream_dirty_file_raises(self, tmp_path, payload):
        output_path = tmp_path / "output.json"
        write_json(output_path, {"metadata": {}, "results": [{"public_body_id": 1}]})
        up = tmp_path / "upstream"
        up.mkdir()
        write_json(up / "dirty_ids.json", payload)
        with pytest.raises(ValueError, match="dirty_ids.json"):
            IncrementalWriter(output_path, "s", upstream_dirty_path=up / "dirty_ids.json")


class TestScopedRunUpstreamDirty:
    def _setup(self, tmp_path, dirty):
        output_path = tmp_path / "output.json"
        write_json(output_path, {"metadata": {}, "results": [
            {"public_body_id": 1}, {"public_body_id": 2}, {"public_body_id": 3}]})
        up = tmp_path / "upstream"
        up.mkdir()
        write_json(up / "dirty_ids.json", dirty)
        return output_path, up / "dirty_ids.json"

    def test_scoped_run_does_not_evict_other_upstream_dirty_bodies(self, tmp_path):
        out, up = self._setup(tmp_path, [2, 3])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up, target_public_body=1)
        assert {r["public_body_id"] for r in w.results} == {2, 3}
        assert w.processed_keys == {2, 3}

    def test_scoped_run_reports_deferred_dirty_bodies(self, tmp_path, capsys):
        out, up = self._setup(tmp_path, [2, 3])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up, target_public_body=1)
        assert w.deferred_dirty_body_ids == {2, 3}
        assert w._upstream_dirty_ids == {2, 3}
        assert w._upstream_dirty_path == up
        stdout = capsys.readouterr().out
        assert "deferred" in stdout and ": 2, 3" in stdout

    def test_scoped_run_evicts_target_even_if_not_dirty(self, tmp_path):
        out, up = self._setup(tmp_path, [2])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up, target_public_body=1)
        assert {r["public_body_id"] for r in w.results} == {2, 3}

    def test_unscoped_run_still_evicts_all_upstream_dirty(self, tmp_path):
        out, up = self._setup(tmp_path, [2, 3])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up)
        assert {r["public_body_id"] for r in w.results} == {1}


class TestDirtyStateLifecycle:
    def _out(self, tmp_path, ids):
        out_dir = tmp_path / "out"
        out_dir.mkdir(exist_ok=True)
        out = out_dir / "output.json"
        write_json(out, {"metadata": {}, "results": [{"public_body_id": i} for i in ids]})
        return out, out_dir / "dirty_ids.json"

    def _up(self, tmp_path, ids):
        d = tmp_path / "upstream"
        d.mkdir(exist_ok=True)
        write_json(d / "dirty_ids.json", ids)
        return d / "dirty_ids.json"

    def test_finalize_unions_with_previous_dirty_ids(self, tmp_path):
        out, own = self._out(tmp_path, [7])
        write_json(own, [5])
        IncrementalWriter(out, "s", target_public_body=7).finalize()
        assert read_json(own) == [5, 7]

    def test_consecutive_scoped_runs_keep_both_dirty_ids(self, tmp_path):
        out, own = self._out(tmp_path, [1, 2])
        IncrementalWriter(out, "s", target_public_body=1).finalize()
        IncrementalWriter(out, "s", target_public_body=2).finalize()
        assert read_json(own) == [1, 2]

    def test_finalize_removes_consumed_ids_from_upstream_file(self, tmp_path):
        out, own = self._out(tmp_path, [2, 3])
        up = self._up(tmp_path, [2, 3])
        IncrementalWriter(out, "s", upstream_dirty_path=up).finalize()
        assert read_json(up) == []
        assert read_json(own) == [2, 3]

    def test_scoped_finalize_keeps_deferred_ids_in_upstream_file(self, tmp_path):
        out, own = self._out(tmp_path, [1, 2, 3])
        up = self._up(tmp_path, [2, 3])
        IncrementalWriter(out, "s", upstream_dirty_path=up, target_public_body=1).finalize()
        assert read_json(up) == [2, 3]

    def test_scoped_finalize_consumes_target_from_upstream_file(self, tmp_path):
        out, own = self._out(tmp_path, [1, 2])
        up = self._up(tmp_path, [1, 2])
        IncrementalWriter(out, "s", upstream_dirty_path=up, target_public_body=1).finalize()
        assert read_json(up) == [2]

    def test_consumed_id_without_local_records_still_cascades(self, tmp_path):
        out, own = self._out(tmp_path, [1])
        up = self._up(tmp_path, [9])
        IncrementalWriter(out, "s", upstream_dirty_path=up).finalize()
        assert read_json(up) == []
        assert 9 in read_json(own)

    def test_crash_after_append_still_cascades_on_rerun(self, tmp_path):
        out, own = self._out(tmp_path, [4])
        up = self._up(tmp_path, [4])
        a = IncrementalWriter(out, "s", upstream_dirty_path=up)
        a.append([])
        assert read_json(up) == [4]
        b = IncrementalWriter(out, "s", upstream_dirty_path=up)
        assert b.dirty_body_ids == set()
        b.finalize()
        assert 4 in read_json(own)
        assert read_json(up) == []

    def test_upstream_file_untouched_if_finalize_not_reached(self, tmp_path):
        out, own = self._out(tmp_path, [2])
        up = self._up(tmp_path, [2])
        IncrementalWriter(out, "s", upstream_dirty_path=up)
        assert read_json(up) == [2]

    def test_finalize_does_not_create_missing_upstream_file(self, tmp_path):
        out, own = self._out(tmp_path, [2])
        up = tmp_path / "upstream" / "dirty_ids.json"
        IncrementalWriter(out, "s", upstream_dirty_path=up).finalize()
        assert not up.exists()

    def test_same_path_upstream_is_not_consumed_or_clobbered(self, tmp_path, capsys):
        out, own = self._out(tmp_path, [2, 3])
        write_json(own, [2])
        w = IncrementalWriter(out, "s", upstream_dirty_path=own)
        w.dirty_body_ids.add(3)  # as an override would
        w.finalize()
        assert read_json(own) == [2, 3]
        assert "not consuming" in capsys.readouterr().out

    def test_forced_unscoped_run_consumes_nothing(self, tmp_path):
        out, own = self._out(tmp_path, [2, 3])
        up = self._up(tmp_path, [2, 3])
        IncrementalWriter(out, "s", force=True, upstream_dirty_path=up).finalize()
        assert read_json(up) == [2, 3]
        assert read_json(own) == []

    def test_forced_scoped_run_follows_scoped_rules(self, tmp_path):
        out, own = self._out(tmp_path, [1, 2])
        up = self._up(tmp_path, [1, 2])
        w = IncrementalWriter(out, "s", force=True, upstream_dirty_path=up,
                              target_public_body=1)
        w.finalize()
        assert read_json(up) == [2]
        assert 2 in {r["public_body_id"] for r in read_json(out)["results"]}

    def test_corrupt_previous_dirty_file_raises(self, tmp_path):
        out, own = self._out(tmp_path, [2])
        write_json(own, {"a": 1})
        up = self._up(tmp_path, [2])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up)
        with pytest.raises(ValueError, match="dirty_ids.json"):
            w.finalize()
        assert "completed_at" not in read_json(out)["metadata"]
        assert read_json(up) == [2]

    def test_read_dirty_ids_invalid_json_names_path(self, tmp_path):
        from lib.file_utils import read_dirty_ids
        p = tmp_path / "dirty_ids.json"
        p.write_text("{not json")
        with pytest.raises(ValueError, match="dirty_ids.json"):
            read_dirty_ids(p)

    def test_scoped_finalize_warns_about_deferred_ids(self, tmp_path, capsys):
        out, own = self._out(tmp_path, [1, 2, 3])
        up = self._up(tmp_path, [2, 3])
        IncrementalWriter(out, "my_step", upstream_dirty_path=up,
                          target_public_body=1).finalize()
        o = capsys.readouterr().out
        assert "WARNING" in o and "my_step" in o and "[2, 3]" in o
        assert "--from my_step" in o


_APPEND_WORKER = """
import sys
from lib.file_utils import append_error
step_dir, worker, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
for i in range(n):
    append_error(step_dir, {"step": "s", "timestamp": "t", "error_type": "W" + worker,
                            "error_message": str(i), "context": {}})
"""


def test_append_error_is_safe_across_processes(tmp_path):
    """Worker processes appending to one errors.json must not lose entries."""
    import os
    import subprocess
    import sys

    # Fresh interpreters with the parent's sys.path: independent of cwd and of
    # how pytest names this module (spawn would re-import it by dotted name).
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    procs = [subprocess.Popen([sys.executable, "-c", _APPEND_WORKER, str(tmp_path), str(w), "40"],
                              env=env) for w in range(6)]
    for p in procs:
        assert p.wait(timeout=60) == 0
    assert len(read_json(tmp_path / "errors.json")) == 6 * 40


class TestIncrementalWriterJournal:
    """Records are journalled as they arrive; output.json is written once."""

    def _input(self, tmp_path, text="input"):
        path = tmp_path / "input.json"
        path.write_text(text)
        return path

    def _results(self, out):
        return read_json(out)["results"]

    def test_output_written_once_and_journal_grows_linearly(self, tmp_path, monkeypatch):
        import lib.file_utils as fu
        out = tmp_path / "output.json"
        written = []
        real = fu.write_json
        monkeypatch.setattr(fu, "write_json",
                            lambda p, d: (written.append(Path(p)), real(p, d)))
        records = [{"public_body_id": i, "text": "x" * 200} for i in range(100)]
        w = IncrementalWriter(out, "s")
        for record in records:
            w.append([record])
        size = (tmp_path / "output.partial.ndjson").stat().st_size
        assert size < 2 * sum(len(json.dumps(r)) for r in records)
        w.finalize()
        assert written.count(out) == 1

    def test_existing_output_untouched_until_finalize(self, tmp_path):
        out = tmp_path / "output.json"
        write_json(out, {"metadata": {}, "results": [{"public_body_id": 1}]})
        before = out.read_bytes()
        w = IncrementalWriter(out, "s")
        w.append([{"public_body_id": 2}])
        assert out.read_bytes() == before
        assert (tmp_path / "output.partial.ndjson").exists()
        w.finalize()
        assert not (tmp_path / "output.partial.ndjson").exists()
        assert [r["public_body_id"] for r in self._results(out)] == [1, 2]

    def test_resume_matches_uninterrupted_run(self, tmp_path):
        def run(folder, crash):
            folder.mkdir()
            out = folder / "output.json"
            write_json(out, {"metadata": {}, "results": [{"public_body_id": 0}]})
            override = folder / "override.json"
            write_json(override, [{"public_body_id": 9, "overridden": True}])
            make = lambda: IncrementalWriter(out, "s", override_path=override)
            w = make()
            # Several records for one key are all kept.
            w.append([{"public_body_id": 1, "n": 1}, {"public_body_id": 1, "n": 2}])
            if crash:
                w = make()
                assert w.processed_keys == {0, 1, 9}
            w.append([{"public_body_id": 2}])
            w.finalize()
            data = read_json(out)
            del data["metadata"]["completed_at"]
            return data

        assert run(tmp_path / "a", True) == run(tmp_path / "b", False)

    def _interrupted(self, tmp_path, input_text="input", **kwargs):
        out = tmp_path / "output.json"
        write_json(out, {"metadata": {}, "results": [{"public_body_id": 1}]})
        w = IncrementalWriter(out, "s", input_path=self._input(tmp_path, input_text), **kwargs)
        w.append([{"public_body_id": 2}])
        return out

    def test_same_input_and_scope_continues(self, tmp_path):
        out = self._interrupted(tmp_path)
        w = IncrementalWriter(out, "s", input_path=tmp_path / "input.json")
        assert w.processed_keys == {1, 2}

    def test_force_starts_again(self, tmp_path):
        out = self._interrupted(tmp_path)
        w = IncrementalWriter(out, "s", input_path=tmp_path / "input.json", force=True)
        assert w.processed_keys == set()
        w.finalize()
        assert self._results(out) == []

    def test_changed_input_starts_again_and_keeps_stale_journal(self, tmp_path):
        from lib.step_journal import read_journal
        out = self._interrupted(tmp_path)
        w = IncrementalWriter(out, "s", input_path=self._input(tmp_path, "new input"))
        assert w.processed_keys == {1}
        stale = tmp_path / "output.partial.stale-1.ndjson"
        assert read_journal(stale)[1] == [{"records": [{"public_body_id": 2}]}]

    def test_changed_input_after_forced_run_ignores_old_output(self, tmp_path):
        out = self._interrupted(tmp_path, force=True)
        new_input = self._input(tmp_path, "new input")
        w = IncrementalWriter(out, "s", input_path=new_input)
        assert w.processed_keys == set()
        # ... and still does after a second interruption.
        w = IncrementalWriter(out, "s", input_path=new_input)
        assert w.processed_keys == set()

    def test_resumed_forced_run_still_ignores_old_output(self, tmp_path):
        out = self._interrupted(tmp_path, force=True)
        w = IncrementalWriter(out, "s", input_path=tmp_path / "input.json")
        assert w.processed_keys == {2}

    @pytest.mark.parametrize("scope", [{"target_public_body": 1}, {"target_key": 1}])
    def test_scope_mismatch_stops(self, tmp_path, scope):
        out = self._interrupted(tmp_path)
        partial = tmp_path / "output.partial.ndjson"
        before = partial.read_bytes()
        with pytest.raises(ValueError, match="--force"):
            IncrementalWriter(out, "s", input_path=tmp_path / "input.json", **scope)
        assert partial.read_bytes() == before

    def test_directory_input_resumes(self, tmp_path):
        out = tmp_path / "output.json"
        IncrementalWriter(out, "s", input_path=tmp_path).append([{"public_body_id": 1}])
        assert IncrementalWriter(out, "s", input_path=tmp_path).processed_keys == {1}

    def test_replaced_record_appears_once_after_resume(self, tmp_path):
        out = tmp_path / "output.json"
        write_json(out, {"metadata": {}, "results": [{"public_body_id": 1, "v": "old"}]})
        w = IncrementalWriter(out, "s")
        w.results = []
        w.processed_keys.discard(1)
        w.append([{"public_body_id": 1, "v": "new"}])
        IncrementalWriter(out, "s").finalize()
        assert self._results(out) == [{"public_body_id": 1, "v": "new"}]

    def test_eviction_after_construction_survives_resume(self, tmp_path):
        out = tmp_path / "output.json"
        write_json(out, {"metadata": {}, "results": [{"public_body_id": 1}]})
        w = IncrementalWriter(out, "s")
        w._evict_keys({1})  # as resolve_website_urls does
        w = IncrementalWriter(out, "s")
        assert w.processed_keys == set()
        w.finalize()
        assert self._results(out) == []
        assert read_json(tmp_path / "dirty_ids.json") == [1]

    def test_crashed_dirty_run(self, tmp_path):
        out = tmp_path / "output.json"
        write_json(out, {"metadata": {}, "results": [
            {"public_body_id": 1, "v": "old"}, {"public_body_id": 2, "v": "old"}]})
        (tmp_path / "up").mkdir()
        up = tmp_path / "up" / "dirty_ids.json"
        write_json(up, [1, 2])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up)
        w.append([{"public_body_id": 1, "v": "new"}])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up)
        assert w.is_processed(1) and not w.is_processed(2)
        w.finalize()
        assert self._results(out) == [{"public_body_id": 1, "v": "new"}]
        assert read_json(tmp_path / "dirty_ids.json") == [1, 2]
        assert read_json(up) == []

    def test_empty_append_writes_no_record(self, tmp_path):
        from lib.step_journal import read_journal
        w = IncrementalWriter(tmp_path / "output.json", "s")
        w.append([])
        assert read_journal(tmp_path / "output.partial.ndjson")[1] == []

    def test_override_appears_once_after_resume(self, tmp_path):
        out = tmp_path / "output.json"
        override = tmp_path / "override.json"
        record = {"public_body_id": 9, "overridden": True}
        write_json(override, [record])
        IncrementalWriter(out, "s", override_path=override).append([{"public_body_id": 1}])
        IncrementalWriter(out, "s", override_path=override).finalize()
        assert self._results(out) == [record, {"public_body_id": 1}]

    def test_override_added_after_a_crash_wins(self, tmp_path):
        out = tmp_path / "output.json"
        override = tmp_path / "override.json"
        IncrementalWriter(out, "s", override_path=override).append([{"public_body_id": 9}])
        write_json(override, [{"public_body_id": 9, "overridden": True}])
        IncrementalWriter(out, "s", override_path=override).finalize()
        assert self._results(out) == [{"public_body_id": 9, "overridden": True}]

    @pytest.mark.parametrize("survivor", ["output.partial.ndjson", "dirty_ids.json"])
    def test_crash_inside_finalize_then_rerun(self, tmp_path, monkeypatch, survivor):
        import lib.file_utils as fu
        out = tmp_path / "output.json"
        write_json(out, {"metadata": {}, "results": [{"public_body_id": 1, "v": "old"}]})
        (tmp_path / "up").mkdir()
        up = tmp_path / "up" / "dirty_ids.json"
        write_json(up, [1])
        w = IncrementalWriter(out, "s", upstream_dirty_path=up)
        w.append([{"public_body_id": 1, "v": "new"}])

        real_write, real_unlink = fu.write_json, Path.unlink

        def die_on_write(path, data):
            if Path(path) == tmp_path / survivor:
                raise KeyboardInterrupt
            real_write(path, data)

        def die_on_unlink(self, *args, **kwargs):
            if self.name == survivor:
                raise KeyboardInterrupt
            real_unlink(self, *args, **kwargs)

        monkeypatch.setattr(fu, "write_json", die_on_write)
        monkeypatch.setattr(Path, "unlink", die_on_unlink)
        with pytest.raises(KeyboardInterrupt):
            w.finalize()
        monkeypatch.undo()

        IncrementalWriter(out, "s", upstream_dirty_path=up).finalize()
        assert self._results(out) == [{"public_body_id": 1, "v": "new"}]
        assert read_json(tmp_path / "dirty_ids.json") == [1]
        assert read_json(up) == []


def _error(message, step="s", timestamp="t"):
    return {"step": step, "timestamp": timestamp, "error_type": "Boom",
            "error_message": message, "context": {}}


class TestErrorJournal:
    def _messages(self, tmp_path):
        return [e["error_message"] for e in read_json(tmp_path / "errors.json")]

    def test_errors_json_written_once_at_the_end(self, tmp_path, monkeypatch):
        import lib.file_utils as fu
        written = []
        real = fu.write_json
        monkeypatch.setattr(fu, "write_json",
                            lambda p, d: (written.append(Path(p).name), real(p, d)))
        w = IncrementalWriter(tmp_path / "output.json", "s")
        for i in range(100):
            append_error(tmp_path, _error(str(i)))
        assert not (tmp_path / "errors.json").exists()
        w.finalize()
        assert written.count("errors.json") == 1
        assert self._messages(tmp_path) == [str(i) for i in range(100)]
        assert not (tmp_path / "errors.partial.ndjson").exists()

    def test_batch_errors_are_journalled(self, tmp_path):
        from lib.file_utils import append_errors
        w = IncrementalWriter(tmp_path / "output.json", "s")
        append_errors(tmp_path, [_error("a"), _error("b")])
        assert not (tmp_path / "errors.json").exists()
        w.finalize()
        assert self._messages(tmp_path) == ["a", "b"]

    def test_without_an_open_writer_errors_json_updates_at_once(self, tmp_path):
        IncrementalWriter(tmp_path / "output.json", "s").finalize()
        append_error(tmp_path, _error("a"))
        assert self._messages(tmp_path) == ["a"]

    def test_clean_run_creates_no_errors_json(self, tmp_path):
        IncrementalWriter(tmp_path / "output.json", "s").finalize()
        assert not (tmp_path / "errors.json").exists()

    def test_errors_from_worker_processes(self, tmp_path):
        import os
        import subprocess

        w = IncrementalWriter(tmp_path / "output.json", "s")
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
        procs = [subprocess.Popen(
            [sys.executable, "-c", _APPEND_WORKER, str(tmp_path), str(n), "40"], env=env)
            for n in range(4)]
        for p in procs:
            assert p.wait(timeout=60) == 0
        w.append([])
        w.finalize()
        assert len(read_json(tmp_path / "errors.json")) == 160

    def test_crash_and_resume_keeps_errors_without_repeats(self, tmp_path):
        out = tmp_path / "output.json"
        write_json(tmp_path / "errors.json", [_error("earlier")])
        IncrementalWriter(out, "s")
        append_error(tmp_path, _error("item-a", timestamp="t1"))
        append_error(tmp_path, _error("item-b", timestamp="t1"))
        w = IncrementalWriter(out, "s")
        append_error(tmp_path, _error("item-b", timestamp="t2"))  # redone
        w.finalize()
        assert self._messages(tmp_path) == ["earlier", "item-a", "item-b"]

    def test_normal_run_keeps_repeated_errors(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.json", "s")
        append_error(tmp_path, _error("a", timestamp="t1"))
        append_error(tmp_path, _error("a", timestamp="t2"))
        w.finalize()
        assert self._messages(tmp_path) == ["a", "a"]

    def test_unscoped_force_clears_earlier_errors(self, tmp_path):
        write_json(tmp_path / "errors.json", [_error("old")])
        IncrementalWriter(tmp_path / "output.json", "s")
        append_error(tmp_path, _error("interrupted"))
        IncrementalWriter(tmp_path / "output.json", "s", force=True).finalize()
        assert read_json(tmp_path / "errors.json") == []

    @pytest.mark.parametrize("kwargs", [{}, {"force": True, "target_public_body": 1}])
    def test_scoped_or_ordinary_run_keeps_earlier_errors(self, tmp_path, kwargs):
        write_json(tmp_path / "errors.json", [_error("old")])
        w = IncrementalWriter(tmp_path / "output.json", "s", **kwargs)
        append_error(tmp_path, _error("new"))
        w.finalize()
        assert self._messages(tmp_path) == ["old", "new"]

    def test_changed_input_keeps_the_abandoned_runs_errors(self, tmp_path):
        source = tmp_path / "input.json"
        source.write_text("one")
        IncrementalWriter(tmp_path / "output.json", "s", input_path=source)
        append_error(tmp_path, _error("abandoned"))
        source.write_text("three")
        w = IncrementalWriter(tmp_path / "output.json", "s", input_path=source)
        assert self._messages(tmp_path) == ["abandoned"]
        w.finalize()
        assert self._messages(tmp_path) == ["abandoned"]

    def test_discard_keeps_errors_and_no_partial_files(self, tmp_path):
        w = IncrementalWriter(tmp_path / "output.retry.tmp.json", "s", force=True)
        w.append([{"public_body_id": 1}])
        append_error(tmp_path, _error("a"))
        w.discard()
        assert self._messages(tmp_path) == ["a"]
        assert not list(tmp_path.glob("*.ndjson"))
        assert not (tmp_path / "output.retry.tmp.json").exists()

    @pytest.mark.parametrize("survivor", ["output.partial.ndjson", "errors.partial.ndjson"])
    def test_crash_inside_finalize_does_not_duplicate_errors(
            self, tmp_path, monkeypatch, survivor):
        out = tmp_path / "output.json"
        w = IncrementalWriter(out, "s")
        append_error(tmp_path, _error("a"))
        w.append([{"public_body_id": 1}])
        real_unlink = Path.unlink

        def die(self, *args, **kwargs):
            if self.name == survivor:
                raise KeyboardInterrupt
            real_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", die)
        with pytest.raises(KeyboardInterrupt):
            w.finalize()
        monkeypatch.undo()
        w = IncrementalWriter(out, "s")
        append_error(tmp_path, _error("b"))
        w.finalize()
        assert self._messages(tmp_path) == ["a", "b"]
        assert not list(tmp_path.glob("*.ndjson"))

    def test_step_that_clears_errors_json_on_rerun_keeps_journalled_errors(
            self, tmp_path, monkeypatch):
        import lib.file_utils as fu
        out = tmp_path / "output.json"
        w = IncrementalWriter(out, "s")
        append_error(tmp_path, _error("a"))
        real_unlink = Path.unlink

        def die(self, *args, **kwargs):
            if self.name == "output.partial.ndjson":
                raise KeyboardInterrupt
            real_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", die)
        with pytest.raises(KeyboardInterrupt):
            w.finalize()
        monkeypatch.undo()
        w = IncrementalWriter(out, "s")
        write_json(tmp_path / "errors.json", [])  # many steps do this on entry
        w.finalize()
        assert self._messages(tmp_path) == ["a"]

    def test_errors_are_printed_as_the_step_runs(self, tmp_path, capsys):
        w = IncrementalWriter(tmp_path / "output.json", "s")
        append_error(tmp_path, {**_error("visible"), "context": {"name": "SECRET"}})
        w.append([])
        err = capsys.readouterr().err
        assert "Boom: see" in err
        assert "visible" not in err and "SECRET" not in err


def _run_script(script, *args):
    import os
    import subprocess

    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    return subprocess.run([sys.executable, "-c", script, *map(str, args)], env=env,
                          capture_output=True, text=True, timeout=60)


_CRASH_OR_RESUME = """
import sys
from pathlib import Path
from lib.file_utils import IncrementalWriter, append_error
folder, mode = Path(sys.argv[1]), sys.argv[2]
def error(item, when):
    append_error(folder, {"step": "s", "timestamp": when, "error_type": "Boom",
                          "error_message": item, "context": {}})
w = IncrementalWriter(folder / "output.json", "s")
if mode == "crash":
    error("saved", "t1")
    w.append([{"public_body_id": 1}])
    error("unsaved", "t1")
    raise RuntimeError("mid-run")
error("unsaved", "t2")
w.append([{"public_body_id": 2}])
w.finalize()
"""


class TestErrorFlush:
    def _messages(self, tmp_path):
        return [e["error_message"] for e in read_json(tmp_path / "errors.json")]

    def test_flush_errors_keeps_both_partial_files(self, tmp_path):
        out = tmp_path / "output.json"
        w = IncrementalWriter(out, "s")
        append_error(tmp_path, _error("a"))
        w.flush_errors()
        assert self._messages(tmp_path) == ["a"]
        assert (tmp_path / "output.partial.ndjson").exists()
        assert (tmp_path / "errors.partial.ndjson").exists()
        w.flush_errors()
        append_error(tmp_path, _error("b"))
        w.finalize()
        assert self._messages(tmp_path) == ["a", "b"]

    def test_crashed_process_leaves_errors_json_complete(self, tmp_path):
        crashed = _run_script(_CRASH_OR_RESUME, tmp_path, "crash")
        assert crashed.returncode != 0 and "mid-run" in crashed.stderr
        assert self._messages(tmp_path) == ["saved", "unsaved"]
        assert (tmp_path / "output.partial.ndjson").exists()
        resumed = _run_script(_CRASH_OR_RESUME, tmp_path, "resume")
        assert resumed.returncode == 0, resumed.stderr
        assert self._messages(tmp_path) == ["saved", "unsaved"]

    def test_exit_hook_is_harmless_if_the_folder_is_gone(self, tmp_path):
        result = _run_script("""
import shutil, sys
from pathlib import Path
from lib.file_utils import IncrementalWriter, append_error
folder = Path(sys.argv[1]) / "step"
folder.mkdir()
w = IncrementalWriter(folder / "output.json", "s")
append_error(folder, {"error_type": "Boom"})
shutil.rmtree(folder)
""", tmp_path)
        assert result.returncode == 0 and "Traceback" not in result.stderr
        assert "Exception ignored" not in result.stderr

    @pytest.mark.parametrize("close", ["finalize", "discard"])
    def test_closed_writer_is_not_kept_alive_and_has_no_hook(
            self, tmp_path, monkeypatch, close):
        import atexit
        import gc
        import weakref

        hooks = []
        monkeypatch.setattr(atexit, "register", lambda f, *a: hooks.append(f) or f)
        monkeypatch.setattr(atexit, "unregister", hooks.remove)
        w = IncrementalWriter(tmp_path / "output.json", "s")
        assert len(hooks) == 1
        getattr(w, close)()
        assert hooks == []
        ref = weakref.ref(w)
        del w
        gc.collect()
        assert ref() is None


class TestReplacementOnResume:
    def _results(self, out):
        return read_json(out)["results"]

    def _base(self, tmp_path, records):
        out = tmp_path / "output.json"
        write_json(out, {"metadata": {}, "results": records})
        return out

    def test_adding_pages_keeps_the_bodys_other_records(self, tmp_path):
        out = self._base(tmp_path, [{"public_body_id": 1, "page": "a"}])
        IncrementalWriter(out, "s").append([{"public_body_id": 1, "page": "b"}])
        IncrementalWriter(out, "s").finalize()
        assert [r["page"] for r in self._results(out)] == ["a", "b"]

    def test_removed_then_appended_twice_across_resumes(self, tmp_path):
        out = self._base(tmp_path, [{"public_body_id": 1, "v": "old"}])
        w = IncrementalWriter(out, "s")
        w.append([{"public_body_id": 1, "v": "extra"}])
        w.results = []
        w.processed_keys.discard(1)
        w.append([{"public_body_id": 1, "v": "new"}])
        IncrementalWriter(out, "s").finalize()
        assert self._results(out) == [{"public_body_id": 1, "v": "new"}]

    def test_late_eviction_also_drops_earlier_journalled_records(self, tmp_path):
        out = tmp_path / "output.json"
        w = IncrementalWriter(out, "s")
        w.append([{"public_body_id": 1, "v": "failed"}])
        w._evict_keys({1})
        w.append([{"public_body_id": 1, "v": "retried"}])
        IncrementalWriter(out, "s").finalize()
        assert self._results(out) == [{"public_body_id": 1, "v": "retried"}]

    def _die_after_output(self, writer, monkeypatch, out):
        import lib.file_utils as fu
        real = fu.write_json

        def die(path, data):
            if Path(path) != out:
                raise KeyboardInterrupt
            real(path, data)

        monkeypatch.setattr(fu, "write_json", die)
        with pytest.raises(KeyboardInterrupt):
            writer.finalize()
        monkeypatch.undo()

    def test_finished_output_is_loaded_whole(self, tmp_path, monkeypatch):
        out = self._base(tmp_path, [{"public_body_id": 1, "v": "old"}])
        (tmp_path / "up").mkdir()
        up = tmp_path / "up" / "dirty_ids.json"
        write_json(up, [1])
        override = tmp_path / "override.json"
        write_json(override, [{"public_body_id": 9, "overridden": True}])
        make = lambda: IncrementalWriter(out, "s", upstream_dirty_path=up,
                                         override_path=override)
        w = make()
        record = {"public_body_id": 1, "v": "new"}
        w.append([record, {"no_key": True}])
        record["v"] = "mutated"
        self._die_after_output(w, monkeypatch, out)
        finished = self._results(out)

        # As on any unforced run, overrides are reloaded at the end.
        reloaded = sorted(finished, key=lambda r: bool(r.get("overridden")))
        w = make()
        assert w.results == reloaded
        # Work done after this resume survives another interruption.
        w.append([{"public_body_id": 2}])
        w = make()
        w.finalize()
        assert self._results(out) == reloaded + [{"public_body_id": 2}]
        assert read_json(tmp_path / "dirty_ids.json") == [1]
        assert read_json(up) == []

    def test_interrupted_before_output_was_written_resumes_normally(
            self, tmp_path, monkeypatch):
        import lib.file_utils as fu
        out = self._base(tmp_path, [{"public_body_id": 1}])
        w = IncrementalWriter(out, "s")
        w.append([{"public_body_id": 2}, {"no_key": True}])

        def die(path, data):
            raise KeyboardInterrupt

        monkeypatch.setattr(fu, "write_json", die)
        with pytest.raises(KeyboardInterrupt):
            w.finalize()
        monkeypatch.undo()
        IncrementalWriter(out, "s").finalize()
        assert self._results(out) == [
            {"public_body_id": 1}, {"public_body_id": 2}, {"no_key": True}]
