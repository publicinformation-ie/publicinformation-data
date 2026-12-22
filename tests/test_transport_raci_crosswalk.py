"""Tests for the stage anchor and crosswalk tables."""
import csv
import shutil
from collections import Counter
from pathlib import Path

import pytest

from src.lib.transport_raci import load_master
from src.lib.transport_raci.crosswalk import load_crosswalk, validate_crosswalk
from src.lib.transport_raci.model import MASTER_DIR

STAGE_IDS = {stage.stage_id for stage in load_master().stages}


def mutated(tmp_path: Path, table: str, change) -> list[str]:
    """Copy the master, rewrite one table through change(rows), return messages."""
    root = tmp_path / "master"
    shutil.copytree(MASTER_DIR, root)
    path = root / table
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header, rows = list(reader.fieldnames or []), list(reader)
    rows = change(rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return [str(e) for e in validate_crosswalk(load_crosswalk(root), STAGE_IDS)]


def edit(key: str, value: str, /, **cells):
    """Return a change that updates every row whose key column equals value."""
    def change(rows):
        hits = [row for row in rows if row[key] == value]
        assert hits
        for row in hits:
            row.update(cells)
        return rows
    return change


def test_committed_tables_are_valid():
    assert validate_crosswalk(load_crosswalk(), STAGE_IDS) == []


def test_seven_functions_and_twenty_placements():
    crosswalk = load_crosswalk()
    assert [f.function_id for f in crosswalk.functions] == [
        "policy", "planning", "funding", "regulation", "implementation",
        "operation-maintenance", "monitoring-evaluation"]
    assert set(crosswalk.placement_by_stage()) == STAGE_IDS
    assert Counter(p.status for p in crosswalk.placements) == {
        "confirmed": 9, "candidate": 10, "none": 1}
    assert crosswalk.placement_by_stage()["S5G"].function_id == ""


@pytest.mark.parametrize("change, expected", [
    (lambda rows: rows[1:], "stage_functions[S1]"),
    (lambda rows: rows + [dict(rows[0])], "stage_functions[S1]"),
    (edit("stage_id", "S7D", stage_id="S7d"), "stage_functions[S7d]"),
    (edit("stage_id", "S1", function_id="strategy"), "unknown function"),
    (edit("stage_id", "S1", status="settled"), "unknown status"),
    (edit("stage_id", "S4", reason=""), "reason"),
    (edit("stage_id", "S5G", reason=""), "reason"),
    (edit("stage_id", "S5G", function_id="policy"), "stage_functions[S5G]"),
    (edit("stage_id", "S1", source_ref=""), "source_ref"),
    (edit("stage_id", "S4", reason="See Decision 3."), "internal reference"),
])
def test_a_bad_placement_is_named(tmp_path, change, expected):
    errors = mutated(tmp_path, "stage_functions.csv", change)
    assert any(expected in error for error in errors), errors


def test_every_external_term_is_covered():
    crosswalk = load_crosswalk()
    assert Counter(t.framework_id for t in crosswalk.terms) == {
        "taf": 10, "nta-pag": 18, "oc4ids": 8, "lga-sch15": 8}
    assert len(crosswalk.links) == 73
    assert sum(link.comparison == "none" for link in crosswalk.links) == 5
    assert all(crosswalk.links_for(t.framework_id, t.term_id)
               for t in crosswalk.terms)


def test_stages_with_no_outside_term_are_known():
    linked = {link.stage_id for link in load_crosswalk().links if link.stage_id}
    assert STAGE_IDS - linked == {"S1", "S13a"}


@pytest.mark.parametrize("table, change, expected", [
    ("crosswalk_links.csv", lambda r: r + [dict(r[0])], "duplicate"),
    ("crosswalk_links.csv", edit("stage_id", "S7D", stage_id="S7d"), "unknown stage"),
    ("crosswalk_links.csv", edit("term_id", "ag1", term_id="ag9"), "unknown term"),
    ("crosswalk_links.csv", edit("term_id", "ag1", comparison="equal"), "unknown comparison"),
    ("crosswalk_links.csv", edit("term_id", "ag1", stage_id=""), "taf|ag1"),
    ("crosswalk_links.csv", edit("term_id", "item-5", stage_id="S9"), "lga-sch15|item-5"),
    ("crosswalk_links.csv", edit("term_id", "item-5", note=""), "note"),
    ("crosswalk_links.csv",
     lambda r: [x for x in r if x["term_id"] != "ag1"], "no crosswalk line"),
    ("crosswalk_links.csv",
     lambda r: r + [{"framework_id": "taf", "term_id": "ag1", "stage_id": "",
                     "comparison": "none", "note": "x"}], "alongside"),
    ("crosswalk_terms.csv", edit("term_id", "ag1", framework_id="tfa"), "unknown framework"),
    ("crosswalk_terms.csv", lambda r: r + [dict(r[0])], "duplicate"),
    ("crosswalk_frameworks.csv", edit("framework_id", "taf", edition=""), "edition"),
    ("crosswalk_frameworks.csv", edit("framework_id", "taf", url=""), "url"),
    ("crosswalk_frameworks.csv", edit("framework_id", "taf", checked_on="soon"), "checked_on"),
])
def test_a_bad_crosswalk_line_is_named(tmp_path, table, change, expected):
    errors = mutated(tmp_path, table, change)
    assert any(expected in error for error in errors), errors


def test_every_schedule_15_match_says_it_is_not_accountability():
    matched = [link for link in load_crosswalk().links
               if link.framework_id == "lga-sch15" and link.stage_id]
    assert len(matched) == 8
    for link in matched:
        assert "does not make the Chief Executive Accountable" in link.note, link


def test_a_framework_with_no_terms_is_named(tmp_path):
    errors = mutated(
        tmp_path, "crosswalk_frameworks.csv",
        lambda rows: rows + [dict(rows[0], framework_id="empty")])
    assert any("crosswalk_frameworks[empty]: framework has no terms" in e
               for e in errors), errors


def test_oc4ids_preparation_readings_are_labelled_as_ours():
    notes = {link.stage_id: link.note
             for link in load_crosswalk().links_for("oc4ids", "preparation")}
    for stage_id in ("S7a", "S7b", "S7c", "S8"):
        assert "This link is our reading." in notes[stage_id], stage_id
    assert not any(notes[stage_id] for stage_id in ("S3", "S5", "S6", "S9"))


@pytest.mark.parametrize("phase", ["phase-3", "phase-5"])
def test_nta_business_case_phases_link_to_the_funding_application(phase):
    links = {link.stage_id: link.comparison
             for link in load_crosswalk().links_for("nta-pag", phase)}
    assert links["S4"] == "overlaps" and links["S5"] == "overlaps"
