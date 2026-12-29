import copy
import json
import pytest
from steps.export_status.process import (
    STEP_NAME,
    DISCLOSURE_STEPS,
    PER_BODY_STEPS,
    collect_disclosure_ids,
    collect_overridden_ids,
    format_coverage_summary,
    merge,
    publish_public_artifacts,
    merge_validate_websites,
    merge_find_foi_pages,
    merge_check_foi_pages,
    merge_get_foi_emails,
    merge_find_foi_email_pages,
    merge_find_disclosure_pages,
    merge_find_disclosure_files,
    merge_transform_disclosure_files,
    merge_extract_disclosures_canonicalize,
    write_public_output,
    write_disclosure_files_output,
    write_foi_disclosures_output,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

PIPELINE_STEPS = [
    "find_public_bodies",
    "find_public_bodies_subject_to_foi",
    "resolve_website_urls",
    "validate_websites",
    "find_foi_pages",
    "check_foi_pages",
    "get_foi_emails",
    "find_disclosure_pages",
    "find_disclosure_files",
    "transform_disclosure_files",
    "extract_disclosures_detect_header_row",
    "extract_disclosures_canonicalize",
    "export_status",
]

BASE_OUTPUT = {
    "metadata": {"step": "find_public_bodies", "completed_at": "2026-05-04T00:00:00+00:00"},
    "public_bodies": [
        {
            "public_body_id": 1001,
            "name": "Dept A",
            "official_website_url": "https://dept-a.ie/",
            "category": "government department",
            "status": {
                "website_url": {"url": "https://dept-a.ie/", "status": "not_attempted"},
                "foi_page": {"url": None, "status": "not_attempted"},
                "foi_email": {"email": None, "status": "not_attempted"},
                "disclosures_page": {"url": None, "status": "not_attempted"},
                "disclosure_files": {"total": 0, "valid": 0, "failed": 0, "status": "not_attempted"},
                "foi_requests": {"valid": 0, "errors": 0, "status": "not_attempted"},
            },
        },
        {
            "public_body_id": 1002,
            "name": "Dept B",
            "official_website_url": "https://dept-b.ie/",
            "category": "public service body",
            "status": {
                "website_url": {"url": "https://dept-b.ie/", "status": "not_attempted"},
                "foi_page": {"url": None, "status": "not_attempted"},
                "foi_email": {"email": None, "status": "not_attempted"},
                "disclosures_page": {"url": None, "status": "not_attempted"},
                "disclosure_files": {"total": 0, "valid": 0, "failed": 0, "status": "not_attempted"},
                "foi_requests": {"valid": 0, "errors": 0, "status": "not_attempted"},
            },
        },
    ],
}


def make_body(bid):
    return {
        "public_body_id": bid,
        "name": f"Body {bid}",
        "official_website_url": f"https://body-{bid}.ie/",
        "category": "government department",
        "status": {
            "website_url": {"url": f"https://body-{bid}.ie/", "status": "not_attempted"},
            "foi_page": {"url": None, "status": "not_attempted"},
            "foi_email": {"email": None, "status": "not_attempted"},
            "disclosures_page": {"url": None, "status": "not_attempted"},
            "disclosure_files": {"total": 0, "valid": 0, "failed": 0, "status": "not_attempted"},
            "foi_requests": {"valid": 0, "errors": 0, "status": "not_attempted"},
        },
    }


def make_body_map(*bids):
    return {bid: make_body(bid) for bid in bids}


def setup_steps_dir(tmp_path, outputs: dict):
    steps_dir = tmp_path / "steps"
    for step_name, data in outputs.items():
        step_dir = steps_dir / step_name
        step_dir.mkdir(parents=True)
        (step_dir / "output.json").write_text(json.dumps(data))
    return steps_dir


# ---------------------------------------------------------------------------
# STEP_NAME
# ---------------------------------------------------------------------------

def test_step_name():
    assert STEP_NAME == "export_status"


# ---------------------------------------------------------------------------
# merge_validate_websites
# ---------------------------------------------------------------------------

def test_validate_websites_reachable_sets_success():
    body_map = make_body_map(1001)
    merge_validate_websites(body_map, {"results": [{"public_body_id": 1001, "is_reachable": True}]})
    assert body_map[1001]["status"]["website_url"]["status"] == "success"


def test_validate_websites_unreachable_sets_failed():
    body_map = make_body_map(1001)
    merge_validate_websites(body_map, {"results": [{"public_body_id": 1001, "is_reachable": False}]})
    assert body_map[1001]["status"]["website_url"]["status"] == "failed"


def test_validate_websites_absent_body_stays_not_attempted():
    body_map = make_body_map(1001, 1002)
    merge_validate_websites(body_map, {"results": [{"public_body_id": 1001, "is_reachable": True}]})
    assert body_map[1002]["status"]["website_url"]["status"] == "not_attempted"


def test_validate_websites_does_not_touch_other_fields():
    body_map = make_body_map(1001)
    merge_validate_websites(body_map, {"results": [{"public_body_id": 1001, "is_reachable": True}]})
    assert body_map[1001]["status"]["foi_page"]["status"] == "not_attempted"


# ---------------------------------------------------------------------------
# merge_find_foi_pages
# ---------------------------------------------------------------------------

def test_find_foi_pages_sets_url_and_success():
    body_map = make_body_map(1001)
    merge_find_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "foi_page_url": "https://dept-a.ie/foi/"}]
    })
    assert body_map[1001]["status"]["foi_page"]["url"] == "https://dept-a.ie/foi/"
    assert body_map[1001]["status"]["foi_page"]["status"] == "success"


def test_find_foi_pages_absent_body_stays_not_attempted():
    body_map = make_body_map(1001, 1002)
    merge_find_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "foi_page_url": "https://dept-a.ie/foi/"}]
    })
    assert body_map[1002]["status"]["foi_page"]["status"] == "not_attempted"


# ---------------------------------------------------------------------------
# merge_check_foi_pages
# ---------------------------------------------------------------------------

def test_check_foi_pages_reachable_sets_success():
    body_map = make_body_map(1001)
    body_map[1001]["status"]["foi_page"]["status"] = "success"
    merge_check_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "is_reachable": True}]
    })
    assert body_map[1001]["status"]["foi_page"]["status"] == "success"


def test_check_foi_pages_unreachable_sets_failed():
    body_map = make_body_map(1001)
    body_map[1001]["status"]["foi_page"]["status"] = "success"
    merge_check_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "is_reachable": False}]
    })
    assert body_map[1001]["status"]["foi_page"]["status"] == "failed"


def test_check_foi_pages_absent_body_stays_not_attempted():
    body_map = make_body_map(1001, 1002)
    merge_check_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "is_reachable": True}]
    })
    assert body_map[1002]["status"]["foi_page"]["status"] == "not_attempted"


