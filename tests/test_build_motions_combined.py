"""Tests for building the combined motions files from per-council CSVs."""
import csv
import hashlib
import io
import json
import stat
from pathlib import Path

import pytest

from scripts import build_motions_combined as bmc
from scripts import transform_motions as tm
from src.lib.dataset_publish import render_csv

BASE_URI = "https://data.publicinformation.ie"
TTL_TEXT = (
    "@prefix dct: <http://purl.org/dc/terms/> .\n"
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
    "<https://example.ie/dataset/motions>\n"
    '    dct:modified "2020-01-01"^^xsd:date ;\n'
    "    .\n"
)
LFS_POINTER = (
    b"version https://git-lfs.github.com/spec/v1\n"
    b"oid sha256:0123456789abcdef\n"
    b"size 12\n"
)


def _row(slug, body_id, motion_id, meeting_date, **kw):
    row = {
        "id": f"{BASE_URI}/motion/{motion_id}",
        "public_body": f"{BASE_URI}/body/{slug}",
        "public_body_id": str(body_id),
        "motion_id": motion_id,
        "municipal_district": "",
        "committee": "",
        "meeting_date": meeting_date,
        "meeting_type": "council",
        "source_file_url": "https://example.ie/minutes.pdf",
        "motion_text": "Text",
        "proposer": "",
        "proposer_councillor_id": "",
        "seconder": "",
        "seconder_councillor_id": "",
        "status": "carried",
    }
    row.update(kw)
    return row


def _fixture_rows():
    return [
        _row("b-council", 2, "b-council/2026-01-05/m001", "2026-01-05", motion_text="B done"),
        _row("a-council", 1, "a-council/2026-02-01/m002", "2026-02-01",
             committee="Planning SPC", meeting_type="committee", proposer="Ann"),
        _row("a-council", 1, "a-council/2026-01-01/m001", "2026-01-01"),
        _row("a-council", 1, "a-council/2026-02-01/m001", "2026-02-01",
             municipal_district="Navan", meeting_type="municipal_district",
             proposer="Ann", proposer_councillor_id="a-council/ann",
             seconder="Bob", seconder_councillor_id="a-council/bob"),
        _row("b-council", 2, "b-council/2026-01-01/m001", "2026-01-01"),
    ]


def _write_source(root, rows=None):
    rows = _fixture_rows() if rows is None else rows
    latest = root / "public/latest/motions"
    generated = tm.build_split_files(rows, tm.CSV_FIELDNAMES, latest)
    for path, data in generated.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    catalog = root / "public/catalog"
    catalog.mkdir(parents=True, exist_ok=True)
    (catalog / "dataset-motions.ttl").write_text(TTL_TEXT, encoding="utf-8")
    (catalog / "dataset-other.ttl").write_text(
        TTL_TEXT.replace("motions", "other"), encoding="utf-8")
    return latest


def _make_root(tmp_path):
    _write_source(tmp_path)
    return tmp_path


def _body_rows(root, rel):
    path = root / "public/latest/motions" / rel
    text = path.read_bytes().decode("utf-8")
    old_limit = csv.field_size_limit()
    csv.field_size_limit(max(old_limit, len(text) + 1))
    try:
        return list(csv.DictReader(io.StringIO(text, newline="")))
    finally:
        csv.field_size_limit(old_limit)


def _write_body_rows(root, rel, rows):
    path = root / "public/latest/motions" / rel
    path.write_bytes(render_csv(tm.CSV_FIELDNAMES, rows))


def _sync_manifest(root):
    latest = root / "public/latest/motions"
    manifest_path = latest / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    total = 0
    for entry in manifest["files"]:
        if entry["kind"] != "body":
            continue
        path = latest / entry["path"]
        data = path.read_bytes()
        text = data.decode("utf-8")
        old_limit = csv.field_size_limit()
        csv.field_size_limit(max(old_limit, len(text) + 1))
        try:
            rows = list(csv.reader(io.StringIO(text, newline="")))
        finally:
            csv.field_size_limit(old_limit)
        entry["row_count"] = max(len(rows) - 1, 0)
        entry["sha256"] = hashlib.sha256(data).hexdigest()
        total += entry["row_count"]
    manifest["total_motions"] = total
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _edit_manifest(root, change):
    path = root / "public/latest/motions/manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    change(manifest)
    path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _combined_paths(root):
    return [
        root / "public/v3.1.0/motions/motions.csv",
        root / "public/v3.1.0/motions/motions.jsonld",
        root / "public/latest/motions/motions.csv",
        root / "public/latest/motions/motions.jsonld",
    ]


