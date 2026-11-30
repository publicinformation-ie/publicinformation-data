"""Tests for the transport RACI public-note rewrite check."""
from __future__ import annotations

import csv
from pathlib import Path

from scripts import check_transport_raci_public_notes as checker

OLD = "s.204 / s.206 LGA 2001 (reserved, MD members); see S66 and RT-39.S3"


def test_a_rewrite_that_keeps_every_citation_passes() -> None:
    new = ("The council makes the rules under s.204 and s.206 of the "
           "LGA 2001. The members of the municipal district decide. "
           "Sources: S66, and see RT-39.S3.")
    assert checker.note_problems(OLD, new) == []


def test_a_dropped_section_number_is_named() -> None:
    new = ("The council makes the rules under s.204 of the LGA 2001. "
           "Sources: S66, and see RT-39.S3.")
    assert checker.note_problems(OLD, new) == [
        "missing citation token '206'", "missing citation token 's.206'"]


def test_style_rules_and_banned_terms_are_reported() -> None:
    old = "s.13 RTA 1994"
    problems = checker.note_problems(
        old, "The council manages it under s.13 of the RTA 1994; see below — ok")
    assert "contains a semicolon" in problems
    assert "contains an em-dash" in problems
    assert "banned term 'manages'" in problems


def test_a_banned_term_the_original_uses_is_kept() -> None:
    old = "TII makes the bye-laws for national managed roads under s.9A."
    new = "TII makes the bye-laws for national managed roads under s.9A."
    assert checker.note_problems(old + " x", new) == []


def test_taking_in_charge_is_not_a_banned_term() -> None:
    assert checker.note_problems(
        "s.180 PDA 2000", "Roads are taken in charge of the council under "
        "s.180 of the PDA 2000.") == []


def write(path: Path, notes: dict[str, str]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["assignment_id", "public_note"])
        writer.writerows(notes.items())
    return path


def test_main_checks_changed_notes_only(tmp_path: Path) -> None:
    baseline = write(tmp_path / "old.csv", {"A": "s.38(3) RTA 1994; x",
                                            "B": "kept; as is"})
    master = write(tmp_path / "new.csv", {"A": "Under s.38 of the RTA 1994.",
                                          "B": "kept; as is"})
    assert checker.check(baseline, master) == ["A: missing citation token 's.38(3)'"]
    assert checker.main(["--baseline", str(baseline),
                         "--master", str(master)]) == 1


def test_the_committed_master_passes() -> None:
    assert checker.main([]) == 0
