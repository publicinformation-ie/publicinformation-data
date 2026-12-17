import hashlib
import json
from pathlib import Path

import pytest

from steps.build_action_files import process as step
from steps.build_action_files.process import (
    ActionContext, StaleActionsPipeline, build_document, check_fresh, process, render,
    select_documents)
from steps.publish_bundles.process import CONTRACT_VERSION

PLAN = "climate-action-plan-2025"
ANNEX = "climate-action-plan-2025-annex-of-actions"


def own(slug, number, page, ref, **extra):
    row = {
        "action_id": f"{slug}#{number}", "plan_slug": slug, "action_number": number,
        "action_reference_printed": number, "action_text_clean": f"Text of {number}",
        "original_deadline_raw": "Q4 2025", "original_deadline_start": "2025-10-01",
        "original_deadline_end": "2025-12-31", "original_deadline_precision": "quarter",
        "original_timeline_raw": "", "lead": "DECC", "support": "", "sector": "transport",
        "recurring": False, "source_page": page, "source_ref": ref,
        "in_annex": False, "in_annex_source": "annex-document", "id_variants": [],
    }
    row.update(extra)
    return row


def section(chapter, first, last, text="", name="overview"):
    return {"chapter": chapter, "section": name, "source_pages": [first, last], "text": text}


SECTIONS = [section("chapter-6-transport", 10, 20), section("chapter-7-agriculture", 21, 30)]


def make_ctx(**kw):
    annex_row = own(ANNEX, "TR/25/2", 5, "p005-t01-r01", lead="DoT", support="NTA",
                    original_timeline_raw="2025", in_annex=True)
    resolved = {
        "metadata": {"extract_actions_sha256": "x"},
        "actions": [own(PLAN, "TR/25/1", 12, "p012-t01-r02"),
                    own(PLAN, "AG/25/1", 25, "p025-t01-r01", sector="agriculture"),
                    annex_row],
        "joined_rows": [{
            "action_id": f"{ANNEX}#TR/25/2", "source_slug": PLAN, "action_number": "TR/25/2",
            "action_reference_printed": "TR/25/2", "action_text_clean": "Plan text of TR/25/2",
            "source_page": 11, "source_ref": "p011-t01-r01"}],
        "observations": [
            {"action_id": f"{PLAN}#TR/25/1", "report_slug": "r1", "as_of": "2025-06-01",
             "status": "Delayed"},
            {"action_id": f"{PLAN}#TR/25/1", "report_slug": "r2", "as_of": "2025-12-01",
             "status": "Complete"}],
        "reprints": kw.get("reprints", []),
    }
    return ActionContext(resolved, kw.get("stated", []), kw.get("relationships", []))


def test_rows_are_in_source_page_order_with_joined_rows_between():
    content, errors = build_document(PLAN, make_ctx(), SECTIONS)
    assert [a["id"] for a in content["actions"]] == ["TR/25/2", "TR/25/1", "AG/25/1"]
    assert errors == []


def test_a_row_is_placed_in_the_section_holding_its_page():
    content, _ = build_document(PLAN, make_ctx(), SECTIONS)
    placed = {a["id"]: (a["chapter_slug"], a["section_slug"]) for a in content["actions"]}
    assert placed["TR/25/1"] == ("chapter-6-transport", "overview")
    assert placed["AG/25/1"] == ("chapter-7-agriculture", "overview")


def test_a_joined_row_keeps_the_plan_text_and_the_annex_action_facts():
    content, _ = build_document(PLAN, make_ctx(), SECTIONS)
    joined = content["actions"][0]
    assert joined["action_id"] == f"{ANNEX}#TR/25/2"
    assert joined["text"] == "Plan text of TR/25/2"
    assert (joined["lead_body"], joined["support"], joined["timeline"]) == ("DoT", "NTA", "2025")
    assert joined["in_annex"] is True
    assert joined["source_page"] == 11


def test_empty_cells_become_null_never_empty_strings():
    content, _ = build_document(PLAN, make_ctx(), SECTIONS)
    row = next(a for a in content["actions"] if a["id"] == "TR/25/1")
    assert row["support"] is None and row["timeline"] is None
    assert row["lead_body"] == "DECC"


