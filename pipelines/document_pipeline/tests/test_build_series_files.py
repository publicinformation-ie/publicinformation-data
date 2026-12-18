import json
from pathlib import Path

import pytest

from steps.build_series_files.builders import (
    build_changelog,
    build_crosswalk,
    build_register,
    extract_citations,
    format_due,
    render_json,
)
from steps.build_series_files import process as step

DOCUMENTS = [
    {"doc_slug": "climate-action-plan-2023-annex-of-actions", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "action-plan"},
    {"doc_slug": "climate-action-plan-2024-annex-of-actions", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "action-plan"},
    {"doc_slug": "climate-action-plan-2024", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "primary"},
    {"doc_slug": "climate-action-plan-2025-annex-of-actions", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "action-plan"},
    {"doc_slug": "climate-action-plan-2025", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "primary"},
    {"doc_slug": "climate-action-plan-2026-2027", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "primary"},
    {"doc_slug": "climate-action-plan-2025-q4-progress-report",
     "policy_id": "climate-action-plan", "role": "report",
     "policy_role": "progress-report", "reports_on": ["climate-action-plan-2025-annex-of-actions"]},
    {"doc_slug": "other-plan-2026", "policy_id": "other-policy",
     "role": "plan", "policy_role": "primary"},
]

META = {
    "climate-action-plan-2025": {"chapters": [
        {"slug": "chapter-5-electricity", "title": "Electricity"},
        {"slug": "chapter-9-agri", "title": "Agriculture"}]},
    "climate-action-plan-2026-2027": {"chapters": [
        {"slug": "chapter-5-electricity", "title": "Electricity 26"},
        {"slug": "chapter-9-agri-marine", "title": "Agriculture and the Marine"}]},
}

CROSSWALK_ENTRY = {
    "from_doc": "climate-action-plan-2025",
    "to_doc": "climate-action-plan-2026-2027",
    "reviewed_on": "2026-12-18",
    "mappings": [
        {"from_chapter_slug": "chapter-5-electricity", "to_chapter_slug": "chapter-5-electricity",
         "chapter_key": "electricity", "relation": "carried", "reason": None, "note": ""},
        {"from_chapter_slug": "chapter-9-agri", "to_chapter_slug": "chapter-9-agri-marine",
         "chapter_key": "agri-marine", "relation": "carried", "reason": None, "note": ""},
    ],
}


def action(slug, number, text="Text", plan_slug=None, **extra):
    plan = plan_slug or slug
    row = {
        "action_id": f"{plan}#{number}", "plan_slug": plan, "action_number": number,
        "id": number,
        "action_reference_printed": number, "id_variants": [],
        "action_text_clean": text, "action_text": text, "lead": "DECC",
        "text": text, "lead_body": "DECC", "timeline": "Q4 2025",
        "in_annex": "annex" in plan, "chapter_slug": "chapter-5-electricity",
        "section_slug": "overview", "original_deadline_raw": "Q4 2025",
        "original_deadline_start": "2025-10-01", "original_deadline_end": "2025-12-31",
        "original_deadline_precision": "quarter", "original_timeline_raw": "Q4 2025",
        "sector": "electricity", "recurring": False,
    }
    row.update(extra)
    return row


# --- crosswalk.json -------------------------------------------------------

def test_build_crosswalk_copies_titles_from_meta_and_keeps_order():
    crosswalk = build_crosswalk(CROSSWALK_ENTRY, META, "3.8.0")
    assert crosswalk["from_doc"] == "climate-action-plan-2025"
    assert crosswalk["to_doc"] == "climate-action-plan-2026-2027"
    assert crosswalk["contract_version"] == "3.8.0"
    assert crosswalk["reviewed_on"] == "2026-12-18"
    m = crosswalk["mappings"][0]
    assert list(m) == ["from_chapter_slug", "from_title", "to_chapter_slug", "to_title",
                       "chapter_key", "relation", "reason", "note"]
    assert (m["from_title"], m["to_title"]) == ("Electricity", "Electricity 26")
    assert crosswalk["mappings"][1]["note"] == ""
    assert render_json(crosswalk) == render_json(
        build_crosswalk(CROSSWALK_ENTRY, META, "3.8.0"))


