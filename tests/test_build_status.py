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
    coverage:
      unit: thing
      null_reason: "no population"
      held: {null_reason: "not recorded"}
      withheld: {zero_reason: "none exists"}
    known_limitations: []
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
    assert doc["schema_version"] == 3 and doc["generated_at"] == "2026-12-02T10:00:00Z"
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
    assert d["errors"] == {"total": 0, "by_category": {"fault": 0, "finding": 0, "review": 0}, "by_step": []}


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
    assert path.read_text().endswith("}\n") and json.loads(path.read_text())["schema_version"] == 3


def test_refresh_status_warns_instead_of_raising(tmp_path, capsys, monkeypatch):
    make_pipeline(tmp_path, "x_pipeline", {"steps": ["a"]})
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    monkeypatch.setattr(bs, "REPO_ROOT", tmp_path)
    bs.refresh_status()
    assert "WARNING" in capsys.readouterr().err


# ---- coverage, known limitations, sanitised error summaries (status.json v2) ----

import jsonschema  # noqa: E402
import yaml  # noqa: E402

from scripts.status_datasets import load_specs  # noqa: E402

REPO = Path(__file__).resolve().parents[1]

COVERED = """    coverage:
      unit: local authority
      denominator: {counter: local_authorities, source: "public-bodies records of type local_authority"}
      covered: {counter: motions_authorities}
      held: {counter: motions_held_back, unit: "held bodies and files"}
      withheld: {zero_reason: "no withheld stage"}
    known_limitations: []
"""
BODIES = "id,name,type,foi_scope\nu/1,A,local_authority,x#FullScope\nu/2,B,local_authority,x#NoScope\nu/3,C,local_authority,x#FullScope\nu/4,D,public_body,x#FullScope\n"


def covered_repo(tmp_path, *, held=True):
    make_ran(tmp_path, "x_pipeline")
    add_file(tmp_path, "latest/ds/ds.csv", "id,d\n1,2026-11-07\n")
    add_file(tmp_path, "latest/public-bodies/public-bodies.csv", BODIES)
    add_file(tmp_path, "latest/motions/manifest.json", json.dumps({"files": [
        {"kind": "body", "public_body": "u/1", "row_count": 2},
        {"kind": "municipal_district", "public_body": "u/1", "row_count": 1},
        {"kind": "body", "public_body": "u/4", "row_count": 1},
    ]}))
    if held:
        hb = tmp_path / bs.HELD_BACK
        hb.parent.mkdir(parents=True, exist_ok=True)
        hb.write_text(json.dumps({"bodies": {"3": {"name": "C", "reason": "r"}}, "file_urls": {"u1": {}, "u2": {}}}))
    spec = SINGLE.split("    coverage:")[0] + COVERED
    write_spec(tmp_path, spec)
    return tmp_path


def test_motions_style_coverage_values(tmp_path):
    cov = build_status(covered_repo(tmp_path), NOW)["datasets"][0]["coverage"]
    assert cov["unit"] == "local authority"
    assert cov["denominator"] == 3  # local authorities only: not the public body
    assert cov["covered"] == 1  # body 4 has motions but is not a local authority
    assert cov["held"] == 3 and cov["held_basis"] == "held bodies and files"  # 1 body + 2 files
    assert cov["withheld"] == 0 and cov["withheld_basis"] == "no withheld stage"
    assert cov["null_reason"] is None and cov["held_null_reason"] is None


def test_motions_coverage_reads_manifest_not_combined_csv(tmp_path):
    repo = covered_repo(tmp_path)
    assert not (repo / "public/latest/motions/motions.csv").exists()
    assert bs.counter_motions_authorities(repo) == (1, None)
    (repo / "public/latest/motions/manifest.json").unlink()
    value, reason = bs.counter_motions_authorities(repo)
    assert value is None and "manifest.json" in reason


def test_missing_hold_list_gives_null_with_reason_not_zero(tmp_path):
    cov = build_status(covered_repo(tmp_path, held=False), NOW)["datasets"][0]["coverage"]
    assert cov["held"] is None and "held_back.json" in cov["held_null_reason"]


def test_foi_style_counters(tmp_path):
    covered_repo(tmp_path)
    body = tmp_path / "public/latest/foi-disclosures/bodies"
    body.mkdir(parents=True)
    for pid, name in ((1, "A"), (2, "B"), (4, "D"), (9, "Unknown")):  # B is out of scope, Unknown is not a public body
        (body / f"{pid}.ndjson").write_text(json.dumps({"public_body_id": pid, "name": name}) + "\n")
    assert bs.counter_foi_in_scope_bodies(tmp_path) == (3, None)
    assert bs.counter_foi_bodies_with_disclosures(tmp_path) == (2, None)


