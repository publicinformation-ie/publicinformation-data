from pathlib import Path

import pytest

from domain_model import candidate_key
from steps.normalize_candidates.process import (
    load_existing_documents,
    load_existing_policies,
    normalize_candidates,
)

FIXTURES = Path(__file__).parent / "fixtures"
BODY_CANDIDATES = [
    (1213, "Department of Transport", "department of transport"),
    (1234, "Department of Agriculture, Food and the Marine",
     "department of agriculture, food and the marine"),
]


def _existing_documents():
    return load_existing_documents(FIXTURES / "mini_documents.yml")


def _existing_policies():
    return load_existing_policies(FIXTURES)


def _candidate(**overrides):
    row = {
        "candidate_id": "",
        "source_kind": "listing",
        "title_as_listed": "Example Document",
        "url": "https://example.ie/document.pdf",
        "publisher_name": "Department of Transport",
        "published_date": None,
        "date_evidence": "not_stated",
        "lifecycle_stage": None,
        "document_type": None,
        "geographic_scope": None,
        "origins": [{
            "source_url": "https://example.ie/listing/",
            "accessed_on": "2026-12-14",
            "note": None,
        }],
        "policy_title": None,
        "reports_on_candidate": None,
        "supersedes_candidate": None,
        "eu_linkage_as_stated": None,
        "domain_hint": None,
    }
    row.update(overrides)
    row["candidate_id"] = candidate_key({"url": row["url"]})
    return row


def test_loaders_read_fixtures():
    docs = _existing_documents()
    assert {d["doc_slug"] for d in docs} == {"existing-report", "existing-plan"}
    policies = _existing_policies()
    assert len(policies) == 1
    assert policies[0]["policy_id"] == "existing-policy-plan"


def test_same_document_from_seed_and_listing_merges_with_two_origins_and_seed_date():
    listing = _candidate(
        title_as_listed="Example Document",
        source_kind="listing",
        origins=[{"source_url": "https://example.ie/listing/",
                  "accessed_on": "2026-12-14", "note": None}],
    )
    seed = _candidate(
        title_as_listed="Example Document",
        source_kind="research_seed",
        published_date="2024-03-01",
        date_evidence="seed",
        origins=[{"source_url": "reports/pilot.md#table-b",
                  "accessed_on": "2026-12-14", "note": "Table B row 1"}],
    )
    results, errors, summary = normalize_candidates(
        [listing, seed], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert len(results) == 1
    merged = results[0]
    assert len(merged["origins"]) == 2
    assert {o["source_url"] for o in merged["origins"]} == {
        "https://example.ie/listing/", "reports/pilot.md#table-b"}
    assert merged["published_date"] == "2024-03-01"
    assert merged["date_evidence"] == "seed"
    assert merged["match_status"] == "new"
    assert merged["candidate_key"] == candidate_key({"url": merged["url"]})
    assert errors == []
    assert summary["input_count"] == 2
    assert summary["merged_count"] == 1
    assert summary["by_match_status"]["new"] == 1


def test_same_document_with_different_domain_hints_merges_additively_not_conflict():
    listing = _candidate(domain_hint="transport")
    seed = _candidate(domain_hint=["pesticides-weed-control", "health"],
                      origins=[{"source_url": "reports/pilot.md#table-b",
                                "accessed_on": "2026-12-14", "note": "Table B row B1"}])
    results, errors, summary = normalize_candidates(
        [listing, seed], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert len(results) == 1
    assert results[0]["match_status"] == "new"
    assert results[0]["domain_hint"] == [
        "transport", "pesticides-weed-control", "health"]
    assert errors == []
    assert summary["by_match_status"]["conflict"] == 0


def test_undated_candidate_keeps_not_stated_evidence():
    results, errors, _ = normalize_candidates(
        [_candidate()], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert results[0]["published_date"] is None
    assert results[0]["date_evidence"] == "not_stated"
    assert results[0]["match_status"] == "new"
    assert errors == []


def test_exact_url_against_existing_document_is_existing_document():
    cand = _candidate(url="https://Assets.gov.ie/existing-report.pdf?utm=1")
    results, errors, _ = normalize_candidates(
        [cand], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert results[0]["match_status"] == "existing_document"
    assert results[0]["matched_doc_slug"] == "existing-report"
    assert errors == []


def test_different_url_same_title_and_body_is_possible_duplicate():
    cand = _candidate(url="https://assets.gov.ie/existing-plan-new-upload.pdf",
                      title_as_listed="Existing Plan 2024")
    results, _, _ = normalize_candidates(
        [cand], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert results[0]["match_status"] == "possible_duplicate"
    assert results[0]["matched_doc_slug"] == "existing-plan"


def test_different_url_same_title_but_different_body_is_new():
    cand = _candidate(url="https://assets.gov.ie/existing-plan-new-upload.pdf",
                      title_as_listed="Existing Plan 2024",
                      publisher_name="Department of Agriculture, Food and the Marine")
    results, _, _ = normalize_candidates(
        [cand], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert results[0]["match_status"] == "new"
    assert results[0]["public_body_id"] == 1234


def test_existing_policy_match_is_existing_policy():
    cand = _candidate(title_as_listed="Existing Policy Plan",
                      policy_title="Existing Policy Plan")
    results, errors, _ = normalize_candidates(
        [cand], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert results[0]["match_status"] == "existing_policy"
    assert results[0]["matched_policy_id"] == "existing-policy-plan"
    assert errors == []


def test_policy_title_matching_existing_policy_different_publisher_is_conflict():
    cand = _candidate(title_as_listed="Existing Policy Plan",
                      policy_title="Existing Policy Plan",
                      publisher_name="Department of Agriculture, Food and the Marine")
    results, errors, summary = normalize_candidates(
        [cand], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert results[0]["match_status"] == "conflict"
    assert results[0]["matched_policy_id"] == "existing-policy-plan"
    assert any(e["error_type"] == "PolicyConflict" for e in errors)
    assert summary["by_match_status"]["conflict"] == 1


def test_conflicting_seed_row_merges_into_conflict_quarantined():
    listing = _candidate(lifecycle_stage="action-plan")
    seed = _candidate(lifecycle_stage="strategy",
                      origins=[{"source_url": "reports/pilot.md",
                                "accessed_on": "2026-12-14", "note": None}])
    results, errors, summary = normalize_candidates(
        [listing, seed], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert len(results) == 1
    assert results[0]["match_status"] == "conflict"
    conflicts = [e for e in errors if e["error_type"] == "CandidateConflict"]
    assert len(conflicts) == 1
    assert "lifecycle_stage" in conflicts[0]["context"]["conflicting_fields"]
    assert summary["by_match_status"]["conflict"] == 1


def test_body_below_match_threshold_leaves_public_body_id_null_and_logs_error():
    cand = _candidate(publisher_name="Completely Unrelated Widgets Office")
    results, errors, _ = normalize_candidates(
        [cand], _existing_documents(), _existing_policies(), BODY_CANDIDATES)
    assert results[0]["public_body_id"] is None
    assert results[0]["public_body_match"] is None
    assert any(e["error_type"] == "UnresolvedPublisher" for e in errors)
    assert results[0]["match_status"] == "new"