def test_check_foi_pages_does_not_touch_url():
    body_map = make_body_map(1001)
    body_map[1001]["status"]["foi_page"]["url"] = "https://dept-a.ie/foi/"
    merge_check_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "is_reachable": False}]
    })
    assert body_map[1001]["status"]["foi_page"]["url"] == "https://dept-a.ie/foi/"


# ---------------------------------------------------------------------------
# merge_get_foi_emails
# ---------------------------------------------------------------------------

def test_get_foi_emails_found_sets_email_and_success():
    body_map = make_body_map(1001)
    merge_get_foi_emails(body_map, {
        "results": [{"public_body_id": 1001, "foi_email": "foi@dept-a.ie", "email_status": "found"}]
    })
    assert body_map[1001]["status"]["foi_email"]["email"] == "foi@dept-a.ie"
    assert body_map[1001]["status"]["foi_email"]["status"] == "success"


def test_get_foi_emails_not_found_sets_failed():
    body_map = make_body_map(1001)
    merge_get_foi_emails(body_map, {
        "results": [{"public_body_id": 1001, "foi_email": None, "email_status": "not_found"}]
    })
    assert body_map[1001]["status"]["foi_email"]["status"] == "failed"


def test_get_foi_emails_multiple_found_sets_failed():
    body_map = make_body_map(1001)
    merge_get_foi_emails(body_map, {
        "results": [{"public_body_id": 1001, "foi_email": None, "email_status": "multiple_found"}]
    })
    assert body_map[1001]["status"]["foi_email"]["status"] == "failed"


def test_get_foi_emails_absent_body_stays_not_attempted():
    body_map = make_body_map(1001, 1002)
    merge_get_foi_emails(body_map, {
        "results": [{"public_body_id": 1001, "foi_email": "foi@dept-a.ie", "email_status": "found"}]
    })
    assert body_map[1002]["status"]["foi_email"]["status"] == "not_attempted"


# ---------------------------------------------------------------------------
# merge_find_disclosure_pages
# ---------------------------------------------------------------------------

def test_find_disclosure_pages_sets_url_and_success():
    body_map = make_body_map(1001)
    merge_find_disclosure_pages(body_map, {
        "results": [{"public_body_id": 1001, "disclosure_page_url": "https://dept-a.ie/disclosure/"}]
    })
    assert body_map[1001]["status"]["disclosures_page"]["url"] == "https://dept-a.ie/disclosure/"
    assert body_map[1001]["status"]["disclosures_page"]["status"] == "success"


def test_find_disclosure_pages_absent_body_stays_not_attempted():
    body_map = make_body_map(1001, 1002)
    merge_find_disclosure_pages(body_map, {
        "results": [{"public_body_id": 1001, "disclosure_page_url": "https://dept-a.ie/disclosure/"}]
    })
    assert body_map[1002]["status"]["disclosures_page"]["status"] == "not_attempted"


# ---------------------------------------------------------------------------
# merge_find_disclosure_files
# ---------------------------------------------------------------------------

def test_find_disclosure_files_counts_files_per_body():
    body_map = make_body_map(1001)
    merge_find_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.pdf", "file_type": "pdf"},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.pdf", "file_type": "pdf"},
        ]
    })
    assert body_map[1001]["status"]["disclosure_files"]["total"] == 2
    assert body_map[1001]["status"]["disclosure_files"]["valid"] == 2
    assert body_map[1001]["status"]["disclosure_files"]["failed"] == 0
    assert body_map[1001]["status"]["disclosure_files"]["status"] == "success"


def test_find_disclosure_files_absent_body_sets_failed():
    body_map = make_body_map(1001, 1002)
    merge_find_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.pdf", "file_type": "pdf"},
        ]
    })
    assert body_map[1002]["status"]["disclosure_files"]["status"] == "failed"


def test_find_disclosure_files_counts_are_per_body():
    body_map = make_body_map(1001, 1002)
    merge_find_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.pdf", "file_type": "pdf"},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.pdf", "file_type": "pdf"},
            {"public_body_id": 1002, "file_url": "https://dept-b.ie/q1.pdf", "file_type": "pdf"},
        ]
    })
    assert body_map[1001]["status"]["disclosure_files"]["total"] == 2
    assert body_map[1002]["status"]["disclosure_files"]["total"] == 1


# ---------------------------------------------------------------------------
# merge_transform_disclosure_files
# ---------------------------------------------------------------------------

def test_transform_disclosure_files_counts_xlsx_with_rows():
    body_map = make_body_map(1001)
    body_map[1001]["status"]["disclosure_files"]["total"] = 2
    merge_transform_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx", "rows": [["a", "b"]]},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.xlsx", "file_type": "xlsx", "rows": [["c", "d"]]},
        ]
    })
    assert body_map[1001]["status"]["disclosure_files"]["valid"] == 2


def test_transform_disclosure_files_pdf_rows_none_not_counted():
    body_map = make_body_map(1001)
    body_map[1001]["status"]["disclosure_files"]["total"] = 3
    merge_transform_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx", "rows": [["a"]]},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.pdf", "file_type": "pdf", "rows": None},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q3.pdf", "file_type": "pdf", "rows": None},
        ]
    })
    assert body_map[1001]["status"]["disclosure_files"]["valid"] == 1


def test_transform_disclosure_files_failed_transform_rows_none_not_counted():
    body_map = make_body_map(1001)
    body_map[1001]["status"]["disclosure_files"]["total"] = 2
    merge_transform_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx", "rows": [["a"]]},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.xlsx", "file_type": "xlsx", "rows": None},
        ]
    })
    assert body_map[1001]["status"]["disclosure_files"]["valid"] == 1


def test_transform_disclosure_files_counts_are_per_body():
    body_map = make_body_map(1001, 1002)
    body_map[1001]["status"]["disclosure_files"]["total"] = 2
    body_map[1002]["status"]["disclosure_files"]["total"] = 1
    merge_transform_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx", "rows": [["a"]]},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.pdf", "file_type": "pdf", "rows": None},
            {"public_body_id": 1002, "file_url": "https://dept-b.ie/q1.xlsx", "file_type": "xlsx", "rows": [["b"]]},
        ]
    })
    assert body_map[1001]["status"]["disclosure_files"]["valid"] == 1
    assert body_map[1002]["status"]["disclosure_files"]["valid"] == 1


def test_transform_disclosure_files_body_with_no_transform_records_gets_zero():
    body_map = make_body_map(1001, 1002)
    body_map[1001]["status"]["disclosure_files"]["total"] = 2
    body_map[1002]["status"]["disclosure_files"]["total"] = 1
    merge_transform_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx", "rows": [["a"]]},
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.xlsx", "file_type": "xlsx", "rows": [["b"]]},
            # 1002 is absent from transform output
        ]
    })
    assert body_map[1001]["status"]["disclosure_files"]["valid"] == 2
    assert body_map[1002]["status"]["disclosure_files"]["valid"] == 0