EXPECTED_MOTION_IDS = [
    "a-council/2026-01-01/m001",
    "a-council/2026-02-01/m001",
    "a-council/2026-02-01/m002",
    "b-council/2026-01-01/m001",
    "b-council/2026-01-05/m001",
]


def _csv_rows(path):
    text = path.read_bytes().decode("utf-8")
    old_limit = csv.field_size_limit()
    csv.field_size_limit(max(old_limit, len(text) + 1))
    try:
        return list(csv.DictReader(io.StringIO(text, newline="")))
    finally:
        csv.field_size_limit(old_limit)


def _ttl_snapshot(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*.ttl"))
    }


def test_build_writes_sorted_csv_and_jsonld_to_both_folders(tmp_path):
    root = _make_root(tmp_path)
    ttl_before = _ttl_snapshot(root)

    summary = bmc.build(root)

    assert summary["total_motions"] == 5
    assert summary["total_bodies"] == 2
    assert summary["written"] == 4
    csv_paths = _combined_paths(root)[0::2]
    jsonld_paths = _combined_paths(root)[1::2]
    assert csv_paths[0].read_bytes() == csv_paths[1].read_bytes()
    assert jsonld_paths[0].read_bytes() == jsonld_paths[1].read_bytes()
    assert _ttl_snapshot(root) == ttl_before

    rows = _csv_rows(csv_paths[0])
    assert [row["motion_id"] for row in rows] == EXPECTED_MOTION_IDS
    keys = [(r["public_body"], r["meeting_date"], r["motion_id"]) for r in rows]
    assert keys == sorted(keys)
    assert list(rows[0]) == tm.CSV_FIELDNAMES

    doc = json.loads(jsonld_paths[0].read_bytes().decode("utf-8"))
    assert doc["@context"] == tm.transform_to_jsonld([])["@context"]
    assert [r["@id"] for r in doc["@graph"]] == [row["id"] for row in rows]
    records = {r["@id"]: r for r in doc["@graph"]}
    plain = records[f"{BASE_URI}/motion/a-council/2026-01-01/m001"]
    assert list(plain) == [
        "@id", "@type", "public_body", "motion_id", "public_body_id",
        "meeting_date", "meeting_type", "source_file_url", "motion_text",
        "status",
    ]
    assert plain["public_body_id"] == 1
    assert isinstance(plain["public_body_id"], int)
    full = records[f"{BASE_URI}/motion/a-council/2026-02-01/m001"]
    assert list(full) == [
        "@id", "@type", "public_body", "motion_id", "public_body_id",
        "municipal_district", "meeting_date", "meeting_type", "source_file_url",
        "motion_text", "proposer", "proposer_councillor_id", "seconder",
        "seconder_councillor_id", "status",
    ]
    committee = records[f"{BASE_URI}/motion/a-council/2026-02-01/m002"]
    assert list(committee) == [
        "@id", "@type", "public_body", "motion_id", "public_body_id",
        "committee", "meeting_date", "meeting_type", "source_file_url",
        "motion_text", "proposer", "status",
    ]
    assert all(r["@type"] == "mot:Motion" for r in doc["@graph"])
    for path in _combined_paths(root):
        assert stat.S_IMODE(path.stat().st_mode) == 0o644


def test_build_is_byte_identical_on_repeat_and_does_not_rewrite(tmp_path):
    root = _make_root(tmp_path)
    bmc.build(root)
    first = {path: path.read_bytes() for path in _combined_paths(root)}
    stamps = {
        path: (path.stat().st_ino, path.stat().st_mtime_ns)
        for path in _combined_paths(root)
    }

    summary = bmc.build(root)

    assert summary["written"] == 0
    assert {path: path.read_bytes() for path in _combined_paths(root)} == first
    assert {
        path: (path.stat().st_ino, path.stat().st_mtime_ns)
        for path in _combined_paths(root)
    } == stamps


