import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import build_status as bs
from scripts.build_status import StatusError, build_status, main
from tests.test_pipeline_status import make_pipeline, write_errors, write_output, write_status, step_dir

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
T0 = 1_700_000_000


def make_ran(repo: Path, name: str, target=7, *, stale=False, errors=None, completed="2026-11-15T19:08:00+00:00"):
    p = make_pipeline(repo, name, {"steps": ["a", "b"], "refresh_target_days": target} if target else {"steps": ["a", "b"]})
    write_output(repo, step_dir(p, "a"), T0 + (20 if stale else 0))
    write_output(repo, step_dir(p, "b"), T0 + 10)
    write_status(step_dir(p, "a"), 1, completed)
    write_status(step_dir(p, "b"), 1, completed)
    if errors:
        write_errors(step_dir(p, "a"), errors)
    return p


def write_spec(repo: Path, body: str) -> None:
    (repo / "scripts").mkdir(exist_ok=True)
    (repo / "scripts/status_datasets.yml").write_text("datasets:\n" + body)


def add_file(repo: Path, rel: str, text: str = "id,d\n1,2026-11-07\n") -> None:
    p = repo / "public" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


SINGLE = """  - id: ds
    title: DS
    pipelines: [x_pipeline]
    files: ["latest/ds/*"]
    records: "latest/ds/ds.csv"
    date_field: d
"""


@pytest.fixture
def tmp_repo(tmp_path):
    make_ran(tmp_path, "x_pipeline")
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    return tmp_path


def test_single_pipeline_dataset(tmp_repo):
    doc = build_status(tmp_repo, NOW)
    d = doc["datasets"][0]
    assert doc["schema_version"] == 1 and doc["generated_at"] == "2026-12-02T10:00:00Z"
    assert d["data_as_of"] == "2026-11-15T19:08:00+00:00"
    assert d["refresh_target_days"] == 7
    assert d["newest_record_date"] == "2026-11-07" and d["record_count"] == 1
    assert d["pipeline_state"] == "up_to_date"
    assert set(d) >= {"id", "title", "page_url", "pipelines", "data_as_of", "newest_record_date",
                      "record_count", "body_count", "pipeline_state", "errors",
                      "content_sha256", "file_count", "refresh_target_days"}
    assert "overdue" not in json.dumps(doc)


def test_two_pipelines_take_worst_state_earliest_date_summed_errors(tmp_repo):
    make_ran(tmp_repo, "y_pipeline", target=30, stale=True, completed="2026-11-01T00:00:00+00:00",
             errors=[{"message": "m"}] * 2)
    write_errors(step_dir(tmp_repo / "pipelines/x_pipeline", "a"), [{"message": "m"}])
    write_spec(tmp_repo, SINGLE.replace("[x_pipeline]", "[x_pipeline, y_pipeline]"))
    d = build_status(tmp_repo, NOW)["datasets"][0]
    assert d["pipeline_state"] == "needs_run"
    assert d["data_as_of"] == "2026-11-01T00:00:00+00:00"
    assert d["refresh_target_days"] == 7
    assert d["errors"]["total"] == 3
    assert d["errors"]["by_step"] == [["a", 3]]


def test_by_step_has_no_messages(tmp_repo):
    write_errors(step_dir(tmp_repo / "pipelines/x_pipeline", "a"), [{"message": "bad foi@example.ie"}])
    text = json.dumps(build_status(tmp_repo, NOW))
    assert "foi@example.ie" not in text and '"by_step": [["a", 1]]' in text.replace("\n", "")


