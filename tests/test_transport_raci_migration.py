"""Tests for the one-off handoff migration."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scripts.migrate_transport_raci_handoff import (
    assign_l4_codes,
    main,
    near_duplicate_variants,
)
from src.lib.transport_raci import Variant, load_master, validate
from src.lib.transport_raci.model import Grouping, PUBLIC_TEXT_HEADER, TABLE_FIELDS

RESOLUTION_HEADER = TABLE_FIELDS["migration_resolutions"]

# The level 4 notation of every grouping in the committed master. A new or
# re-anchored grouping is a reviewed edit to this map.
L4_CODES = {
    "RT1": "04.5.1.1",
    "RT2": "04.5.1.2",
    "RT3": "04.5.1.3",
    "RT4": "04.5.1.4",
    "RT5": "04.5.1.5",
    "RT6": "04.5.1.6",
    "RT7": "04.5.1.7",
    "RT8": "04.5.1.8",
    "RT9": "04.5.1.9",
    "WT1": "04.5.2.1",
    "WT2": "04.5.2.2",
    "WT3": "04.5.2.3",
    "WT4": "04.5.2.4",
    "RL1": "04.5.3.1",
    "RL2": "04.5.3.2",
    "RL3": "04.5.3.3",
    "RL4": "04.5.3.4",
    "RL5": "04.5.3.5",
    "AT1": "04.5.4.1",
    "AT2": "04.5.4.2",
    "AT3": "04.5.4.3",
    "AT4": "04.5.4.4",
    "OT1": "04.5.5.1",
    "OT2": "04.5.5.2",
    "X1": "03.1.0.1",
    "X2": "05.3.0.1",
    "X3": "06.2.0.1",
    "X4": "06.4.0.1",
    "X5": "04.3.5.1",
    "X6": "09.6.0.1",
    "X7": "x-none",
}

REPO = Path(__file__).resolve().parent.parent
HANDOFF = REPO / "docs" / "handoff-l4-raci"
MASTER = REPO / "reference" / "transport-raci"
# Committed inputs and hand-written notes that the migration does not write.
NOT_WRITTEN = {"public_text.csv", "added_sources.csv", "plain_notes.csv",
               "migration_notes.md",
               "skill_mismatches.md", "benchmark.md", "gs_research.md",
               # Coverage research is hand-authored and lives beside the master.
               "coverage_gaps.csv", "coverage_research_README.md",
               "coverage_resolutions.csv", "coverage_wave0_triage.md",
               "coverage_research_wave1.md", "coverage_research_wave1_review.md",
               "coverage_research_wave1_redraft.md", "coverage_research_wave2.md", "coverage_research_wave3.md", "coverage_research_reopen.md", "coverage_open_items.md",
               "provision_index.csv", "coverage_research_external_bodies.md",
               "coverage_research_ports.md",
               "coverage_research_funder.md", "coverage_research_funder_review.md",
               "coverage_research_funder_retags.md",
               "coverage_research_siblings.md", "coverage_research_bus_stops.md",
               "coverage_research_competing.md",
               "handoff_funder_followup.md"}

FIXTURE = Path(__file__).parent / "fixtures" / "transport_raci" / "handoff"
REGISTER = FIXTURE / "register.md"
ASSIGNMENTS = FIXTURE / "assignments.csv"
SOURCES = FIXTURE / "sources.csv"
RESOLUTIONS = FIXTURE / "resolutions.csv"


def migrate(out: Path, resolutions: Path = RESOLUTIONS,
            public_text: Path | None = None,
            register: Path = REGISTER,
            corrections: Path | None = None,
            added_sources: Path | None = None,
            review_decisions: Path | None = None,
            assignments: Path = ASSIGNMENTS) -> int:
    argv = [
        "--register", str(register),
        "--assignments", str(assignments),
        "--sources", str(SOURCES),
        "--out", str(out),
        "--resolutions", str(resolutions),
        "--no-count-check",
    ]
    if public_text is not None:
        argv += ["--public-text", str(public_text)]
    if corrections is not None:
        argv += ["--corrections", str(corrections)]
    if added_sources is not None:
        argv += ["--added-sources", str(added_sources)]
    if review_decisions is not None:
        argv += ["--review-decisions", str(review_decisions)]
    return main(argv)


def write_corrections(path: Path, entries: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TABLE_FIELDS["corrections"], lineterminator="\n")
        writer.writeheader()
        for entry in entries:
            writer.writerow({"evidence_id": "", "source_ids": "",
                             "rationale": "", "ruled_by": "Test",
                             "date": "2026-11-28", **entry})
    return path


CORRECTION_ENTRY = {
    "table": "activities", "key": "T-01", "field": "definition",
    "original": "A test activity.", "corrected": "A corrected test activity.",
    "rationale": "A test correction.",
}


def write_public_text(path: Path, entries: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=PUBLIC_TEXT_HEADER, lineterminator="\n")
        writer.writeheader()
        for entry in entries:
            writer.writerow({"reviewed_by": "Test", "date": "2026-11-28",
                             **entry})
    return path


NOTE_ENTRY = {
    "table": "assignments", "key": "T-01.S2~test-variant-one",
    "field": "note", "original": "See F9", "public_text": "Not confirmed.",
}


def roles(master, assignment_id: str) -> list[tuple[str, str, str]]:
    return [
        (role.role, role.party_id, role.qualifier)
        for role in master.assignment_roles
        if role.assignment_id == assignment_id
    ]


def test_migration_maps_exact_values(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert migrate(out) == 0
    master = load_master(out)
    assert validate(master) == []
    assert [assignment.assignment_id for assignment in master.assignments] == [
        "T-01.S1", "T-01.S2~test-variant-one"]
    assert [variant.variant_id for variant in master.variants] == [
        "test-variant-one"]
    assert master.assignments[1].evidence_id == "source"
    assert master.assignments[0].evidence_id == "statute"
    assert sorted(roles(master, "T-01.S1")) == [
        ("A", "LA-CE", ""),
        ("C", "AT", "SRTS"),
        ("C", "DoE", ""),
        ("I", "TP", ""),
        ("R", "DA", "contractor"),
        ("R", "LA-CE", ""),
    ]
    assert len(master.assignment_sources) == 3
    errors = json.loads((out / "migration_errors.json").read_text())
    assert all(error["value"] != "DoE, AT (SRTS)" for error in errors)


def test_not_assessed_line_produces_nothing(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert migrate(out) == 0
    master = load_master(out)
    assert all("ignored" not in assignment.assignment_id
               for assignment in master.assignments)


def test_unmappable_party_is_logged_and_left_out(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert migrate(out) == 0
    master = load_master(out)
    assert all(role.party_id != "mystery bodies"
               for role in master.assignment_roles)
    errors = json.loads((out / "migration_errors.json").read_text())
    assert any(error["value"] == "mystery bodies" for error in errors)


def test_internal_note_is_flagged(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert migrate(out) == 0
    master = load_master(out)
    assignment = next(
        item for item in master.assignments
        if item.assignment_id == "T-01.S2~test-variant-one")
    assert assignment.public_note == ""
    errors = json.loads((out / "migration_errors.json").read_text())
    assert any("needs_public_note" in error["reason"] for error in errors)


def test_stale_ruling_fails(tmp_path: Path) -> None:
    resolutions = tmp_path / "resolutions.csv"
    with RESOLUTIONS.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows.append({"error_key": "NOPE|-|C|Nobody", "ruling": "DoE",
                 "ruled_by": "Test", "date": "2026-11-28",
                 "evidence_id": "", "source_ids": "", "rationale": ""})
    with resolutions.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=RESOLUTION_HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    out = tmp_path / "out"
    with pytest.raises(SystemExit):
        migrate(out, resolutions)
    assert not (out / "assignments.csv").exists()


def test_migration_is_byte_identical(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    assert migrate(first) == 0
    assert migrate(second) == 0
    names = sorted(path.name for path in first.iterdir())
    assert names == sorted(path.name for path in second.iterdir())
    for name in names:
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_public_text_entry_supplies_the_public_note(tmp_path: Path) -> None:
    public_text = write_public_text(tmp_path / "public_text.csv", [NOTE_ENTRY])
    out = tmp_path / "out"
    assert migrate(out, public_text=public_text) == 0
    master = load_master(out)
    assignment = next(
        item for item in master.assignments
        if item.assignment_id == "T-01.S2~test-variant-one")
    assert assignment.note == "See F9"
    assert assignment.public_note == "Not confirmed."
    errors = json.loads((out / "migration_errors.json").read_text())
    assert not [error for error in errors
                if "needs_public" in error["reason"]]


def test_note_without_internal_reference_is_published_unchanged(
        tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert migrate(out) == 0
    master = load_master(out)
    plain = next(item for item in master.assignments
                 if item.assignment_id == "T-01.S1")
    assert plain.public_note == plain.note == "Plain note"


@pytest.mark.parametrize("change", [
    {"original": "See F10"},                      # source text has changed
    {"key": "T-01.S9"},                           # no such assignment
    {"key": "T-01.S1", "original": "Plain note"},  # source has no reference
])
def test_stale_public_text_fails(tmp_path: Path, change) -> None:
    public_text = write_public_text(
        tmp_path / "public_text.csv", [{**NOTE_ENTRY, **change}])
    out = tmp_path / "out"
    with pytest.raises(SystemExit):
        migrate(out, public_text=public_text)
    assert not (out / "assignments.csv").exists()


def test_missing_public_text_for_prose_is_logged(tmp_path: Path) -> None:
    register = tmp_path / "register.md"
    register.write_text(
        REGISTER.read_text(encoding="utf-8").replace(
            "| A test activity. |", "| A test activity (Decision 3). |"),
        encoding="utf-8")
    out = tmp_path / "out"
    assert migrate(out, register=register) == 0
    master = load_master(out)
    activity = master.activities_by_id()["T-01"]
    assert activity.definition == "A test activity (Decision 3)."
    assert activity.public_definition == ""
    assert activity.public_name == activity.name
    errors = json.loads((out / "migration_errors.json").read_text())
    assert any(error["row_id"] == "T-01"
               and error["column"] == "activities.definition"
               and "needs_public_text" in error["reason"] for error in errors)


def test_public_text_entry_supplies_public_prose(tmp_path: Path) -> None:
    register = tmp_path / "register.md"
    register.write_text(
        REGISTER.read_text(encoding="utf-8").replace(
            "| A test activity. |", "| A test activity (Decision 3). |"),
        encoding="utf-8")
    public_text = write_public_text(tmp_path / "public_text.csv", [{
        "table": "activities", "key": "T-01", "field": "definition",
        "original": "A test activity (Decision 3).",
        "public_text": "A test activity.",
    }])
    out = tmp_path / "out"
    assert migrate(out, register=register, public_text=public_text) == 0
    activity = load_master(out).activities_by_id()["T-01"]
    assert activity.definition == "A test activity (Decision 3)."
    assert activity.public_definition == "A test activity."


def test_near_duplicate_variants_are_detected() -> None:
    labels = [
        "NTA-delivered (BusConnects, GDA)", "Royal Canal Greenway",
        "NTA-delivered (BusConnects)", "s.38 route", "s.38 trial",
        "Royal Canal Greenway (Waterways Ireland land)", "LA scheme",
        "LA scheme, NTA-funded (e.g. SRTS, Active Travel)",
    ]
    variants = [Variant(label, label, "") for label in labels]
    assert near_duplicate_variants(variants) == [
        ("NTA-delivered (BusConnects)", "NTA-delivered (BusConnects, GDA)"),
        ("Royal Canal Greenway",
         "Royal Canal Greenway (Waterways Ireland land)"),
    ]
    assert near_duplicate_variants(list(reversed(variants))) == \
        near_duplicate_variants(variants)


@pytest.mark.skipif(not HANDOFF.is_dir(),
                    reason="the handoff is gitignored and absent in CI")
def test_rerun_reproduces_the_committed_master(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main([
        "--register", str(HANDOFF / "L4_Activity_Register_v0.4.md"),
        "--assignments", str(HANDOFF / "L4_RACI_Assignments_v0.1.csv"),
        "--sources", str(HANDOFF / "L4_Sources.csv"),
        "--out", str(out),
        "--resolutions", str(MASTER / "migration_resolutions.csv"),
        "--public-text", str(MASTER / "public_text.csv"),
        "--corrections", str(MASTER / "corrections.csv"),
        "--plain-notes", str(MASTER / "plain_notes.csv"),
        "--added-sources", str(MASTER / "added_sources.csv"),
        "--review-decisions", str(MASTER / "review_decisions.csv"),
    ]) == 0
    written = {path.name for path in out.iterdir()}
    committed = {path.name for path in MASTER.iterdir() if path.is_file()}
    assert committed - NOT_WRITTEN == written
    with (out / "groupings.csv").open(newline="") as handle:
        migrated_codes = {row["grouping_id"]: row["l4_code"]
                          for row in csv.DictReader(handle)}
    assert migrated_codes == L4_CODES
    # Coverage research adds sources and assignment lines after the one-off
    # migration. Compare only the rows the migration owns.
    with (MASTER / "coverage_resolutions.csv").open(newline="") as f:
        coverage_ids = {
            row["error_key"].split("|")[0] for row in csv.DictReader(f)
            if "." in row["error_key"]
            and row["ruling"] in {"ASSIGNED", "NO_ROLE"}}
    for name in sorted(written):
        if name in {"sources.csv", "assignments.csv", "assignment_roles.csv",
                    "assignment_sources.csv", "variants.csv"}:
            with (MASTER / name).open(newline="") as f:
                committed_rows = [row for row in csv.DictReader(f)
                                  if (row.get("source_id", "").startswith(("W0-", "W1S-", "W2S-", "W3S-", "W6S-", "W7S-", "W8S-", "W9S-", "W10S-", "W11S-", "W12S-", "REO-"))
                                      or row.get("variant_id") in {"passenger-operators", "haulage-operators", "tii-works", "national-freight-policy", "development-plan", "green-schools-delivery", "la-delivered-bus-priority"}
                                      or row.get("assignment_id", "").split("~")[0] in coverage_ids) is False]
            with (out / name).open(newline="") as f:
                written_rows = list(csv.DictReader(f))
            assert committed_rows == written_rows, name
        elif name == "parties.csv":
            # The party table is hand-extended after the migration when a ruled
            # line needs a body the handoff did not supply. Every party the
            # handoff supplies must still be present.
            with (out / name).open(newline="") as f:
                migrated_parties = {row["party_id"] for row in csv.DictReader(f)}
            with (MASTER / name).open(newline="") as f:
                committed_parties = {row["party_id"] for row in csv.DictReader(f)}
            assert migrated_parties <= committed_parties, name
        else:
            assert (out / name).read_bytes() == (MASTER / name).read_bytes(), name


def test_correction_is_applied_and_written_back(tmp_path: Path) -> None:
    corrections = write_corrections(
        tmp_path / "corrections.csv", [CORRECTION_ENTRY])
    out = tmp_path / "out"
    assert migrate(out, corrections=corrections) == 0
    activity = load_master(out).activities_by_id()["T-01"]
    assert activity.definition == "A corrected test activity."
    assert activity.public_definition == "A corrected test activity."
    written = list(csv.DictReader(
        (out / "corrections.csv").open(encoding="utf-8", newline="")))
    assert written == [{**CORRECTION_ENTRY, "evidence_id": "", "source_ids": "",
                        "ruled_by": "Test", "date": "2026-11-28"}]


@pytest.mark.parametrize("change", [
    {"original": "A different activity."},   # the source text has changed
    {"key": "T-09"},                          # no such activity
    {"table": "assignments", "key": "T-01.S1",
     "field": "public_note"},                 # not a correctable field
])
def test_stale_correction_fails(tmp_path: Path, change) -> None:
    corrections = write_corrections(
        tmp_path / "corrections.csv", [{**CORRECTION_ENTRY, **change}])
    out = tmp_path / "out"
    with pytest.raises((SystemExit, ValueError)):
        migrate(out, corrections=corrections)
    assert not (out / "activities.csv").exists()


def test_review_decision_clears_the_item_but_is_kept(tmp_path: Path) -> None:
    assignments = tmp_path / "assignments.csv"
    assignments.write_text(
        ASSIGNMENTS.read_text(encoding="utf-8").rstrip("\n") +
        "\nT-01.S2,T-01,Test activity,S2,Test variant (two),LA-CE,LA-CE,,,"
        "Source,S1,2,Plain note\n",
        encoding="utf-8")
    decisions = tmp_path / "review_decisions.csv"
    with decisions.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TABLE_FIELDS["review_decisions"],
            lineterminator="\n")
        writer.writeheader()
        writer.writerow({
            "error_key": "|-|Variant|Test variant (one) | Test variant (two)",
            "decision": "kept separate",
            "rationale": "A test reason.", "ruled_by": "Test",
            "date": "2026-11-28"})
    out = tmp_path / "out"
    assert migrate(out, assignments=assignments,
                   review_decisions=decisions) == 0
    master = load_master(out)
    assert [item.decision for item in master.review_decisions] == [
        "kept separate"]
    errors = json.loads((out / "migration_errors.json").read_text())
    assert not [error for error in errors if error["column"] == "Variant"]
    written = list(csv.DictReader(
        (out / "review_decisions.csv").open(encoding="utf-8", newline="")))
    assert written[0]["decision"] == "kept separate"


def test_stale_review_decision_fails(tmp_path: Path) -> None:
    decisions = tmp_path / "review_decisions.csv"
    with decisions.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TABLE_FIELDS["review_decisions"],
            lineterminator="\n")
        writer.writeheader()
        writer.writerow({
            "error_key": "|-|Variant|Not | A pair",
            "decision": "kept separate", "rationale": "A test reason.",
            "ruled_by": "Test", "date": "2026-11-28"})
    out = tmp_path / "out"
    with pytest.raises(SystemExit):
        migrate(out, review_decisions=decisions)
    assert not (out / "assignments.csv").exists()


def test_review_decision_may_not_clear_a_role_error(tmp_path: Path) -> None:
    decisions = tmp_path / "review_decisions.csv"
    with decisions.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TABLE_FIELDS["review_decisions"],
            lineterminator="\n")
        writer.writeheader()
        writer.writerow({
            "error_key": "T-01.S2|Test variant (one)|C|mystery bodies",
            "decision": "accept", "rationale": "A test reason.",
            "ruled_by": "Test", "date": "2026-11-28"})
    out = tmp_path / "out"
    with pytest.raises(ValueError):
        migrate(out, review_decisions=decisions)


def test_version_marker_needs_public_text(tmp_path: Path) -> None:
    register = tmp_path / "register.md"
    register.write_text(
        REGISTER.read_text(encoding="utf-8").replace(
            "| Department of Education | DoE |",
            "| Department of Education (v0.4) | DoE |"),
        encoding="utf-8")
    out = tmp_path / "out"
    assert migrate(out, register=register) == 0
    party = load_master(out).parties_by_id()["DoE"]
    assert party.name == "Department of Education (v0.4)"
    assert party.public_name == ""
    errors = json.loads((out / "migration_errors.json").read_text())
    assert any(error["row_id"] == "DoE" and error["column"] == "parties.name"
               and "needs_public_text" in error["reason"] for error in errors)


# --- Level 4 notation -------------------------------------------------------


def test_level_4_codes_follow_the_anchor_in_natural_order() -> None:
    groupings = [
        Grouping("RT10", "Ten", "04.5.1", "confirmed", "active", ""),
        Grouping("RT2", "Two", "04.5.1", "confirmed", "active", ""),
        Grouping("X7", "None", "", "", "active", ""),
    ]
    codes = {g.grouping_id: g.l4_code for g in assign_l4_codes(groupings)}
    assert codes == {"RT2": "04.5.1.1", "RT10": "04.5.1.2", "X7": "x-none"}


def test_a_division_anchor_fails_the_migration() -> None:
    with pytest.raises(ValueError, match="not a COFOG class"):
        assign_l4_codes(
            [Grouping("X6", "Education", "09", "candidate", "active", "")])


def test_two_unanchored_groupings_fail_the_migration() -> None:
    with pytest.raises(ValueError, match="more than one grouping"):
        assign_l4_codes([
            Grouping("X6", "A", "", "", "active", ""),
            Grouping("X7", "B", "", "", "active", ""),
        ])