def test_build_replaces_only_files_that_are_wrong_or_missing(tmp_path):
    root = _make_root(tmp_path)
    bmc.build(root)
    versioned_csv, versioned_jsonld, latest_csv, latest_jsonld = _combined_paths(root)
    versioned_jsonld.write_bytes(b"stale\n")
    latest_jsonld.unlink()
    untouched_before = latest_csv.stat().st_ino

    summary = bmc.build(root)

    assert summary["written"] == 2
    assert versioned_jsonld.read_bytes() == latest_jsonld.read_bytes()
    assert latest_csv.stat().st_ino == untouched_before
    assert versioned_csv.read_bytes() == latest_csv.read_bytes()
    assert stat.S_IMODE(versioned_csv.stat().st_mode) == 0o644


def test_build_fixes_wrong_mode_without_rewriting(tmp_path):
    root = _make_root(tmp_path)
    bmc.build(root)
    target = _combined_paths(root)[0]
    target.chmod(0o600)
    inode = target.stat().st_ino
    data = target.read_bytes()

    bmc.build(root)

    assert stat.S_IMODE(target.stat().st_mode) == 0o644
    assert target.read_bytes() == data
    assert target.stat().st_ino == inode


def test_build_ignores_district_files_when_checking_bodies(tmp_path):
    root = _make_root(tmp_path)
    latest = root / "public/latest/motions"
    assert (latest / "districts/a-council/navan.csv").is_file()
    bmc.build(root)


def test_build_ignores_hidden_files_in_bodies(tmp_path):
    root = _make_root(tmp_path)
    bodies = root / "public/latest/motions/bodies"
    (bodies / ".DS_Store").write_bytes(b"junk")
    hidden_dir = bodies / ".cache"
    hidden_dir.mkdir()
    (hidden_dir / "stray.csv").write_bytes(b"junk")

    summary = bmc.build(root)

    assert summary["total_motions"] == 5
    assert summary["written"] == 4


def test_build_rejects_extra_body_file(tmp_path):
    root = _make_root(tmp_path)
    extra = root / "public/latest/motions/bodies/extra-council.csv"
    extra.write_bytes(b"id\n")
    with pytest.raises(bmc.MotionsBuildError, match="extra-council.csv"):
        bmc.build(root)


def test_build_rejects_manifest_as_lfs_pointer(tmp_path):
    root = _make_root(tmp_path)
    manifest = root / "public/latest/motions/manifest.json"
    manifest.write_bytes(LFS_POINTER)
    with pytest.raises(bmc.MotionsBuildError, match="manifest.json") as exc:
        bmc.build(root)
    assert "LFS pointer" in str(exc.value)


def test_build_rejects_missing_body_file(tmp_path):
    root = _make_root(tmp_path)
    (root / "public/latest/motions/bodies/a-council.csv").unlink()
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv"):
        bmc.build(root)


def test_build_rejects_missing_manifest(tmp_path):
    root = _make_root(tmp_path)
    (root / "public/latest/motions/manifest.json").unlink()
    with pytest.raises(bmc.MotionsBuildError, match="manifest.json"):
        bmc.build(root)


def test_build_rejects_lfs_pointer_in_body_file(tmp_path):
    root = _make_root(tmp_path)
    path = root / "public/latest/motions/bodies/a-council.csv"
    path.write_bytes(LFS_POINTER)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "LFS pointer" in str(exc.value)


def test_build_rejects_sha256_mismatch(tmp_path):
    root = _make_root(tmp_path)
    path = root / "public/latest/motions/bodies/a-council.csv"
    path.write_bytes(path.read_bytes().replace(b"Text", b"Text!", 1))
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "sha256" in str(exc.value)


def test_build_rejects_row_count_mismatch(tmp_path):
    root = _make_root(tmp_path)

    def change(manifest):
        for entry in manifest["files"]:
            if entry["path"] == "bodies/a-council.csv":
                entry["row_count"] += 1

    _edit_manifest(root, change)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "row count" in str(exc.value)


def test_build_rejects_total_motions_mismatch(tmp_path):
    root = _make_root(tmp_path)

    def change(manifest):
        manifest["total_motions"] += 1

    _edit_manifest(root, change)
    with pytest.raises(bmc.MotionsBuildError, match="manifest.json") as exc:
        bmc.build(root)
    assert "total_motions" in str(exc.value)


