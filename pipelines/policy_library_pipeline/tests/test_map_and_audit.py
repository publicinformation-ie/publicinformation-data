import copy

import pytest

from domain_model import STAGES, candidate_key
from steps.audit_lifecycle.process import audit_lifecycle
from steps.map_domains.process import map_domains, validate_domains

BODY_CANDIDATES = [
    (1213, "Department of Transport", "department of transport"),
    (1234, "Department of Agriculture, Food and the Marine",
     "department of agriculture, food and the marine"),
    (1300, "Department of Health", "department of health"),
]

DOMAINS = [
    {
        "domain_id": "pesticides-weed-control",
        "title": "Pesticides and weed control",
        "cofog_codes": ["04.4"],
        "owner_public_body_names": [
            "Department of Agriculture, Food and the Marine",
            "Department of Transport",
        ],
        "motion_keywords": ["glyphosat", "herbicide"],
    },
    {
        "domain_id": "health",
        "title": "Health",
        "cofog_codes": ["07"],
        "owner_public_body_names": ["Department of Health"],
        "motion_keywords": [],
    },
]


def _candidate(**overrides):
    row = {
        "candidate_id": "",
        "source_kind": "research_seed",
        "title_as_listed": "National Pesticide Action Plan",
        "url": "https://www.gov.ie/en/publication/pesticide-action-plan/",
        "publisher_name": "Department of Agriculture, Food and the Marine",
        "published_date": "2024-03-01",
        "date_evidence": "seed",
        "lifecycle_stage": "action-plan",
        "document_type": "plan",
        "geographic_scope": "national",
        "origins": [{"source_url": "reports/pilot.md", "accessed_on": "2026-12-14",
                     "note": None}],
        "policy_title": "National Pesticide Action Plan",
        "reports_on_candidate": None,
        "supersedes_candidate": None,
        "eu_linkage_as_stated": None,
        "domain_hint": "pesticides-weed-control",
        "public_body_id": 1234,
        "public_body_match": "exact",
        "match_score": 1.0,
        "matched_doc_slug": None,
        "matched_policy_id": None,
        "match_status": "new",
    }
    row.update(overrides)
    row["candidate_id"] = candidate_key({"url": row["url"]})
    return row


def test_committed_domains_json_validates_with_pilot_domain_keywords():
    import json
    from pathlib import Path
    pipeline_dir = Path(__file__).parent.parent
    domains = validate_domains(json.loads((pipeline_dir / "domains.json").read_text()))
    assert len(domains) == 66
    pilot = next(d for d in domains if d["domain_id"] == "pesticides-weed-control")
    assert pilot["motion_keywords"] == [
        "glyphosat", "herbicide", "weedkiller", "pesticide"]
    assert pilot["cofog_codes"] == ["05.3"]


def test_validate_domains_rejects_missing_motion_keywords():
    bad = copy.deepcopy(DOMAINS)
    del bad[0]["motion_keywords"]
    with pytest.raises(ValueError):
        validate_domains(bad)


def test_validate_domains_rejects_duplicate_domain_id():
    bad = copy.deepcopy(DOMAINS)
    bad[1]["domain_id"] = bad[0]["domain_id"]
    with pytest.raises(ValueError):
        validate_domains(bad)


def test_candidate_referenced_by_two_domains_keeps_one_canonical_candidate_id():
    candidate = _candidate(domain_hint=["pesticides-weed-control", "health"])
    results, register, errors = map_domains(
        [candidate], DOMAINS, BODY_CANDIDATES)
    assert len(results) == 1
    assert results[0]["candidate_id"] == candidate["candidate_id"]
    assert results[0]["domain_refs"] == ["pesticides-weed-control", "health"]
    assert errors == []
    reg = {r["domain_id"]: r for r in register}
    assert reg["pesticides-weed-control"]["owner_public_body_ids"] == [1234, 1213]
    assert reg["pesticides-weed-control"]["motion_keywords"] == ["glyphosat", "herbicide"]
    assert reg["pesticides-weed-control"]["motion_cluster_ids"] == []
    assert reg["health"]["owner_public_body_ids"] == [1300]


def test_candidate_with_unknown_domain_hint_logs_error_and_has_no_refs():
    candidate = _candidate(domain_hint="no-such-domain")
    results, _, errors = map_domains([candidate], DOMAINS, BODY_CANDIDATES)
    assert results[0]["domain_refs"] == []
    assert len(errors) == 1
    assert errors[0]["error_type"] == "UnknownDomainHint"


