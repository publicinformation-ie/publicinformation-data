"""CI guard: the committed public/status.json must match the files in public/."""
from pathlib import Path

from scripts.build_status import main, verify_status, write_status
from tests.test_build_status import NOW, SINGLE, add_file, tmp_repo, write_spec  # noqa: F401

REPO = Path(__file__).resolve().parents[1]


def test_published_status_matches_public_files():
    problems = verify_status(REPO)
    assert problems == [], (
        "public/status.json is stale; run: uv run python scripts/build_status.py\n" + "\n".join(problems)
    )


def test_verify_status_clean_after_write(tmp_repo):
    write_status(tmp_repo, NOW)
    assert verify_status(tmp_repo) == []


def test_verify_status_flags_added_file(tmp_repo):
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/ds/extra.csv", "x\n")
    problems = verify_status(tmp_repo)
    assert len(problems) == 1 and "ds" in problems[0]


def test_verify_status_flags_changed_file(tmp_repo):
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/ds/ds.csv", "id,d\n1,2026-11-08\n")
    assert len(verify_status(tmp_repo)) == 1


def test_verify_status_flags_missing_and_extra_dataset(tmp_repo):
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/other/o.csv")
    write_spec(tmp_repo, SINGLE.replace("id: ds", "id: other").replace("latest/ds/", "latest/other/"))
    problems = verify_status(tmp_repo)
    assert any("other: missing" in p for p in problems) and any("ds: in status.json" in p for p in problems)


def test_verify_status_flags_absent_file(tmp_path):
    write_spec(tmp_path, SINGLE)
    assert verify_status(tmp_path) == ["public/status.json does not exist"]


def test_check_flag_returns_1_when_stale(tmp_repo, monkeypatch, capsys):
    from scripts import build_status as bs
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/ds/extra.csv", "x\n")
    monkeypatch.setattr(bs, "REPO_ROOT", tmp_repo)
    assert main(["--check"]) == 1 and "ds" in capsys.readouterr().err


# ---- status.json v2: schema, backward compatibility, limitation links ----

import json  # noqa: E402

import jsonschema  # noqa: E402

DATA_HOST = "https://data.publicinformation.ie/"
V1_FIELDS = {  # dataset field -> JSON types it had in version 1
    "id": {str}, "title": {str}, "page_url": {str, type(None)}, "pipelines": {list},
    "refresh_target_days": {int, type(None)}, "data_as_of": {str, type(None)},
    "newest_record_date": {str, type(None)}, "record_count": {int, type(None)}, "body_count": {int, type(None)},
    "pipeline_state": {str, type(None)}, "errors": {dict}, "content_sha256": {str}, "file_count": {int},
}


def published():
    return json.loads((REPO / "public/status.json").read_text())


def test_status_json_validates_against_its_schema():
    schema = json.loads((REPO / "public/schemas/status.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(published()), key=str)
    assert errors == [], [e.message for e in errors[:3]]


def test_every_v1_field_is_still_present_with_the_same_type():
    doc = published()
    assert doc["schema_version"] == 3 and {"generated_at", "datasets"} <= set(doc)
    for d in doc["datasets"]:
        for field, types in V1_FIELDS.items():
            assert field in d and type(d[field]) in types, (d["id"], field)
        assert set(d["errors"]) >= {"total", "by_step"} and isinstance(d["errors"]["total"], int)


def test_schema_rejects_a_dataset_with_no_denominator_and_no_reason():
    schema = json.loads((REPO / "public/schemas/status.schema.json").read_text())
    doc = published()
    doc["datasets"][0]["coverage"].update(denominator=None, covered=None, null_reason=None)
    assert list(jsonschema.Draft202012Validator(schema).iter_errors(doc))


def test_known_limitation_urls_under_the_data_host_are_files_in_public():
    for d in published()["datasets"]:
        for lim in d["known_limitations"]:
            if lim["url"].startswith(DATA_HOST):
                assert (REPO / "public" / lim["url"][len(DATA_HOST):]).is_file(), (d["id"], lim["url"])


def test_error_summary_urls_point_at_published_files():
    for d in published()["datasets"]:
        url = d["errors"].get("summary_url")
        assert (url is not None) == (d["errors"]["total"] > 0), d["id"]
        if url:
            assert (REPO / "public" / url[len(DATA_HOST):]).is_file()


def test_every_dataset_publishes_all_three_category_counts_summing_to_total():
    for d in published()["datasets"]:
        by_category = d["errors"]["by_category"]
        assert set(by_category) == {"fault", "finding", "review"}, d["id"]
        assert sum(by_category.values()) == d["errors"]["total"], d["id"]


def test_published_error_summaries_carry_categories_and_category_totals():
    for d in published()["datasets"]:
        url = d["errors"].get("summary_url")
        if not url:
            continue
        summary = json.loads((REPO / "public" / url[len(DATA_HOST):]).read_text())
        assert summary["by_category"] == d["errors"]["by_category"], d["id"]
        for e in summary["errors"]:
            assert set(e) == {"step", "error_type", "count", "category"}, (d["id"], e)
            assert e["category"] in {"fault", "finding", "review"}, (d["id"], e)