def test_build_crosswalk_rejects_a_slug_missing_from_meta():
    bad = dict(CROSSWALK_ENTRY, mappings=[{
        **CROSSWALK_ENTRY["mappings"][0], "from_chapter_slug": "chapter-99"}])
    with pytest.raises(ValueError, match="chapter-99"):
        build_crosswalk(bad, META, "3.8.0")


# --- changelog.json -------------------------------------------------------

def test_build_changelog_orders_chapters_actions_targets_terms_and_diffs_only():
    crosswalk = build_crosswalk(CROSSWALK_ENTRY, META, "3.8.0")
    actions_by_doc = {
        "climate-action-plan-2025": {"actions": [
            action("climate-action-plan-2025", "EL/25/1", "Old text", lead_body="A"),
            action("climate-action-plan-2025", "EL/25/2", "Same"),
            action("climate-action-plan-2025", "EL/25/3", "Removed action")]},
        "climate-action-plan-2026-2027": {"actions": [
            action("climate-action-plan-2026-2027", "EL/26/1", "New text", lead_body="B",
                   replaces=["climate-action-plan-2025#EL/25/1"]),
            action("climate-action-plan-2026-2027", "EL/26/2", "Same",
                   replaces=["climate-action-plan-2025#EL/25/2"]),
            action("climate-action-plan-2026-2027", "EL/26/9", "Added action")]},
    }
    targets_by_doc = {
        "climate-action-plan-2025": {"targets": [
            {"metric_key": "wind", "metric": "Wind", "year": 2030, "value": 9,
             "unit": "GW", "sector": "electricity", "baseline_year": None,
             "baseline_value": None},
            {"metric_key": "gone", "metric": "Gone", "year": 2030, "value": 1,
             "unit": "GW", "sector": "electricity", "baseline_year": None,
             "baseline_value": None}]},
        "climate-action-plan-2026-2027": {"targets": [
            {"metric_key": "wind", "metric": "Wind", "year": 2030, "value": 10,
             "unit": "GW", "sector": "electricity", "baseline_year": None,
             "baseline_value": None},
            {"metric_key": "new", "metric": "New", "year": 2030, "value": 2,
             "unit": "GW", "sector": "electricity", "baseline_year": None,
             "baseline_value": None}]},
    }
    glossaries_by_doc = {
        "climate-action-plan-2025": {"terms": [
            {"term": "CAP", "definition": "old def"},
            {"term": "AAA", "definition": "old only"}]},
        "climate-action-plan-2026-2027": {"terms": [
            {"term": "CAP", "definition": "new def"},
            {"term": "BBB", "definition": "new only"}]},
    }
    term_aliases = {"aliases": [{
        "key": "private-wires", "kind": "term", "metric_key": None,
        "terms": [
            {"doc_slug": "climate-action-plan-2024", "term": "Private Wires",
             "note": "old note"},
            {"doc_slug": "climate-action-plan-2026-2027",
             "term": "privately owned electricity wires", "note": "new note"}]}]}
    out = build_changelog(
        from_doc="climate-action-plan-2025", to_doc="climate-action-plan-2026-2027",
        contract_version="3.8.0", crosswalk_entry=crosswalk,
        actions_by_doc=actions_by_doc, targets_by_doc=targets_by_doc,
        glossaries_by_doc=glossaries_by_doc, term_aliases=term_aliases,
        relationships=[{"from_action_id": "climate-action-plan-2025#EL/25/3",
                        "to_action_id": None, "family": "reference"}])
    types = [e["item_type"] for e in out["entries"]]
    # Chapter, action, target, term order.
    assert types == sorted(types, key=["chapter", "action", "target", "term"].index)
    assert all(list(e) == ["item_type", "item", "field", "old_value", "new_value",
                           "status", "note"] for e in out["entries"])
    by = {(e["item_type"], e["item"], e["field"]): e for e in out["entries"]}
    # chapter entries
    assert by[("chapter", "electricity", "relation")]["old_value"] == "Electricity"
    assert by[("chapter", "electricity", "relation")]["new_value"] == "Electricity 26"
    assert by[("chapter", "electricity", "relation")]["status"] == "changed"
    # action changed only for differing fields; equal row EL/25/2/EL/26/2 has none.
    assert by[("action", "EL/25/1", "text")]["old_value"] == "Old text"
    assert by[("action", "EL/25/1", "text")]["new_value"] == "New text"
    assert by[("action", "EL/25/1", "lead_body")]["status"] == "changed"
    assert not any(e["item"] == "EL/25/2" for e in out["entries"])
    assert by[("action", "EL/26/9", "text")]["status"] == "added"
    assert by[("action", "EL/25/3", "text")]["status"] == "removed"
    # target changed / added / removed, sorted sector+metric_key+year.
    assert by[("target", "wind:2030", "value")]["old_value"] == "9"
    assert by[("target", "wind:2030", "value")]["new_value"] == "10"
    assert by[("target", "new:2030", "metric")]["status"] == "added"
    assert by[("target", "gone:2030", "metric")]["status"] == "removed"
    # terms: alias wording with curated note + glossary definition diffs.
    alias = by[("term", "private-wires", "term")]
    assert (alias["old_value"], alias["new_value"]) == (
        "Private Wires", "privately owned electricity wires")
    assert alias["note"] == "new note"
    assert by[("term", "CAP", "definition")]["old_value"] == "old def"
    assert by[("term", "CAP", "definition")]["new_value"] == "new def"
    assert by[("term", "AAA", "definition")]["status"] == "removed"
    assert by[("term", "BBB", "definition")]["status"] == "added"


