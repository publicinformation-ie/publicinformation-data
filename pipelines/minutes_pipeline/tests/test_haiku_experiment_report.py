import importlib.util
from pathlib import Path

import pytest

_E = Path(__file__).parent.parent / "experiments" / "2026-12-07-haiku-vs-deepseek"
_spec = importlib.util.spec_from_file_location("haiku_report", _E / "write_report.py")
report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(report)

PRICES = {
    "deepseek-v4.1-flash": {"text": {"input": {"price": 0.15, "cache": {"read": 0.003}},
                                     "output": {"price": 0.6}}},
    "claude-haiku-5-5": {"text": {"input": {"price": 0.1, "cache": {"read": 0.01}},
                                  "output": {"price": 0.5}}},
}
FIRST = "that the Council repair the footpath on Main Street"
SECOND = "that the Council resurface the road at Church Lane"
TEXT = (f"Proposed by A seconded by B {FIRST}. This was agreed. "
        + "word " * 200
        + f"Proposed by C seconded by D {SECOND}. Agreed.")


def _motion(text, seconder="B"):
    return {"motion_text": text, "seconder": seconder, "status_label": "carried"}


BOTH = [_motion(FIRST), _motion(SECOND)]
INVENTED = [_motion(FIRST), _motion("that the airport move to the town square now", None)]
FILES = [{"file_url": f"u{i}", "group": ("new_meath", "existing_meath", "other")[i % 3],
          "text": TEXT, "extractor": "pdfplumber"} for i in range(30)]


def _records(haiku=BOTH, deepseek=INVENTED, change=None):
    records = []
    for f in FILES:
        for model_key, model, motions in (
                ("deepseek", "deepseek-v4.1-flash", deepseek),
                ("haiku", "claude-haiku-5-5", haiku)):
            for prompt_key, number in (("old", 1), ("new", 1), ("new", 2)):
                record = {
                    "file_url": f["file_url"], "group": f["group"],
                    "model_key": model_key, "model": model, "prompt_key": prompt_key,
                    "run": number, "status": "ok", "motions": motions,
                    "skip_reason": None, "error": None, "elapsed_s": 2.0,
                    "started_at": "2026-12-07T20:00:00+00:00",
                    "ended_at": "2026-12-07T20:00:02+00:00",
                    "calls": [{"usage": {"prompt_tokens": 1000, "completion_tokens": 100},
                               "cost": None, "finish_reason": "stop",
                               "at": "2026-12-07T20:00:00+00:00"}]}
                if change:
                    change(record)
                records.append(record)
    return records


def _fail(record):
    record.update(status="failed", motions=None, error="ReadTimeout: timed out",
                  calls=[])


def _decide(records):
    return report.decide(records, FILES, PRICES)


def _passed(decision):
    return {n: c["passed"] for n, c in decision["criteria"].items()}


def test_haiku_recommended_when_all_criteria_hold():
    d = _decide(_records())
    assert d["complete"] and d["stable"]
    assert _passed(d) == {1: True, 2: True, 3: True, 4: True, 5: True}
    assert d["recommend"] == "haiku"


def test_missing_run_means_no_decision():
    d = _decide(_records()[:-1])
    assert not d["complete"] and d["recommend"] == "no_decision"


def test_dearer_haiku_fails_criterion_1():
    def dear(record):
        if record["model_key"] == "haiku":
            record["calls"][0]["usage"] = {"prompt_tokens": 9000, "completion_tokens": 900}
    d = _decide(_records(change=dear))
    assert not d["criteria"][1]["passed"] and d["recommend"] == "human_decides"


@pytest.mark.parametrize("haiku_failures,passes", [(2, True), (3, False)])
def test_failure_limit_is_two_of_sixty(haiku_failures, passes):
    def change(record):
        index = int(record["file_url"][1:])
        if record["prompt_key"] == "new" and record["run"] == 1:
            limit = haiku_failures if record["model_key"] == "haiku" else 5
            if index < limit:
                _fail(record)
    assert _decide(_records(change=change))["criteria"][2]["passed"] is passes


