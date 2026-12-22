"""Tests for the published stage crosswalk."""
import csv
import json
from dataclasses import replace
from pathlib import Path

from src.lib.transport_raci import load_master
from src.lib.transport_raci.crosswalk import (
    CrosswalkLink, ExternalTerm, Framework, load_crosswalk)
from src.lib.transport_raci.crosswalk_publish import (
    CROSSWALK_FIELDS, crosswalk_json, crosswalk_markdown, crosswalk_rows)

LATEST = Path(__file__).resolve().parents[1] / "public/latest/transport-raci"
STAGES = load_master().stages


def section(text: str, heading: str) -> str:
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def row(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(f"| {start} |"))


def test_reader_finds_their_term_in_their_order():
    text = section(crosswalk_markdown(load_crosswalk(), STAGES),
                   "If you use the NTA Project Approval Guidelines")
    assert text.index("Phase 1: Scope") < text.index("Phase 7: Close-out") < text.index("Gateway 1")
    assert "S5G Gateway and acceptance decision" in row(text, "Gateway 5B")
    assert "March 2024" in text


def test_a_term_we_lack_says_so_with_a_reason():
    text = section(crosswalk_markdown(load_crosswalk(), STAGES),
                   "If you use the OC4IDS project status")
    line = row(text, "Decommissioning")
    assert "no equivalent" in line
    assert "no term for closing or disposing of an asset" in line


def test_schedule_15_does_not_claim_accountability():
    text = section(crosswalk_markdown(load_crosswalk(), STAGES),
                   "If you use the Local Government Act 2001, Schedule 15")
    assert "It does not show that the Chief Executive is Accountable" in text


def test_reverse_view_lists_every_stage_and_never_a_blank():
    crosswalk = load_crosswalk()
    text = section(crosswalk_markdown(crosswalk, STAGES), "From our stages to theirs")
    for stage in STAGES:
        line = row(text, f"{stage.stage_id} {stage.public_name}")
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        assert len(cells) == 1 + len(crosswalk.frameworks) and all(cells), line
    assert row(text, "S1 Policy and strategy").count("no equivalent") == 4


def test_a_new_framework_needs_rows_not_code():
    base = load_crosswalk()
    extra = replace(
        base,
        frameworks=[*base.frameworks, Framework(
            "demo", "Demo Method", "2026", "Demo", "https://example.org", "A demo.", "2026-12-22")],
        terms=[*base.terms, ExternalTerm("demo", "t1", "Build | run", "stage", "p. 1", 1)],
        links=[*base.links, CrosswalkLink("demo", "t1", "S10", "wider", "")])
    text = crosswalk_markdown(extra, STAGES)
    assert r"Build \| run" in section(text, "If you use the Demo Method")
    assert len(crosswalk_rows(extra, STAGES)) == 74


def test_published_forms_agree():
    with (LATEST / "stage-crosswalk.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    assert reader.fieldnames == CROSSWALK_FIELDS
    assert len(rows) == 73 and len({r["crosswalk_id"] for r in rows}) == 73
    gap = next(r for r in rows if r["term_id"] == "decommissioning")
    assert gap["crosswalk_id"] == "oc4ids.decommissioning~none"
    assert gap["comparison"] == "none" and gap["stage_id"] == "" and gap["note"]
    payload = json.loads((LATEST / "stage-crosswalk.json").read_text(encoding="utf-8"))
    assert payload == crosswalk_json(load_crosswalk(), STAGES, "0.17.0")
    links = [(f["framework_id"], t["term_id"], link["stage_id"] or "", link["comparison"])
             for f in payload["frameworks"] for t in f["terms"] for link in t["links"]]
    assert links == [(r["framework_id"], r["term_id"], r["stage_id"], r["comparison"])
                     for r in rows]


def test_the_crosswalk_is_linked_from_every_entry_point():
    public = LATEST.parents[1]
    for path in (LATEST / "README.md", LATEST / "llms.txt",
                 public / "vocabularies/transport-stage.md",
                 public / "ns/transport-stage/index.html"):
        assert "stage-crosswalk.md" in path.read_text(encoding="utf-8"), path