def test_by_step_capped_at_five(tmp_path):
    for name, steps in (("x_pipeline", "abc"), ("y_pipeline", "def")):
        p = make_pipeline(tmp_path, name, {"steps": list(steps), "refresh_target_days": 7})
        for i, s in enumerate(steps):
            write_output(tmp_path, step_dir(p, s), T0 + i)
            write_status(step_dir(p, s), 1)
            write_errors(step_dir(p, s), [{"message": "m"}] * (i + 1 + (name == "y_pipeline")))
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE.replace("[x_pipeline]", "[x_pipeline, y_pipeline]"))
    by_step = build_status(tmp_path, NOW)["datasets"][0]["errors"]["by_step"]
    assert len(by_step) == 5 and by_step[0] == ["f", 4]


def test_always_run_step_does_not_refresh_data_as_of(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b"], "always_run": ["b"], "refresh_target_days": 7})
    write_output(tmp_path, step_dir(p, "a"), T0)
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    write_status(step_dir(p, "a"), 1, "2026-11-12T00:00:00+00:00")
    write_status(step_dir(p, "b"), 1, "2026-12-01T00:00:00+00:00")
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    assert build_status(tmp_path, NOW)["datasets"][0]["data_as_of"] == "2026-11-12T00:00:00+00:00"


def test_step_without_status_file_falls_back_to_output_mtime(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"], "refresh_target_days": 7})
    write_output(tmp_path, step_dir(p, "a"), 1_764_000_000)  # 2025-11-24T16:00:00Z
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    d = build_status(tmp_path, NOW)["datasets"][0]
    assert d["data_as_of"] == "2025-11-24T16:00:00+00:00"


def test_as_of_step_overrides_last_step(tmp_path):
    p = make_pipeline(tmp_path, "x_pipeline", {"steps": ["a", "b"], "refresh_target_days": 7})
    write_output(tmp_path, step_dir(p, "a"), T0)
    write_output(tmp_path, step_dir(p, "b"), T0 + 10)
    write_status(step_dir(p, "a"), 1, "2026-11-12T00:00:00+00:00")
    write_status(step_dir(p, "b"), 1, "2026-11-05T00:00:00+00:00")
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE + "    as_of_step: a\n")
    assert build_status(tmp_path, NOW)["datasets"][0]["data_as_of"] == "2026-11-12T00:00:00+00:00"


def test_newest_record_date_ignores_dates_after_data_as_of(tmp_repo):
    add_file(tmp_repo, "latest/ds/ds.csv", "id,d\n1,2026-11-07\n2,2026-11-30\n")
    assert build_status(tmp_repo, NOW)["datasets"][0]["newest_record_date"] == "2026-11-07"


def test_curated_dataset_nulls(tmp_path):
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE.replace("[x_pipeline]", "[]"))
    d = build_status(tmp_path, NOW)["datasets"][0]
    assert (d["data_as_of"], d["pipeline_state"], d["refresh_target_days"]) == (None, None, None)
    assert d["errors"] == {"total": 0, "by_step": []}


def test_no_target_configured_is_null(tmp_path):
    make_ran(tmp_path, "x_pipeline", target=None)
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    assert build_status(tmp_path, NOW)["datasets"][0]["refresh_target_days"] is None


def test_pipeline_never_run_raises(tmp_path):
    make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"]})
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    with pytest.raises(StatusError, match="x_pipeline"):
        build_status(tmp_path, NOW)


def test_main_returns_1_on_status_error(tmp_path, capsys, monkeypatch):
    make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"]})
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    monkeypatch.setattr(bs, "REPO_ROOT", tmp_path)
    assert main([]) == 1
    assert "x_pipeline" in capsys.readouterr().err


def test_write_status_writes_file(tmp_repo):
    (tmp_repo / "public").mkdir(exist_ok=True)
    path = bs.write_status(tmp_repo, NOW)
    assert path == tmp_repo / "public/status.json"
    assert path.read_text().endswith("}\n") and json.loads(path.read_text())["schema_version"] == 1


def test_refresh_status_warns_instead_of_raising(tmp_path, capsys, monkeypatch):
    make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"]})
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    monkeypatch.setattr(bs, "REPO_ROOT", tmp_path)
    bs.refresh_status()
    assert "WARNING" in capsys.readouterr().err
