"""Tests for the build_coverage step (contract 3.8.0)."""
import json
from pathlib import Path

import pytest

from steps.build_coverage.process import (
    build_document,
    coverage_flags,
    image_placeholder_count,
    normalize_title,
    render_coverage,
)

DOC = "fixture-doc"

CONTRACT = "3.8.0"


def meta(page_count=4, chapters=None):
    if chapters is None:
        chapters = [
            {"slug": "intro", "title": "Introduction",
             "sections": [{"slug": "overview", "title": "Introduction",
                           "file": "sections/intro/overview.html",
                           "source_pages": [1, 2]}]},
            {"slug": "body", "title": "The Body",
             "sections": [{"slug": "part-1", "title": "Part One",
                           "file": "sections/body/part-1.html",
                           "source_pages": [3, 4]}]},
        ]
    return {"doc_slug": DOC, "page_count": page_count, "chapters": chapters}


def toc(entries=None):
    if entries is None:
        entries = [
            {"level": 1, "title": "Introduction"},
            {"level": 2, "title": "A subsection"},
            {"level": 1, "title": "The Body"},
        ]
    return {"doc_slug": DOC, "printed_contents": entries}


def body(html="<p>Text</p>"):
    return {"sections/intro/overview.html": html,
            "sections/body/part-1.html": "<p>More text</p>"}


def build(**kw):
    return build_document(
        DOC,
        kw.get("meta", meta()),
        kw.get("toc", toc()),
        kw.get("html", body()),
        kw.get("entry", {"expected_action_count": None, "expected_parts": None}),
        kw.get("actions_doc"),
        source_action_ids=kw.get("source_action_ids"),
        contract_version=CONTRACT,
    )


# --- shape and metrics (task 2.1) ------------------------------------------

def test_manifest_has_the_contracted_shape_and_is_complete():
    content = build()
    assert content == {
        "doc_slug": DOC,
        "contract_version": CONTRACT,
        "pages": {"expected": 4, "extracted": 4},
        "sections": {"printed_toc": 2, "extracted": 2},
        "actions": {"expected": None, "extracted": 0, "missing_ids": []},
        "parts": [],
        "image_placeholders": 0,
    }


def test_pages_expected_uses_meta_page_count_and_extracted_section_ranges():
    content = build(meta=meta(page_count=6))
    assert content["pages"] == {"expected": 6, "extracted": 4}


def test_sections_printed_toc_uses_top_level_entries_and_matches_chapter_titles():
    content = build(toc=toc([
        {"level": 1, "title": "Introduction:"},
        {"level": 1, "title": "The  BODY!"},
        {"level": 1, "title": "Not Extracted"},
        {"level": 2, "title": "Subsection"},
    ]))
    assert content["sections"] == {"printed_toc": 3, "extracted": 2}


def test_sections_with_no_parsed_printed_contents_is_null_without_a_flag():
    content = build(toc=toc([]))
    assert content["sections"] == {"printed_toc": None, "extracted": 0}
    assert "sections_missing" not in coverage_flags(content)
    assert coverage_flags(content) == []


def test_actions_metrics_from_expected_count_release_and_source_ids():
    actions = {"actions": [
        {"action_id": f"{DOC}#A/1"},
        {"action_id": f"{DOC}#A/2"},
    ]}
    content = build(
        entry={"expected_action_count": 3, "expected_parts": None},
        actions_doc=actions,
        source_action_ids=[f"{DOC}#A/2", f"{DOC}#A/3", f"{DOC}#A/1"],
    )
    assert content["actions"] == {
        "expected": 3,
        "extracted": 2,
        "missing_ids": [f"{DOC}#A/3"],
    }


