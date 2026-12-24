import json
import sys
from pathlib import Path

import pytest

from domain_model import candidate_key
from steps.export_inventory.process import build_exports


def _candidate(**overrides):
    row = {
        "candidate_id": "",
        "source_kind": "research_seed",
        "title_as_listed": "Pesticide Action Plan 2024-2028",
        "url": "https://www.gov.ie/en/publication/pesticide-action-plan/",
        "publisher_name": "Department of Agriculture, Food and the Marine",
        "published_date": "2024-03-01",
        "date_evidence": "seed",
        "lifecycle_stage": "action-plan",
        "document_type": "plan",
        "geographic_scope": "national",
        "origins": [{"source_url": "reports/pilot.md", "accessed_on": "2026-12-14",
                     "note": None}],
        "policy_title": "Pesticide Action Plan",
        "reports_on_candidate": None,
        "supersedes_candidate": None,
        "eu_linkage_as_stated": None,
        "domain_hint": "pesticides-weed-control",
        "domain_refs": ["pesticides-weed-control"],
        "public_body_id": 1196,
        "public_body_match": "exact",
        "match_score": 1.0,
        "match_status": "new",
        "matched_doc_slug": None,
        "matched_policy_id": None,
    }
    row.update(overrides)
    row["candidate_id"] = candidate_key({"url": row["url"]})
    return row


def _input_data():
    new_a = _candidate()
    new_b = _candidate(
        url="https://www.gov.ie/en/publication/pesticide-action-plan-annex/",
        title_as_listed="Pesticide Action Plan Annex",
        policy_title="Pesticide Action Plan",
        match_status="new",
    )
    conflict = _candidate(
        url="https://www.gov.ie/en/publication/conflict/",
        title_as_listed="Conflicted Candidate",
        match_status="conflict",
    )
    possible_dup = _candidate(
        url="https://www.gov.ie/en/publication/possible-dup/",
        title_as_listed="Possible Duplicate Candidate",
        match_status="possible_duplicate",
        matched_doc_slug="existing-doc",
    )
    existing_doc = _candidate(
        url="https://www.gov.ie/en/publication/existing-doc/",
        title_as_listed="Existing Document Candidate",
        match_status="existing_document",
        matched_doc_slug="existing-doc",
    )
    existing_policy = _candidate(
        url="https://www.gov.ie/en/publication/existing-policy/",
        title_as_listed="Existing Policy Candidate",
        match_status="existing_policy",
        matched_policy_id="existing-policy",
    )
    domains = [{
        "domain_id": "pesticides-weed-control",
        "title": "Pesticides and weed control",
        "cofog_codes": ["04.2"],
        "owner_public_body_ids": [1196],
        "motion_keywords": ["glyphosat"],
        "motion_cluster_ids": ["pesticides-weed-control:glyphosat"],
    }]
    clusters = [{
        "cluster_id": "pesticides-weed-control:glyphosat",
        "domain_id": "pesticides-weed-control",
        "matched_keyword": "glyphosat",
        "motion_ids": ["m1"],
        "public_body_ids": [1162],
        "count": 1,
    }]
    audit = [
        {"domain_id": "pesticides-weed-control", "stage": "action-plan",
         "status": "present_listing", "candidate_ids": [new_a["candidate_id"]],
         "searched_sources": ["agri"], "searched_on": "2026-12-14"},
        {"domain_id": "pesticides-weed-control", "stage": "strategy",
         "status": "not_found", "candidate_ids": [],
         "searched_sources": ["agri"], "searched_on": "2026-12-14"},
        {"domain_id": "pesticides-weed-control", "stage": "review",
         "status": "requires_verification", "candidate_ids": [],
         "searched_sources": [], "searched_on": "2026-12-14"},
    ]
    return {
        "results": [new_a, new_b, conflict, possible_dup, existing_doc, existing_policy],
        "domain_register": domains,
        "motion_clusters": clusters,
        "lifecycle_audit": audit,
    }


def test_build_exports_excludes_conflict_and_possible_duplicate():
    files, summary = build_exports(_input_data())
    assert set(files) == {
        "domain_register.json",
        "policy_candidates.json",
        "document_candidates.json",
        "review_candidates.json",
        "lifecycle_gaps.json",
    }
    doc_candidates = files["document_candidates.json"]
    assert len(doc_candidates) == 2
    assert all(c["match_status"] == "new" for c in doc_candidates)
    assert all(c["evidence_tier"] == "Tier 0" for c in doc_candidates)
    assert summary["document_candidate_count"] == 2

    policy_candidates = files["policy_candidates.json"]
    assert len(policy_candidates) == 1
    assert policy_candidates[0]["policy_title"] == "Pesticide Action Plan"
    assert policy_candidates[0]["document_count"] == 2
    assert len(policy_candidates[0]["document_candidate_ids"]) == 2

    data = _input_data()
    dumped = {name: json.dumps(content) for name, content in files.items()}
    for excluded in (data["results"][2], data["results"][3], data["results"][4],
                     data["results"][5]):
        for content in dumped.values():
            assert excluded["candidate_id"] not in content
            assert excluded["title_as_listed"] not in content


def test_lifecycle_gaps_contain_only_gap_rows_with_source_and_date():
    files, summary = build_exports(_input_data())
    gaps = files["lifecycle_gaps.json"]
    assert len(gaps) == 2
    assert {g["status"] for g in gaps} == {"not_found", "requires_verification"}
    for gap in gaps:
        assert "searched_sources" in gap
        assert gap["searched_on"] == "2026-12-14"
    assert summary["lifecycle_gap_count"] == 2