def test_original_due_is_an_object_and_null_without_precision():
    ctx = make_ctx()
    content, _ = build_document(PLAN, ctx, SECTIONS)
    row = next(a for a in content["actions"] if a["id"] == "TR/25/1")
    assert row["original_due"] == {"start": "2025-10-01", "end": "2025-12-31",
                                   "precision": "quarter"}
    assert row["due_raw"] == "Q4 2025"
    ctx.by_id[f"{PLAN}#AG/25/1"]["original_deadline_precision"] = None
    content, _ = build_document(PLAN, ctx, SECTIONS)
    assert next(a for a in content["actions"] if a["id"] == "AG/25/1")["original_due"] is None


def test_status_comes_from_the_latest_observation():
    content, _ = build_document(PLAN, make_ctx(), SECTIONS)
    row = next(a for a in content["actions"] if a["id"] == "TR/25/1")
    assert (row["status"], row["status_as_of"], row["status_source_doc"]) == (
        "Complete", "2025-12-01", "r2")
    other = next(a for a in content["actions"] if a["id"] == "AG/25/1")
    assert (other["status"], other["status_as_of"], other["status_source_doc"]) == (
        None, None, None)


def test_stated_due_takes_the_latest_stated_deadline():
    stated = [
        {"action_id": f"{PLAN}#TR/25/1", "report_slug": "r1", "as_of": "2025-06-01",
         "stated_deadline_start": "2026-01-01", "stated_deadline_end": "2026-03-31",
         "stated_deadline_precision": "quarter"},
        {"action_id": f"{PLAN}#TR/25/1", "report_slug": "r2", "as_of": "2025-12-01",
         "stated_deadline_start": "2026-04-01", "stated_deadline_end": "2026-06-30",
         "stated_deadline_precision": "quarter"}]
    content, _ = build_document(PLAN, make_ctx(stated=stated), SECTIONS)
    row = next(a for a in content["actions"] if a["id"] == "TR/25/1")
    assert row["stated_due"]["start"] == "2026-04-01"


def test_a_reprint_with_another_date_becomes_the_stated_due():
    reprints = [{"action_id": f"{PLAN}#TR/25/1", "source_slug": "climate-action-plan-2026",
                 "stated_due_start": "2025-04-01", "stated_due_end": "2025-06-30",
                 "stated_due_precision": "quarter"}]
    content, _ = build_document(PLAN, make_ctx(reprints=reprints), SECTIONS)
    row = next(a for a in content["actions"] if a["id"] == "TR/25/1")
    assert row["stated_due"] == {"start": "2025-04-01", "end": "2025-06-30",
                                 "precision": "quarter"}


def test_a_reprint_with_the_original_date_adds_nothing():
    reprints = [{"action_id": f"{PLAN}#TR/25/1", "source_slug": "climate-action-plan-2026",
                 "stated_due_start": "2025-10-01", "stated_due_end": "2025-12-31",
                 "stated_due_precision": "quarter"}]
    content, _ = build_document(PLAN, make_ctx(reprints=reprints), SECTIONS)
    row = next(a for a in content["actions"] if a["id"] == "TR/25/1")
    assert row["stated_due"] is None


def test_replaces_lists_curated_lineage_only():
    relationships = [
        {"from_action_id": "old#1", "to_action_id": f"{PLAN}#TR/25/1",
         "relationship": "carried_forward_to", "family": "lineage", "method": "curated"},
        {"from_action_id": "old#2", "to_action_id": f"{PLAN}#TR/25/1",
         "relationship": "shares_reference_with", "family": "reference", "method": "extracted"},
        {"from_action_id": "old#3", "to_action_id": f"{PLAN}#TR/25/1",
         "relationship": "carried_forward_to", "family": "lineage", "method": "extracted"}]
    content, _ = build_document(PLAN, make_ctx(relationships=relationships), SECTIONS)
    row = next(a for a in content["actions"] if a["id"] == "TR/25/1")
    assert row["replaces"] == ["old#1"]