def test_transform_disclosure_files_skips_bodies_with_no_found_files():
    """Bodies with total=0 are not touched — no transform data means nothing to report."""
    body_map = make_body_map(1001)
    body_map[1001]["status"]["disclosure_files"]["total"] = 0
    original_valid = body_map[1001]["status"]["disclosure_files"]["valid"]
    merge_transform_disclosure_files(body_map, {"results": []})
    assert body_map[1001]["status"]["disclosure_files"]["valid"] == original_valid


def test_transform_disclosure_files_does_not_touch_other_fields():
    body_map = make_body_map(1001)
    body_map[1001]["status"]["disclosure_files"]["total"] = 1
    merge_transform_disclosure_files(body_map, {
        "results": [
            {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx", "rows": [["a"]]},
        ]
    })
    assert body_map[1001]["status"]["foi_page"]["status"] == "not_attempted"
    assert body_map[1001]["status"]["disclosure_files"]["total"] == 1
    assert body_map[1001]["status"]["disclosure_files"]["failed"] == 0


# ---------------------------------------------------------------------------
# merge_extract_disclosures_canonicalize
# ---------------------------------------------------------------------------

def test_extract_disclosures_canonicalize_counts_records_sets_success():
    body_map = make_body_map(1001)
    merge_extract_disclosures_canonicalize(body_map, {
        "results": [
            {"public_body_id": 1001, "foi_reference_id": "16/001"},
            {"public_body_id": 1001, "foi_reference_id": "16/002"},
        ]
    })
    assert body_map[1001]["status"]["foi_requests"]["valid"] == 2
    assert body_map[1001]["status"]["foi_requests"]["errors"] == 0
    assert body_map[1001]["status"]["foi_requests"]["status"] == "success"


def test_extract_disclosures_canonicalize_absent_body_sets_failed():
    body_map = make_body_map(1001, 1002)
    merge_extract_disclosures_canonicalize(body_map, {
        "results": [{"public_body_id": 1001, "foi_reference_id": "16/001"}]
    })
    assert body_map[1002]["status"]["foi_requests"]["status"] == "failed"


def test_extract_disclosures_canonicalize_counts_are_per_body():
    body_map = make_body_map(1001, 1002)
    merge_extract_disclosures_canonicalize(body_map, {
        "results": [
            {"public_body_id": 1001, "foi_reference_id": "16/001"},
            {"public_body_id": 1001, "foi_reference_id": "16/002"},
            {"public_body_id": 1002, "foi_reference_id": "16/003"},
        ]
    })
    assert body_map[1001]["status"]["foi_requests"]["valid"] == 2
    assert body_map[1002]["status"]["foi_requests"]["valid"] == 1


def test_extract_disclosures_canonicalize_empty_results_sets_failed():
    body_map = make_body_map(1001)
    merge_extract_disclosures_canonicalize(body_map, {"results": []})
    assert body_map[1001]["status"]["foi_requests"]["status"] == "failed"


def test_extract_disclosures_canonicalize_does_not_touch_other_status_fields():
    body_map = make_body_map(1001)
    merge_extract_disclosures_canonicalize(body_map, {
        "results": [{"public_body_id": 1001, "foi_reference_id": "16/001"}]
    })
    assert body_map[1001]["status"]["disclosure_files"]["status"] == "not_attempted"
    assert body_map[1001]["status"]["foi_page"]["status"] == "not_attempted"


# ---------------------------------------------------------------------------
# merge() orchestration
# ---------------------------------------------------------------------------

def test_merge_returns_all_base_bodies(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS)
    assert {b["public_body_id"] for b in result} == {1001, 1002}


def test_merge_all_not_attempted_when_only_base_exists(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS)
    for body in result:
        assert body["status"]["website_url"]["status"] == "not_attempted"
        assert body["status"]["foi_page"]["status"] == "not_attempted"
        assert body["status"]["foi_email"]["status"] == "not_attempted"
        assert body["status"]["disclosures_page"]["status"] == "not_attempted"
        assert body["status"]["disclosure_files"]["status"] == "not_attempted"


def test_merge_applies_validate_websites(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "validate_websites": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "is_reachable": True},
                {"public_body_id": 1002, "is_reachable": False},
            ],
        },
    })
    result = merge(steps_dir, PIPELINE_STEPS)
    by_id = {b["public_body_id"]: b for b in result}
    assert by_id[1001]["status"]["website_url"]["status"] == "success"
    assert by_id[1002]["status"]["website_url"]["status"] == "failed"


def test_merge_check_foi_pages_refines_find_foi_pages(tmp_path):
    """check_foi_pages should overwrite foi_page.status set by find_foi_pages."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "find_foi_pages": {
            "metadata": {},
            "results": [{"public_body_id": 1001, "foi_page_url": "https://dept-a.ie/foi/"}],
        },
        "check_foi_pages": {
            "metadata": {},
            "results": [{"public_body_id": 1001, "is_reachable": False}],
        },
    })
    result = merge(steps_dir, PIPELINE_STEPS)
    by_id = {b["public_body_id"]: b for b in result}
    assert by_id[1001]["status"]["foi_page"]["url"] == "https://dept-a.ie/foi/"
    assert by_id[1001]["status"]["foi_page"]["status"] == "failed"


def test_merge_skips_step_with_no_output_file(tmp_path):
    """A missing step output.json leaves that step's fields as not_attempted."""
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS)
    assert result[0]["status"]["website_url"]["status"] == "not_attempted"


