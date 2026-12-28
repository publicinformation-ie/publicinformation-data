import json
import os
from pathlib import Path

import pytest

from lib.file_utils import IncrementalWriter
from scripts.pipeline_status import (
    interrupted_run,
    Command,
    PipelineReport,
    main,
    sort_reports,
    PipelineDataError,
    build_report,
    discover_pipelines,
    format_paid,
    entry_output,
    input_entry,
    load_config,
    read_steps,
)

T0 = 1_700_000_000


def make_pipeline(repo: Path, dir_name: str, config: dict) -> Path:
    d = repo / "pipelines" / dir_name
    d.mkdir(parents=True, exist_ok=True)
    (d / "pipeline.json").write_text(json.dumps(config))
    return d


def write_output(repo: Path, entry_dir: Path, mtime: float, size_bytes: int = 2) -> None:
    entry_dir.mkdir(parents=True, exist_ok=True)
    out = entry_dir / "output.json"
    out.write_text("{}"[:size_bytes] if size_bytes else "")
    os.utime(out, (mtime, mtime))


def write_status(entry_dir: Path, record_count, completed_at: str = "2026-11-15T19:08:00+00:00") -> None:
    entry_dir.mkdir(parents=True, exist_ok=True)
    (entry_dir / "pipeline-status.json").write_text(
        json.dumps({"record_count": record_count, "completed_at": completed_at})
    )


def write_errors(entry_dir: Path, payload) -> None:
    entry_dir.mkdir(parents=True, exist_ok=True)
    (entry_dir / "errors.json").write_text(json.dumps(payload))


def step_dir(p: Path, name: str) -> Path:
    return p / "steps" / name


def states(repo: Path, p: Path):
    cfg = load_config(p)
    return read_steps(repo, p, cfg)


# ---------- Task 1: step model ----------

