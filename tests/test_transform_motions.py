import csv
import io
import json
from pathlib import Path

import pytest

from scripts import transform_motions as transform
from scripts.transform_motions import (
    build_record, check_no_empty_strings, check_unique_ids, publish_splits,
    record_from_csv_row, transform_to_csv_rows, transform_to_jsonld,
)
from src.lib.body_refs import BASE_URI
from src.lib.dataset_publish import render_csv


def _motion():
    return {
        "motion_id": "meath/2026-05-20/m001",
        "public_body_id": 1511,
        "public_body_slug": "meath",
        "public_body_name": "Meath County Council",
        "municipal_district": "Navan",
        "meeting_date": "2026-05-20",
        "meeting_type": "municipal_district",
        "source_file_url": "https://www.meath.ie/system/files/media/file-uploads/2026-06/05-2026%20Minutes%20Navan%20MD.pdf",
        "motion_text": "To ask the Executive to approve the construction of a pedestrian crossing on Abbey Road.",
        "proposer": "Eddie Fennessy",
        "proposer_councillor_id": "meath/eddie-fennessy",
        "seconder": "Francis Deane",
        "seconder_councillor_id": None,
        "status": "not_recorded",
    }


def test_build_record_shape():
    record = build_record(_motion(), {1511: "meath-county-council"})
    assert record == {
        "@id": f"{BASE_URI}/motion/meath/2026-05-20/m001",
        "@type": "mot:Motion",
        "public_body": f"{BASE_URI}/body/meath-county-council",
        "public_body_id": 1511,
        "motion_id": "meath/2026-05-20/m001",
        "municipal_district": "Navan",
        "meeting_date": "2026-05-20",
        "meeting_type": "municipal_district",
        "source_file_url": "https://www.meath.ie/system/files/media/file-uploads/2026-06/05-2026%20Minutes%20Navan%20MD.pdf",
        "motion_text": "To ask the Executive to approve the construction of a pedestrian crossing on Abbey Road.",
        "proposer": "Eddie Fennessy",
        "proposer_councillor_id": "meath/eddie-fennessy",
        "seconder": "Francis Deane",
        "status": "not_recorded",
    }


def test_build_record_resolves_authoritative_slug_not_motions_own():
    motion = _motion()
    motion["public_body_slug"] = "meath"
    record = build_record(motion, {1511: "meath-county-council"})
    assert record["public_body"] == f"{BASE_URI}/body/meath-county-council"


def test_build_record_omits_null_fields():
    motion = _motion()
    motion["municipal_district"] = None
    motion["proposer"] = None
    motion["proposer_councillor_id"] = None
    record = build_record(motion, {1511: "meath-county-council"})
    assert "municipal_district" not in record
    assert "proposer" not in record
    assert "proposer_councillor_id" not in record
    assert "seconder_councillor_id" not in record
    assert record["status"] == "not_recorded"


def test_build_record_raises_for_unknown_public_body_id():
    try:
        build_record(_motion(), {})
        assert False, "expected ValueError"
    except ValueError as e:
        assert "1511" in str(e)


def test_transform_to_jsonld_wraps_records_in_graph():
    records = [{"@id": f"{BASE_URI}/motion/meath/2026-05-20/m001",
                "@type": "mot:Motion"}]
    doc = transform_to_jsonld(records)
    assert doc["@graph"] == records
    assert doc["@context"]["mot"] == f"{BASE_URI}/ns/motions#"
    assert doc["@context"]["public_body"]["@type"] == "@id"


def test_transform_to_csv_rows_flattens_records():
    records = [build_record(_motion(), {1511: "meath-county-council"})]
    fieldnames, rows = transform_to_csv_rows(records)
    assert fieldnames == [
        "id", "public_body", "public_body_id", "motion_id", "municipal_district",
        "committee", "meeting_date", "meeting_type", "source_file_url", "motion_text",
        "proposer", "proposer_councillor_id", "seconder", "seconder_councillor_id",
        "status",
    ]
    assert rows[0]["id"] == records[0]["@id"]
    assert rows[0]["public_body"] == records[0]["public_body"]
    assert rows[0]["motion_id"] == "meath/2026-05-20/m001"
    assert rows[0]["proposer_councillor_id"] == "meath/eddie-fennessy"
    assert rows[0]["seconder_councillor_id"] == ""