def test_merge_skips_steps_with_no_merger(tmp_path):
    """Steps not in STEP_MERGERS (e.g. extract_disclosures_detect_header_row)
    are silently skipped without error."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "transform_disclosure_files": {"metadata": {}, "results": []},
    })
    result = merge(steps_dir, PIPELINE_STEPS)
    assert len(result) == 2


def test_merge_does_not_mutate_base_output(tmp_path):
    original = copy.deepcopy(BASE_OUTPUT)
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "validate_websites": {
            "metadata": {},
            "results": [{"public_body_id": 1001, "is_reachable": True}],
        },
    })
    merge(steps_dir, PIPELINE_STEPS)
    assert BASE_OUTPUT == original


def test_merge_full_pipeline(tmp_path):
    """Integration: apply all implemented steps and verify consolidated output."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "validate_websites": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "is_reachable": True},
                {"public_body_id": 1002, "is_reachable": True},
            ],
        },
        "find_foi_pages": {
            "metadata": {},
            "results": [{"public_body_id": 1001, "foi_page_url": "https://dept-a.ie/foi/"}],
        },
        "check_foi_pages": {
            "metadata": {},
            "results": [{"public_body_id": 1001, "is_reachable": True}],
        },
        "get_foi_emails": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "foi_email": "foi@dept-a.ie", "email_status": "found"}
            ],
        },
        "find_disclosure_pages": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "disclosure_page_url": "https://dept-a.ie/disclosure/"}
            ],
        },
        "find_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx"},
                {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.pdf", "file_type": "pdf"},
            ],
        },
        "transform_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx", "file_type": "xlsx", "rows": [["a"]]},
                {"public_body_id": 1001, "file_url": "https://dept-a.ie/q2.pdf", "file_type": "pdf", "rows": None},
            ],
        },
    })
    result = merge(steps_dir, PIPELINE_STEPS)
    by_id = {b["public_body_id"]: b for b in result}

    a = by_id[1001]
    assert a["status"]["website_url"]["status"] == "success"
    assert a["status"]["foi_page"]["url"] == "https://dept-a.ie/foi/"
    assert a["status"]["foi_page"]["status"] == "success"
    assert a["status"]["foi_email"]["email"] == "foi@dept-a.ie"
    assert a["status"]["foi_email"]["status"] == "success"
    assert a["status"]["disclosures_page"]["url"] == "https://dept-a.ie/disclosure/"
    assert a["status"]["disclosures_page"]["status"] == "success"
    assert a["status"]["disclosure_files"]["total"] == 2
    assert a["status"]["disclosure_files"]["valid"] == 1  # only the xlsx
    assert a["status"]["disclosure_files"]["status"] == "success"
    assert a["status"]["foi_requests"]["status"] == "not_attempted"

    b = by_id[1002]
    assert b["status"]["website_url"]["status"] == "success"
    assert b["status"]["foi_page"]["status"] == "not_attempted"
    assert b["status"]["foi_email"]["status"] == "not_attempted"
    assert b["status"]["disclosures_page"]["status"] == "not_attempted"
    assert b["status"]["disclosure_files"]["status"] == "failed"


def test_merge_renames_name_to_public_body_name(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS)
    assert result[0]["public_body_name"] == "Dept A"
    assert "name" not in result[0]


def test_merge_renames_official_website_url_to_public_body_url(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS)
    assert result[0]["public_body_url"] == "https://dept-a.ie/"
    assert "official_website_url" not in result[0]


def test_merge_renames_category_to_public_body_category(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS)
    by_id = {b["public_body_id"]: b for b in result}
    assert by_id[1001]["public_body_category"] == "government department"
    assert by_id[1002]["public_body_category"] == "public service body"
    assert "category" not in by_id[1001]


# ---------------------------------------------------------------------------
# write_public_output
# ---------------------------------------------------------------------------

def test_write_public_output_returns_correct_path(tmp_path):
    output = {"metadata": {"step": "export_status"}, "public_bodies": []}
    path = write_public_output(output, tmp_path)
    assert path == tmp_path / "public" / "pipeline-data.json"


def test_write_public_output_creates_file(tmp_path):
    output = {"metadata": {"step": "export_status"}, "public_bodies": []}
    write_public_output(output, tmp_path)
    assert (tmp_path / "public" / "pipeline-data.json").exists()


def test_write_public_output_content_matches(tmp_path):
    output = {
        "metadata": {"step": "export_status", "completed_at": "2026-05-06T00:00:00+00:00"},
        "public_bodies": [{"public_body_id": 1001, "name": "Dept A"}],
    }
    write_public_output(output, tmp_path)
    data = json.loads((tmp_path / "public" / "pipeline-data.json").read_text())
    assert data == output


def test_write_public_output_creates_public_dir(tmp_path):
    output = {"metadata": {}, "public_bodies": []}
    write_public_output(output, tmp_path)
    assert (tmp_path / "public").is_dir()


def test_write_public_output_overwrites_existing_file(tmp_path):
    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "pipeline-data.json").write_text('{"old": true}')
    output = {"metadata": {}, "public_bodies": [{"public_body_id": 99}]}
    write_public_output(output, tmp_path)
    data = json.loads((tmp_path / "public" / "pipeline-data.json").read_text())
    assert data["public_bodies"][0]["public_body_id"] == 99


# ---------------------------------------------------------------------------
# write_disclosure_files_output
# ---------------------------------------------------------------------------


def _make_disclosure_steps_dir(tmp_path, results):
    """Helper: write find_disclosure_files/output.json into a steps dir."""
    steps_dir = tmp_path / "steps"
    disc_dir = steps_dir / "find_disclosure_files"
    disc_dir.mkdir(parents=True)
    (disc_dir / "output.json").write_text(json.dumps({
        "metadata": {"step": "find_disclosure_files"},
        "results": results,
    }))
    return steps_dir


def test_write_disclosure_files_output_maps_fields(tmp_path):
    steps_dir = _make_disclosure_steps_dir(tmp_path, [
        {
            "public_body_id": 1001,
            "name": "Dept A",
            "disclosure_page_url": "https://dept-a.ie/disclosure/",
            "file_url": "https://assets.gov.ie/q1.pdf",
            "file_type": "pdf",
        }
    ])
    write_disclosure_files_output(steps_dir, tmp_path)
    data = json.loads((tmp_path / "public" / "disclosure-files.json").read_text())
    assert len(data) == 1
    assert data[0]["document_url"] == "https://assets.gov.ie/q1.pdf"
    assert data[0]["source_page_url"] == "https://dept-a.ie/disclosure/"
    assert data[0]["file_type"] == "pdf"
    assert data[0]["date_added"] is None
    assert data[0]["public_body_id"] == 1001
    assert "file_url" not in data[0]
    assert "name" not in data[0]
    assert "disclosure_page_url" not in data[0]


def test_write_disclosure_files_output_returns_path(tmp_path):
    steps_dir = _make_disclosure_steps_dir(tmp_path, [])
    path = write_disclosure_files_output(steps_dir, tmp_path)
    assert path == tmp_path / "public" / "disclosure-files.json"


def test_write_disclosure_files_output_returns_none_when_no_input(tmp_path):
    steps_dir = tmp_path / "steps"
    steps_dir.mkdir()
    path = write_disclosure_files_output(steps_dir, tmp_path)
    assert path is None


def test_write_disclosure_files_output_creates_public_dir(tmp_path):
    steps_dir = _make_disclosure_steps_dir(tmp_path, [])
    write_disclosure_files_output(steps_dir, tmp_path)
    assert (tmp_path / "public").is_dir()