def test_states_never_stale_ok(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b", "c"]})
    write_output(tmp_path, step_dir(p, "a"), T0)
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    assert [s.state for s in states(tmp_path, p)] == ["ok", "ok", "never"]


def test_stale_when_input_newer(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b"]})
    write_output(tmp_path, step_dir(p, "a"), T0 + 20)
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    assert [s.state for s in states(tmp_path, p)] == ["ok", "stale"]


def test_input_steps_override(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b", "c"], "input_steps": {"c": "a"}})
    write_output(tmp_path, step_dir(p, "a"), T0)
    write_output(tmp_path, step_dir(p, "b"), T0 + 30)
    write_output(tmp_path, step_dir(p, "c"), T0 + 10)
    steps = states(tmp_path, p)
    assert steps[2].state == "ok"
    assert steps[2].input == "a"


def test_input_steps_absolute_path(tmp_path):  # Review Focus 3
    other = make_pipeline(tmp_path, "other_pipeline", {"steps": ["x"]})
    write_output(tmp_path, step_dir(other, "x"), T0 + 50)
    p = make_pipeline(
        tmp_path,
        "x_pipeline",
        {"steps": ["a", "b"], "input_steps": {"b": "/pipelines/other_pipeline/steps/x"}},
    )
    write_output(tmp_path, step_dir(p, "a"), T0)
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    assert states(tmp_path, p)[1].state == "stale"


def test_upstream_entry_state(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["/pipelines/cso_pipeline/steps/r", "a"]})
    assert states(tmp_path, p)[0].state == "upstream"


def test_always_state_only_when_not_never_or_stale(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b"], "always_run": ["b"]})
    write_output(tmp_path, step_dir(p, "a"), T0)
    assert states(tmp_path, p)[1].state == "never"
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    assert states(tmp_path, p)[1].state == "always"


def test_code_state_when_py_newer_than_output(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b"]})
    write_output(tmp_path, step_dir(p, "a"), T0)
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    py = step_dir(p, "b") / "process.py"
    py.write_text("")
    os.utime(py, (T0 + 20, T0 + 20))
    assert states(tmp_path, p)[1].state == "code"
    os.utime(py, (T0, T0))
    assert states(tmp_path, p)[1].state == "ok"


def test_status_file_missing_malformed_or_null(tmp_path):  # Review Focus 1
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b", "c"]})
    for n in "abc":
        write_output(tmp_path, step_dir(p, n), T0)
    (step_dir(p, "b") / "pipeline-status.json").write_text("{not json")
    write_status(step_dir(p, "c"), None)
    a, b, c = states(tmp_path, p)
    assert (a.completed_at, a.record_count) == (None, None)
    assert (b.completed_at, b.record_count) == (None, None)
    assert c.record_count is None


def test_errors_count_list_dict_malformed_missing(tmp_path):  # Review Focus 2
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b", "c", "d"]})
    for n in "abcd":
        write_output(tmp_path, step_dir(p, n), T0)
    write_errors(step_dir(p, "a"), [1, 2, 3])
    write_errors(step_dir(p, "b"), {"a": 1})
    (step_dir(p, "c") / "errors.json").write_text("{bad")
    assert [s.errors for s in states(tmp_path, p)] == [3, 0, 0, 0]


def test_paid_kinds_attached(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b"], "paid_steps": {"b": ["llm"]}})
    steps = states(tmp_path, p)
    assert steps[1].paid == ["llm"]
    assert steps[0].paid == []


@pytest.mark.parametrize("paid", [{"zzz": ["llm"]}, {"a": ["money"]}, {"a": []}])
def test_load_config_rejects_bad_paid_steps(tmp_path, paid):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"], "paid_steps": paid})
    with pytest.raises(PipelineDataError):
        load_config(p)


def test_load_config_rejects_missing_or_bad_json(tmp_path):
    empty = tmp_path / "pipelines" / "e_pipeline"
    empty.mkdir(parents=True)
    with pytest.raises(PipelineDataError):
        load_config(empty)
    (empty / "pipeline.json").write_text("{bad")
    with pytest.raises(PipelineDataError):
        load_config(empty)
    (empty / "pipeline.json").write_text(json.dumps({"steps": "a"}))
    with pytest.raises(PipelineDataError):
        load_config(empty)


def test_entry_output_and_input_entry(tmp_path):
    p = tmp_path / "pipelines" / "x_pipeline"
    assert entry_output(tmp_path, p, "/pipelines/o/steps/s") == tmp_path / "pipelines/o/steps/s/output.json"
    assert entry_output(tmp_path, p, "a") == p / "steps/a/output.json"
    assert input_entry(["a", "b"], 1, {}) == "a"
    assert input_entry(["a", "b"], 0, {}) is None
    assert input_entry(["a", "b"], 1, {"b": "z"}) == "z"


# ---------- Task 2: report ----------

def build(tmp_path, steps, mtimes, counts=None, **cfg):
    """Create pipeline x_pipeline; mtimes maps step -> output mtime (absent = no output)."""
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": steps, **cfg})
    for name, t in mtimes.items():
        write_output(tmp_path, step_dir(p, name), t)
    for name, n in (counts or {}).items():
        write_status(step_dir(p, name), n)
    return p


BASE = "uv run python pipelines/x_pipeline/process.py pipelines/x_pipeline --stop-on-error"


def test_window_cascades_from_first_stale(tmp_path):
    p = build(tmp_path, list("abcd"), {"a": T0 + 20, "b": T0 + 10, "c": T0 + 30, "d": T0 + 40})
    r = build_report(tmp_path, p)
    assert r.window == ["b", "c", "d"]
    assert r.run_start == "b"
    assert r.status == "needs_run"


def test_window_branch_not_triggered_stays_out(tmp_path):
    p = build(
        tmp_path, list("abcd"),
        {"a": T0 + 20, "b": T0 + 10, "c": T0 + 30, "d": T0 + 40},
        input_steps={"c": "a", "d": "c"}, paid_steps={"c": ["llm"]},
    )
    r = build_report(tmp_path, p)
    assert r.window == ["b"]
    assert r.paid_in_window == {}


def test_always_run_before_stale_widens_window(tmp_path):  # Review Focus 5
    p = build(
        tmp_path, list("abcd"),
        {"a": T0, "b": T0 + 5, "c": T0 + 50, "d": T0 + 10},
        counts={"c": 77}, always_run=["b"],
    )
    r = build_report(tmp_path, p)
    assert r.window == ["b", "c", "d"]
    assert r.run_start == "d"
    assert r.volume == 77


def test_volume_from_run_start_input_and_unknown_cases(tmp_path):
    p = build(tmp_path, list("ab"), {"a": T0 + 20, "b": T0}, counts={"a": 278})
    assert build_report(tmp_path, p).volume == 278
    # run_start is first step -> None
    p2 = make_pipeline(tmp_path, "y_pipeline", {"steps": ["a", "b"]})
    assert build_report(tmp_path, p2).volume is None
    # input has no status -> None
    p3 = make_pipeline(tmp_path, "z_pipeline", {"steps": ["a", "b"]})
    write_output(tmp_path, step_dir(p3, "a"), T0)
    assert build_report(tmp_path, p3).volume is None


def test_volume_from_upstream_input(tmp_path):
    up = tmp_path / "pipelines/cso_pipeline/steps/r"
    write_output(tmp_path, up, T0)
    write_status(up, 50)
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["/pipelines/cso_pipeline/steps/r", "a"]})
    r = build_report(tmp_path, p)
    assert r.status == "needs_run"
    assert r.volume == 50


def test_blocked_when_upstream_missing_or_empty(tmp_path):  # Review Focus 4
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["/pipelines/cso_pipeline/steps/r", "a"]})
    r = build_report(tmp_path, p)
    assert (r.status, r.blocked_by, r.commands) == ("blocked", "cso_pipeline", [])
    write_output(tmp_path, tmp_path / "pipelines/cso_pipeline/steps/r", T0, size_bytes=0)
    assert build_report(tmp_path, p).status == "blocked"


def test_commands_bounded_then_paid(tmp_path):
    p = build(
        tmp_path, list("abcd"),
        {"a": T0 + 20, "b": T0 + 10, "c": T0 + 30, "d": T0 + 40},
        paid_steps={"c": ["llm"], "d": ["apify"]},
    )
    r = build_report(tmp_path, p)
    assert r.commands == [Command(BASE + " --to b", []), Command(BASE, ["c", "d"])]
    assert r.paid_in_window == {"llm": 1, "apify": 1}


def test_commands_only_paid_when_first_window_step_paid(tmp_path):
    p = build(tmp_path, ["a"], {}, paid_steps={"a": ["llm"]})
    assert build_report(tmp_path, p).commands == [Command(BASE, ["a"])]


def test_code_signal_command_uses_from(tmp_path):
    p = build(tmp_path, list("abc"), {"a": T0, "b": T0 + 10, "c": T0 + 20}, counts={"b": 9})
    py = step_dir(p, "c") / "process.py"
    py.write_text("")
    os.utime(py, (T0 + 30, T0 + 30))
    r = build_report(tmp_path, p)
    assert r.status == "up_to_date"
    assert r.code_changed_from == "c"
    assert r.commands[-1].command.endswith("--stop-on-error --from c")
    assert r.volume == 9


def test_code_signal_window_excludes_always_before_from(tmp_path):
    p = build(tmp_path, list("abc"), {"a": T0, "b": T0 + 10, "c": T0 + 20}, always_run=["a"])
    py = step_dir(p, "c") / "process.py"
    py.write_text("")
    os.utime(py, (T0 + 30, T0 + 30))
    assert build_report(tmp_path, p).window == ["c"]


def test_always_only_gives_up_to_date_with_note(tmp_path):
    p = build(
        tmp_path, list("abc"), {"a": T0, "b": T0 + 10, "c": T0 + 20},
        always_run=["b"], paid_steps={"c": ["llm"]},
    )
    r = build_report(tmp_path, p)
    assert r.status == "up_to_date"
    assert r.commands == []
    assert r.note == "any run re-checks sources from b → 2 steps, paid: llm"


def test_format_paid():
    assert format_paid({"llm": 2, "apify": 1}) == "llm×2, apify"
    assert format_paid({}) == "—"


def test_errors_total_and_top3(tmp_path):
    names = list("abcde")
    p = build(tmp_path, names, {n: T0 for n in names})
    for n, c in zip(names, [5, 0, 9, 5, 1]):
        write_errors(step_dir(p, n), list(range(c)))
    r = build_report(tmp_path, p)
    assert r.error_total == 20
    assert r.top_error_steps == [("c", 9), ("a", 5), ("d", 5)]


def test_last_run_excludes_upstream(tmp_path):
    up = tmp_path / "pipelines/cso_pipeline/steps/r"
    write_output(tmp_path, up, T0)
    write_status(up, 1, "2026-11-16T10:00:00+00:00")
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["/pipelines/cso_pipeline/steps/r", "a"]})
    write_output(tmp_path, step_dir(p, "a"), T0 + 5)
    write_status(step_dir(p, "a"), 1, "2026-11-15T10:00:00+00:00")
    assert build_report(tmp_path, p).last_run == "2026-11-15T10:00:00+00:00"