def test_transform_to_csv_rows_null_fields_become_empty_cells():
    motion = _motion()
    motion["municipal_district"] = None
    motion["proposer"] = None
    motion["proposer_councillor_id"] = None
    records = [build_record(motion, {1511: "meath-county-council"})]
    _, rows = transform_to_csv_rows(records)
    assert rows[0]["municipal_district"] == ""
    assert rows[0]["proposer"] == ""
    assert rows[0]["proposer_councillor_id"] == ""


def _ttl_text(modified_date):
    return (
        "@prefix dct: <http://purl.org/dc/terms/> .\n"
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
        "<https://example.ie/dataset/motions>\n"
        "    a dcat:Dataset ;\n"
        f'    dct:modified "{modified_date}"^^xsd:date ;\n'
        '    owl:versionInfo "1.0.0" ;\n'
        "    .\n"
    )


def test_publish_splits_writes_files_and_stamps_ttl_when_content_changed(tmp_path):
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))

    changed = publish_splits(
        transform.CSV_FIELDNAMES, _split_rows(), ttl_path=ttl_path, split_root=tmp_path,
    )

    assert changed is True
    assert (tmp_path / "bodies/a-council.csv").is_file()
    assert (tmp_path / "districts/a-council/navan.csv").is_file()
    assert (tmp_path / "manifest.json").is_file()
    assert not (tmp_path / "motions.csv").exists()
    assert not (tmp_path / "motions.jsonld").exists()
    assert '"2020-01-01"' not in ttl_path.read_text()


def test_publish_splits_is_noop_when_content_identical(tmp_path):
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))
    rows = _split_rows()
    assert publish_splits(
        transform.CSV_FIELDNAMES, rows, ttl_path=ttl_path, split_root=tmp_path,
    ) is True
    ttl_path.write_text(_ttl_text("2020-01-01"))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p != ttl_path}

    changed = publish_splits(
        transform.CSV_FIELDNAMES, rows, ttl_path=ttl_path, split_root=tmp_path,
    )

    assert changed is False
    assert '"2020-01-01"' in ttl_path.read_text()
    assert {
        p: p.read_bytes() for p in tmp_path.rglob("*")
        if p.is_file() and p != ttl_path
    } == before


def test_publish_splits_stamps_ttl_when_only_a_stale_file_is_removed(tmp_path):
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))
    rows = _split_rows()
    publish_splits(transform.CSV_FIELDNAMES, rows, ttl_path=ttl_path, split_root=tmp_path)
    ttl_path.write_text(_ttl_text("2020-01-01"))
    stale = tmp_path / "districts/gone-council/old.csv"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x")

    changed = publish_splits(
        transform.CSV_FIELDNAMES, rows, ttl_path=ttl_path, split_root=tmp_path,
    )

    assert changed is True
    assert not stale.exists()
    assert '"2020-01-01"' not in ttl_path.read_text()


def test_publish_splits_does_not_touch_combined_files_or_stamp_for_them(tmp_path):
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))
    rows = _split_rows()
    publish_splits(transform.CSV_FIELDNAMES, rows, ttl_path=ttl_path, split_root=tmp_path)
    ttl_path.write_text(_ttl_text("2020-01-01"))
    combined = tmp_path / "motions.csv"
    combined.write_bytes(b"old combined bytes")

    changed = publish_splits(
        transform.CSV_FIELDNAMES, rows, ttl_path=ttl_path, split_root=tmp_path,
    )

    assert changed is False
    assert '"2020-01-01"' in ttl_path.read_text()
    assert combined.read_bytes() == b"old combined bytes"

def test_duplicate_ids_abort_publication():
    records = [{"@id": "u/1"}, {"@id": "u/2"}, {"@id": "u/1"}]
    with pytest.raises(ValueError, match="u/1"):
        check_unique_ids(records)


# --- per-authority files public/motions/<slug>.json --------------------------

from scripts.transform_motions import build_split_payloads  # noqa: E402


def _canonical(motion_id, body_id=1511):
    return {"motion_id": motion_id, "public_body_id": body_id,
            "public_body_slug": "meath", "public_body_name": "Meath County Council",
            "municipal_district": None, "meeting_date": "2024-07-08",
            "meeting_type": "council", "source_file_url": "u", "motion_text": "t",
            "proposer": None, "seconder": None, "status": "not_recorded"}


