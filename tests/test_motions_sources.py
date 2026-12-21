"""The shared committed motions manifest helper and its four readers."""
import json
from pathlib import Path

import pytest

from pipelines.minutes_pipeline.reference import build_councillor_reference as bcr
from scripts import councillor_league_table as clt
from src.lib import metric_defs as md
from src.lib import motions_sources as ms
from src.lib import semantic_bindings as sb
from src.lib import vocabulary_publish as vp


def write_manifest(latest: Path, files: list[dict], *, total: int = 2) -> Path:
    latest.mkdir(parents=True, exist_ok=True)
    path = latest / "manifest.json"
    path.write_text(json.dumps({"files": files, "total_motions": total}) + "\n",
                    encoding="utf-8")
    return path


def body_entry(rel: str, row_count: int = 1) -> dict:
    return {
        "kind": "body",
        "path": rel,
        "sha256": "a" * 64,
        "row_count": row_count,
        "public_body": f"https://data.publicinformation.ie/body/{Path(rel).stem}",
    }


def make_latest(tmp_path: Path, names=("a-council.csv", "b-council.csv"),
                written=("a-council.csv",), order=None):
    latest = tmp_path / "public/latest/motions"
    bodies = latest / "bodies"
    bodies.mkdir(parents=True)
    for name in written:
        (bodies / name).write_text("status\ncarried\n", encoding="utf-8")
    entries = [body_entry(f"bodies/{name}") for name in (order or names)]
    entries.append({"kind": "municipal_district", "path": "districts/a/navan.csv",
                    "row_count": 1, "sha256": "b" * 64})
    write_manifest(latest, entries, total=sum(e["row_count"] for e in entries
                                              if e["kind"] == "body"))
    return latest


def test_body_csv_files_returns_listed_files_in_manifest_order(tmp_path):
    latest = make_latest(tmp_path, order=("b-council.csv", "a-council.csv"),
                         written=("a-council.csv", "b-council.csv"))
    assert ms.body_csv_files(latest) == [
        latest / "bodies/b-council.csv",
        latest / "bodies/a-council.csv",
    ]


def test_body_csv_files_names_missing_listed_file(tmp_path):
    latest = make_latest(tmp_path, written=("a-council.csv",))
    with pytest.raises(ms.MotionsSourcesError, match="b-council.csv"):
        ms.body_csv_files(latest)


def test_body_csv_files_names_unlisted_non_hidden_file(tmp_path):
    latest = make_latest(tmp_path, written=("a-council.csv", "b-council.csv"))
    (latest / "bodies/extra-council.csv").write_text("x\n", encoding="utf-8")
    with pytest.raises(ms.MotionsSourcesError, match="extra-council.csv"):
        ms.body_csv_files(latest)


def test_body_csv_files_ignores_hidden_files(tmp_path):
    latest = make_latest(tmp_path, written=("a-council.csv", "b-council.csv"))
    (latest / "bodies/.DS_Store").write_bytes(b"junk")
    hidden_dir = latest / "bodies/.cache"
    hidden_dir.mkdir()
    (hidden_dir / "stray.csv").write_bytes(b"junk")
    assert len(ms.body_csv_files(latest)) == 2


@pytest.mark.parametrize("content", [
    None,
    b"not json",
    b"[]",
    b'{"files": "not a list"}',
    b'{"files": [{"kind": "body", "path": "bodies/../x.csv"}]}',
])
def test_body_csv_files_rejects_missing_or_invalid_manifest(tmp_path, content):
    latest = tmp_path / "public/latest/motions"
    (latest / "bodies").mkdir(parents=True)
    if content is not None:
        (latest / "manifest.json").write_bytes(content)
    with pytest.raises(ms.MotionsSourcesError, match="manifest.json"):
        ms.body_csv_files(latest)


def test_semantic_bindings_raises_when_a_council_file_is_missing(tmp_path):
    from types import SimpleNamespace

    make_latest(tmp_path, written=("a-council.csv",))
    binding = sb.parse_bindings({"bindings": [{
        "dataset": "motions", "field": "status", "match": "scheme",
        "target": {"scheme": "motion-status"},
    }]})
    vocabs = {"motion-status": SimpleNamespace(id="motion-status", resolve=lambda v: None)}
    with pytest.raises(vp.SchemeError, match="b-council.csv"):
        sb.value_problems(tmp_path, binding, vocabs)


def test_metric_defs_raises_when_a_council_file_is_missing(tmp_path):
    make_latest(tmp_path, written=("a-council.csv",))
    with pytest.raises(vp.SchemeError, match="b-council.csv"):
        md._read_dataset_rows(tmp_path, "motions")


def test_league_table_raises_when_a_council_file_is_missing(tmp_path, monkeypatch):
    make_latest(tmp_path, written=("a-council.csv",))
    monkeypatch.setattr(clt, "ROOT", tmp_path)
    with pytest.raises(ms.MotionsSourcesError, match="b-council.csv"):
        list(clt.iter_motions())


def test_councillor_reference_raises_when_a_council_file_is_missing(
        tmp_path, monkeypatch):
    latest = make_latest(tmp_path, written=("a-council.csv",))
    monkeypatch.setattr(bcr, "MOTIONS", latest)
    with pytest.raises(ms.MotionsSourcesError, match="b-council.csv"):
        bcr.main()
