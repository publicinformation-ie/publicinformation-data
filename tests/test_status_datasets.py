import csv
import json
from datetime import date
from pathlib import Path

import pytest

from scripts.status_datasets import (
    DatasetSpec,
    RecordStats,
    content_sha256,
    load_specs,
    record_stats,
    resolve_files,
)

REPO = Path(__file__).resolve().parents[1]


def spec_for(**kw) -> DatasetSpec:
    base = dict(id="d", title="D", page_url=None, pipelines=[], files=["latest/*/*"],
                records=None, date_field=None, body_field=None)
    base.update(kw)
    return DatasetSpec(**base)


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def write_ndjson(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


def test_record_stats_csv_dates_and_bodies(tmp_path):
    write_csv(tmp_path / "latest/m/m.csv", ["meeting_date", "body"],
              [["2026-10-01", "a"], ["", "b"], ["n/a", "a"], ["2026-11-07T10:00:00Z", "b"]])
    spec = spec_for(records="latest/m/*.csv", date_field="meeting_date", body_field="body")
    assert record_stats(tmp_path, spec) == RecordStats(4, "2026-11-07", 2)


def test_record_stats_ignores_future_dates(tmp_path):
    write_ndjson(tmp_path / "latest/f/a.ndjson", [{"d": "2026-01-01"}, {"d": "2034-06-23"}])
    spec = spec_for(records="latest/f/*.ndjson", date_field="d")
    stats = record_stats(tmp_path, spec, today=date(2026, 12, 2))
    assert stats.newest_record_date == "2026-01-01" and stats.record_count == 2


def test_record_stats_ndjson_glob(tmp_path):
    write_ndjson(tmp_path / "latest/f/a.ndjson", [{"d": "2026-01-01", "b": 1}, {"d": "2026-03-01", "b": 1}])
    write_ndjson(tmp_path / "latest/f/b.ndjson", [{"d": "2026-02-01", "b": 2}])
    spec = spec_for(records="latest/f/*.ndjson", date_field="d", body_field="b")
    assert record_stats(tmp_path, spec) == RecordStats(3, "2026-03-01", 2)


def test_record_stats_no_date_field(tmp_path):
    write_csv(tmp_path / "latest/r/r.csv", ["x"], [["1"], ["2"]])
    stats = record_stats(tmp_path, spec_for(records="latest/r/r.csv"))
    assert stats == RecordStats(2, None, None)


def test_record_stats_without_records_is_all_none(tmp_path):
    assert record_stats(tmp_path, spec_for()) == RecordStats(None, None, None)


def _files(tmp_path, *names):
    out = []
    for n in names:
        p = tmp_path / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(n)
        out.append(p)
    return out


def test_content_sha256_changes_when_file_added(tmp_path):
    a, b = _files(tmp_path, "latest/x/a.txt", "latest/x/b.txt")
    assert content_sha256(tmp_path, [a]) != content_sha256(tmp_path, [a, b])


def test_content_sha256_independent_of_glob_order(tmp_path):
    a, b = _files(tmp_path, "latest/x/a.txt", "latest/x/b.txt")
    assert content_sha256(tmp_path, [a, b]) == content_sha256(tmp_path, [b, a])


def test_content_sha256_changes_when_content_changes(tmp_path):
    (a,) = _files(tmp_path, "latest/x/a.txt")
    before = content_sha256(tmp_path, [a])
    a.write_text("changed")
    assert content_sha256(tmp_path, [a]) != before


def test_resolve_files_unmatched_glob_raises(tmp_path):
    with pytest.raises(ValueError, match="latest/missing"):
        resolve_files(tmp_path, spec_for(files=["latest/missing/*.csv"]))


def test_resolve_files_missing_built_file_names_the_build_command(tmp_path):
    _files(tmp_path, "latest/motions/README.md")
    with pytest.raises(ValueError) as exc:
        resolve_files(tmp_path, spec_for(files=["latest/motions/*"]))
    message = str(exc.value)
    assert "public/latest/motions/motions.csv" in message
    assert "scripts/build_motions_combined.py" in message
    assert "public/latest/motions/motions.jsonld" in message


def test_record_stats_and_resolve_files_reject_missing_listed_council_file(tmp_path):
    latest = tmp_path / "latest/motions"
    (latest / "bodies").mkdir(parents=True)
    (latest / "bodies/a-council.csv").write_text("meeting_date\n2026-01-01\n")
    (latest / "manifest.json").write_text(json.dumps({
        "total_motions": 2,
        "files": [
            {"kind": "body", "path": "bodies/a-council.csv", "row_count": 1,
             "sha256": "a" * 64},
            {"kind": "body", "path": "bodies/b-council.csv", "row_count": 1,
             "sha256": "b" * 64},
        ],
    }))
    spec = spec_for(files=["latest/motions/bodies/*.csv"],
                    records="latest/motions/bodies/*.csv",
                    date_field="meeting_date")
    with pytest.raises(ValueError, match="b-council.csv"):
        record_stats(tmp_path, spec)
    with pytest.raises(ValueError, match="b-council.csv"):
        resolve_files(tmp_path, spec)


def test_resolve_files_dedups_and_skips_dirs(tmp_path):
    _files(tmp_path, "latest/x/a.txt", "latest/x/sub/b.txt")
    got = resolve_files(tmp_path, spec_for(files=["latest/x/**/*", "latest/x/a.txt"]))
    assert [p.name for p in got] == ["a.txt", "b.txt"]


def test_load_specs_rejects_duplicate_id(tmp_path):
    y = tmp_path / "s.yml"
    cov = "coverage: {unit: u, null_reason: r, held: {zero_reason: z}, withheld: {zero_reason: z}}, known_limitations: []"
    y.write_text(f"datasets:\n  - {{id: a, title: A, files: [x], {cov}}}\n  - {{id: a, title: B, files: [y], {cov}}}\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_specs(y)


def test_load_specs_rejects_missing_title(tmp_path):
    y = tmp_path / "s.yml"
    y.write_text("datasets:\n  - {id: a, files: [x]}\n")
    with pytest.raises(ValueError, match="title"):
        load_specs(y)


def test_repo_specs_resolve():
    specs = load_specs(REPO / "scripts/status_datasets.yml")
    assert len(specs) == 15
    for spec in specs:
        assert resolve_files(REPO / "public", spec), spec.id
        if spec.records:
            assert record_stats(REPO / "public", spec).record_count


def test_repo_specs_cover_every_latest_directory():
    on_disk = {p.name for p in (REPO / "public/latest").iterdir() if p.is_dir()}
    assert on_disk == {s.id for s in load_specs(REPO / "scripts/status_datasets.yml")}