def test_split_payload_groups_by_authority_in_the_legacy_shape():
    payloads = build_split_payloads([_canonical("meath/2024-07-08/m001"),
                                     _canonical("meath/2024-07-08/m002")])
    assert list(payloads) == ["meath"]
    p = payloads["meath"]
    assert (p["public_body_slug"], p["public_body_name"], p["public_body_id"]) == (
        "meath", "Meath County Council", 1511)
    assert [m["motion_id"] for m in p["motions"]] == [
        "meath/2024-07-08/m001", "meath/2024-07-08/m002"]


# Kildare's file predates the combined dataset and is not in it (reported, not fixed).
_NOT_IN_COMBINED = {"kildare"}


def test_committed_split_files_match_the_combined_dataset():
    import json
    by_body = {}
    for source in sorted(Path("public/latest/motions/bodies").glob("*.csv")):
        with source.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                record = record_from_csv_row(row)
                by_body.setdefault(record["public_body_id"], []).append(record)
    checked = 0
    for path in sorted(Path("public/motions").glob("*.json")):
        if path.stem in {"index"} | _NOT_IN_COMBINED:
            continue
        split = json.loads(path.read_text())
        strip = lambda m: {k: v for k, v in m.items() if v is not None
                           and k not in ("public_body_slug", "public_body_name")}
        want = [{k: v for k, v in r.items() if k not in ("@id", "@type", "public_body")}
                for r in by_body[split["public_body_id"]]]
        assert (sorted((strip(m) for m in split["motions"]), key=lambda m: m["motion_id"])
                == sorted(want, key=lambda m: m["motion_id"])), path.name
        checked += 1
    assert checked >= 1


def _split_rows():
    base = "https://data.publicinformation.ie/body/"
    def row(body, mid, district, date):
        return {"id": f"x/{mid}", "public_body": base + body, "public_body_id": "1",
                "motion_id": mid, "municipal_district": district, "meeting_date": date,
                "meeting_type": "municipal_district" if district else "council",
                "source_file_url": "u", "motion_text": "t", "proposer": "", "seconder": "",
                "status": "carried"}
    return [
        row("a-council", "a/2026-02-01/m001", "Navan", "2026-02-01"),
        row("a-council", "a/2026-01-01/m001", "Navan", "2026-01-01"),
        row("a-council", "a/2026-03-01/m001", "", "2026-03-01"),
        row("b-council", "b/2026-01-01/m001", "Bray-Greystones", "2026-01-01"),
    ]


def test_build_split_files_layout_counts_and_order(tmp_path):
    import csv, io, json
    from scripts.transform_motions import build_split_files
    out = build_split_files(_split_rows(), root=tmp_path)
    assert set(out) == {
        tmp_path / "bodies/a-council.csv", tmp_path / "bodies/b-council.csv",
        tmp_path / "districts/a-council/navan.csv",
        tmp_path / "districts/b-council/bray-greystones.csv",
        tmp_path / "manifest.json",
    }
    body = list(csv.DictReader(io.StringIO(out[tmp_path / "bodies/a-council.csv"].decode())))
    assert [r["meeting_date"] for r in body] == ["2026-01-01", "2026-02-01", "2026-03-01"]
    district = list(csv.DictReader(io.StringIO(out[tmp_path / "districts/a-council/navan.csv"].decode())))
    assert len(district) == 2  # the full-council motion has no district
    manifest = json.loads(out[tmp_path / "manifest.json"])
    assert manifest["total_motions"] == 4
    assert manifest["total_bodies"] == 2
    assert manifest["total_municipal_districts"] == 2
    counts = {f["path"]: f["row_count"] for f in manifest["files"]}
    assert counts["bodies/a-council.csv"] == 3
    assert counts["districts/a-council/navan.csv"] == 2


def test_build_split_files_rejects_district_slug_collision(tmp_path):
    import pytest
    from scripts.transform_motions import build_split_files
    rows = _split_rows()
    rows[0]["municipal_district"] = "Bray Greystones"
    rows[3]["public_body"] = rows[0]["public_body"]
    rows[3]["municipal_district"] = "Bray-Greystones"
    with pytest.raises(ValueError, match="share the slug"):
        build_split_files(rows, root=tmp_path)