def test_discover_pipelines_sorted(tmp_path):
    make_pipeline(tmp_path, "b_pipeline", {"steps": []})
    make_pipeline(tmp_path, "a_pipeline", {"steps": []})
    (tmp_path / "pipelines/c_pipeline").mkdir()
    assert [d.name for d in discover_pipelines(tmp_path)] == ["a_pipeline", "b_pipeline"]


# ---------- Task 3: rendering and CLI ----------

def fake_report(name, status, errors):
    return PipelineReport(
        dir_name=f"{name}_pipeline", name=name, status=status, last_run=None, run_start=None,
        code_changed_from=None, window=[], volume=None, paid_in_window={}, error_total=errors,
        top_error_steps=[], commands=[], note=None, blocked_by=None, steps=[],
    )


def test_sort_needs_run_and_blocked_first_then_errors():
    reports = [
        fake_report("ok50", "up_to_date", 50),
        fake_report("a_needs", "needs_run", 0),
        fake_report("b_blocked", "blocked", 0),
        fake_report("ok100", "up_to_date", 100),
    ]
    assert [r.name for r in sort_reports(reports)] == ["a_needs", "b_blocked", "ok100", "ok50"]


def two_pipelines(tmp_path):
    p = build(
        tmp_path, list("abcd"),
        {"a": T0 + 20, "b": T0 + 10, "c": T0 + 30, "d": T0 + 40},
        paid_steps={"c": ["llm"]}, counts={"a": 12},
    )
    q = make_pipeline(tmp_path, "y_pipeline", {"steps": ["a"]})
    write_output(tmp_path, step_dir(q, "a"), T0)
    return p, q