def test_actions_missing_ids_are_sorted_and_empty_on_an_exact_match():
    actions = {"actions": [{"action_id": f"{DOC}#A/1"},
                           {"action_id": f"{DOC}#A/2"}]}
    exact = build(entry={"expected_action_count": 2, "expected_parts": None},
                  actions_doc=actions,
                  source_action_ids=[f"{DOC}#A/2", f"{DOC}#A/1"])
    assert exact["actions"] == {"expected": 2, "extracted": 2, "missing_ids": []}
    missing = build(entry={"expected_action_count": 2, "expected_parts": None},
                    actions_doc=actions,
                    source_action_ids=[f"{DOC}#Z/9", f"{DOC}#A/2",
                                       f"{DOC}#A/1", f"{DOC}#B/3"])
    assert missing["actions"]["missing_ids"] == [f"{DOC}#B/3", f"{DOC}#Z/9"]


def test_actions_without_actions_json_or_expectation_are_zero_and_empty():
    content = build(actions_doc=None, source_action_ids=None)
    assert content["actions"] == {"expected": None, "extracted": 0, "missing_ids": []}


def test_image_placeholders_count_image_only_table_cells_not_figures_or_text_cells():
    html = {
        "sections/intro/overview.html": (
            '<table><tr>'
            '<td><img src="assets/p001-f01.webp" alt=""></td>'
            '<td><img src="assets/p001-f02.webp" alt=""><img src="assets/p001-f03.webp" alt=""></td>'
            '<td><img src="assets/p001-f04.webp" alt=""> Caption</td>'
            '<td>   </td>'
            '</tr></table>'
            '<figure><img src="assets/p002-f01.webp" alt=""></figure>'
            '<p>Prose with <img src="assets/p003-f01.webp" alt=""></p>'
        ),
        "sections/body/part-1.html": (
            '<table><tr><th><img src="assets/p004-f01.webp" alt=""></th><th>Lead</th></tr></table>'
        ),
    }
    assert image_placeholder_count(html) == 3
    assert build(html=html)["image_placeholders"] == 3


def test_render_is_deterministic():
    first = render_coverage(build())
    second = render_coverage(build())
    assert first == second
    assert first.endswith(b"\n")
    assert json.loads(first) == build()


# --- part statuses (task 2.3) -----------------------------------------------

def test_part_matches_a_chapter_title_section_title_or_prefix():
    entry = {"expected_action_count": None, "expected_parts": [
        {"label": "Introduction", "evidence": "e1", "absent_from_pdf": False},
        {"label": "part one", "evidence": "e2", "absent_from_pdf": False},
        {"label": "The Body", "evidence": "e3", "absent_from_pdf": False},
    ]}
    content = build(entry=entry)
    assert [(p["label"], p["status"], p["evidence"]) for p in content["parts"]] == [
        ("Introduction", "present", "e1"),
        ("part one", "present", "e2"),
        ("The Body", "present", "e3"),
    ]


def test_part_matches_an_html_heading_not_prose():
    html = body('<h2 data-page="1">Appendix 1</h2><p>Information is contained at Appendix 2.</p>')
    entry = {"expected_action_count": None, "expected_parts": [
        {"label": "Appendix 1", "evidence": "quoted", "absent_from_pdf": False},
        {"label": "Appendix 2", "evidence": "quoted", "absent_from_pdf": False},
    ]}
    content = build(html=html, entry=entry)
    assert [(p["label"], p["status"]) for p in content["parts"]] == [
        ("Appendix 1", "present"),
        ("Appendix 2", "missing-from-extraction"),
    ]


def test_part_absent_in_source_and_missing_without_absence_evidence():
    entry = {"expected_action_count": None, "expected_parts": [
        {"label": "Appendix 1", "evidence": "Information ... at Appendix 1",
         "absent_from_pdf": True},
        {"label": "Appendix 2", "evidence": "The legacy exercise", "absent_from_pdf": False},
    ]}
    content = build(entry=entry)
    assert content["parts"] == [
        {"label": "Appendix 1", "status": "absent-in-source",
         "evidence": "Information ... at Appendix 1"},
        {"label": "Appendix 2", "status": "missing-from-extraction",
         "evidence": "The legacy exercise"},
    ]