def test_publish_splits_writes_splits_and_removes_stale_files(tmp_path):
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))
    stale = tmp_path / "districts/gone-council/old.csv"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x")
    fieldnames = ["id", "public_body", "motion_id", "municipal_district", "meeting_date"]
    rows = [{"id": "1", "public_body": "https://data.publicinformation.ie/body/a-council",
             "motion_id": "a/1", "municipal_district": "Navan", "meeting_date": "2026-01-01"}]
    kwargs = dict(ttl_path=ttl_path, split_root=tmp_path)

    assert publish_splits(fieldnames, rows, **kwargs) is True
    assert not stale.exists()
    assert (tmp_path / "bodies/a-council.csv").exists()
    assert (tmp_path / "districts/a-council/navan.csv").exists()
    assert publish_splits(fieldnames, rows, **kwargs) is False


# --- combined files are built from the committed split files ---------------

def test_check_no_empty_strings_names_the_motion():
    record = {
        "@id": f"{BASE_URI}/motion/a/2026-01-01/m001",
        "motion_id": "a/2026-01-01/m001",
        "motion_text": "",
    }
    with pytest.raises(ValueError, match="a/2026-01-01/m001"):
        check_no_empty_strings([record])


def test_record_from_csv_row_matches_build_record_key_order():
    record = build_record(_motion(), {1511: "meath-county-council"})
    fieldnames, rows = transform_to_csv_rows([record])
    data = render_csv(fieldnames, rows)
    parsed = list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))
    rebuilt = record_from_csv_row(parsed[0])
    assert rebuilt == record
    assert list(rebuilt) == list(record)


@pytest.mark.parametrize(
    "value",
    [
        "line one\nline two",
        "line one\r\nline two",
        'He said "yes", then left',
        "comma, separated, value",
        "  padded value  ",
        "Café — ‘quoted’ 日本語",
    ],
)
def test_csv_round_trip_preserves_special_text_values(value):
    motion = _motion()
    motion["motion_text"] = value
    record = build_record(motion, {1511: "meath-county-council"})
    fieldnames, rows = transform_to_csv_rows([record])
    data = render_csv(fieldnames, rows)
    parsed = list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))
    assert parsed[0]["motion_text"] == value
    assert record_from_csv_row(parsed[0]) == record
    assert list(record_from_csv_row(parsed[0])) == list(record)


def test_csv_round_trip_preserves_special_values_in_every_text_field():
    motion = _motion()
    motion.update({
        "municipal_district": "  Navan  ",
        "committee": 'Planning "A", B\nC',
        "source_file_url": "https://example.ie/a,b.pdf",
        "motion_text": "line one\nline two\r\nline three",
        "proposer": "Café 日本語",
        "seconder": ' O\'Brien, "Pat" ',
        "status": "carried",
    })
    record = build_record(motion, {1511: "meath-county-council"})
    fieldnames, rows = transform_to_csv_rows([record])
    data = render_csv(fieldnames, rows)
    parsed = list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))
    assert record_from_csv_row(parsed[0]) == record


def test_copy_to_latest_copies_only_metadata_and_readme(tmp_path, monkeypatch):
    public = tmp_path / "public"
    versioned = public / "v9.0.0/motions"
    latest = public / "latest/motions"
    versioned.mkdir(parents=True)
    (versioned / "README.md").write_text(
        "# Motions\n\n- [csv](motions.csv)\n", encoding="utf-8")
    (versioned / "motions.csv-metadata.json").write_text(
        '{"url": "motions.csv"}\n', encoding="utf-8")
    (versioned / "motions.csv").write_text("id\n1\n", encoding="utf-8")
    (versioned / "motions.jsonld").write_text('{"@graph": []}\n', encoding="utf-8")
    monkeypatch.setattr(transform, "OUTPUT_DIR", str(versioned))
    monkeypatch.setattr(transform, "LATEST_DIR", str(latest))
    monkeypatch.setattr(transform, "PUBLIC_DIR", public)

    transform.copy_to_latest()

    assert (latest / "README.md").is_file()
    assert "https://data.publicinformation.ie/latest/motions/motions.csv" in (
        latest / "README.md").read_text(encoding="utf-8")
    assert (latest / "motions.csv-metadata.json").read_bytes() == (
        versioned / "motions.csv-metadata.json").read_bytes()
    assert not (latest / "motions.csv").exists()
    assert not (latest / "motions.jsonld").exists()