def test_write_disclosure_files_output_multiple_bodies(tmp_path):
    steps_dir = _make_disclosure_steps_dir(tmp_path, [
        {
            "public_body_id": 1001,
            "name": "Dept A",
            "disclosure_page_url": "https://dept-a.ie/disclosure/",
            "file_url": "https://assets.gov.ie/q1.pdf",
            "file_type": "pdf",
        },
        {
            "public_body_id": 1002,
            "name": "Dept B",
            "disclosure_page_url": "https://dept-b.ie/disclosure/",
            "file_url": "https://assets.gov.ie/q2.xlsx",
            "file_type": "xlsx",
        },
    ])
    write_disclosure_files_output(steps_dir, tmp_path)
    data = json.loads((tmp_path / "public" / "disclosure-files.json").read_text())
    assert len(data) == 2
    ids = {r["public_body_id"] for r in data}
    assert ids == {1001, 1002}


def _make_deduplicate_steps_dir(tmp_path, results):
    """Helper: write extract_disclosures_deduplicate/output.json into a steps dir."""
    steps_dir = tmp_path / "steps"
    dedup_dir = steps_dir / "extract_disclosures_deduplicate"
    dedup_dir.mkdir(parents=True)
    (dedup_dir / "output.json").write_text(json.dumps({
        "metadata": {"step": "extract_disclosures_deduplicate"},
        "results": results,
    }))
    return steps_dir


def _disclosure(body_id, row_id, **overrides):
    record = {
        "public_body_id": body_id, "name": f"Dept {body_id}",
        "file_url": f"https://x.ie/{body_id}.xlsx", "file_type": "xlsx",
        "foi_reference_id": "16/001", "date_received": None, "decision_date": None,
        "requester_type": None, "decision_status": None, "review_status": None,
        "related_request": None, "request_description": "Test request",
        "row_id": row_id, "known_issues": [], "missing_columns": [],
    }
    record.update(overrides)
    return record


def _bodies_dir(tmp_path):
    return tmp_path / "public" / "latest" / "foi-disclosures" / "bodies"


def _read_body(tmp_path, body_id):
    return [json.loads(line) for line in (_bodies_dir(tmp_path) / f"{body_id}.ndjson").read_text().splitlines()]


def _write_ttl(tmp_path, modified="2020-01-01"):
    ttl = tmp_path / "public" / "catalog" / "dataset-foi-disclosures.ttl"
    ttl.parent.mkdir(parents=True)
    ttl.write_text(f'<x> dct:modified "{modified}"^^xsd:date ;\n')
    return ttl


def _reset_ttl(ttl, modified="2020-01-01"):
    ttl.write_text(f'<x> dct:modified "{modified}"^^xsd:date ;\n')


# ---------------------------------------------------------------------------
# write_foi_disclosures_output
# ---------------------------------------------------------------------------


def test_write_foi_disclosures_output_returns_per_body_dir(tmp_path):
    steps_dir = _make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a")])
    assert write_foi_disclosures_output(steps_dir, tmp_path) == _bodies_dir(tmp_path)


def test_write_foi_disclosures_output_returns_none_when_no_input(tmp_path):
    steps_dir = tmp_path / "steps"
    steps_dir.mkdir()
    assert write_foi_disclosures_output(steps_dir, tmp_path) is None


def test_write_foi_disclosures_output_does_not_write_combined_json(tmp_path):
    steps_dir = _make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a")])
    write_foi_disclosures_output(steps_dir, tmp_path)
    assert not (tmp_path / "public" / "foi-disclosures.json").exists()


def test_write_foi_disclosures_output_preserves_row_id_known_issues_missing_columns(tmp_path):
    record = _disclosure(
        1001, "abc123def456",
        known_issues=[{"field": "date_received", "issue_type": "UnparseableDate", "raw_value": "32/13/2023"}],
        missing_columns=["date_received", "requester_type", "review_status", "related_request"],
    )
    steps_dir = _make_deduplicate_steps_dir(tmp_path, [record])
    write_foi_disclosures_output(steps_dir, tmp_path)
    data = _read_body(tmp_path, 1001)
    assert data[0]["row_id"] == "abc123def456"
    assert data[0]["known_issues"] == record["known_issues"]
    assert data[0]["missing_columns"] == record["missing_columns"]


def test_write_foi_disclosures_output_one_file_per_body(tmp_path):
    records = [_disclosure(1001, "a"), _disclosure(1002, "b"), _disclosure(1001, "c")]
    steps_dir = _make_deduplicate_steps_dir(tmp_path, records)
    write_foi_disclosures_output(steps_dir, tmp_path)
    assert sorted(p.name for p in _bodies_dir(tmp_path).iterdir()) == ["1001.ndjson", "1002.ndjson"]
    assert [r["row_id"] for r in _read_body(tmp_path, 1001)] == ["a", "c"]
    assert _read_body(tmp_path, 1002)[0] == records[1]


def test_write_foi_disclosures_output_row_without_body_fails_and_writes_nothing(tmp_path):
    steps_dir = _make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a"), _disclosure(None, "b")])
    with pytest.raises(ValueError, match="public_body_id"):
        write_foi_disclosures_output(steps_dir, tmp_path)
    assert not _bodies_dir(tmp_path).exists() or not list(_bodies_dir(tmp_path).iterdir())


def test_unchanged_export_leaves_ttl_byte_identical(tmp_path):
    steps_dir = _make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a")])
    ttl = _write_ttl(tmp_path)
    write_foi_disclosures_output(steps_dir, tmp_path)  # first export adds a file -> stamps
    _reset_ttl(ttl)
    before = ttl.read_bytes()
    write_foi_disclosures_output(steps_dir, tmp_path)
    assert ttl.read_bytes() == before


def test_changed_row_stamps_dct_modified(tmp_path):
    ttl = _write_ttl(tmp_path)
    write_foi_disclosures_output(_make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a")]), tmp_path)
    _reset_ttl(ttl)
    (tmp_path / "steps").rename(tmp_path / "steps_old")
    steps_dir = _make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a", request_description="Changed")])
    write_foi_disclosures_output(steps_dir, tmp_path)
    assert '"2020-01-01"' not in ttl.read_text()


def test_removed_body_stamps_and_deletes_its_file(tmp_path):
    ttl = _write_ttl(tmp_path)
    write_foi_disclosures_output(
        _make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a"), _disclosure(1002, "b")]), tmp_path)
    _reset_ttl(ttl)
    (tmp_path / "steps").rename(tmp_path / "steps_old")
    write_foi_disclosures_output(_make_deduplicate_steps_dir(tmp_path, [_disclosure(1001, "a")]), tmp_path)
    assert not (_bodies_dir(tmp_path) / "1002.ndjson").exists()
    assert '"2020-01-01"' not in ttl.read_text()


# ---------------------------------------------------------------------------
# verified flag — overridden records propagate verified: True
# ---------------------------------------------------------------------------

def test_validate_websites_overridden_sets_verified():
    body_map = make_body_map(1001)
    merge_validate_websites(body_map, {
        "results": [{"public_body_id": 1001, "is_reachable": True, "overridden": True}]
    })
    assert body_map[1001]["status"]["website_url"].get("verified") is True


def test_validate_websites_not_overridden_omits_verified():
    body_map = make_body_map(1001)
    merge_validate_websites(body_map, {
        "results": [{"public_body_id": 1001, "is_reachable": True}]
    })
    assert "verified" not in body_map[1001]["status"]["website_url"]


def test_find_foi_pages_overridden_sets_verified():
    body_map = make_body_map(1001)
    merge_find_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "foi_page_url": "https://dept-a.ie/foi/", "overridden": True}]
    })
    assert body_map[1001]["status"]["foi_page"].get("verified") is True


