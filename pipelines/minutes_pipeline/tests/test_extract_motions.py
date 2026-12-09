import json
from pathlib import Path
from unittest import mock

import pytest

from steps.extract_motions.process import (
    STEP_NAME,
    _SYSTEM_PROMPT,
    build_user_prompt,
    extract_one,
    process,
)
from steps.extract_motions.chunking import MAX_CHUNK_CHARS, split_text
from lib.file_utils import read_json


def _doc(motions=None, text="…minutes text…"):
    d = {
        "public_body_id": 1511, "municipal_district": "Navan",
        "file_url": "https://x.ie/m.pdf", "meeting_date": "2024-07-08",
        "text": text,
    }
    if motions is not None:
        d["motions"] = motions
    return d


def test_extract_one_parses_motions():
    payload = {"motions": [
        {"motion_text": "That the council…", "proposer": "Cllr A",
         "seconder": "Cllr B", "status_label": "carried"}
    ]}
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=payload):
        record = extract_one(_doc())
    assert record["motions"] == payload["motions"]


def test_extract_one_none_on_bad_json():
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=None):
        record = extract_one(_doc())
    assert record["motions"] is None


def test_process_logs_error_with_full_file_url(tmp_path, make_writer):
    # Deep path + query string so a regression (collapse to the bare domain)
    # is unambiguous.
    full_url = ("https://www.meath.ie/system/files/media/file-uploads/2026-05/"
                "05-2026%20Minutes%20Navan%20MD.pdf?ver=2")
    item = _doc()
    item["file_url"] = full_url
    with mock.patch("steps.extract_motions.process.extract_json", return_value=None):
        writer = make_writer(STEP_NAME, key_field="file_url")
        process({"results": [item]}, tmp_path, writer)
        writer.finalize()
    errors = read_json(tmp_path / "errors.json")
    assert len(errors) == 1
    assert errors[0]["error_type"] == "MotionExtractionError"
    ctx = errors[0]["context"]
    assert ctx["file_url"] == full_url    # full URL preserved, not collapsed to a domain
    assert "url" not in ctx


def test_process_calls_model_once_per_duplicate_file_url(tmp_path, make_writer):
    # Upstream output can list one file under several pages (one Laois file
    # appeared 21 times). Each duplicate would otherwise cost a model call
    # and add a duplicate record.
    first = _doc()
    first["link_text"] = "June minutes"
    second = _doc()
    second["link_text"] = "Minutes (PDF)"
    payload = {"motions": []}
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=payload) as api:
        writer = make_writer(STEP_NAME, key_field="file_url")
        process({"results": [first, second]}, tmp_path, writer)
        writer.finalize()
    assert api.call_count == 1
    results = read_json(writer.output_path)["results"]
    assert len(results) == 1
    assert results[0]["link_text"] == "June minutes"   # first occurrence wins


def test_extract_one_passes_llm_date_through_as_stated_date():
    payload = {"meeting_date": "10th October", "motions": [
        {"motion_text": "That the council…", "proposer": "Cllr A",
         "seconder": "Cllr B", "status_label": "carried"}
    ]}
    doc = _doc()
    doc["meeting_date"] = None            # nothing deterministic upstream
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=payload):
        record = extract_one(doc)
    assert record["stated_date"] == "10th October"   # raw, unvalidated
    assert record["meeting_date"] is None             # untouched, not resolved
    assert record["motions"] == payload["motions"]


def test_extract_one_stated_date_none_when_llm_omits_it():
    payload = {"motions": []}
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=payload):
        record = extract_one(_doc())
    assert record["stated_date"] is None
    assert record["motions"] == []


def test_extract_one_bad_json_still_sets_stated_date_key():
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=None):
        record = extract_one(_doc())
    assert record["motions"] is None
    assert record["stated_date"] is None


def test_extract_one_defaults_preserve_current_call():
    with mock.patch("steps.extract_motions.process.extract_json", return_value={"motions": []}) as m:
        extract_one(_doc())
        assert m.call_args.kwargs.get("model") is None
        assert m.call_args.kwargs.get("effort") is None