def test_build_rejects_wrong_csv_header(tmp_path):
    root = _make_root(tmp_path)
    path = root / "public/latest/motions/bodies/a-council.csv"
    data = path.read_bytes().replace(b"status\r\n", b"outcome\r\n", 1)
    path.write_bytes(data)
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "header" in str(exc.value)


def test_build_rejects_malformed_row_length(tmp_path):
    root = _make_root(tmp_path)
    path = root / "public/latest/motions/bodies/a-council.csv"
    lines = path.read_bytes().splitlines(keepends=True)
    path.write_bytes(b"".join(lines[:-1]) + b"only,three,fields\r\n")
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv"):
        bmc.build(root)


def test_build_reports_csv_error_with_path_and_line(tmp_path, capsys):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    simple = [r for r in rows
              if r["motion_id"] == "a-council/2026-01-01/m001"][0]
    fields = [simple[field] for field in tm.CSV_FIELDNAMES]
    fields[-1] = '"unterminated'
    path = root / "public/latest/motions/bodies/a-council.csv"
    path.write_bytes((
        ",".join(tm.CSV_FIELDNAMES) + "\r\n" + ",".join(fields) + "\r\n"
    ).encode("utf-8"))
    _sync_manifest(root)

    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)

    message = str(exc.value)
    assert ":2:" in message
    assert "CSV error" in message
    assert bmc.main(["--root", str(root)]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ")
    assert "a-council.csv" in captured.err
    assert "Traceback" not in captured.err


def test_build_rejects_public_body_slug_mismatch(tmp_path):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    rows[0]["public_body"] = f"{BASE_URI}/body/other-council"
    _write_body_rows(root, "bodies/a-council.csv", rows)
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "public_body" in str(exc.value)
    assert "other-council" in str(exc.value)


@pytest.mark.parametrize(
    "value", ["abc", "1.0", " 1", "1 ", "01", "+1", "-1", "1_000"]
)
def test_build_rejects_non_plain_integer_public_body_id(tmp_path, value):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    rows[0]["public_body_id"] = value
    _write_body_rows(root, "bodies/a-council.csv", rows)
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "public_body_id" in str(exc.value)


@pytest.mark.parametrize(
    "value", ["2026-2-1", "2026/02/01", "2026-02-30", "not-a-date", "20260201"]
)
def test_build_rejects_bad_meeting_date(tmp_path, value):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    rows[0]["meeting_date"] = value
    _write_body_rows(root, "bodies/a-council.csv", rows)
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "meeting_date" in str(exc.value)


def test_build_rejects_id_not_matching_motion_id(tmp_path):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    rows[0]["id"] = f"{BASE_URI}/motion/wrong"
    _write_body_rows(root, "bodies/a-council.csv", rows)
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "id" in str(exc.value)


def test_build_rejects_duplicate_id(tmp_path):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    rows.append(dict(rows[0]))
    _write_body_rows(root, "bodies/a-council.csv", rows)
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    assert "duplicate" in str(exc.value).lower()
    assert rows[0]["id"] in str(exc.value)


def test_build_rejects_duplicate_id_across_council_files(tmp_path):
    root = _make_root(tmp_path)
    a_rows = _body_rows(root, "bodies/a-council.csv")
    duplicate_id = a_rows[0]["id"]
    duplicate_motion_id = a_rows[0]["motion_id"]
    b_rows = _body_rows(root, "bodies/b-council.csv")
    duplicate = dict(b_rows[0])
    duplicate["id"] = duplicate_id
    duplicate["motion_id"] = duplicate_motion_id
    b_rows.append(duplicate)
    _write_body_rows(root, "bodies/b-council.csv", b_rows)
    _sync_manifest(root)

    with pytest.raises(bmc.MotionsBuildError, match="duplicate id") as exc:
        bmc.build(root)

    message = str(exc.value)
    assert duplicate_id in message
    assert "a-council.csv" in message
    assert "b-council.csv" in message


def test_build_sorts_rows_from_an_unsorted_body_csv(tmp_path):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    unsorted = sorted(rows, key=lambda r: r["motion_id"], reverse=True)
    assert unsorted != rows
    _write_body_rows(root, "bodies/a-council.csv", unsorted)
    _sync_manifest(root)
    source_order = [r["motion_id"] for r in _body_rows(root, "bodies/a-council.csv")]
    assert source_order != [
        "a-council/2026-01-01/m001",
        "a-council/2026-02-01/m001",
        "a-council/2026-02-01/m002",
    ]

    bmc.build(root)

    assert [r["motion_id"] for r in _csv_rows(_combined_paths(root)[0])] == (
        EXPECTED_MOTION_IDS)
    doc = json.loads(_combined_paths(root)[1].read_bytes().decode("utf-8"))
    assert [r["motion_id"] for r in doc["@graph"]] == EXPECTED_MOTION_IDS


@pytest.mark.parametrize(
    "field",
    [
        "id", "public_body", "public_body_id", "motion_id", "meeting_date",
        "meeting_type", "source_file_url", "motion_text", "status",
    ],
)
def test_build_rejects_empty_required_field(tmp_path, field):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    motion = rows[0]["motion_id"]
    rows[0][field] = ""
    _write_body_rows(root, "bodies/a-council.csv", rows)
    _sync_manifest(root)
    with pytest.raises(bmc.MotionsBuildError, match="a-council.csv") as exc:
        bmc.build(root)
    message = str(exc.value)
    assert field in message
    assert "empty" in message
    if field != "motion_id":
        assert motion in message


def test_build_allows_empty_optional_fields(tmp_path):
    root = _make_root(tmp_path)
    rows = _body_rows(root, "bodies/a-council.csv")
    plain = [r for r in rows if r["motion_id"] == "a-council/2026-01-01/m001"][0]
    assert plain["municipal_district"] == plain["committee"] == ""
    bmc.build(root)
    doc = json.loads(_combined_paths(root)[1].read_text(encoding="utf-8"))
    record = [r for r in doc["@graph"] if r["motion_id"] == "a-council/2026-01-01/m001"][0]
    for field in ("municipal_district", "committee", "proposer",
                  "proposer_councillor_id", "seconder", "seconder_councillor_id"):
        assert field not in record


def test_build_creates_combined_files_without_touching_ttls(tmp_path):
    root = _make_root(tmp_path)
    ttl_before = _ttl_snapshot(root)
    assert len(ttl_before) == 2
    bmc.build(root)
    bmc.build(root)
    assert _ttl_snapshot(root) == ttl_before


def test_build_round_trips_field_over_default_csv_limit_and_restores_limit(tmp_path):
    root = _make_root(tmp_path)
    long_text = "x" * 131072 + "end"
    rows = _body_rows(root, "bodies/a-council.csv")
    target = [r for r in rows
              if r["motion_id"] == "a-council/2026-01-01/m001"][0]
    target["motion_text"] = long_text
    _write_body_rows(root, "bodies/a-council.csv", rows)
    _sync_manifest(root)
    original_limit = csv.field_size_limit()
    try:
        csv.field_size_limit(100_000)
        summary = bmc.build(root)
        assert csv.field_size_limit() == 100_000
    finally:
        csv.field_size_limit(original_limit)

    assert summary["total_motions"] == 5
    record = [
        r for r in json.loads(_combined_paths(root)[1].read_bytes().decode("utf-8"))["@graph"]
        if r["motion_id"] == "a-council/2026-01-01/m001"
    ][0]
    assert record["motion_text"] == long_text
    csv_record = [
        r for r in _csv_rows(_combined_paths(root)[0])
        if r["motion_id"] == "a-council/2026-01-01/m001"
    ][0]
    assert csv_record["motion_text"] == long_text


def test_main_reports_success_summary(tmp_path, capsys):
    root = _make_root(tmp_path)
    assert bmc.main(["--root", str(root)]) == 0
    assert capsys.readouterr().out == "Built 5 motions from 2 bodies\n"


def test_main_prints_error_and_returns_1(tmp_path, capsys):
    root = _make_root(tmp_path)
    (root / "public/latest/motions/bodies/a-council.csv").write_bytes(LFS_POINTER)
    assert bmc.main(["--root", str(root)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: ")
    assert "a-council.csv" in captured.err
