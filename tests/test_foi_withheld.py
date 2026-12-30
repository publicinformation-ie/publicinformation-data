import json
from pathlib import Path

import pytest

from src.lib import foi_dataset, foi_withheld

ROOT = Path(__file__).resolve().parent.parent
URL = "https://www.tusla.ie/uploads/content/2023_FOI_Disclosures_Log.pdf"


def _row(url):
    return {"public_body_id": 1112, "file_url": url, "row_id": "abc", "foi_reference_id": "X1",
            "request_description": "text read from the log", "known_issues": []}


@pytest.fixture
def listed(tmp_path, monkeypatch):
    """A list with one withheld log and one withheld field, whatever is committed."""
    path = tmp_path / "withheld.json"
    path.write_text(json.dumps({
        "logs": {URL: {"public_body_id": 1112, "reason": "read wrongly"}},
        "rows": {"def": {"fields": ["decision_status"], "reason": "differs from the log"}},
    }))
    monkeypatch.setattr(foi_withheld, "LIST_PATH", path)


def test_only_the_description_changes(tmp_path, listed):
    row = _row(URL)
    foi_dataset.write_parts([row], tmp_path)
    published, = foi_dataset.load_parts(tmp_path)
    assert published == {**row, "request_description": foi_withheld.WITHHELD_TEXT, "known_issues": [
        {"field": "request_description", "issue_type": "ValueWithheld"}]}
    assert foi_withheld.withhold(published) == published


def test_listed_fields_are_emptied_and_flagged(listed):
    row = {**_row("https://example.ie/log.pdf"), "row_id": "def", "decision_status": "Granted"}
    assert foi_withheld.withhold(row) == {**row, "decision_status": None, "known_issues": [
        {"field": "decision_status", "issue_type": "ValueWithheld"}]}


def test_published_files_hold_no_withheld_field():
    rows = {r["row_id"]: r for r in foi_dataset.load_parts(ROOT / "public/latest/foi-disclosures/bodies")}
    for row_id, entry in foi_withheld.withheld_rows().items():
        assert all(rows[row_id][field] is None for field in entry["fields"])


def test_the_address_is_matched_with_or_without_https(listed):
    assert foi_withheld.is_withheld(URL.replace("https:", "http:"))


def test_other_logs_are_published_as_read(listed):
    row = _row("https://example.ie/log.pdf")
    assert foi_withheld.withhold(row) == row
    assert foi_withheld.withheld_errors([row]) == []


def test_one_error_per_withheld_log(listed):
    error, = foi_withheld.withheld_errors([_row(URL), _row(URL)])
    assert error["context"] == {"file_url": URL, "public_body_id": 1112, "rows": 2}


def test_published_files_hold_no_withheld_description():
    rows = foi_dataset.load_parts(ROOT / "public/latest/foi-disclosures/bodies")
    topics = json.loads((ROOT / "public/topics.json").read_text(encoding="utf-8"))
    rows += [d for topic in topics for d in topic["disclosures"]]
    assert all(r["request_description"] == foi_withheld.WITHHELD_TEXT
               for r in rows if foi_withheld.is_withheld(r["file_url"]))