def test_extract_one_preserves_nonnull_upstream_meeting_date():
    payload = {"meeting_date": "2024-09-09", "motions": [
        {"motion_text": "That the council…", "proposer": "Cllr A",
         "seconder": "Cllr B", "status_label": "carried"}
    ]}
    doc = _doc()
    doc["meeting_date"] = "2024-01-02"    # non-null deterministic upstream date
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=payload):
        record = extract_one(doc)
    assert record["meeting_date"] == "2024-01-02"     # upstream preserved, untouched
    assert record["stated_date"] == "2024-09-09"      # LLM value carried through raw
    assert record["motions"] == payload["motions"]


def _payload(text, *, date=None):
    return {"meeting_date": date, "motions": [
        {"motion_text": text, "proposer": "Cllr A", "seconder": "Cllr B",
         "status_label": "carried"}
    ]}


def test_short_doc_makes_exactly_one_call_with_the_current_prompt():
    doc = _doc(text="a" * (MAX_CHUNK_CHARS - 1))
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value={"motions": []}) as m:
        extract_one(doc)
    assert m.call_count == 1
    prompt = m.call_args.args[1]
    assert prompt.startswith(
        "Extract the motions from these minutes "
        "(municipal district Navan, meeting date 2024-07-08).\n\n"
    )
    assert prompt.split("\n\n", 1)[1] == doc["text"]


def test_exactly_max_chars_makes_exactly_one_call():
    doc = _doc(text="a" * MAX_CHUNK_CHARS)
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value={"motions": []}) as m:
        extract_one(doc)
    assert m.call_count == 1


def test_large_doc_calls_once_per_chunk_and_merges_in_order():
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    doc = _doc(text=text)
    payloads = [_payload("m1"), _payload("m2"), _payload("m3")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads) as m:
        record = extract_one(doc)
    assert m.call_count == len(split_text(text)) == 3
    bodies = [call.args[1].split("\n\n", 1)[1] for call in m.call_args_list]
    assert bodies == split_text(text)
    assert all(len(body) <= MAX_CHUNK_CHARS for body in bodies)
    assert [x["motion_text"] for x in record["motions"]] == ["m1", "m2", "m3"]


def test_chunked_extraction_dedupes_an_overlap_duplicate():
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    doc = _doc(text=text)
    payloads = [_payload("same motion"), _payload("same motion"), _payload("m3")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads):
        record = extract_one(doc)
    assert [x["motion_text"] for x in record["motions"]] == ["same motion", "m3"]


def test_within_chunk_duplicates_are_preserved():
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    doc = _doc(text=text)
    same = _payload("same motion")["motions"][0]
    payloads = [{"motions": [same, same]}, _payload("m2"), _payload("m3")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads):
        record = extract_one(doc)
    assert [x["motion_text"] for x in record["motions"]] == [
        "same motion", "same motion", "m2", "m3"
    ]


def test_chunked_extraction_uses_first_non_null_stated_date():
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    doc = _doc(text=text)
    payloads = [{"meeting_date": None, "motions": []},
                _payload("m2", date="2024-09-09"),
                _payload("m3", date="2024-10-10")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads):
        record = extract_one(doc)
    assert record["stated_date"] == "2024-09-09"


def test_one_failed_chunk_fails_the_whole_document_and_stops_early():
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    doc = _doc(text=text)
    payloads = [_payload("m1", date="2024-09-09"), None, _payload("m3")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads) as m:
        record = extract_one(doc)
    assert m.call_count == 2
    assert record["motions"] is None
    assert record["stated_date"] == "2024-09-09"
    assert record["failed_chunks"] == [2]
    assert record["chunk_count"] == 3


def test_a_non_object_motion_item_fails_the_chunk():
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    doc = _doc(text=text)
    payloads = [{"motions": ["not an object"]}, _payload("m2"), _payload("m3")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads):
        record = extract_one(doc)
    assert record["motions"] is None
    assert record["failed_chunks"] == [1]
    assert record["chunk_count"] == 3


def test_chunked_prompt_asks_for_complete_motions_only():
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    doc = _doc(text=text)
    payloads = [_payload("m1"), _payload("m2"), _payload("m3")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads) as m:
        extract_one(doc)
    second_prompt = m.call_args_list[1].args[1]
    assert "part 2 of 3" in second_prompt
    assert "fully contained" in second_prompt.lower()