def test_part_is_unverified_when_there_is_no_published_structure_to_check():
    entry = {"expected_action_count": None, "expected_parts": [
        {"label": "Appendix 1", "evidence": "quoted", "absent_from_pdf": False},
    ]}
    content = build(meta={"doc_slug": DOC, "page_count": 1, "chapters": []},
                    html={}, entry=entry)
    assert content["parts"] == [{"label": "Appendix 1", "status": "unverified",
                                 "evidence": "quoted"}]


def test_prefix_matching_does_not_match_appendix_10_for_appendix_1():
    chapters = [{"slug": "a10", "title": "Appendix 10 Glossary",
                 "sections": [{"slug": "overview", "title": "Appendix 10 Glossary",
                               "file": "sections/a10/overview.html",
                               "source_pages": [1, 1]}]}]
    entry = {"expected_action_count": None, "expected_parts": [
        {"label": "Appendix 1", "evidence": "quoted", "absent_from_pdf": False},
    ]}
    content = build(meta=meta(page_count=1, chapters=chapters), html={}, entry=entry)
    assert content["parts"][0]["status"] == "missing-from-extraction"


def test_match_normalises_case_punctuation_and_whitespace():
    assert normalize_title("  Appendix 1: Sectoral — Graphics! ") == \
        normalize_title("appendix 1 sectoral graphics")


@pytest.mark.parametrize("coverage,expected", [
    ({"pages": {"expected": 5, "extracted": 4},
      "sections": {"printed_toc": 2, "extracted": 2},
      "actions": {"expected": None, "extracted": 0, "missing_ids": []},
      "parts": [], "image_placeholders": 0}, ["pages_gap"]),
    ({"pages": {"expected": 4, "extracted": 4},
      "sections": {"printed_toc": 3, "extracted": 2},
      "actions": {"expected": None, "extracted": 0, "missing_ids": []},
      "parts": [], "image_placeholders": 0}, ["sections_missing"]),
    ({"pages": {"expected": 4, "extracted": 4},
      "sections": {"printed_toc": 2, "extracted": 2},
      "actions": {"expected": 3, "extracted": 2, "missing_ids": []},
      "parts": [], "image_placeholders": 0}, ["actions_missing"]),
    ({"pages": {"expected": 4, "extracted": 4},
      "sections": {"printed_toc": 2, "extracted": 2},
      "actions": {"expected": 2, "extracted": 2, "missing_ids": ["a#X"]},
      "parts": [], "image_placeholders": 0}, ["actions_missing"]),
    ({"pages": {"expected": 4, "extracted": 4},
      "sections": {"printed_toc": 2, "extracted": 2},
      "actions": {"expected": None, "extracted": 0, "missing_ids": []},
      "parts": [{"label": "A", "status": "missing-from-extraction", "evidence": "e"}],
      "image_placeholders": 0}, ["part_missing"]),
    ({"pages": {"expected": 4, "extracted": 4},
      "sections": {"printed_toc": 2, "extracted": 2},
      "actions": {"expected": None, "extracted": 0, "missing_ids": []},
      "parts": [{"label": "A", "status": "absent-in-source", "evidence": "e"}],
      "image_placeholders": 0}, ["part_absent_in_source"]),
    ({"pages": {"expected": 4, "extracted": 4},
      "sections": {"printed_toc": None, "extracted": 0},
      "actions": {"expected": None, "extracted": 0, "missing_ids": []},
      "parts": [{"label": "A", "status": "unverified", "evidence": "e"}],
      "image_placeholders": 0}, ["part_unverified"]),
    ({"pages": {"expected": 4, "extracted": 4},
      "sections": {"printed_toc": 2, "extracted": 2},
      "actions": {"expected": None, "extracted": 0, "missing_ids": []},
      "parts": [], "image_placeholders": 2}, ["image_placeholders"]),
])
def test_coverage_flags_codes(coverage, expected):
    assert coverage_flags(coverage) == expected