def test_unresolved_domain_owner_logs_error_and_is_omitted():
    domains = copy.deepcopy(DOMAINS)
    domains[0]["owner_public_body_names"].append("Completely Unrelated Widgets Office")
    results, register, errors = map_domains(
        [_candidate()], domains, BODY_CANDIDATES)
    reg = {r["domain_id"]: r for r in register}
    assert reg["pesticides-weed-control"]["owner_public_body_ids"] == [1234, 1213]
    assert any(e["error_type"] == "UnresolvedDomainOwner" for e in errors)


def _register():
    return [
        {
            "domain_id": "pesticides-weed-control",
            "title": "Pesticides and weed control",
            "cofog_codes": ["04.4"],
            "owner_public_body_ids": [1234, 1213],
            "motion_keywords": ["glyphosat"],
            "motion_cluster_ids": [],
        },
        {
            "domain_id": "health",
            "title": "Health",
            "cofog_codes": ["07"],
            "owner_public_body_ids": [1300],
            "motion_keywords": [],
            "motion_cluster_ids": [],
        },
    ]


def _fetch_rows():
    return [
        {
            "source_id": "agri-listings",
            "public_body_name": "Department of Agriculture, Food and the Marine",
            "listing_url": "https://www.gov.ie/en/department-of-agriculture-food-and-the-marine/publications/",
            "domain_hint": "pesticides-weed-control",
            "public_body_id": 1234,
            "fetch_ok": True,
            "cache_path": "cache/agri-listings.html",
            "accessed_on": "2026-12-14",
        },
        {
            "source_id": "agri-failed",
            "public_body_name": "Department of Agriculture, Food and the Marine",
            "listing_url": "https://www.gov.ie/en/department-of-agriculture-food-and-the-marine/broken/",
            "domain_hint": "pesticides-weed-control",
            "public_body_id": 1234,
            "fetch_ok": False,
            "cache_path": None,
            "accessed_on": "2026-12-14",
        },
        {
            "source_id": "health-failed",
            "public_body_name": "Department of Health",
            "listing_url": "https://www.gov.ie/en/department-of-health/broken/",
            "domain_hint": "health",
            "public_body_id": 1300,
            "fetch_ok": False,
            "cache_path": None,
            "accessed_on": "2026-12-14",
        },
    ]


def _audit_map(rows):
    return {(r["domain_id"], r["stage"]): r for r in rows}


def test_audit_present_listing_and_present_verified_and_gap_rules():
    new_candidate = _candidate(lifecycle_stage="action-plan", match_status="new")
    verified_candidate = _candidate(
        lifecycle_stage="review", match_status="existing_document",
        url="https://assets.gov.ie/existing-report.pdf",
        matched_doc_slug="existing-report",
        domain_hint=["pesticides-weed-control", "health"],
    )
    mapped, register, map_errors = map_domains(
        [new_candidate, verified_candidate], DOMAINS, BODY_CANDIDATES)
    assert map_errors == []
    rows, errors = audit_lifecycle(
        mapped, register, _fetch_rows(), searched_on="2026-12-14")
    assert errors == []
    assert len(rows) == len(STAGES) * 2
    audit = _audit_map(rows)

    action = audit[("pesticides-weed-control", "action-plan")]
    assert action["status"] == "present_listing"
    assert action["candidate_ids"] == [new_candidate["candidate_id"]]
    assert action["searched_sources"] == ["agri-listings"]

    review = audit[("pesticides-weed-control", "review")]
    assert review["status"] == "present_verified"
    assert review["candidate_ids"] == [verified_candidate["candidate_id"]]

    # Present stage in health too: same canonical candidate referenced by two domains.
    health_review = audit[("health", "review")]
    assert health_review["status"] == "present_verified"
    assert health_review["candidate_ids"] == [verified_candidate["candidate_id"]]

    # No candidate: successful source exists -> not_found, listing only fetched source.
    strategy = audit[("pesticides-weed-control", "strategy")]
    assert strategy["status"] == "not_found"
    assert strategy["searched_sources"] == ["agri-listings"]
    assert strategy["searched_on"] == "2026-12-14"

    # No candidate and only failed sources -> requires_verification, never not_found.
    framework = audit[("health", "framework")]
    assert framework["status"] == "requires_verification"
    assert framework["searched_sources"] == []
    assert framework["searched_on"] == "2026-12-14"


def test_audit_ignores_conflict_candidates():
    conflicted = _candidate(lifecycle_stage="strategy", match_status="conflict",
                            domain_hint="pesticides-weed-control")
    mapped, register, _ = map_domains([conflicted], DOMAINS, BODY_CANDIDATES)
    rows, _ = audit_lifecycle(mapped, register, _fetch_rows(),
                              searched_on="2026-12-14")
    strategy = _audit_map(rows)[("pesticides-weed-control", "strategy")]
    assert strategy["status"] == "not_found"
    assert strategy["candidate_ids"] == []