def _main_motion(motion_id, body_id=1, **kw):
    motion = {
        "motion_id": motion_id,
        "public_body_id": body_id,
        "public_body_slug": "a-council",
        "public_body_name": "Council A",
        "municipal_district": None,
        "committee": None,
        "meeting_date": "2026-01-01",
        "meeting_type": "council",
        "source_file_url": "https://example.ie/minutes.pdf",
        "motion_text": "Text",
        "proposer": None,
        "proposer_councillor_id": None,
        "seconder": None,
        "seconder_councillor_id": None,
        "status": "carried",
    }
    motion.update(kw)
    return motion


def _setup_main_fixture(tmp_path, monkeypatch, motions):
    public = tmp_path / "public"
    versioned = public / "v3.1.0/motions"
    latest = public / "latest/motions"
    versioned.mkdir(parents=True)
    latest.mkdir(parents=True)
    (versioned / "README.md").write_text(
        "# Motions\n\n- [csv](motions.csv)\n", encoding="utf-8")
    (versioned / "motions.csv-metadata.json").write_text(
        '{"url": "motions.csv"}\n', encoding="utf-8")
    ttl = public / "catalog/dataset-motions.ttl"
    ttl.parent.mkdir(parents=True)
    ttl.write_text(_ttl_text("2020-01-01"))
    export = tmp_path / "pipelines/minutes_pipeline/steps/export_motions/output.json"
    export.parent.mkdir(parents=True)
    _write_export(export, motions)
    bodies = tmp_path / "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
    bodies.parent.mkdir(parents=True)
    bodies.write_text(json.dumps({"public_bodies": [
        {"public_body_id": 1, "name": "Council A"}]}))
    seed = tmp_path / "pipelines/foi_pipeline/steps/db_upload/slug_seed.json"
    seed.parent.mkdir(parents=True)
    seed.write_text(json.dumps({"1": "a-council"}))
    for attr, value in {
        "PUBLIC_DIR": public,
        "OUTPUT_DIR": str(versioned),
        "LATEST_DIR": str(latest),
        "TTL_PATH": str(ttl),
        "SPLIT_ROOT": latest,
        "SPLIT_DIR": str(public / "motions"),
        "EXPORT_MOTIONS_PATH": str(export),
        "FIND_PUBLIC_BODIES_PATH": str(bodies),
        "SLUG_SEED_PATH": str(seed),
        "REPO_ROOT": tmp_path,
    }.items():
        monkeypatch.setattr(transform, attr, value)
    return {
        "root": tmp_path, "public": public, "versioned": versioned,
        "latest": latest, "ttl": ttl, "export": export,
    }


def _write_export(path, motions):
    path.write_text(json.dumps({"results": motions}))


def _csv_motion_ids(path):
    text = path.read_bytes().decode("utf-8")
    return [r["motion_id"] for r in csv.DictReader(io.StringIO(text, newline=""))]


def _jsonld_motion_ids(path):
    doc = json.loads(path.read_bytes().decode("utf-8"))
    return [r["motion_id"] for r in doc["@graph"]]