def test_find_foi_pages_not_overridden_omits_verified():
    body_map = make_body_map(1001)
    merge_find_foi_pages(body_map, {
        "results": [{"public_body_id": 1001, "foi_page_url": "https://dept-a.ie/foi/"}]
    })
    assert "verified" not in body_map[1001]["status"]["foi_page"]


def test_get_foi_emails_overridden_sets_verified():
    body_map = make_body_map(1001)
    merge_get_foi_emails(body_map, {
        "results": [{"public_body_id": 1001, "foi_email": "foi@dept-a.ie", "email_status": "found", "overridden": True}]
    })
    assert body_map[1001]["status"]["foi_email"].get("verified") is True


def test_get_foi_emails_not_overridden_omits_verified():
    body_map = make_body_map(1001)
    merge_get_foi_emails(body_map, {
        "results": [{"public_body_id": 1001, "foi_email": "foi@dept-a.ie", "email_status": "found"}]
    })
    assert "verified" not in body_map[1001]["status"]["foi_email"]


def test_find_disclosure_pages_overridden_sets_verified():
    body_map = make_body_map(1001)
    merge_find_disclosure_pages(body_map, {
        "results": [{"public_body_id": 1001, "disclosure_page_url": "https://dept-a.ie/disclosure/", "overridden": True}]
    })
    assert body_map[1001]["status"]["disclosures_page"].get("verified") is True


def test_find_disclosure_pages_not_overridden_omits_verified():
    body_map = make_body_map(1001)
    merge_find_disclosure_pages(body_map, {
        "results": [{"public_body_id": 1001, "disclosure_page_url": "https://dept-a.ie/disclosure/"}]
    })
    assert "verified" not in body_map[1001]["status"]["disclosures_page"]


def test_scoped_export_only_targets_body(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS, target_public_body=1002)
    body_ids = [b["public_body_id"] for b in result]
    assert body_ids == [1002]
    assert 1001 not in body_ids


# ---------------------------------------------------------------------------
# Orphan guard: disclosure ids must exist in the canonical body map
# ---------------------------------------------------------------------------

def test_collect_disclosure_ids_extracts_ids_from_results():
    step_data = {"results": [{"public_body_id": 1001}, {"public_body_id": 1002}]}
    assert collect_disclosure_ids(step_data) == {1001, 1002}


def test_collect_disclosure_ids_empty_results():
    assert collect_disclosure_ids({"results": []}) == set()


def test_merge_raises_on_orphan_disclosure_id(tmp_path):
    """A disclosure record referencing a public_body_id absent from the
    canonical body map must raise loudly, naming the offending id and step."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "extract_disclosures_canonicalize": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001},
                {"public_body_id": 9999},  # orphan: not in BASE_OUTPUT (1001, 1002)
            ],
        },
    })
    with pytest.raises(ValueError) as exc:
        merge(steps_dir, PIPELINE_STEPS)
    msg = str(exc.value)
    assert "9999" in msg
    assert "extract_disclosures_canonicalize" in msg
    assert "1001" not in msg  # valid ids must not be reported


def test_merge_raises_on_orphan_in_find_disclosure_files(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "find_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 8888, "file_url": "x", "file_type": "xlsx"},
            ],
        },
    })
    with pytest.raises(ValueError) as exc:
        merge(steps_dir, PIPELINE_STEPS)
    assert "8888" in str(exc.value)
    assert "find_disclosure_files" in str(exc.value)


def test_merge_tolerates_retired_body_and_reports_it(tmp_path):
    """A disclosure record for a body that exists in find_public_bodies but is no
    longer FOI-subject is not corruption: foi.gov.ie dropped it from its
    directory, so its stale records are simply not consumable. Must not wedge
    the pipeline, but must be reported for review."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies": {
            "metadata": {},
            "public_bodies": BASE_OUTPUT["public_bodies"] + [
                {"public_body_id": 1500, "name": "Retired Body",
                 "official_website_url": None, "category": "public body"},
            ],
        },
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "find_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 1500, "file_url": "x", "file_type": "xlsx"},
            ],
        },
    })
    retired = {}
    result = merge(steps_dir, PIPELINE_STEPS, retired=retired)

    assert {b["public_body_id"] for b in result} == {1001, 1002}
    assert retired["find_disclosure_files"] == [1500]


def test_merge_still_raises_for_unknown_orphan_id(tmp_path):
    """An id that matches no body at all is real corruption and must still raise."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies": BASE_OUTPUT,
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "find_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 9999, "file_url": "x", "file_type": "xlsx"},
            ],
        },
    })
    with pytest.raises(ValueError) as exc:
        merge(steps_dir, PIPELINE_STEPS)
    assert "9999" in str(exc.value)


def test_merge_raises_for_manual_override_about_a_retired_body(tmp_path):
    """A hand-asserted record about a body outside the canonical set is the
    wrong-id class of mistake the guard exists for -- even though the id is a
    real body -- so it must still fail loudly."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies": {
            "metadata": {},
            "public_bodies": BASE_OUTPUT["public_bodies"] + [
                {"public_body_id": 1500, "name": "Retired Body",
                 "official_website_url": None, "category": "public body"},
            ],
        },
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "find_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 1500, "file_url": "x", "file_type": "xlsx",
                 "overridden": True},
            ],
        },
    })
    with pytest.raises(ValueError) as exc:
        merge(steps_dir, PIPELINE_STEPS)
    assert "1500" in str(exc.value)


def test_collect_overridden_ids_only_manual_records():
    step_data = {"results": [
        {"public_body_id": 1},
        {"public_body_id": 2, "overridden": True},
        {"public_body_id": 3, "overridden": False},
    ]}
    assert collect_overridden_ids(step_data) == {2}