def test_curated_dataset_coverage_is_null_with_reason(tmp_path):
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE.replace("[x_pipeline]", "[]"))
    cov = build_status(tmp_path, NOW)["datasets"][0]["coverage"]
    assert cov["denominator"] is None and cov["covered"] is None and cov["null_reason"] == "no population"


def spec_with(tmp_path, coverage_yaml):
    write_spec(tmp_path, SINGLE.split("    coverage:")[0] + coverage_yaml)
    return load_specs(tmp_path / "scripts/status_datasets.yml")


def test_load_specs_rejects_neither_denominator_nor_null_reason(tmp_path):
    with pytest.raises(ValueError, match="either a denominator or a null_reason"):
        spec_with(tmp_path, "    coverage:\n      unit: x\n      held: {zero_reason: z}\n      withheld: {zero_reason: z}\n    known_limitations: []\n")


def test_load_specs_rejects_missing_held_and_missing_coverage(tmp_path):
    with pytest.raises(ValueError, match="held"):
        spec_with(tmp_path, "    coverage:\n      unit: x\n      null_reason: r\n      withheld: {zero_reason: z}\n    known_limitations: []\n")
    with pytest.raises(ValueError, match="coverage is required"):
        spec_with(tmp_path, "    known_limitations: []\n")


def test_shipped_specs_all_load_and_every_dataset_has_coverage():
    specs = load_specs(REPO / "scripts/status_datasets.yml")
    assert len(specs) == 15 and all(s.coverage and s.coverage.unit for s in specs)
    assert all((s.coverage.denominator is None) == bool(s.coverage.null_reason) for s in specs)


def test_unknown_counter_is_an_error(tmp_path):
    covered_repo(tmp_path)
    write_spec(tmp_path, SINGLE.split("    coverage:")[0] + COVERED.replace("motions_held_back", "no_such_counter"))
    with pytest.raises(StatusError, match="no_such_counter"):
        build_status(tmp_path, NOW)


RAW = "Smith, John (Cllr) <j.smith@example.ie> https://x.ie/secret/file.pdf /Users/me/private.csv"


def errored_repo(tmp_path):
    make_ran(tmp_path, "x_pipeline", errors=[
        {"error_type": "TextInDateColumn", "error_message": RAW, "context": {"file_url": "https://x.ie/f.pdf", "raw_value": RAW}},
        {"error_type": "TextInDateColumn", "error_message": RAW},
        {"error_type": RAW, "error_message": "m"},
        {"error_message": "no type"},
    ])
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    return tmp_path


def test_error_summary_has_step_type_count_and_no_raw_value(tmp_path):
    repo = errored_repo(tmp_path)
    path = bs.write_status(repo, NOW)
    doc = json.loads(path.read_text())
    entry = doc["datasets"][0]
    assert entry["errors"]["total"] == 4
    assert entry["errors"]["summary_url"] == "https://data.publicinformation.ie/status-errors/ds.json"
    text = (repo / "public/status-errors/ds.json").read_text()
    summary = json.loads(text)
    assert summary["total"] == 4
    assert {(e["error_type"], e["count"]) for e in summary["errors"]} == {("TextInDateColumn", 2), ("Other", 2)}
    assert {e["error_type"] for e in summary["errors"]} == {"TextInDateColumn", "Other"}
    assert all(set(e) == {"step", "error_type", "count", "category"} for e in summary["errors"])
    assert summary["by_category"] == {"fault": 4, "finding": 0, "review": 0}
    assert entry["errors"]["by_category"] == {"fault": 4, "finding": 0, "review": 0}
    assert sum(summary["by_category"].values()) == summary["total"]
    assert sum(entry["errors"]["by_category"].values()) == entry["errors"]["total"]
    for leaked in ("Smith", "example.ie", "x.ie", "/Users", "secret", "no type"):
        assert leaked not in text


def test_no_errors_no_summary(tmp_repo):
    (tmp_repo / "public").mkdir(exist_ok=True)
    bs.write_status(tmp_repo, NOW)
    assert not (tmp_repo / "public/status-errors").exists()
    assert "summary_url" not in json.loads((tmp_repo / "public/status.json").read_text())["datasets"][0]["errors"]