def test_build_changelog_missing_source_file_yields_empty_group():
    crosswalk = build_crosswalk(CROSSWALK_ENTRY, META, "3.8.0")
    out = build_changelog(
        from_doc="climate-action-plan-2025", to_doc="climate-action-plan-2026-2027",
        contract_version="3.8.0", crosswalk_entry=crosswalk)
    assert all(e["item_type"] == "chapter" for e in out["entries"])


def test_build_changelog_is_byte_identical_on_rebuild():
    crosswalk = build_crosswalk(CROSSWALK_ENTRY, META, "3.8.0")
    args = dict(from_doc="climate-action-plan-2025",
                to_doc="climate-action-plan-2026-2027", contract_version="3.8.0",
                crosswalk_entry=crosswalk)
    assert render_json(build_changelog(**args)) == render_json(build_changelog(**args))


def test_build_changelog_reports_a_reprint_due_date_change():
    crosswalk = build_crosswalk(CROSSWALK_ENTRY, META, "3.8.0")
    old_action = action("climate-action-plan-2024-annex-of-actions", "EL/24/3",
                        original_deadline_start="2024-07-01",
                        original_deadline_end="2024-09-30",
                        original_deadline_precision="quarter")
    records = {old_action["action_id"]: old_action}
    reprints = [{"action_id": old_action["action_id"],
                 "source_slug": "climate-action-plan-2025-annex-of-actions",
                 "stated_due_start": "2024-04-01", "stated_due_end": "2024-06-30",
                 "stated_due_precision": "quarter", "stated_due_label": "Q2 2024"}]
    out = build_changelog(
        from_doc="climate-action-plan-2025", to_doc="climate-action-plan-2026-2027",
        contract_version="3.8.0", crosswalk_entry=crosswalk,
        reprints=reprints, action_records=records)
    entry = next(e for e in out["entries"]
                 if e["item_type"] == "action" and e["item"] == "EL/24/3")
    assert entry["field"] == "original_due"
    assert (entry["old_value"], entry["new_value"], entry["status"]) == (
        "Q3 2024", "Q2 2024", "changed")


# --- action-register.json ------------------------------------------------

def register_actions():
    return [
        action("climate-action-plan-2023-annex-of-actions", "AG/23/1", "Old 23"),
        action("climate-action-plan-2024-annex-of-actions", "AG/24/2", "Old 24"),
        action("climate-action-plan-2024", "AG/24/3", "Plan-only 24"),
        action("climate-action-plan-2025-annex-of-actions", "AG/25/1", "Old 25"),
        action("climate-action-plan-2026-2027", "AG/26/1", "New 26",
               in_annex=False, chapter_slug="chapter-5-electricity"),
        action("other-plan-2026", "AG/26/2", "Transport excluded"),
    ]