def test_coverage_flags_are_sorted_and_empty_when_complete():
    content = build(entry={"expected_action_count": None, "expected_parts": []})
    assert coverage_flags(content) == []
    content["pages"]["extracted"] = 3
    content["image_placeholders"] = 1
    assert coverage_flags(content) == ["image_placeholders", "pages_gap"]


# --- process wiring and determinism (task 2.2) ------------------------------

def _process_fixture(tmp_path):
    assemble_dir = tmp_path / "assemble_html"
    section_file = assemble_dir / "bundles" / DOC / "sections" / "intro" / "overview.html"
    section_file.parent.mkdir(parents=True)
    section_file.write_text("<p>Text</p>", encoding="utf-8")
    record = {
        "doc_slug": DOC, "publishable": True, "page_count": 2,
        "converter": "marker", "converter_version": "1", "converter_config_sha256": "c",
        "source_sha256": "a", "bundle_dir": f"bundles/{DOC}",
        "coverage": {"gaps": [], "overlaps": []},
        "sections": [{"key": "intro/overview", "chapter": "intro",
                      "chapter_title": "Introduction", "slug": "overview",
                      "title": "Introduction", "order": 1,
                      "file": "sections/intro/overview.html",
                      "source_pages": [1, 2], "word_count": 1, "assets": []}],
    }
    fetched = {DOC: {"doc_slug": DOC, "title": "Fixture", "url": "https://e.org/a.pdf",
                     "source_sha256": "a", "fetched_at": "2026-01-01T00:00:00Z"}}
    structure = {DOC: {"detection_method": "numbering", "nodes": [],
                       "printed_contents": [{"level": 1, "title": "Introduction"}]}}
    documents = [{"doc_slug": DOC, "expected_action_count": None,
                  "expected_parts": None, "companions": None, "section_titles": None}]
    return record, fetched, structure, documents, assemble_dir


def test_process_writes_deterministic_coverage_and_flags(tmp_path):
    from steps.build_coverage.process import process
    record, fetched, structure, documents, assemble_dir = _process_fixture(tmp_path)
    results1 = process([record], fetched, structure, documents, assemble_dir,
                       tmp_path / "one", contract_version=CONTRACT)
    results2 = process([record], fetched, structure, documents, assemble_dir,
                       tmp_path / "two", contract_version=CONTRACT)
    one = (tmp_path / "one" / DOC / "coverage.json").read_bytes()
    two = (tmp_path / "two" / DOC / "coverage.json").read_bytes()
    assert one == two
    assert results1 == results2 == [{"doc_slug": DOC, "status": "written",
                                     "coverage_flags": []}]
    content = json.loads(one)
    assert content["pages"] == {"expected": 2, "extracted": 2}
    assert content["sections"] == {"printed_toc": 1, "extracted": 1}


def test_process_skips_held_document_and_removes_stale_file(tmp_path):
    from steps.build_coverage.process import process
    record, fetched, structure, documents, assemble_dir = _process_fixture(tmp_path)
    step_dir = tmp_path / "step"
    process([record], fetched, structure, documents, assemble_dir, step_dir,
            contract_version=CONTRACT)
    assert (step_dir / DOC / "coverage.json").exists()
    results = process([record], {DOC: {"hold": "withheld"}}, structure,
                      documents, assemble_dir, step_dir, contract_version=CONTRACT)
    assert results == [{"doc_slug": DOC, "status": "skipped", "reason": "held",
                        "coverage_flags": []}]
    assert not (step_dir / DOC / "coverage.json").exists()


def test_the_step_is_registered_before_publish_bundles_and_always_runs():
    from steps.build_coverage import process as coverage_step
    config = json.loads((Path(coverage_step.__file__).parents[2] / "pipeline.json")
                        .read_text())
    steps = config["steps"]
    assert steps.index("extract_targets_glossary") < steps.index("build_coverage") \
        < steps.index("publish_bundles")
    assert config["input_steps"]["build_coverage"] == "assemble_html"
    assert "build_coverage" in config["always_run"]