def test_verify_flags_inconsistent_summary(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    assert bs.verify_status(repo) == []
    f = repo / "public/status-errors/ds.json"
    body = json.loads(f.read_text())
    body["errors"][0]["count"] += 1
    f.write_text(json.dumps(body))
    assert any("does not match errors.total" in p for p in bs.verify_status(repo))
    f.unlink()
    assert any("summary_url" in p for p in bs.verify_status(repo))


def test_verify_flags_a_summary_with_extra_fields(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    f = repo / "public/status-errors/ds.json"
    body = json.loads(f.read_text())
    body["errors"][0]["message"] = "leak"
    f.write_text(json.dumps(body))
    assert any("fields other than" in p for p in bs.verify_status(repo))


def test_verify_flags_a_summary_with_an_unexpected_top_level_key(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    f = repo / "public/status-errors/ds.json"
    body = json.loads(f.read_text())
    body["leaked"] = "secret"
    f.write_text(json.dumps(body))
    assert any("unexpected top-level key" in p for p in bs.verify_status(repo))


def test_error_summary_and_dataset_publish_category_counts(tmp_path):
    make_ran(tmp_path, "x_pipeline", errors=[
        {"error_type": "DeadlineDivergedAtFirstReport"},
        {"error_type": "RelationshipCandidate"},
        {"error_type": "RelationshipCandidate"},
        {"error_type": "TextInDateColumn"},
        {"error_type": "UnknownFutureType"},
    ])
    add_file(tmp_path, "latest/ds/ds.csv")
    write_spec(tmp_path, SINGLE)
    path = bs.write_status(tmp_path, NOW)
    entry = json.loads(path.read_text())["datasets"][0]
    summary = json.loads((tmp_path / "public/status-errors/ds.json").read_text())
    expected = {"fault": 2, "finding": 1, "review": 2}
    assert entry["errors"]["total"] == 5
    assert entry["errors"]["by_category"] == expected
    assert sum(entry["errors"]["by_category"].values()) == entry["errors"]["total"]
    assert summary["total"] == 5
    assert summary["by_category"] == expected
    assert sum(summary["by_category"].values()) == summary["total"]
    categories = {(e["error_type"], e["category"]) for e in summary["errors"]}
    assert categories == {
        ("DeadlineDivergedAtFirstReport", "finding"),
        ("RelationshipCandidate", "review"),
        ("TextInDateColumn", "fault"),
        ("UnknownFutureType", "fault"),
    }


def test_verify_flags_unknown_category_in_summary(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    f = repo / "public/status-errors/ds.json"
    body = json.loads(f.read_text())
    body["errors"][0]["category"] = "warning"
    f.write_text(json.dumps(body))
    assert any("unknown category" in p for p in bs.verify_status(repo))


def test_verify_flags_missing_category_in_summary(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    f = repo / "public/status-errors/ds.json"
    body = json.loads(f.read_text())
    del body["errors"][0]["category"]
    f.write_text(json.dumps(body))
    assert any("fields other than" in p for p in bs.verify_status(repo))


def test_verify_flags_gap_in_category_counts(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    f = repo / "public/status-errors/ds.json"
    body = json.loads(f.read_text())
    body["by_category"]["fault"] -= 1
    f.write_text(json.dumps(body))
    assert any("category counts" in p for p in bs.verify_status(repo))
    f = repo / "public/status.json"
    body = json.loads(f.read_text())
    body["datasets"][0]["errors"]["by_category"]["fault"] += 1
    f.write_text(json.dumps(body))
    assert any("category counts" in p or "does not match" in p for p in bs.verify_status(repo))


def test_verify_flags_wrong_dataset_category_sum(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    f = repo / "public/status.json"
    body = json.loads(f.read_text())
    body["datasets"][0]["errors"]["by_category"]["fault"] = 99
    f.write_text(json.dumps(body))
    assert any("sum" in p for p in bs.verify_status(repo))


def test_verify_flags_unknown_category_key_in_dataset(tmp_path):
    repo = errored_repo(tmp_path)
    bs.write_status(repo, NOW)
    f = repo / "public/status.json"
    body = json.loads(f.read_text())
    body["datasets"][0]["errors"]["by_category"]["warning"] = 0
    f.write_text(json.dumps(body))
    assert any("by_category" in p for p in bs.verify_status(repo))


def test_verify_flags_changed_coverage_and_dead_limitation_url(tmp_path):
    repo = covered_repo(tmp_path)
    bs.write_status(repo, NOW)
    assert bs.verify_status(repo) == []
    add_file(repo, "latest/motions/manifest.json", json.dumps({"files": [
        {"kind": "body", "public_body": "u/4", "row_count": 1},
    ]}))
    assert any("coverage differs" in p for p in bs.verify_status(repo))
    write_spec(repo, SINGLE.split("    coverage:")[0] + COVERED.replace("known_limitations: []", 'known_limitations: [{title: t, url: "https://data.publicinformation.ie/nope.md"}]'))
    assert any("has no file in public/" in p for p in bs.verify_status(repo))


def test_pipelines_root_reads_outputs_from_another_checkout(tmp_path):
    other, repo = tmp_path / "other", tmp_path / "repo"
    other.mkdir(), repo.mkdir()
    make_ran(other, "x_pipeline")
    add_file(repo, "latest/ds/ds.csv")
    write_spec(repo, SINGLE)
    assert build_status(repo, NOW, pipelines_root=other)["datasets"][0]["pipeline_state"] == "up_to_date"
