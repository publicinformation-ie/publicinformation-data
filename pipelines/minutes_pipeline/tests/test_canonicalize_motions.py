import json
from pathlib import Path

import pytest

from steps.canonicalize_motions.process import (
    STEP_NAME,
    CANONICAL_STATUSES,
    canonicalize_records,
    map_status,
)
from lib.file_utils import read_json


def _motion_record(status_label="carried", meeting_date="2024-07-08",
                   district="Navan", text="That the council…"):
    return {
        "public_body_id": 1511, "municipal_district": district,
        "meeting_date": meeting_date, "file_url": "https://x.ie/m.pdf",
        "motions": [{"motion_text": text, "proposer": "Cllr A",
                     "seconder": "Cllr B", "status_label": status_label}],
    }


def test_map_status_known():
    assert map_status("carried") == "carried"


def test_map_status_unknown_to_not_recorded():
    assert map_status("passed overwhelmingly") == "not_recorded"


def test_canonicalize_assigns_composite_id_and_status():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    records = [_motion_record()]
    canonical, errors = canonicalize_records(records, authorities, "1511")
    assert len(canonical) == 1
    m = canonical[0]
    assert m["motion_id"] == "meath/navan/2024-07-08/m001"
    assert m["public_body_id"] == 1511
    assert m["public_body_slug"] == "meath"
    assert m["public_body_name"] == "Meath County Council"
    assert m["municipal_district"] == "Navan"
    assert m["meeting_type"] == "municipal_district"
    assert m["source_file_url"] == "https://x.ie/m.pdf"
    assert m["status"] == "carried"
    assert errors == []


def test_canonicalize_unknown_status_errors_and_not_recorded():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    records = [_motion_record(status_label="weird label")]
    canonical, errors = canonicalize_records(records, authorities, "1511")
    assert canonical[0]["status"] == "not_recorded"
    assert any(e["error_type"] == "UnknownStatusLabel" for e in errors)


def test_canonicalize_missing_date_excludes_and_errors():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    records = [_motion_record(meeting_date=None)]
    canonical, errors = canonicalize_records(records, authorities, "1511")
    assert canonical == []
    assert any(e["error_type"] == "MissingMeetingDate" for e in errors)


def test_canonicalize_empty_motions_list_is_no_motions_not_missing_date():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    rec = _motion_record(meeting_date=None)
    rec["motions"] = []                       # empty list, not None
    canonical, errors = canonicalize_records([rec], authorities, "1511")
    assert canonical == []
    assert [e["error_type"] for e in errors] == ["NoMotionsExtracted"]
    assert not any(e["error_type"] == "MissingMeetingDate" for e in errors)


def test_canonicalize_deduplicates_adjacent_duplicate_text():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    records = [
        _motion_record(text="That the council adopt A"),
        _motion_record(text="That the council adopt A"),
        _motion_record(text="That the council adopt B"),
    ]
    canonical, errors = canonicalize_records(records, authorities, "1511")
    assert [m["motion_text"] for m in canonical] == [
        "That the council adopt A", "That the council adopt B"]
    assert canonical[1]["motion_id"] == "meath/navan/2024-07-08/m002"


def test_canonicalize_sequences_ids_across_documents_same_meeting():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    # Two documents, same (district, date): ids continue across them.
    a = _motion_record(text="Motion one")
    b = _motion_record(text="Motion two")
    canonical, _ = canonicalize_records([a, b], authorities, "1511")
    assert [m["motion_id"] for m in canonical] == [
        "meath/navan/2024-07-08/m001", "meath/navan/2024-07-08/m002"]


def test_canonicalize_meeting_type_council_when_district_null():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    records = [_motion_record(district=None)]
    canonical, _ = canonicalize_records(records, authorities, "1511")
    assert canonical[0]["municipal_district"] is None
    assert canonical[0]["meeting_type"] == "council"


def test_canonicalize_skipped_document_errors_with_reason():
    authorities = {"1511": {"slug": "meath", "name": "Meath County Council"}}
    rec = _motion_record()
    rec["motions"] = None
    rec["skip_reason"] = "ce_recommendation_schedule"
    canonical, errors = canonicalize_records([rec], authorities, "1511")
    assert canonical == []
    assert [e["error_type"] for e in errors] == ["SkippedDocument"]
    assert errors[0]["context"]["skip_reason"] == "ce_recommendation_schedule"


_MEATH = {"1511": {"slug": "meath", "name": "Meath County Council"}}


def test_motion_ids_are_unique_across_districts_meeting_the_same_day():
    records = [_motion_record(district="Navan", text="a"),
               _motion_record(district="Laytown-Bettystown", text="b"),
               _motion_record(district=None, text="c")]
    canonical, _ = canonicalize_records(records, _MEATH)
    assert [m["motion_id"] for m in canonical] == [
        "meath/navan/2024-07-08/m001",
        "meath/laytown-bettystown/2024-07-08/m001",
        "meath/2024-07-08/m001",
    ]


def test_district_spellings_with_one_slug_share_a_sequence():
    records = [_motion_record(district="Navan", text="a"),
               _motion_record(district="navan", text="b")]
    canonical, _ = canonicalize_records(records, _MEATH)
    assert [m["motion_id"] for m in canonical] == [
        "meath/navan/2024-07-08/m001", "meath/navan/2024-07-08/m002"]


# --- meeting scope from classify_meeting_scope ---------------------------

_AUTH = {"1511": {"slug": "meath", "name": "Meath County Council"}}


def test_committee_scope_puts_the_committee_in_the_id():
    r = _motion_record(district=None)
    r.update(meeting_scope="committee",
             committee="Environmental Protection and Agriculture Strategic Policy Committee")
    [m], _ = canonicalize_records([r], _AUTH)
    assert m["meeting_type"] == "committee"
    assert m["committee"] == r["committee"]
    assert m["motion_id"] == (
        "meath/environmental-protection-and-agriculture-strategic-policy-committee/2024-07-08/m001")


def test_district_scope_from_the_file():
    r = _motion_record(district="Edenderry")
    r.update(meeting_scope="municipal_district", committee=None)
    [m], _ = canonicalize_records([r], _AUTH)
    assert (m["meeting_type"], m["motion_id"]) == (
        "municipal_district", "meath/edenderry/2024-07-08/m001")


def test_council_scope_has_no_id_segment_and_null_committee():
    r = _motion_record(district=None)
    r.update(meeting_scope="council", committee=None)
    [m], _ = canonicalize_records([r], _AUTH)
    assert (m["meeting_type"], m["committee"], m["motion_id"]) == (
        "council", None, "meath/2024-07-08/m001")


def test_district_or_committee_without_a_name_is_held():
    for scope in ("municipal_district", "committee"):
        record = {"public_body_id": 1511, "municipal_district": None, "committee": None,
                  "meeting_scope": scope, "meeting_date": "2026-01-05", "file_url": "https://x.ie/m.pdf",
                  "motions": [{"motion_text": "That X be done.", "status_label": "carried"}]}
        motions, errors = canonicalize_records([record], {"1511": {"slug": "meath", "name": "Meath"}})
        assert motions == []
        assert [e["error_type"] for e in errors] == ["MissingMeetingName"]