def test_failed_file_gives_neither_model_unique_motions():
    def change(record):
        if record["file_url"] == "u0" and record["model_key"] == "deepseek":
            _fail(record)
    criterion = _decide(_records(change=change))["criteria"][3]
    assert criterion["haiku"]["supported"] == 29
    assert criterion["deepseek"]["suspect"] == 29


def test_no_differences_does_not_pass_criterion_3():
    d = _decide(_records(haiku=BOTH, deepseek=BOTH))
    assert not d["criteria"][3]["passed"]


def test_no_ok_pairs_passes_nothing():
    d = _decide(_records(change=_fail))
    assert not any(d["criteria"][n]["passed"] for n in (1, 2, 3, 4, 5))
    assert d["recommend"] == "human_decides"


def test_unstable_haiku_passes_criterion_4_only_if_deepseek_is_no_better():
    def change(record):
        if record["model_key"] == "haiku" and record["run"] == 2:
            record["motions"] = [_motion(FIRST)]
    criterion = _decide(_records(change=change))["criteria"][4]
    assert criterion["haiku"]["share"] == pytest.approx(2 / 3)
    assert criterion["deepseek"]["share"] == 1.0 and not criterion["passed"]


def test_run_two_reversal_is_unstable():
    def change(record):
        if record["run"] == 2:
            record["motions"] = INVENTED if record["model_key"] == "haiku" else BOTH
    d = _decide(_records(change=change))
    assert d["criteria"][3]["passed"]
    assert d["stable"] is False and d["recommend"] == "human_decides"


def test_worse_count_gap_fails_criterion_5():
    def change(record):
        if record["model_key"] == "haiku":
            record["motions"] = [_motion(FIRST, None), _motion(SECOND, None)]
    assert not _decide(_records(change=change))["criteria"][5]["passed"]


def test_report_has_required_sections():
    def change(record):
        if record["file_url"] == "u0" and record["model_key"] == "haiku":
            _fail(record)
    md = report.render(_records(change=change), FILES, PRICES)
    for heading in ("## Decision", "## Cells", "## Differences", "## By sample group",
                    "## Cost and tokens", "## Failures and skips", "## Limitations"):
        assert heading in md
    assert "ReadTimeout" in md and "deepseek-v4-flash" in md
    assert "answer key" in md and "unmetered" in md


def test_report_on_an_incomplete_run_says_no_decision():
    md = report.render(_records()[:7], FILES, PRICES)
    assert "No decision" in md and "7 of 180" in md


def test_report_shows_the_gateway_list_cost_and_allowance():
    def change(record):
        record["calls"][0]["usage"]["opencode"] = {"list_cost": 0.001,
                                                   "allowance": 0.004}
    md = report.render(_records(change=change), FILES, PRICES)
    assert "| haiku new/1 | $0.030000 | $0.120000 |" in md
    assert "not returned" in report.render(_records(), FILES, PRICES)


def _decision_section(haiku_allowance, deepseek_allowance):
    def change(record):
        allowance = (haiku_allowance if record["model_key"] == "haiku"
                     else deepseek_allowance)
        record["calls"][0]["usage"]["opencode"] = {"list_cost": 0.001,
                                                   "allowance": allowance}
    md = report.render(_records(change=change), FILES, PRICES)
    return md.split("## Decision")[1].split("## Cells")[0]


def test_decision_warns_when_the_allowance_reverses_the_list_price():
    section = _decision_section(0.004, 0.001)
    assert "Haiku $0.004000, deepseek $0.001000" in section
    assert "contradicts criterion 1" in section


def test_decision_shows_allowance_without_a_warning_when_it_agrees():
    section = _decision_section(0.001, 0.004)
    assert "Haiku $0.001000, deepseek $0.004000" in section
    assert "contradicts" not in section