def test_main_builds_combined_from_splits_and_stamps_only_for_split_changes(
        tmp_path, monkeypatch):
    fixture = _setup_main_fixture(tmp_path, monkeypatch, [
        _main_motion("a-council/2026-02-01/m002", municipal_district="Navan",
                     meeting_type="municipal_district", meeting_date="2026-02-01"),
        _main_motion("a-council/2026-01-01/m001"),
    ])

    transform.main()

    versioned, latest, ttl = fixture["versioned"], fixture["latest"], fixture["ttl"]
    assert '"2020-01-01"' not in ttl.read_text()
    assert (versioned / "motions.csv").read_bytes() == (
        latest / "motions.csv").read_bytes()
    assert (versioned / "motions.jsonld").read_bytes() == (
        latest / "motions.jsonld").read_bytes()
    assert _csv_motion_ids(versioned / "motions.csv") == [
        "a-council/2026-01-01/m001", "a-council/2026-02-01/m002"]
    assert _jsonld_motion_ids(versioned / "motions.jsonld") == [
        "a-council/2026-01-01/m001", "a-council/2026-02-01/m002"]
    manifest = json.loads((latest / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["total_motions"] == 2
    assert (latest / "bodies/a-council.csv").is_file()
    assert (latest / "districts/a-council/navan.csv").is_file()
    assert "https://data.publicinformation.ie/latest/motions/motions.csv" in (
        latest / "README.md").read_text(encoding="utf-8")
    assert (latest / "motions.csv-metadata.json").read_bytes() == (
        versioned / "motions.csv-metadata.json").read_bytes()
    split_json = json.loads((fixture["public"] / "motions/a-council.json").read_text())
    assert [m["motion_id"] for m in split_json["motions"]] == [
        "a-council/2026-02-01/m002", "a-council/2026-01-01/m001"]

    old_csv = (versioned / "motions.csv").read_bytes()
    old_jsonld = (versioned / "motions.jsonld").read_bytes()
    ttl.write_text(_ttl_text("2020-01-01"))
    (versioned / "motions.jsonld").unlink()
    (latest / "motions.csv").write_bytes(b"stale combined")
    (versioned / "README.md").write_text(
        "# Motions\n\nUpdated\n\n- [csv](motions.csv)\n", encoding="utf-8")

    transform.main()

    assert '"2020-01-01"' in ttl.read_text()
    assert (versioned / "motions.csv").read_bytes() == old_csv
    assert (versioned / "motions.jsonld").read_bytes() == old_jsonld
    assert (latest / "motions.csv").read_bytes() == old_csv
    assert "Updated" in (latest / "README.md").read_text(encoding="utf-8")

    _write_export(fixture["export"], [
        _main_motion("a-council/2026-01-01/m001"),
        _main_motion("a-council/2026-02-01/m002", municipal_district="Navan",
                     meeting_type="municipal_district", meeting_date="2026-02-01"),
        _main_motion("a-council/2026-03-01/m001", meeting_date="2026-03-01"),
    ])

    transform.main()

    assert '"2020-01-01"' not in ttl.read_text()
    assert _csv_motion_ids(versioned / "motions.csv") == [
        "a-council/2026-01-01/m001", "a-council/2026-02-01/m002",
        "a-council/2026-03-01/m001",
    ]
    assert (versioned / "motions.csv").read_bytes() == (
        latest / "motions.csv").read_bytes()


def test_main_raises_for_empty_string_motion_field_before_writing(tmp_path, monkeypatch):
    fixture = _setup_main_fixture(tmp_path, monkeypatch, [
        _main_motion("a-council/2026-01-01/m001", motion_text=""),
    ])
    with pytest.raises(ValueError, match="a-council/2026-01-01/m001"):
        transform.main()
    assert '"2020-01-01"' in fixture["ttl"].read_text()
    assert not (fixture["versioned"] / "motions.csv").exists()
    assert not (fixture["latest"] / "bodies/a-council.csv").exists()


def test_failed_build_after_new_splits_is_repaired_on_next_run(tmp_path, monkeypatch):
    import scripts.build_motions_combined as bmc

    fixture = _setup_main_fixture(tmp_path, monkeypatch, [
        _main_motion("a-council/2026-01-01/m001"),
    ])
    transform.main()
    old_csv = (fixture["versioned"] / "motions.csv").read_bytes()

    _write_export(fixture["export"], [
        _main_motion("a-council/2026-01-01/m001"),
        _main_motion("a-council/2026-02-01/m001", meeting_date="2026-02-01"),
    ])
    original_build = bmc.build

    def fail(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(bmc, "build", fail)
    with pytest.raises(RuntimeError, match="disk full"):
        transform.main()

    assert _csv_motion_ids(fixture["latest"] / "bodies/a-council.csv") == [
        "a-council/2026-01-01/m001", "a-council/2026-02-01/m001"]
    assert (fixture["versioned"] / "motions.csv").read_bytes() == old_csv

    monkeypatch.setattr(bmc, "build", original_build)
    assert bmc.build(fixture["root"])["total_motions"] == 2
    assert _jsonld_motion_ids(fixture["versioned"] / "motions.jsonld") == [
        "a-council/2026-01-01/m001", "a-council/2026-02-01/m001"]
    assert (fixture["versioned"] / "motions.csv").read_bytes() == (
        fixture["latest"] / "motions.csv").read_bytes()


def test_main_round_trips_field_over_default_csv_limit(tmp_path, monkeypatch):
    long_text = "x" * 131072 + "end"
    fixture = _setup_main_fixture(tmp_path, monkeypatch, [
        _main_motion("a-council/2026-01-01/m001", motion_text=long_text),
    ])
    original_limit = csv.field_size_limit()
    try:
        csv.field_size_limit(131072)
        transform.main()
        assert csv.field_size_limit() == 131072
    finally:
        csv.field_size_limit(original_limit)

    doc = json.loads((fixture["versioned"] / "motions.jsonld").read_bytes().decode("utf-8"))
    assert doc["@graph"][0]["motion_text"] == long_text
    old_limit = csv.field_size_limit()
    try:
        csv.field_size_limit(max(old_limit, len(long_text) + 1_000))
        rows = list(csv.DictReader(io.StringIO(
            (fixture["versioned"] / "motions.csv").read_bytes().decode("utf-8"),
            newline="")))
    finally:
        csv.field_size_limit(old_limit)
    assert rows[0]["motion_text"] == long_text


def test_rerun_after_failed_build_keeps_first_run_modified_date(tmp_path, monkeypatch):
    from datetime import date as real_date

    import scripts.build_motions_combined as bmc
    import src.lib.dataset_publish as dataset_publish

    class FakeDate(real_date):
        current = real_date(2026, 3, 1)

        @classmethod
        def today(cls):
            return cls.current

    monkeypatch.setattr(dataset_publish, "date", FakeDate)
    fixture = _setup_main_fixture(tmp_path, monkeypatch, [
        _main_motion("a-council/2026-01-01/m001"),
    ])
    original_build = bmc.build

    def fail(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(bmc, "build", fail)
    with pytest.raises(RuntimeError, match="disk full"):
        transform.main()
    assert '"2026-03-01"' in fixture["ttl"].read_text()
    assert not (fixture["versioned"] / "motions.csv").exists()

    FakeDate.current = real_date(2026, 3, 2)
    monkeypatch.setattr(bmc, "build", original_build)
    transform.main()

    ttl_text = fixture["ttl"].read_text()
    assert '"2026-03-01"' in ttl_text
    assert '"2026-03-02"' not in ttl_text
    assert (fixture["versioned"] / "motions.csv").is_file()


def _two_body_fixture(tmp_path, monkeypatch, held):
    a = _main_motion("a-council/2026-01-01/m001")
    b = _main_motion("b-council/2026-01-01/m001", body_id=2,
                     public_body_slug="b-council", public_body_name="Council B")
    fixture = _setup_main_fixture(tmp_path, monkeypatch, [a, b])
    (tmp_path / "pipelines/foi_pipeline/steps/db_upload/slug_seed.json").write_text(
        json.dumps({"1": "a-council", "2": "b-council"}))
    (tmp_path / "pipelines/foi_pipeline/steps/find_public_bodies/output.json").write_text(
        json.dumps({"public_bodies": [{"public_body_id": 1, "name": "Council A"},
                                      {"public_body_id": 2, "name": "Council B"}]}))
    held_path = tmp_path / "held_back.json"
    held_path.write_text(json.dumps({"bodies": held}))
    monkeypatch.setattr(transform, "HELD_BACK_PATH", str(held_path))
    transform.main()
    _write_export(fixture["export"], [a])
    return fixture


def test_main_refuses_an_export_that_lacks_a_published_body(tmp_path, monkeypatch):
    fixture = _two_body_fixture(tmp_path, monkeypatch, {})
    before = {p: p.read_bytes() for p in fixture["public"].rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="b-council.*without --public-body.*held_back.json"):
        transform.main()
    assert {p: p.read_bytes() for p in fixture["public"].rglob("*") if p.is_file()} == before


def test_main_removes_the_files_of_a_held_back_body(tmp_path, monkeypatch):
    fixture = _two_body_fixture(tmp_path, monkeypatch, {"2": {}})
    transform.main()
    assert not (fixture["latest"] / "bodies/b-council.csv").exists()
    assert (fixture["latest"] / "bodies/a-council.csv").exists()