def test_merge_does_not_raise_when_all_disclosure_ids_valid(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "find_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "file_url": "x", "file_type": "xlsx"},
                {"public_body_id": 1002, "file_url": "y", "file_type": "pdf"},
            ],
        },
        "extract_disclosures_canonicalize": {
            "metadata": {},
            "results": [{"public_body_id": 1001}, {"public_body_id": 1002}],
        },
    })
    result = merge(steps_dir, PIPELINE_STEPS)  # must not raise
    assert {b["public_body_id"] for b in result} == {1001, 1002}


def test_scoped_export_does_not_false_positive_on_other_bodies_ids(tmp_path):
    """A single-body run must only see the targeted body's disclosure records,
    so another body's id present in the raw output must not trip the guard."""
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "extract_disclosures_canonicalize": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001},
                {"public_body_id": 9999},  # filtered out when scoping to 1002
            ],
        },
    })
    # Scope to 1002: the 9999 record is filtered out before the guard sees it.
    result = merge(steps_dir, PIPELINE_STEPS, target_public_body=1002)
    assert [b["public_body_id"] for b in result] == [1002]


def test_disclosure_steps_are_registered_mergers():
    """Every guarded disclosure step must also have a real merger."""
    from steps.export_status.process import STEP_MERGERS
    for step in DISCLOSURE_STEPS:
        assert step in STEP_MERGERS


# ---------------------------------------------------------------------------
# coverage computation
# ---------------------------------------------------------------------------

def test_per_body_steps_constant():
    assert PER_BODY_STEPS == {
        "validate_websites",
        "find_foi_pages",
        "check_foi_pages",
        "get_foi_emails",
        "find_disclosure_pages",
    }


def test_merge_coverage_reports_missing_body(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "get_foi_emails": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "foi_email": "foi@dept-a.ie", "email_status": "found"}
            ],
        },
    })
    coverage = {}
    merge(steps_dir, PIPELINE_STEPS, coverage=coverage)
    assert coverage["get_foi_emails"]["covered"] == 1
    assert coverage["get_foi_emails"]["missing"] == [1002]


def test_merge_coverage_full_when_all_present(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "validate_websites": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "is_reachable": True},
                {"public_body_id": 1002, "is_reachable": False},
            ],
        },
    })
    coverage = {}
    merge(steps_dir, PIPELINE_STEPS, coverage=coverage)
    assert coverage["validate_websites"] == {"covered": 2, "missing": []}