def test_overview_lists_every_pipeline_with_paid_label(tmp_path, capsys):
    two_pipelines(tmp_path)
    assert main([], repo_root=tmp_path) == 0
    out = capsys.readouterr().out
    assert "x" in out and "y" in out and "up to" in out
    assert "# PAID: c (llm)" in out
    assert out.index("--to b") < out.index("# PAID: c (llm)")


def test_overview_blocked_and_code_cells(tmp_path, capsys):
    make_pipeline(tmp_path, "b_pipeline", {"steps": ["/pipelines/cso_pipeline/steps/r", "a"]})
    p = build(tmp_path, list("abc"), {"a": T0, "b": T0 + 10, "c": T0 + 20})
    py = step_dir(p, "c") / "process.py"
    py.write_text("")
    os.utime(py, (T0 + 30, T0 + 30))
    assert main([], repo_root=tmp_path) == 0
    out = capsys.readouterr().out
    assert "blocked: run cso first" in out
    assert "(code: c)" in out


def test_drilldown_table_and_pointer(tmp_path, capsys):
    p = build(tmp_path, ["a", "b"], {"a": T0, "b": T0 + 5})
    (p / "status.py").write_text("")
    assert main(["--pipeline", "x"], repo_root=tmp_path) == 0
    out = capsys.readouterr().out
    assert "STATE" in out and "a" in out and "b" in out
    assert "per-item view: uv run python pipelines/x_pipeline/status.py --help" in out


def test_pipeline_name_accepts_both_forms(tmp_path):
    build(tmp_path, ["a"], {"a": T0})
    assert main(["--pipeline", "x"], repo_root=tmp_path) == 0
    assert main(["--pipeline", "x_pipeline"], repo_root=tmp_path) == 0


def test_json_overview_and_drilldown_are_arrays(tmp_path, capsys):
    two_pipelines(tmp_path)
    assert main(["--json"], repo_root=tmp_path) == 0
    data = json.loads(capsys.readouterr().out)
    assert isinstance(data, list) and len(data) == 2
    assert main(["--pipeline", "x", "--json"], repo_root=tmp_path) == 0
    one = json.loads(capsys.readouterr().out)
    assert len(one) == 1
    assert set(one[0]["steps"][0]) == {"name", "state", "completed_at", "record_count", "errors", "paid"}
    assert set(one[0]) >= {
        "name", "dir", "status", "last_run", "run_start", "code_changed_from", "blocked_by", "window",
        "volume", "paid_in_window", "error_total", "top_error_steps", "suggested_commands", "note", "steps",
    }


