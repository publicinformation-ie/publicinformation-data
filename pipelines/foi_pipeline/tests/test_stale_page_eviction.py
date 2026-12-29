"""Downstream caches of a FOI page are dropped when the page changes or goes."""
import importlib
import json
import sys

import pytest

from lib.file_utils import write_json

STEPS = ["check_foi_pages", "get_foi_emails", "find_foi_email_pages"]


def _record(bid, page, **extra):
    return {"public_body_id": bid, "name": "x", "foi_page_url": page, "foi_email": "a@x.ie",
            "email_status": "found", "is_reachable": True, **extra}


def _run(step, tmp_path, monkeypatch, cached, inputs, *extra, override=()):
    module = importlib.import_module(f"steps.{step}.process")
    write_json(tmp_path / "output.json", {"results": cached})
    write_json(tmp_path / "override.json", list(override))
    write_json(tmp_path / "input.json", {"results": inputs})
    monkeypatch.setattr(module, "__file__", str(tmp_path / "process.py"))
    monkeypatch.setattr(sys, "argv", ["process.py", "--input", str(tmp_path / "input.json"),
                                      "--output", str(tmp_path / "output.json"), *extra])
    module.main()
    results = json.loads((tmp_path / "output.json").read_text())["results"]
    return {r["public_body_id"]: r["foi_page_url"] for r in results}


@pytest.mark.parametrize("step", STEPS)
def test_changed_page_is_redone_and_dropped_page_removed(step, tmp_path, monkeypatch, requests_mock):
    requests_mock.get("https://new.ie/foi", text="<p>foi@new.ie</p>")
    override = _record(3, "https://manual.ie/foi", overridden=True)
    got = _run(step, tmp_path, monkeypatch,
               [_record(1, "https://old.ie/foi"), _record(2, "https://gone.ie/foi"), override,
                _record(4, "https://same.ie/foi")],
               [_record(1, "https://new.ie/foi", email_status="found"),
                _record(4, "https://same.ie/foi")],
               override=[override])
    assert got == {1: "https://new.ie/foi", 3: "https://manual.ie/foi", 4: "https://same.ie/foi"}
    assert json.loads((tmp_path / "dirty_ids.json").read_text()) == [1, 2]
    assert [r.url for r in requests_mock.request_history if "same.ie" in r.url] == []


@pytest.mark.parametrize("step", STEPS)
def test_scoped_run_evicts_only_the_target(step, tmp_path, monkeypatch, requests_mock):
    requests_mock.get("https://new.ie/foi", text="<p>foi@new.ie</p>")
    got = _run(step, tmp_path, monkeypatch,
               [_record(1, "https://old.ie/foi"), _record(2, "https://gone.ie/foi")],
               [_record(1, "https://new.ie/foi")], "--public-body", "1")
    assert got == {1: "https://new.ie/foi", 2: "https://gone.ie/foi"}