def register_observations():
    return [
        {"action_id": "climate-action-plan-2025-annex-of-actions#AG/25/1",
         "report_slug": "report-a", "as_of": "2025-06-01", "status": "Delayed"},
        {"action_id": "climate-action-plan-2025-annex-of-actions#AG/25/1",
         "report_slug": "report-b", "as_of": "2026-07-29", "status": "Complete"},
        {"action_id": "climate-action-plan-2024-annex-of-actions#AG/24/2",
         "report_slug": "report-a", "as_of": "2025-06-01", "status": "Delayed"},
    ]


def build_test_register(**overrides):
    plan_actions = {
        "climate-action-plan-2025": {"actions": [
            {"action_id": "climate-action-plan-2025-annex-of-actions#AG/25/1",
             "chapter_slug": "chapter-15-agriculture"},
            {"action_id": "climate-action-plan-2025#AG/25/1",
             "chapter_slug": "chapter-15-agriculture"}]},
        "climate-action-plan-2024": {"actions": [
            {"action_id": "climate-action-plan-2024-annex-of-actions#AG/24/2",
             "chapter_slug": "chapter-9-agriculture"},
            {"action_id": "climate-action-plan-2024#AG/24/3",
             "chapter_slug": "chapter-9-agriculture"}]},
        "climate-action-plan-2026-2027": {"actions": [
            {"action_id": "climate-action-plan-2026-2027#AG/26/1",
             "chapter_slug": "chapter-5-electricity"}]},
    }
    kwargs = dict(
        actions=register_actions(), observations=register_observations(),
        relationships=[
            {"from_action_id": "climate-action-plan-2025-annex-of-actions#AG/25/1",
             "to_action_id": "climate-action-plan-2026-2027#AG/26/1",
             "relationship": "carried_forward_to", "family": "lineage",
             "method": "curated"},
            {"from_action_id": "climate-action-plan-2025-annex-of-actions#AG/25/1",
             "to_action_id": "climate-action-plan-2024-annex-of-actions#AG/24/2",
             "relationship": "shares_reference_with", "family": "reference",
             "method": "extracted"}],
        documents=DOCUMENTS, newest_doc="climate-action-plan-2026-2027",
        contract_version="3.8.0", dataset_version="3.4.0",
        plan_action_files=plan_actions, reviewed_without_successor=[],
        report_texts={}, stated_records=[], reprints=[],
        sector_prefixes={"AG"},
    )
    kwargs.update(overrides)
    return build_register(**kwargs)


def test_register_covers_every_cap_action_and_excludes_transport():
    reg = build_test_register()
    assert reg["newest_doc"] == "climate-action-plan-2026-2027"
    assert reg["dataset_version"] == "3.4.0"
    assert reg["series"] == "climate-action-plan"
    ids = [r["action_id"] for r in reg["actions"]]
    assert len(ids) == 5
    assert not any(i.startswith("other-plan") for i in ids)
    # newest edition first, then natural ID order per edition.
    assert [r["action_id"].split("#")[1] for r in reg["actions"]] == [
        "AG/26/1", "AG/25/1", "AG/24/2", "AG/24/3", "AG/23/1"]


def test_every_register_row_carries_the_fixed_fields():
    reg = build_test_register()
    assert list(reg) == ["series", "newest_doc", "contract_version", "dataset_version",
                         "counts", "unmatched_ids", "actions"]
    assert list(reg["actions"][0]) == [
        "action_id", "id", "plan_slug", "edition_year", "in_annex", "text", "lead",
        "chapter_slug", "plan_chapter_slug", "original_due", "stated_due",
        "latest_status", "latest_status_as_of", "latest_status_report",
        "status_timeline", "predecessors", "successors", "report_mentions",
        "reconciliation", "reviewed_without_successor"]
    assert reg["actions"][0]["in_annex"] is False
    assert reg["actions"][0]["edition_year"] == 2026


def test_latest_status_and_timeline_are_oldest_first_and_latest_wins():
    reg = build_test_register()
    row = next(r for r in reg["actions"] if r["id"] == "AG/25/1")
    assert (row["latest_status"], row["latest_status_as_of"], row["latest_status_report"]) == (
        "Complete", "2026-07-29", "report-b")
    assert [t["as_of"] for t in row["status_timeline"]] == ["2025-06-01", "2026-07-29"]
    assert row["successors"] == [{
        "action_id": "climate-action-plan-2026-2027#AG/26/1",
        "relationship": "carried_forward_to"}]
    # Reference-family edges never become successors/predecessors.
    other = next(r for r in reg["actions"] if r["id"] == "AG/24/2")
    assert other["predecessors"] == [] and other["successors"] == []