def test_process_logs_failed_chunk_context(tmp_path, make_writer):
    text = "".join(chr(0x10000 + i) for i in range(200_000))
    item = _doc(text=text)
    payloads = [_payload("m1"), None, _payload("m3")]
    with mock.patch("steps.extract_motions.process.extract_json",
                    side_effect=payloads):
        writer = make_writer(STEP_NAME, key_field="file_url")
        process({"results": [item]}, tmp_path, writer)
        writer.finalize()
    errors = read_json(tmp_path / "errors.json")
    assert len(errors) == 1
    assert errors[0]["error_type"] == "MotionExtractionError"
    assert errors[0]["context"]["failed_chunks"] == [2]
    assert errors[0]["context"]["chunk_count"] == 3
    assert errors[0]["context"]["file_url"] == item["file_url"]


def _ce_schedule_text():
    return "\n".join(
        ["Proposed Material Alteration No. 1"] * 500
        + ["We accept the Chief Executive's recommendation."] * 200
        + ["On the proposal by Cllr. A."] * 200
    )


def _procedural_dump_payload(n=100, accept_n=80, pma_n=80,
                             proposer_n=80, seconder_n=80):
    motions = []
    for i in range(n):
        text = "That the council act."
        if i < accept_n:
            text += " Accept the Chief Executive's recommendation."
        if i < pma_n:
            text += " Proposed Material Alteration No. 1."
        motions.append({
            "motion_text": f"{text} Item {i}.",
            "proposer": "Cllr. Doyle" if i < proposer_n else f"Cllr. Other {i}",
            "seconder": "Cllr. Sammon" if i < seconder_n else f"Cllr. Other {i}",
            "status_label": "carried",
        })
    return {"motions": motions}


def test_extract_one_prefilters_ce_schedule_without_calling_llm():
    doc = _doc(text=_ce_schedule_text())
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value={"motions": []}) as m:
        record = extract_one(doc)
    assert m.call_count == 0
    assert record["motions"] is None
    assert record["skip_reason"] == "ce_recommendation_schedule"
    assert record["guard_evidence"]["proposed_material_alteration_count"] == 500


def test_extract_one_quarantines_procedural_acceptance_dump():
    doc = _doc()
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=_procedural_dump_payload()) as m:
        record = extract_one(doc)
    assert m.call_count == 1
    assert record["motions"] is None
    assert record["skip_reason"] == "procedural_acceptance_dump"
    assert record["guard_evidence"]["motion_count"] == 100


def test_extract_one_keeps_a_legitimate_mixed_motion_list():
    payload = {"motions": [
        {"motion_text": f"That the council act on item {i}.",
         "proposer": f"Cllr. {i}", "seconder": "Cllr. B",
         "status_label": "carried"}
        for i in range(11)
    ]}
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value=payload):
        record = extract_one(_doc())
    assert record["motions"] == payload["motions"]
    assert "skip_reason" not in record


def test_process_logs_guard_skip_with_evidence(tmp_path, make_writer):
    item = _doc(text=_ce_schedule_text())
    with mock.patch("steps.extract_motions.process.extract_json",
                    return_value={"motions": []}) as m:
        writer = make_writer(STEP_NAME, key_field="file_url")
        process({"results": [item]}, tmp_path, writer)
        writer.finalize()
    assert m.call_count == 0
    errors = read_json(tmp_path / "errors.json")
    assert len(errors) == 1
    assert errors[0]["error_type"] == "MotionExtractionSkipped"
    assert errors[0]["context"]["skip_reason"] == "ce_recommendation_schedule"
    assert errors[0]["context"]["guard_evidence"][
        "proposed_material_alteration_count"] == 500
    out = read_json(tmp_path / "output.json")
    assert out["results"][0]["motions"] is None
    assert out["results"][0]["skip_reason"] == "ce_recommendation_schedule"


def _systems_seen(record, **kwargs):
    seen = []

    def api_fn(system, user, session_id):
        seen.append(system)
        return '{"motions": []}'

    extract_one(record, api_fn=api_fn, **kwargs)
    return seen


def test_extract_one_uses_production_prompt_by_default():
    assert _systems_seen(_doc()) == [_SYSTEM_PROMPT]


def test_extract_one_accepts_an_alternative_system_prompt():
    long_doc = _doc(text="x " * (MAX_CHUNK_CHARS // 2 + 100))
    assert _systems_seen(long_doc, system="OLD") == ["OLD", "OLD"]
