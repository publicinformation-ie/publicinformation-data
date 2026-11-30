#!/usr/bin/env python3
"""Check rewritten transport RACI public notes against a baseline release.

A plain-English rewrite of an assignment's ``public_note`` must not lose a
legal fact. For every note that differs from the baseline, this script checks
that each citation token in the baseline note is still present in the new
note, and that the new note follows the house rules for public copy (no
semicolon, no em-dash, no banned term from the transport-governance
vocabulary). Unchanged notes are not checked.

Citation tokens are: section, article, regulation and Part references
(``s.38(3)``, ``ss.38``, ``art. 5``, ``Part 8``, ``Section 95(3)(b)``,
``S.I. No. 601``), Act abbreviations with their year (``LGA 2001``), public
source IDs (``S66``), row and assignment IDs (``RT-39.S3``) and every number.

Usage:
    uv run python scripts/check_transport_raci_public_notes.py \
        [--baseline public/v0.13.1/transport-raci/assignments.csv] \
        [--master reference/transport-raci/assignments.csv]

Exits 1 and lists each assignment and problem when a check fails.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BASELINE = REPO / "public" / "v0.13.1" / "transport-raci" / "assignments.csv"
MASTER = REPO / "reference" / "transport-raci" / "assignments.csv"

CITATION_PATTERNS = [
    # s.38(3), ss.38, art. 5, reg.3, Part 8, Section 95(3)(b), Article 12
    re.compile(r"\b(?:ss?|arts?|regs?|para|Part|Section|Article|Schedule)"
               r"\.?\s?\d+[A-Z]?(?:\(\w+\))*"),
    re.compile(r"\bS\.I\. No\. ?\d+(?: of \d{4})?"),
    # LGA 2001, PDA 2024, RTTA 2006
    re.compile(r"\b[A-Z][A-Za-z]{1,5}A \d{4}\b"),
    # Row and assignment IDs: RT-39.S3, X-02.S14
    re.compile(r"\b[A-Z]{1,2}-\d+\.S\w+"),
    # Public source IDs: S66
    re.compile(r"\bS\d+\b"),
    # Any number, including 5,000 and 2.5
    re.compile(r"\d+(?:[.,]\d+)*"),
]

BANNED = re.compile(
    r"\b(?:manages|managed|managing|oversees|oversaw|oversight|handles|"
    r"handled|owns|owned|owner|looks after)\b"
    r"|(?<!taking )(?<!taken )\bin charge of\b",
    re.IGNORECASE)


def citation_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for pattern in CITATION_PATTERNS:
        tokens.update(match.group(0) for match in pattern.finditer(text))
    return tokens


def note_problems(old: str, new: str) -> list[str]:
    """Problems with ``new`` as a rewrite of ``old``; empty when it passes."""
    problems = []
    if not new.strip() and old.strip():
        return ["note is empty"]
    present = citation_tokens(new)
    for token in sorted(citation_tokens(old) - present):
        if token not in new:
            problems.append(f"missing citation token {token!r}")
    if ";" in new:
        problems.append("contains a semicolon")
    if "—" in new:
        problems.append("contains an em-dash")
    # A rewrite must not introduce a banned term. One the original already
    # uses is kept: it can be a proper name ("National Oversight and Audit
    # Commission"), a title, a defined term ("national managed roads") or
    # literal ownership ("site owner"), and changing it would change a fact.
    kept = {match.group(0).lower() for match in BANNED.finditer(old)}
    for match in BANNED.finditer(new):
        if match.group(0).lower() not in kept:
            problems.append(f"banned term {match.group(0)!r}")
    return problems


def read_notes(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["assignment_id"]: row["public_note"]
                for row in csv.DictReader(handle)}


def check(baseline: Path, master: Path) -> list[str]:
    old_notes = read_notes(baseline)
    errors = []
    for assignment_id, new in read_notes(master).items():
        old = old_notes.get(assignment_id)
        if old is None or old == new:
            continue
        errors += [f"{assignment_id}: {problem}"
                   for problem in note_problems(old, new)]
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check rewritten transport RACI public notes.")
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--master", type=Path, default=MASTER)
    args = parser.parse_args(argv)
    errors = check(args.baseline, args.master)
    for error in errors:
        print(error)
    old_notes = read_notes(args.baseline)
    changed = sum(1 for key, value in read_notes(args.master).items()
                  if old_notes.get(key, value) != value)
    print(f"{changed} changed notes, {len(errors)} problems", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