def test_two_observations_on_the_same_latest_date_fail_naming_action_and_reports():
    observations = register_observations() + [{
        "action_id": "climate-action-plan-2025-annex-of-actions#AG/25/1",
        "report_slug": "report-c", "as_of": "2026-07-29", "status": "Delayed"}]
    with pytest.raises(ValueError) as exc:
        build_test_register(observations=observations)
    message = str(exc.value)
    assert "AG/25/1" in message and "report-b" in message and "report-c" in message


def test_reconciliation_order_and_reviewed_no_successor_flag():
    # AG/25/1 is Complete (takes precedence over its successor), AG/26/1 has no
    # status, AG/24/2 open, AG/24/3 unreported; review AG/24/2? it is open.
    reviews = [{"action_id": "climate-action-plan-2024#AG/24/3",
                "reviewed_on": "2026-12-18", "evidence": "reviewed"}]
    reg = build_test_register(reviewed_without_successor=reviews)
    rec = {r["id"]: (r["reconciliation"], r["reviewed_without_successor"])
           for r in reg["actions"]}
    assert rec["AG/25/1"] == ("complete", False)
    assert rec["AG/24/2"] == ("open", False)
    assert rec["AG/24/3"] == ("reviewed-no-successor", True)
    assert rec["AG/26/1"] == ("unreported", False)
    assert reg["counts"] == {
        "complete": 1, "succeeded": 0, "reviewed-no-successor": 1,
        "open": 1, "unreported": 2}
    # Delayed + successor becomes succeeded when not Complete.
    obs = [o for o in register_observations()
           if not (o["action_id"].endswith("#AG/25/1") and o["status"] == "Complete")]
    reg2 = build_test_register(observations=obs)
    row = next(r for r in reg2["actions"] if r["id"] == "AG/25/1")
    assert row["reconciliation"] == "succeeded"


def test_plan_chapter_slug_comes_from_the_plan_actions_file_and_is_null_without_one():
    reg = build_test_register()
    rows = {r["id"]: r for r in reg["actions"]}
    assert rows["AG/25/1"]["plan_chapter_slug"] == "chapter-15-agriculture"
    assert rows["AG/24/2"]["plan_chapter_slug"] == "chapter-9-agriculture"
    assert rows["AG/23/1"]["plan_chapter_slug"] is None


def test_register_is_byte_identical_on_rebuild():
    assert render_json(build_test_register()) == render_json(build_test_register())


def test_citations_attach_to_rows_and_unmatched_ids_are_listed():
    text = ("See AG/25/1 and AG / 25/1 and AG/99/9; ignore XX/25/1 and TR/25/1.")
    actions = register_actions() + [
        action("climate-action-plan-2025-annex-of-actions", "AG/99/9", "Actually exists")]
    reg = build_test_register(
        actions=actions,
        report_texts={"climate-action-plan-2025-q4-progress-report": text})
    row = next(r for r in reg["actions"] if r["id"] == "AG/25/1")
    assert {m["report_slug"] for m in row["report_mentions"]} == {
        "climate-action-plan-2025-q4-progress-report"}
    assert {m["printed_form"] for m in row["report_mentions"]} == {
        "AG/25/1", "AG / 25/1"}
    # AG/99/9 exists, so it is not unmatched; non-ID tokens are ignored, and
    # citations never create observations or actions.
    assert reg["unmatched_ids"] == []
    assert len(reg["actions"]) == 6  # 5 CAP rows + AG/99/9; transport excluded
    assert all(not r["latest_status"] for r in reg["actions"]
               if r["id"] == "AG/99/9")


def test_unmatched_citation_is_listed_without_creating_an_action():
    reg = build_test_register(
        report_texts={"climate-action-plan-2025-q4-progress-report":
                      "Cites AG/25/1 and AG/99/9."})
    assert reg["unmatched_ids"] == [{
        "id": "AG/99/9", "printed_form": "AG/99/9",
        "report_slug": "climate-action-plan-2025-q4-progress-report"}]
    assert not any(r["id"] == "AG/99/9" for r in reg["actions"])