def test_merge_coverage_omits_steps_with_no_output(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    coverage = {}
    merge(steps_dir, PIPELINE_STEPS, coverage=coverage)
    assert "validate_websites" not in coverage


def test_merge_coverage_ignores_non_per_body_steps(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {
        "find_public_bodies_subject_to_foi": BASE_OUTPUT,
        "find_disclosure_files": {
            "metadata": {},
            "results": [
                {"public_body_id": 1001, "file_url": "https://dept-a.ie/q1.xlsx",
                 "disclosure_page_url": "https://dept-a.ie/d/", "file_type": "xlsx"},
            ],
        },
    })
    coverage = {}
    merge(steps_dir, PIPELINE_STEPS, coverage=coverage)
    assert "find_disclosure_files" not in coverage


def test_merge_without_coverage_arg_still_returns_list(tmp_path):
    steps_dir = setup_steps_dir(tmp_path, {"find_public_bodies_subject_to_foi": BASE_OUTPUT})
    result = merge(steps_dir, PIPELINE_STEPS)
    assert {b["public_body_id"] for b in result} == {1001, 1002}


# ---------------------------------------------------------------------------
# format_coverage_summary
# ---------------------------------------------------------------------------

def test_format_coverage_summary_header():
    out = format_coverage_summary({}, 229)
    assert out == "Coverage report (canonical bodies: 229):"


def test_format_coverage_summary_full_step_has_no_missing_marker():
    out = format_coverage_summary(
        {"validate_websites": {"covered": 229, "missing": []}}, 229
    )
    assert "  validate_websites: 229/229 covered" in out
    assert "MISSING" not in out


def test_format_coverage_summary_flags_missing():
    out = format_coverage_summary(
        {"get_foi_emails": {"covered": 225, "missing": [1200, 1203, 1206, 1210]}}, 229
    )
    assert "  get_foi_emails: 225/229 covered — MISSING 4: [1200, 1203, 1206, 1210]" in out


def test_format_coverage_summary_sorts_steps():
    out = format_coverage_summary(
        {
            "get_foi_emails": {"covered": 1, "missing": [2]},
            "validate_websites": {"covered": 2, "missing": []},
        },
        2,
    )
    lines = out.splitlines()
    assert lines[1].strip().startswith("get_foi_emails")
    assert lines[2].strip().startswith("validate_websites")


# ---------------------------------------------------------------------------
# public-bodies catalog publishing
# ---------------------------------------------------------------------------

def test_publish_public_artifacts_regenerates_the_catalog(monkeypatch, tmp_path):
    """export_status must regenerate public/latest + public/v2.1.0 public-bodies
    from the same bodies it publishes, otherwise the published dataset drifts
    out of step with pipeline-data.json."""
    import steps.export_status.process as proc

    calls = []
    monkeypatch.setattr(
        proc, "publish_public_bodies",
        lambda repo_root, bodies: calls.append((repo_root, bodies)),
    )
    bodies = [{"public_body_id": 1001}]

    publish_public_artifacts(tmp_path, bodies)

    assert calls == [(tmp_path, bodies)]


def test_publish_public_artifacts_skipped_for_scoped_runs(monkeypatch, tmp_path):
    """A --public-body run merges one body but the catalog is built from the full
    body list, so publishing it would strip crawl status from every other body."""
    import steps.export_status.process as proc

    calls = []
    monkeypatch.setattr(
        proc, "publish_public_bodies",
        lambda repo_root, bodies: calls.append((repo_root, bodies)),
    )

    publish_public_artifacts(tmp_path, [{"public_body_id": 1001}], scoped=True)

    assert calls == []


# ---------------------------------------------------------------------------
# merge_find_foi_email_pages
# ---------------------------------------------------------------------------

def _email_rec(bid, email, status="found", **extra):
    return {"public_body_id": bid, "foi_email": email, "email_status": status, **extra}


def test_find_foi_email_pages_accepts_high_confidence():
    body_map = make_body_map(1001)
    merge_find_foi_email_pages(body_map, {"results": [_email_rec(1001, "foi@a.ie", confidence="high")]})
    assert body_map[1001]["status"]["foi_email"]["email"] == "foi@a.ie"
    assert body_map[1001]["status"]["foi_email"]["status"] == "success"


def test_find_foi_email_pages_rejects_confidence_none():
    body_map = make_body_map(1001)
    merge_find_foi_email_pages(body_map, {"results": [_email_rec(1001, "x@a.ie", confidence="none")]})
    assert body_map[1001]["status"]["foi_email"]["status"] == "not_attempted"
    assert body_map[1001]["status"]["foi_email"].get("email") is None


def test_find_foi_email_pages_does_not_downgrade_existing_success():
    body_map = make_body_map(1001)
    merge_get_foi_emails(body_map, {"results": [_email_rec(1001, "foi@a.ie")]})
    merge_find_foi_email_pages(body_map, {"results": [_email_rec(1001, None, status="not_found")]})
    assert body_map[1001]["status"]["foi_email"]["email"] == "foi@a.ie"
    assert body_map[1001]["status"]["foi_email"]["status"] == "success"


def test_find_foi_email_pages_keyless_override_is_verified():
    body_map = make_body_map(1001)
    merge_find_foi_email_pages(body_map, {"results": [_email_rec(1001, "foi@a.ie", overridden=True)]})
    assert body_map[1001]["status"]["foi_email"]["verified"] is True


def test_withdrawn_pages_are_not_published(tmp_path):
    from steps.export_status.process import merge, write_disclosure_files_output

    hacked = "https://www.example.ie/foi/"
    other = "https://www.other.ie/foi/"
    bodies = [{"public_body_id": i, "name": n, "official_website_url": "", "category": "",
               "status": {field: {"url": None, "status": "not_attempted", "verified": False}
                          for field in ("website_url", "foi_page", "disclosures_page")}
               | {"foi_email": {"email": None, "status": "not_attempted", "verified": False}}
               | {"disclosure_files": {"total": 0, "valid": 0, "failed": 0, "status": ""}}}
              for i, n in ((1, "A"), (2, "B"))]
    pages = [{"public_body_id": i, "foi_page_url": u, "disclosure_page_url": u}
             for i, u in ((1, hacked), (2, other))]
    outputs = {
        "find_public_bodies_subject_to_foi": {"public_bodies": bodies},
        "find_foi_pages": {"results": pages},
        "check_foi_pages": {"results": [{**p, "is_reachable": True} for p in pages]},
        "find_disclosure_pages": {"results": pages},
        "find_disclosure_files": {"results": [
            {**p, "file_url": p["disclosure_page_url"] + "log.pdf", "file_type": "pdf"}
            for p in pages] + [
                {**pages[1], "file_url": "https://wrong.ie/a.pdf", "file_type": "pdf"}]},
    }
    for step, data in outputs.items():
        (tmp_path / step).mkdir()
        (tmp_path / step / "output.json").write_text(json.dumps(data))
    (tmp_path / "export_status").mkdir()
    (tmp_path / "export_status" / "withdrawn.json").write_text(
        json.dumps({hacked: "hacked", "x@wrong.ie": "wrong body",
                    "https://wrong.ie/a.pdf": "wrong body"}))
    (tmp_path / "get_foi_emails").mkdir()
    (tmp_path / "get_foi_emails" / "output.json").write_text(json.dumps({"results": [
        {"public_body_id": 1, "foi_email": "x@wrong.ie", "email_status": "found"}]}))

    merged = {b["public_body_id"]: b["status"] for b in merge(tmp_path, list(outputs) + ["get_foi_emails"])}

    for field in ("foi_page", "disclosures_page"):
        assert merged[1][field] == {"url": None, "status": "failed", "verified": False}
        assert merged[2][field]["url"] == other
    files = json.loads(write_disclosure_files_output(tmp_path, tmp_path).read_text())
    assert [(f["source_page_url"], f["document_url"]) for f in files] == [
        ("", hacked + "log.pdf"), (other, other + "log.pdf")]
    assert merged[1]["foi_email"] == {"email": None, "status": "failed", "verified": False}
    assert merged[2]["disclosure_files"]["total"] == 1


SAFELINK = "https://eur04.safelinks.protection.outlook.com/?url=https%3A%2F%2Fexample.ie"


def _foi_page_body():
    return {"status": {"foi_page": {"url": None, "status": "not_attempted", "verified": False}}}


def test_safelinks_foi_page_is_replaced_by_the_checked_page():
    from steps.export_status.process import merge_check_foi_pages, merge_find_foi_pages
    body_map = {1: _foi_page_body()}
    merge_find_foi_pages(body_map, {"results": [{"public_body_id": 1, "foi_page_url": SAFELINK}]})
    merge_check_foi_pages(body_map, {"results": [
        {"public_body_id": 1, "foi_page_url": "https://example.ie/foi", "is_reachable": True}]})
    assert body_map[1]["status"]["foi_page"] == {
        "url": "https://example.ie/foi", "status": "success", "verified": False}


def test_safelinks_foi_page_without_a_replacement_is_failed():
    from steps.export_status.process import merge_check_foi_pages, merge_find_foi_pages
    body_map = {1: _foi_page_body()}
    merge_find_foi_pages(body_map, {"results": [{"public_body_id": 1, "foi_page_url": SAFELINK}]})
    merge_check_foi_pages(body_map, {"results": [
        {"public_body_id": 1, "foi_page_url": SAFELINK, "is_reachable": True}]})
    assert body_map[1]["status"]["foi_page"] == {
        "url": None, "status": "failed", "verified": False}


def test_safelinks_disclosures_page_is_failed():
    from steps.export_status.process import merge_find_disclosure_pages
    body_map = {1: {"status": {"disclosures_page": {
        "url": None, "status": "not_attempted", "verified": False}}}}
    merge_find_disclosure_pages(body_map, {"results": [
        {"public_body_id": 1, "disclosure_page_url": SAFELINK}]})
    assert body_map[1]["status"]["disclosures_page"]["url"] is None
    assert body_map[1]["status"]["disclosures_page"]["status"] == "failed"


def test_safelinks_files_are_left_out_of_the_disclosure_file_list(tmp_path):
    steps_dir = tmp_path / "steps"
    (steps_dir / "find_disclosure_files").mkdir(parents=True)
    good = {"public_body_id": 1, "file_type": "pdf",
            "disclosure_page_url": "https://example.ie/foi", "file_url": "https://example.ie/a.pdf"}
    (steps_dir / "find_disclosure_files" / "output.json").write_text(json.dumps({"results": [
        good,
        {**good, "file_url": SAFELINK},
        {**good, "disclosure_page_url": SAFELINK},
    ]}))
    path = write_disclosure_files_output(steps_dir, tmp_path)
    assert [r["document_url"] for r in json.loads(path.read_text())] == ["https://example.ie/a.pdf"]


def test_safelinks_checked_page_with_no_crawled_page_is_failed():
    from steps.export_status.process import merge_check_foi_pages
    body_map = {1: _foi_page_body()}
    merge_check_foi_pages(body_map, {"results": [
        {"public_body_id": 1, "foi_page_url": SAFELINK, "is_reachable": True}]})
    assert body_map[1]["status"]["foi_page"] == {
        "url": None, "status": "failed", "verified": False}
