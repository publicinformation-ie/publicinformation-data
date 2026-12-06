import importlib.util
import json
from pathlib import Path

_PATH = Path(__file__).parents[1] / "steps" / "extract_stated_deadlines" / "process.py"
_spec = importlib.util.spec_from_file_location("extract_stated_deadlines_process", _PATH)
step = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(step)

OBSERVATION = {"action_id": "a#1", "report_slug": "r", "report_title": "R",
               "as_of": "2026-01-01", "status": "Delayed",
               "progress_text_clean": "Delivery expected by 2026."}


def test_run_writes_output_errors_and_status(tmp_path, monkeypatch):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({
        "actions": [{"action_id": "a#1", "action_text": "A"}],
        "observations": [OBSERVATION],
    }))
    record = {"action_id": "a#1", "report_slug": "r", "as_of": "2026-01-01",
              "stated_deadline_start": "2026-01-01",
              "stated_deadline_end": "2026-12-31",
              "stated_deadline_precision": "year", "stated_deadline_quote": "by 2026"}
    error = {"step": "extract_stated_deadlines", "timestamp": "2026-01-01T00:00:00+00:00",
             "error_type": "StatedDeadlineModelError", "error_message": "x", "context": {}}
    monkeypatch.setattr(step, "build_records",
                        lambda *a, **k: ([record], [error], {
                            "considered": 1, "model_calls": 0, "from_cache": 1,
                            "published": 1, "errors": 1}))
    out = tmp_path / "out.json"
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    (step_dir / "errors.json").write_text('["stale"]')
    count = step.run(input_path, out, step_dir, model="deepseek-v4-flash")
    assert count == 1
    data = json.loads(out.read_text())
    assert data["stated_deadlines"] == [record]
    assert data["metadata"]["stated_deadline_count"] == 1
    assert json.loads((step_dir / "errors.json").read_text())[0]["error_type"] == \
        "StatedDeadlineModelError"
    assert json.loads((step_dir / "pipeline-status.json").read_text())["record_count"] == 1


def test_short_form_errors_from_build_records_are_wrapped(tmp_path, monkeypatch):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({"actions": [], "observations": []}))
    short = {"action_id": "a#1", "report_slug": "r",
             "error_type": "StatedDeadlineQuoteNotInSource", "message": "nope"}
    monkeypatch.setattr(step, "build_records",
                        lambda *a, **k: ([], [short], {
                            "considered": 1, "model_calls": 1, "from_cache": 0,
                            "published": 0, "errors": 1}))
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    step.run(input_path, tmp_path / "out.json", step_dir, model="m")
    err = json.loads((step_dir / "errors.json").read_text())[0]
    assert err["step"] == "extract_stated_deadlines"
    assert err["error_type"] == "StatedDeadlineQuoteNotInSource"
    assert err["error_message"] == "nope"
    assert err["context"] == {"action_id": "a#1", "report_slug": "r"}
    assert (step_dir / "cache.json").exists()


def test_pipeline_registers_the_step_after_resolve_action_identity():
    config = json.loads((Path(__file__).parents[1] / "pipeline.json").read_text())
    assert "extract_stated_deadlines" in config["steps"]
    assert config["input_steps"]["extract_stated_deadlines"] == "resolve_action_identity"
    assert config["paid_steps"]["extract_stated_deadlines"] == ["llm"]