def test_plans_are_not_scanned_only_progress_reports():
    reg = build_test_register(report_texts={
        "climate-action-plan-2025": "Cites AG/99/9.",
        "climate-action-plan-2025-q4-progress-report": "Cites AG/25/1."})
    assert reg["unmatched_ids"] == []
    row = next(r for r in reg["actions"] if r["id"] == "AG/25/1")
    assert row["report_mentions"]


# --- build_series_files process -----------------------------------------

def test_process_writes_crosswalk_changelog_and_register_for_the_target(tmp_path):
    step_dir = tmp_path / "build_series_files"
    step_dir.mkdir()
    crosswalks = {"crosswalks": [CROSSWALK_ENTRY]}
    records = [{"doc_slug": "climate-action-plan-2026-2027", "publishable": True},
               {"doc_slug": "climate-action-plan-2025", "publishable": True}]
    resolved = {"actions": register_actions(),
                "observations": register_observations(), "reprints": []}
    results = step.process(
        records, {}, DOCUMENTS, crosswalks, resolved=resolved,
        stated={"stated_deadlines": []},
        relationships={"relationships": []}, reviews=[], action_files={},
        targets_by_doc={}, glossaries_by_doc={}, term_aliases_by_doc={},
        meta_by_doc=META, report_texts={}, step_dir=step_dir,
        contract_version="3.8.0", dataset_version="3.4.0")
    target = step_dir / "climate-action-plan-2026-2027"
    assert (target / "crosswalk.json").is_file()
    assert (target / "changelog.json").is_file()
    assert (target / "action-register.json").is_file()
    assert not (step_dir / "climate-action-plan-2025").exists()
    assert results[0]["doc_slug"] == "climate-action-plan-2026-2027"
    assert results[0]["files"] == ["action-register.json", "changelog.json",
                                   "crosswalk.json"]


def test_process_does_not_write_for_a_held_target(tmp_path):
    step_dir = tmp_path / "build_series_files"
    step_dir.mkdir()
    resolved = {"actions": [], "observations": [], "reprints": []}
    results = step.process(
        [{"doc_slug": "climate-action-plan-2026-2027", "publishable": True}],
        {"climate-action-plan-2026-2027": {"hold": "wait"}}, DOCUMENTS,
        {"crosswalks": [CROSSWALK_ENTRY]}, resolved=resolved,
        stated={"stated_deadlines": []}, relationships={"relationships": []},
        reviews=[], action_files={}, targets_by_doc={}, glossaries_by_doc={},
        term_aliases_by_doc={}, meta_by_doc=META, report_texts={}, step_dir=step_dir)
    assert not (step_dir / "climate-action-plan-2026-2027").exists()
    assert results[0]["status"] == "skipped" and results[0]["reason"] == "held"


def test_dry_run_writes_nothing(tmp_path):
    step_dir = tmp_path / "build_series_files"
    step_dir.mkdir()
    step.process([{"doc_slug": "climate-action-plan-2026-2027", "publishable": True}],
                 {}, DOCUMENTS, {"crosswalks": [CROSSWALK_ENTRY]},
                 resolved={"actions": [], "observations": [], "reprints": []},
                 stated={"stated_deadlines": []},
                 relationships={"relationships": []}, reviews=[], action_files={},
                 targets_by_doc={}, glossaries_by_doc={}, term_aliases_by_doc={},
                 meta_by_doc=META, report_texts={}, step_dir=step_dir, dry_run=True)
    assert list(step_dir.iterdir()) == []


def test_format_due_and_citation_extraction_helpers():
    assert format_due({"start": "2024-07-01", "end": "2024-09-30",
                       "precision": "quarter"}) == "Q3 2024"
    assert format_due({"start": "2024-01-01", "end": "2024-12-31",
                       "precision": "year"}) == "2024"
    assert format_due(None) is None
    assert extract_citations("See EL/23/10B and AG / 25 / 1 and ZZ/25/1", {"EL", "AG"}) == [
        ("EL/23/10B", "EL/23/10B"), ("AG/25/1", "AG / 25 / 1")]
