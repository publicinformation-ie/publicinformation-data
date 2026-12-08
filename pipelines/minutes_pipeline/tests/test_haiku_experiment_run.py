import importlib.util
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

_E = Path(__file__).parent.parent / "experiments" / "2026-12-07-haiku-vs-deepseek"
_spec = importlib.util.spec_from_file_location("haiku_run_arms", _E / "run_arms.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)

HAIKU = {"text": {"input": {"price": 0.1, "cache": {"read": 0.01, "write": 0.125}},
                  "output": {"price": 0.5}}}
DEEPSEEK = {"text": {"input": {"price": 0.15, "cache": {"read": 0.003}},
                     "output": {"price": 0.6}},
            "multipliers": [{"when": {
                "utc_days": {"in": ["mon", "tue", "wed", "thu", "fri"]},
                "any": [{"all": [{"utc_hours": {"gte": "01:00"}},
                                 {"utc_hours": {"lt": "04:00"}}]},
                        {"all": [{"utc_hours": {"gte": "06:00"}},
                                 {"utc_hours": {"lt": "10:00"}}]}]},
                "factor": 2}]}
PRICES = {"deepseek-v4.1-flash": DEEPSEEK, "claude-haiku-5-5": HAIKU}
USAGE = {"prompt_tokens": 10_000, "completion_tokens": 1_000}


def _file(url="u1", text="The Council met."):
    return {"group": "other", "file_url": url, "public_body_id": 1,
            "municipal_district": None, "meeting_date": None, "text": text}


def _fake_call(answer='{"motions": [{"motion_text": "m"}]}', finish="stop",
               raises=None, seen=None, usage=USAGE):
    def call(system, user, model, effort=None, usage_sink=None):
        if seen is not None:
            seen.append((model, system))
        if raises is not None:
            raise raises
        usage_sink.append({"usage": usage, "cost": None, "finish_reason": finish})
        return answer
    return call


def test_call_cost_prices_cached_input_separately():
    usage = {**USAGE, "prompt_tokens_details": {"cached_tokens": 4_000}}
    assert run.call_cost(usage, HAIKU) == pytest.approx(0.00114)


def test_call_cost_reads_the_deepseek_cache_field_and_peak_factor():
    usage = {**USAGE, "prompt_cache_hit_tokens": 10_000}
    assert run.call_cost(usage, DEEPSEEK) == pytest.approx(0.00063)
    assert run.call_cost(usage, DEEPSEEK, 2.0) == pytest.approx(0.00126)


@pytest.mark.parametrize("usage", [
    None, {}, {"input_tokens": 5, "output_tokens": 1},
    {"prompt_tokens": 100_001, "completion_tokens": 1}])
def test_call_cost_refuses_unknown_usage(usage):
    with pytest.raises(ValueError):
        run.call_cost(usage, HAIKU)


@pytest.mark.parametrize("when,expected", [
    ("2026-12-07T01:00:00", 2), ("2026-12-07T04:00:00", 1),   # a Monday
    ("2026-12-07T09:59:00", 2), ("2026-12-07T21:00:00", 1),
    ("2026-12-06T02:00:00", 1)])                              # a Sunday
def test_peak_factor_follows_the_listed_windows(when, expected):
    at = datetime.fromisoformat(when).replace(tzinfo=timezone.utc)
    assert run.peak_factor(DEEPSEEK, at) == expected
    assert run.peak_factor(HAIKU, at) == 1


def test_run_one_records_an_ok_run():
    seen = []
    rec = run.run_one(_file(), "haiku", "old", 1, call=_fake_call(seen=seen))
    assert seen == [("claude-haiku-5-5", run.PROMPTS["old"])]
    assert rec["status"] == "ok" and rec["motions"] == [{"motion_text": "m"}]
    assert (rec["file_url"], rec["group"], rec["model_key"], rec["prompt_key"],
            rec["run"]) == ("u1", "other", "haiku", "old", 1)
    assert rec["calls"][0]["usage"] == USAGE and rec["calls"][0]["at"]
    assert rec["error"] is None and rec["skip_reason"] is None
    assert rec["elapsed_s"] >= 0 and rec["started_at"] <= rec["ended_at"]


def test_run_one_timeout_is_failed_with_reason():
    rec = run.run_one(_file(), "haiku", "new", 1,
                      call=_fake_call(raises=TimeoutError("Read timed out.")))
    assert rec["status"] == "failed" and "timed out" in rec["error"]
    assert rec["motions"] is None


def test_run_one_truncated_answer_is_failed():
    rec = run.run_one(_file(), "haiku", "new", 1, call=_fake_call(finish="length"))
    assert rec["status"] == "failed" and rec["motions"] is None
    assert "length" in rec["error"]


def test_run_one_unparseable_answer_is_failed():
    rec = run.run_one(_file(), "haiku", "new", 1, call=_fake_call(answer="not json"))
    assert rec["status"] == "failed" and rec["error"]


def test_run_one_guard_skip_is_not_a_failure(monkeypatch):
    monkeypatch.setattr("steps.extract_motions.process.detect_ce_schedule",
                        lambda text: {"hits": 99})
    rec = run.run_one(_file(), "haiku", "new", 1, call=_fake_call())
    assert rec["status"] == "skipped" and rec["calls"] == []
    assert rec["skip_reason"] == "ce_recommendation_schedule"


def _jobs(*urls):
    return run.build_jobs([_file(u) for u in urls])


def test_jobs_cover_every_arm_with_models_interleaved():
    jobs = _jobs("u1", "u2")
    keys = [(f["file_url"], m, p, r) for f, m, p, r in jobs]
    assert len(set(keys)) == 12
    assert [m for _, m, _, _ in jobs[:4]] == ["deepseek", "haiku", "deepseek", "haiku"]
    assert [f["file_url"] for f, *_ in jobs[:6]] == ["u1"] * 6


@pytest.mark.parametrize("message", [
    "Opencode HTTP 401: no", "Opencode HTTP 402: no", "Opencode HTTP 403: no",
    "Opencode HTTP 429: slow down", "no Opencode API key found"])
def test_account_errors_stop_the_run(message, tmp_path):
    path = tmp_path / "results.jsonl"
    seen = []
    reason = run.run_jobs(_jobs("u1", "u2"), path, PRICES, cap=3.0, workers=1,
                          call=_fake_call(raises=RuntimeError(message), seen=seen))
    assert reason == "account" and len(seen) == 1
    assert run.load_results(path) == []


def test_other_http_errors_are_recorded_and_the_run_goes_on(tmp_path):
    path = tmp_path / "results.jsonl"
    reason = run.run_jobs(_jobs("u1"), path, PRICES, cap=3.0, workers=2,
                          call=_fake_call(raises=RuntimeError("Opencode HTTP 500: x")))
    records = run.load_results(path)
    assert reason == "done" and len(records) == 6
    assert {r["status"] for r in records} == {"failed"}


def test_resume_skips_done_keys_and_drops_a_torn_last_line(tmp_path):
    path = tmp_path / "results.jsonl"
    first = run.run_one(_file(), "deepseek", "old", 1,
                        call=_fake_call(raises=TimeoutError("timed out")))
    path.write_text(json.dumps(first) + "\n" + '{"file_url": "x')
    assert len(run.load_results(path)) == 1
    assert path.read_text() == json.dumps(first) + "\n"
    seen = []
    run.run_jobs(_jobs("u1"), path, PRICES, cap=3.0, workers=1,
                 call=_fake_call(seen=seen))
    records = run.load_results(path)
    assert len(seen) == 5 and len(records) == 6
    assert records[0]["status"] == "failed"


def test_a_complete_last_line_without_newline_survives_an_append(tmp_path):
    path = tmp_path / "results.jsonl"
    path.write_text('{"a": 1}')
    assert run.load_results(path) == [{"a": 1}]
    assert path.read_text() == '{"a": 1}\n'


def test_a_bad_line_before_the_last_raises(tmp_path):
    path = tmp_path / "results.jsonl"
    path.write_text('{"a": \n{"b": 1}\n')
    with pytest.raises(ValueError):
        run.load_results(path)


def test_run_stops_at_the_spend_cap(tmp_path):
    path = tmp_path / "results.jsonl"
    # each fake call costs at least $0.001
    reason = run.run_jobs(_jobs("u1", "u2"), path, PRICES, cap=0.001, workers=1,
                          call=_fake_call())
    assert reason == "cap" and len(run.load_results(path)) == 1
    seen = []
    run.run_jobs(_jobs("u1", "u2"), path, PRICES, cap=0.001, workers=1,
                 call=_fake_call(seen=seen))
    assert seen == []


def test_unpriceable_usage_stops_the_run_after_recording_it(tmp_path):
    path = tmp_path / "results.jsonl"
    seen = []
    with pytest.raises(ValueError):
        run.run_jobs(_jobs("u1"), path, PRICES, cap=3.0, workers=1,
                     call=_fake_call(usage=None, seen=seen))
    assert len(seen) == 1 and len(run.load_results(path)) == 1


def test_unpriceable_usage_still_records_the_run_already_in_flight(tmp_path):
    path = tmp_path / "results.jsonl"
    release = threading.Event()

    def call(system, user, model, effort=None, usage_sink=None):
        if model == "claude-haiku-5-5":
            release.wait(0.2)  # finishes after the unpriceable deepseek run
        usage = None if model.startswith("deepseek") else USAGE
        usage_sink.append({"usage": usage, "cost": None, "finish_reason": "stop"})
        return '{"motions": []}'

    with pytest.raises(ValueError):
        run.run_jobs(_jobs("u1"), path, PRICES, cap=3.0, workers=2, call=call)
    assert sorted(r["model_key"] for r in run.load_results(path)) == ["deepseek", "haiku"]


def test_call_cost_reads_the_gateway_cache_write_field():
    usage = {**USAGE, "prompt_tokens_details": {"cached_tokens": 0,
                                                "cache_write_tokens": 4_000}}
    assert run.call_cost(usage, HAIKU) == pytest.approx(0.0016)