def test_unknown_pipeline_exits_2(tmp_path, capsys):
    build(tmp_path, ["a"], {"a": T0})
    assert main(["--pipeline", "nope"], repo_root=tmp_path) == 2
    assert capsys.readouterr().err


def test_bad_pipeline_json_exits_2(tmp_path, capsys):
    d = tmp_path / "pipelines/bad_pipeline"
    d.mkdir(parents=True)
    (d / "pipeline.json").write_text("{bad")
    assert main([], repo_root=tmp_path) == 2
    assert "bad_pipeline" in capsys.readouterr().err


def test_does_not_open_output_json(tmp_path):
    p = build(tmp_path, ["a", "b"], {"a": T0, "b": T0 + 5})
    (step_dir(p, "a") / "output.json").write_text("{{{")
    os.utime(step_dir(p, "a") / "output.json", (T0, T0))
    assert main([], repo_root=tmp_path) == 0


@pytest.mark.parametrize("value", [0, -1, 7.5, "7", True])
def test_load_config_rejects_bad_refresh_target(tmp_path, value):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"], "refresh_target_days": value})
    with pytest.raises(PipelineDataError, match="refresh_target_days"):
        load_config(p)


def test_load_config_accepts_refresh_target(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"], "refresh_target_days": 7})
    assert load_config(p)["refresh_target_days"] == 7


# ---------- slow_steps ----------

STALE_ABCD = {"a": T0 + 20, "b": T0 + 10, "c": T0 + 30, "d": T0 + 40}


def test_slow_step_bounded_command_first_and_label(tmp_path, capsys):
    p = build(tmp_path, list("abcd"), STALE_ABCD, slow_steps={"c": "local-compute"})
    r = build_report(tmp_path, p)
    assert r.commands == [Command(BASE + " --to b", []), Command(BASE, [], ["c"])]
    assert main(["--pipeline", "x"], repo_root=tmp_path) == 0
    lines = [ln for ln in capsys.readouterr().out.splitlines() if "process.py" in ln]
    assert lines[0].endswith("--to b")
    assert "SLOW" not in lines[0]
    assert lines[1].endswith("# SLOW: c (first run hours; cached thereafter)")


def test_slow_step_first_in_window_has_single_labelled_command(tmp_path):
    p = build(tmp_path, ["a"], {}, slow_steps={"a": "local-compute"})
    assert build_report(tmp_path, p).commands == [Command(BASE, [], ["a"])]


def test_paid_and_slow_both_labelled_bounded_before_earliest(tmp_path, capsys):
    p = build(tmp_path, list("abcd"), STALE_ABCD, paid_steps={"d": ["llm"]}, slow_steps={"c": "local-compute"})
    r = build_report(tmp_path, p)
    assert r.commands == [Command(BASE + " --to b", []), Command(BASE, ["d"], ["c"])]
    main(["--pipeline", "x"], repo_root=tmp_path)
    out = capsys.readouterr().out
    assert "# PAID: d (llm)" in out and "SLOW: c (first run hours; cached thereafter)" in out


def test_no_slow_steps_unchanged(tmp_path):
    p = build(tmp_path, list("abcd"), STALE_ABCD)
    assert build_report(tmp_path, p).commands == [Command(BASE, [])]
    assert all(s.slow is None for s in states(tmp_path, p))


@pytest.mark.parametrize("slow", [[], {"zzz": "local-compute"}, {"/pipelines/y": "local-compute"}, {"a": "gpu"}])
def test_load_config_rejects_bad_slow_steps(tmp_path, slow):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"], "slow_steps": slow})
    with pytest.raises(PipelineDataError):
        load_config(p)


# ---------- interrupted steps ----------

def interrupt(p: Path, name: str) -> None:
    d = step_dir(p, name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "output.partial.ndjson").write_text(
        '{"scope": [null, null], "base": "empty", "forced": true}\n')


def test_partial_state_beats_ok_and_never(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b", "c"]})
    write_output(tmp_path, step_dir(p, "a"), T0)
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    interrupt(p, "b")
    interrupt(p, "c")
    assert [s.state for s in states(tmp_path, p)] == ["ok", "partial", "partial"]


def test_partial_step_is_finished_first_then_the_rest_forced(tmp_path, capsys):
    p = build(
        tmp_path, list("abcd"),
        {"a": T0, "b": T0 + 10, "c": T0 + 20, "d": T0 + 30},
        paid_steps={"b": ["llm"], "d": ["apify"]},
    )
    interrupt(p, "b")
    r = build_report(tmp_path, p)
    assert r.status == "needs_run"
    assert r.run_start == "b"
    assert r.window == ["b", "c", "d"]
    assert r.commands == [
        Command(BASE + " --from b --to b", ["b"]),
        Command(BASE + " --from c --force", ["d"]),
    ]
    main(["--pipeline", "x"], repo_root=tmp_path)
    out = capsys.readouterr().out
    assert "--from b --to b  # PAID: b (llm)" in out
    assert "--from c --force  # PAID: d (apify)" in out


def test_partial_last_step_has_one_command(tmp_path):
    p = build(tmp_path, list("ab"), {"a": T0, "b": T0 + 10})
    interrupt(p, "b")
    assert build_report(tmp_path, p).commands == [Command(BASE + " --from b --to b", [])]


def test_partial_step_takes_priority_over_an_earlier_one(tmp_path):
    # The normal command would run on through the partial step without --force.
    p = build(tmp_path, list("abc"), {"a": T0 + 20, "b": T0 + 10, "c": T0 + 30})
    interrupt(p, "c")
    r = build_report(tmp_path, p)
    assert r.run_start == "c"
    assert r.window == ["c"]
    assert r.commands == [Command(BASE + " --from c --to c", [])]


def header(p: Path, name: str, scope, base="output", forced=False) -> None:
    d = step_dir(p, name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "output.partial.ndjson").write_text(json.dumps(
        {"version": 1, "scope": scope, "base": base, "forced": forced}) + "\nnot read\n")


def recovery(tmp_path, scope, **kwargs):
    p = build(tmp_path, list("abc"), {"a": T0, "b": T0 + 10, "c": T0 + 20},
              paid_steps={"c": ["llm"]})
    header(p, "b", scope, **kwargs)
    return [(c.command.removeprefix(BASE), c.paid_steps)
            for c in build_report(tmp_path, p).commands]


@pytest.mark.parametrize("scope,kwargs,finish,rest", [
    ([None, None], {}, "", " --from c"),
    ([None, None], {"base": "empty", "forced": True}, "", " --from c --force"),
    ([None, None], {"forced": True}, "", " --from c --force"),
    ([42, None], {}, " --public-body 42", " --from c --public-body 42"),
    ([None, "a-plan"], {}, " --doc a-plan", " --from c --force --doc a-plan"),
])
def test_recovery_follows_the_interrupted_run(tmp_path, scope, kwargs, finish, rest):
    assert recovery(tmp_path, scope, **kwargs) == [
        (" --from b --to b" + finish, []), (rest, ["c"])]


@pytest.mark.parametrize("first_line", ["not json\n", "{}\n", "", '{"scope": 1}\n'])
def test_unreadable_partial_header_suggests_nothing(tmp_path, capsys, first_line):
    p = build(tmp_path, list("ab"), {"a": T0, "b": T0 + 10}, paid_steps={"b": ["llm"]})
    interrupt(p, "b")
    (step_dir(p, "b") / "output.partial.ndjson").write_text(first_line)
    r = build_report(tmp_path, p)
    assert r.status == "needs_run"
    assert r.commands == []
    assert "unreadable" in r.note and "b" in r.note
    main([], repo_root=tmp_path)
    assert "unreadable" in capsys.readouterr().out


@pytest.mark.parametrize("kwargs,expected", [
    ({}, ("", False)),
    ({"force": True}, ("", True)),
    ({"force": True, "target_public_body": 42}, (" --public-body 42", False)),
    ({"force": True, "target_key": "a-plan.2026"}, (" --doc a-plan.2026", False)),
])
def test_interrupted_run_reads_the_writers_own_header(tmp_path, kwargs, expected):
    IncrementalWriter(tmp_path / "output.json", "s", **kwargs)
    assert interrupted_run(tmp_path / "output.json") == expected