def test_an_unplaceable_row_is_null_with_an_error():
    content, errors = build_document(PLAN, make_ctx(), [section("chapter-6-transport", 1, 5)])
    assert all(a["chapter_slug"] is None for a in content["actions"])
    assert len(errors) == 3
    assert errors[0]["context"]["doc_slug"] == PLAN


def test_the_file_carries_the_contract_version_and_is_deterministic():
    content, _ = build_document(PLAN, make_ctx(), SECTIONS)
    assert content["contract_version"] == CONTRACT_VERSION
    assert render(content) == render(build_document(PLAN, make_ctx(), SECTIONS)[0])
    assert render(content).endswith(b"\n")


def test_select_documents_skips_held_unpublishable_and_non_sources():
    ctx = make_ctx()
    records = [{"doc_slug": PLAN, "publishable": True},
               {"doc_slug": ANNEX, "publishable": False},
               {"doc_slug": "some-strategy", "publishable": True}]
    build, skipped = select_documents(records, {}, {PLAN, ANNEX}, ctx)
    assert build == [PLAN] and skipped == {ANNEX: "not_publishable"}
    build, skipped = select_documents(records, {PLAN: {"hold": "wait"}}, {PLAN}, ctx)
    assert build == [] and skipped == {PLAN: "held"}
    build, skipped = select_documents(
        [{"doc_slug": "empty-plan", "publishable": True}], {}, {"empty-plan"}, ctx)
    assert skipped == {"empty-plan": "no_actions"}


def test_check_fresh_refuses_a_stale_or_missing_extract_actions(tmp_path):
    path = tmp_path / "output.json"
    with pytest.raises(StaleActionsPipeline):
        check_fresh({"metadata": {"extract_actions_sha256": "x"}}, path)
    path.write_text("{}")
    with pytest.raises(StaleActionsPipeline, match="actions pipeline first"):
        check_fresh({"metadata": {"extract_actions_sha256": "x"}}, path)
    digest = hashlib.sha256(b"{}").hexdigest()
    check_fresh({"metadata": {"extract_actions_sha256": digest}}, path)


def test_process_writes_the_file_and_removes_a_stale_one(tmp_path):
    assemble = tmp_path / "assemble_sections"
    (assemble / "sections" / PLAN / "c").mkdir(parents=True)
    (assemble / "sections" / PLAN / "c" / "s.md").write_text("TR/25/1 AG/25/1")
    record = {"doc_slug": PLAN, "publishable": True, "chapters": [
        {"slug": "chapter-6-transport", "sections": [
            {"slug": "overview", "file": f"sections/{PLAN}/c/s.md", "source_pages": [1, 40]}]}]}
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    stale = step_dir / ANNEX
    stale.mkdir()
    (stale / "actions.json").write_text("{}")
    results, errors = process([record, {"doc_slug": ANNEX, "publishable": False}], {},
                              {PLAN, ANNEX}, make_ctx(), assemble, step_dir)
    written = json.loads((step_dir / PLAN / "actions.json").read_text())
    assert [a["id"] for a in written["actions"]] == ["TR/25/2", "TR/25/1", "AG/25/1"]
    assert errors == []
    assert not (stale / "actions.json").exists()
    assert {r["doc_slug"]: r["status"] for r in results} == {PLAN: "written", ANNEX: "skipped"}
    assert results[0]["joined_count"] == 1


def test_dry_run_writes_nothing(tmp_path):
    record = {"doc_slug": PLAN, "publishable": True, "chapters": []}
    process([record], {}, {PLAN}, make_ctx(), tmp_path, tmp_path / "step", dry_run=True)
    assert not (tmp_path / "step").exists()


def test_the_step_is_registered_before_publish_bundles():
    config = json.loads((Path(step.__file__).parents[2] / "pipeline.json").read_text())
    steps = config["steps"]
    assert steps.index("check_companions") < steps.index("build_action_files") \
        < steps.index("publish_bundles")
    assert config["input_steps"]["build_action_files"] == "assemble_html"
    assert "build_action_files" in config["always_run"]


def test_the_readme_states_the_run_order():
    readme = (Path(step.__file__).parent / "README.md").read_text()
    assert "extract_actions" in readme and "actions pipeline" in readme
