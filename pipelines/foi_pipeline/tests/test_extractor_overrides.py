"""Per-file extractor overrides (transform_disclosure_files/extractor_overrides.json)."""
import hashlib
import json
import unittest.mock

import pytest

from lib.file_utils import IncrementalWriter
from steps.transform_disclosure_files import process as proc
from steps.transform_disclosure_files.candidates import CANDIDATE_NAMES
from tests.test_transform_disclosure_files import _make_pdf, _make_pdf_no_tables

URL = "http://example.com/override.pdf"
OTHER_URL = "http://example.com/other.pdf"
REASON = "test: pymupdf reads this layout"


def _write_overrides(step_dir, data):
    (step_dir / "extractor_overrides.json").write_text(json.dumps(data))


def _run(tmp_path, pdf_by_url, overrides=None, mappings=None):
    """Run process() over one cached PDF per URL; return (results, errors)."""
    step_dir = tmp_path / "transform_disclosure_files"
    step_dir.mkdir()
    canon_dir = tmp_path / "extract_disclosures_canonicalize"
    canon_dir.mkdir()
    if mappings is not None:
        (canon_dir / "column_mappings.json").write_text(json.dumps(mappings))
    if overrides is not None:
        _write_overrides(step_dir, overrides)
    cache_dir = step_dir / "cache_data"
    cache_dir.mkdir()
    for url, pdf_bytes in pdf_by_url.items():
        key = hashlib.sha256(url.encode()).hexdigest()
        (cache_dir / f"{key}.bytes").write_bytes(pdf_bytes)
    input_data = {"results": [
        {"file_url": url, "file_type": "pdf", "public_body_id": 1} for url in pdf_by_url
    ]}
    output_path = step_dir / "output.json"
    writer = IncrementalWriter(output_path, "transform_disclosure_files", key_field="file_url", force=True)

    def fake_path(self, file_url, _step_dir):
        return cache_dir / f"{hashlib.sha256(file_url.encode()).hexdigest()}.bytes"

    with unittest.mock.patch.object(proc.DisclosureFileCache, "get_file_path", fake_path):
        proc.process(input_data, step_dir, writer)
    writer.finalize()
    results = json.loads(output_path.read_text())["results"]
    errors_path = step_dir / "errors.json"
    errors = json.loads(errors_path.read_text()) if errors_path.exists() else []
    return results, errors


RULED = [["Ref", "Date Received", "Description"], ["1", "2024-01-01", "first request"]]


# ── loader ────────────────────────────────────────────────────────────────────

def test_load_extractor_overrides_missing_file_returns_empty(tmp_path):
    assert proc._load_extractor_overrides(tmp_path) == {}


def test_load_extractor_overrides_reads_name_per_url(tmp_path):
    _write_overrides(tmp_path, {URL: {"extractor": "pymupdf", "reason": REASON}})
    assert proc._load_extractor_overrides(tmp_path) == {URL: "pymupdf"}


def test_load_extractor_overrides_unknown_name_is_explicit_error(tmp_path):
    _write_overrides(tmp_path, {URL: {"extractor": "pymupdff", "reason": REASON}})
    with pytest.raises(ValueError, match="pymupdff"):
        proc._load_extractor_overrides(tmp_path)


def test_load_extractor_overrides_requires_reason(tmp_path):
    _write_overrides(tmp_path, {URL: {"extractor": "pymupdf", "reason": "  "}})
    with pytest.raises(ValueError, match="reason"):
        proc._load_extractor_overrides(tmp_path)


def test_load_extractor_overrides_all_names_are_known_candidates(tmp_path):
    for name in CANDIDATE_NAMES:
        _write_overrides(tmp_path, {URL: {"extractor": name, "reason": REASON}})
        assert proc._load_extractor_overrides(tmp_path) == {URL: name}


def test_load_extractor_overrides_conflicts_with_column_mapping_extractor(tmp_path):
    canon = tmp_path / "extract_disclosures_canonicalize"
    canon.mkdir()
    (canon / "column_mappings.json").write_text(json.dumps({URL: {"pdf_extractor": "camelot_stream"}}))
    step_dir = tmp_path / "transform_disclosure_files"
    step_dir.mkdir()
    _write_overrides(step_dir, {URL: {"extractor": "pymupdf", "reason": REASON}})
    with pytest.raises(ValueError, match="both"):
        proc._load_extractor_overrides(step_dir)


# ── process() ─────────────────────────────────────────────────────────────────

def test_process_named_extractor_is_used_and_selection_is_skipped(tmp_path, monkeypatch):
    def no_selection(*a, **k):
        raise AssertionError("select_pdf_table must not run for an extractor override")

    monkeypatch.setattr(proc, "select_pdf_table", no_selection)
    results, errors = _run(
        tmp_path, {URL: _make_pdf([[RULED]])},
        overrides={URL: {"extractor": "pymupdf", "reason": REASON}},
    )
    assert errors == []
    assert results[0]["pdf_extractor"] == "pymupdf"
    assert results[0]["rows"][0] == ["Ref", "Date Received", "Description"]
    assert results[0]["rows"][1][:2] == ["1", "2024-01-01"]


def test_process_override_with_no_table_is_error_not_fallback(tmp_path, monkeypatch):
    def no_selection(*a, **k):
        raise AssertionError("no fallback to selection when an override finds nothing")

    monkeypatch.setattr(proc, "select_pdf_table", no_selection)
    results, errors = _run(
        tmp_path, {URL: _make_pdf_no_tables()},
        overrides={URL: {"extractor": "pymupdf", "reason": REASON}},
    )
    assert results == []
    assert len(errors) == 1
    assert errors[0]["context"]["file_url"] == URL
    assert "no tables found (pymupdf)" in errors[0]["error_message"]


def test_process_override_applies_only_to_its_own_file(tmp_path, monkeypatch):
    seen = []
    real_select = proc.select_pdf_table

    def spy(file_bytes, **kwargs):
        seen.append(kwargs["file_url"])
        return real_select(file_bytes, **kwargs)

    monkeypatch.setattr(proc, "select_pdf_table", spy)
    results, errors = _run(
        tmp_path, {URL: _make_pdf([[RULED]]), OTHER_URL: _make_pdf([[RULED]])},
        overrides={URL: {"extractor": "pymupdf", "reason": REASON}},
    )
    assert errors == []
    assert seen == [OTHER_URL]
    by_url = {r["file_url"]: r for r in results}
    assert by_url[URL]["pdf_extractor"] == "pymupdf"
    assert by_url[OTHER_URL]["pdf_extractor"] != "pymupdf" or "pdf_table_selection" in by_url[OTHER_URL]


def test_process_without_override_file_is_unchanged(tmp_path):
    results, errors = _run(tmp_path, {URL: _make_pdf([[RULED]])})
    assert errors == []
    assert "pdf_table_selection" in results[0]