def test_domain_register_includes_motion_evidence():
    files, _ = build_exports(_input_data())
    register = files["domain_register.json"]
    assert len(register) == 1
    assert register[0]["motion_cluster_ids"] == ["pesticides-weed-control:glyphosat"]
    assert register[0]["motion_clusters"][0]["matched_keyword"] == "glyphosat"


def test_export_main_writes_all_files(tmp_path, monkeypatch):
    from steps.export_inventory import process as proc

    monkeypatch.setattr(proc, "STEP_DIR", tmp_path)
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(_input_data()))
    output_dir = tmp_path / "exports"
    output_path = tmp_path / "output.json"
    decisions_path = tmp_path / "decisions.json"
    decisions_path.write_text(json.dumps({"decisions": {}}))
    monkeypatch.setattr(sys, "argv", [
        "process.py", "--input", str(input_path), "--output", str(output_path),
        "--output-dir", str(output_dir), "--decisions", str(decisions_path),
    ])
    proc.main()
    for name in ("domain_register.json", "policy_candidates.json",
                 "document_candidates.json", "review_candidates.json",
                 "lifecycle_gaps.json"):
        assert (output_dir / name).exists()
    output = json.loads(output_path.read_text())
    assert output["summary"]["document_candidate_count"] == 2
    assert output["summary"]["lifecycle_gap_count"] == 2


def _decision(decision, issue_type=None, reason=""):
    return {"decision": decision, "issue_type": issue_type, "reason": reason}


def test_excluded_candidates_leave_promotion_queue_but_stay_reviewable():
    data = _input_data()
    keep, drop = data["results"][:2]
    drop["policy_title"] = "Only In Excluded Row"
    files, summary = build_exports(data, {
        keep["candidate_id"]: _decision("ok"),
        drop["candidate_id"]: _decision("not_ok", "exclusion", "Once-off report"),
        "no-longer-listed": _decision("not_ok", "exclusion", "Gone"),
    })
    queue = files["document_candidates.json"]
    assert [(c["candidate_id"], c["review_status"]) for c in queue] == [
        (keep["candidate_id"], "accepted")]
    assert [(c["candidate_id"], c["review_status"], c["review_reason"])
            for c in files["review_candidates.json"]] == [
        (keep["candidate_id"], "accepted", ""),
        (drop["candidate_id"], "excluded", "Once-off report"),
    ]
    assert [p["policy_title"] for p in files["policy_candidates.json"]] == [
        "Pesticide Action Plan"]
    assert summary["document_candidate_count"] == 1
    assert summary["review_status_counts"] == {"accepted": 1, "excluded": 1}


def test_unreviewed_and_code_change_candidates_stay_queued_and_labelled():
    data = _input_data()
    files, _ = build_exports(data, {
        data["results"][0]["candidate_id"]:
            _decision("not_ok", "code-change", "No document found"),
    })
    assert [(c["review_status"], c["review_reason"])
            for c in files["document_candidates.json"]] == [
        ("needs_change", "No document found"), ("unreviewed", "")]


def test_unrecognised_decision_is_rejected():
    data = _input_data()
    cid = data["results"][0]["candidate_id"]
    for bad in (_decision("not_ok"), _decision("maybe"), "ok"):
        with pytest.raises(ValueError):
            build_exports(data, {cid: bad})


@pytest.mark.parametrize("content", [None, "{not json", "[]"])
def test_missing_or_malformed_decisions_file_is_fatal(tmp_path, monkeypatch, content):
    from steps.export_inventory import process as proc

    monkeypatch.setattr(proc, "STEP_DIR", tmp_path)
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(_input_data()))
    decisions_path = tmp_path / "decisions.json"
    if content is not None:
        decisions_path.write_text(content)
    monkeypatch.setattr(sys, "argv", [
        "process.py", "--input", str(input_path),
        "--output", str(tmp_path / "output.json"),
        "--output-dir", str(tmp_path), "--decisions", str(decisions_path),
    ])
    with pytest.raises(SystemExit) as exc:
        proc.main()
    assert exc.value.code == 1
    assert not (tmp_path / "document_candidates.json").exists()


def test_review_page_reads_full_review_list():
    from review.serve_review import DEFAULT_CANDIDATES

    assert DEFAULT_CANDIDATES.name == "review_candidates.json"


def test_rule_excludes_unless_reviewer_accepted():
    data = _input_data()
    accepted, flagged = data["results"][:2]
    unreviewed = _candidate(url="https://www.gov.ie/en/publication/news/")
    data["results"].append(unreviewed)
    for row in (accepted, flagged, unreviewed):
        row["auto_exclusion"] = {"rule": "gov_ie_no_pdf", "reason": "No PDF on page"}
    files, _ = build_exports(data, {
        accepted["candidate_id"]: _decision("ok"),
        flagged["candidate_id"]: _decision("not_ok", "code-change", "News item"),
    })
    assert [(c["review_status"], c["review_reason"])
            for c in files["review_candidates.json"]] == [
        ("accepted", ""), ("excluded", "No PDF on page"), ("excluded", "No PDF on page")]
    assert [c["candidate_id"] for c in files["document_candidates.json"]] == [
        accepted["candidate_id"]]
