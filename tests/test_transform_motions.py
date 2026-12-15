from pathlib import Path

import pytest

from scripts.transform_motions import (
    build_record, check_unique_ids, publish, transform_to_csv_rows,
    transform_to_jsonld,
)
from src.lib.body_refs import BASE_URI
from src.lib.dataset_publish import render_csv, render_jsonld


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


def test_publish_writes_files_and_stamps_ttl_when_content_changed(tmp_path):
    jsonld_path = tmp_path / "motions.jsonld"
    csv_path = tmp_path / "motions.csv"
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))
    jsonld_data = {"@graph": [{"motion_id": "old"}]}
    fieldnames, rows = ["id", "motion_id"], [{"id": "1", "motion_id": "old"}]

    changed = publish(
        jsonld_data, fieldnames, rows,
        jsonld_path=jsonld_path, csv_path=csv_path, ttl_path=ttl_path,
    )

    assert changed is True
    assert jsonld_path.read_bytes() == render_jsonld(jsonld_data)
    assert csv_path.read_bytes() == render_csv(fieldnames, rows)
    assert '"2020-01-01"' not in ttl_path.read_text()


def test_publish_is_noop_when_content_identical(tmp_path):
    jsonld_path = tmp_path / "motions.jsonld"
    csv_path = tmp_path / "motions.csv"
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))
    jsonld_data = {"@graph": [{"motion_id": "same"}]}
    fieldnames, rows = ["id", "motion_id"], [{"id": "1", "motion_id": "same"}]
    jsonld_path.write_bytes(render_jsonld(jsonld_data))
    csv_path.write_bytes(render_csv(fieldnames, rows))

    changed = publish(
        jsonld_data, fieldnames, rows,
        jsonld_path=jsonld_path, csv_path=csv_path, ttl_path=ttl_path,
    )

    assert changed is False
    assert '"2020-01-01"' in ttl_path.read_text()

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
    combined = json.loads(Path("public/latest/motions/motions.jsonld").read_text())["@graph"]
    by_body = {}
    for r in combined:
        by_body.setdefault(r["public_body_id"], []).append(r)
    checked = 0
    for path in sorted(Path("public/motions").glob("*.json")):
        if path.stem in {"index"} | _NOT_IN_COMBINED:
            continue
        split = json.loads(path.read_text())
        strip = lambda m: {k: v for k, v in m.items() if v is not None
                           and k not in ("public_body_slug", "public_body_name")}
        want = [{k: v for k, v in r.items() if k not in ("@id", "@type", "public_body")}
                for r in by_body[split["public_body_id"]]]
        assert [strip(m) for m in split["motions"]] == want, path.name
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


def test_publish_writes_splits_and_removes_stale_files(tmp_path):
    jsonld_path, csv_path = tmp_path / "motions.jsonld", tmp_path / "motions.csv"
    ttl_path = tmp_path / "dataset-motions.ttl"
    ttl_path.write_text(_ttl_text("2020-01-01"))
    stale = tmp_path / "districts/gone-council/old.csv"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x")
    fieldnames = ["id", "public_body", "motion_id", "municipal_district", "meeting_date"]
    rows = [{"id": "1", "public_body": "https://data.publicinformation.ie/body/a-council",
             "motion_id": "a/1", "municipal_district": "Navan", "meeting_date": "2026-01-01"}]
    kwargs = dict(jsonld_path=jsonld_path, csv_path=csv_path, ttl_path=ttl_path, split_root=tmp_path)

    assert publish({"@graph": []}, fieldnames, rows, **kwargs) is True
    assert not stale.exists()
    assert (tmp_path / "bodies/a-council.csv").exists()
    assert (tmp_path / "districts/a-council/navan.csv").exists()
    assert publish({"@graph": []}, fieldnames, rows, **kwargs) is False
