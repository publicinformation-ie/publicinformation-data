import json
import sys
from pathlib import Path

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


def test_export_main_writes_all_four_files(tmp_path, monkeypatch):
    from steps.export_inventory import process as proc

    monkeypatch.setattr(proc, "STEP_DIR", tmp_path)
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(_input_data()))
    output_dir = tmp_path / "exports"
    output_path = tmp_path / "output.json"
    monkeypatch.setattr(sys, "argv", [
        "process.py", "--input", str(input_path), "--output", str(output_path),
        "--output-dir", str(output_dir),
    ])
    proc.main()
    for name in ("domain_register.json", "policy_candidates.json",
                 "document_candidates.json", "lifecycle_gaps.json"):
        assert (output_dir / name).exists()
    output = json.loads(output_path.read_text())
    assert output["summary"]["document_candidate_count"] == 2
    assert output["summary"]["lifecycle_gap_count"] == 2
