import json
from pathlib import Path

import pytest

import legacy_successor_candidates as script


def _register(open_rows):
    return {"series": "climate-action-plan", "newest_doc": "plan-2026",
            "actions": open_rows}


def _open(id_, chapter_slug, text="Do a thing in electricity", **kw):
    return {"action_id": f"plan-2025-annex#{id_}", "id": id_, "plan_slug": "plan-2025-annex",
            "edition_year": 2025, "plan_chapter_slug": chapter_slug,
            "chapter_slug": "annex-chapter", "text": text,
            "reconciliation": "open", **kw}


def _newer(id_, chapter, text):
    return {"action_id": f"plan-2026#{id_}", "id": id_, "chapter_slug": chapter,
            "text": text}


CROSSWALK = {"from_doc": "plan-2025", "to_doc": "plan-2026", "mappings": [
    {"from_chapter_slug": "chapter-5-electricity", "to_chapter_slug": "chapter-5-electricity",
     "chapter_key": "electricity", "relation": "carried", "reason": None, "note": ""}]}


def test_candidates_are_limited_to_crosswalk_mapped_chapters():
    report = script.build_report(
        _register([_open("EL/25/1", "chapter-5-electricity",
                         "Increase renewable electricity generation")]),
        CROSSWALK,
        {"actions": [
            _newer("EL/26/1", "chapter-5-electricity", "Increase renewable electricity generation"),
            _newer("TR/26/1", "chapter-6-transport", "Increase renewable electricity generation")]})
    ids = [c["id"] for c in report["rows"][0]["candidates"]]
    assert ids == ["EL/26/1"]
    assert "TR/26/1" not in ids


def test_explicit_in_addition_to_citation_is_flagged_complements():
    report = script.build_report(
        _register([_open("AG/24/26", "chapter-5-electricity", "Carbon farming register",
                         plan_slug="plan-2024-annex")]),
        CROSSWALK,
        {"actions": [
            _newer("AG/26/3", "chapter-5-electricity",
                   "In addition to action AG/24/26, support carbon farming."),
            _newer("AG/26/4", "chapter-5-electricity", "Something unrelated entirely")]})
    candidates = report["rows"][0]["candidates"]
    assert candidates[0]["id"] == "AG/26/3"
    assert candidates[0]["relationship"] == "complements"
    assert "In addition to action AG/24/26" in candidates[0]["evidence"]


def test_output_is_deterministic():
    reg = _register([_open("EL/25/1", "chapter-5-electricity")])
    actions = {"actions": [_newer("EL/26/1", "chapter-5-electricity", "Do a thing"),
                           _newer("EL/26/2", "chapter-5-electricity", "Do another thing")]}
    first = script.render_markdown(script.build_report(reg, CROSSWALK, actions))
    second = script.render_markdown(script.build_report(reg, CROSSWALK, actions))
    assert first == second


def test_at_most_three_candidates_per_open_row():
    actions = {"actions": [
        _newer(f"EL/26/{i}", "chapter-5-electricity", f"Do a thing variant {i}")
        for i in range(1, 7)]}
    report = script.build_report(
        _register([_open("EL/25/1", "chapter-5-electricity")]), CROSSWALK, actions)
    assert len(report["rows"][0]["candidates"]) == 3


def test_script_refuses_to_write_under_public(tmp_path):
    with pytest.raises(SystemExit, match="public"):
        script.main(["--output", str(Path(__file__).parents[1] / "public" / "x.md")])


def test_script_writes_a_report_without_touching_public(tmp_path):
    public = Path(__file__).parents[1] / "public"
    before = {p: p.stat().st_mtime_ns for p in public.glob("documents/index.json")}
    register = tmp_path / "register.json"
    crosswalk = tmp_path / "crosswalk.json"
    actions = tmp_path / "actions.json"
    out = tmp_path / "report.md"
    register.write_text(json.dumps(_register([_open("EL/25/1", "chapter-5-electricity")])))
    crosswalk.write_text(json.dumps(CROSSWALK))
    actions.write_text(json.dumps({"actions": [
        _newer("EL/26/1", "chapter-5-electricity", "Do a thing")]}))
    assert script.main(["--register", str(register), "--crosswalk", str(crosswalk),
                        "--newer-actions", str(actions), "--output", str(out)]) == 0
    text = out.read_text()
    assert "EL/25/1" in text and "EL/26/1" in text
    assert {p: p.stat().st_mtime_ns for p in public.glob("documents/index.json")} == before
