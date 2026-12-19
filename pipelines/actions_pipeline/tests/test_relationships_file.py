import pytest

from relationships import VOCABULARY, InvalidRelationshipFile, load_relationships

KNOWN = {"plan-a#1", "plan-a#2", "plan-b#7"}


def write(tmp_path, body):
    path = tmp_path / "action_relationships.yml"
    path.write_text(body, encoding="utf-8")
    return path


def test_the_vocabulary_declares_a_family_for_every_term():
    assert VOCABULARY == {
        "renumbered_as": "lineage", "supersedes": "lineage",
        "split_into": "lineage", "merged_into": "lineage",
        "carried_forward_to": "lineage",
        "complements": "reference", "references": "reference",
        "shares_reference_with": "reference", "reported_under": "reference",
        "part_of": "structure"}


def test_reported_under_is_a_reference_term_not_lineage():
    assert VOCABULARY["reported_under"] == "reference"
    assert "reported_under" not in {
        term for term, family in VOCABULARY.items() if family == "lineage"}


def test_an_empty_file_is_valid():
    assert load_relationships(None, KNOWN) == []


def test_an_empty_relationships_list_is_valid(tmp_path):
    assert load_relationships(write(tmp_path, "relationships: []\n"), KNOWN) == []


def test_a_valid_edge_is_loaded_with_its_family_denormalised(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-a#1
    to: plan-b#7
    relationship: carried_forward_to
    evidence: "Action 1 is carried forward as action 7."
""")
    edge = load_relationships(path, KNOWN)[0]
    assert edge["from_action_id"] == "plan-a#1"
    assert edge["to_action_id"] == "plan-b#7"
    assert edge["family"] == "lineage"
    assert edge["method"] == "curated"
    assert edge["to_plan_hint"] == "plan-b"
    assert edge["to_action_number"] == "7"


def test_an_external_target_needs_no_resolvable_endpoint(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-a#1
    to_plan_hint: CAP
    to_action_number: "233"
    external: true
    relationship: complements
    evidence: "Complements CAP action 233."
""")
    edge = load_relationships(path, KNOWN)[0]
    assert edge["to_action_id"] is None
    assert edge["to_plan_hint"] == "CAP"


def test_an_unresolvable_non_external_endpoint_is_fatal(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-a#1
    to: plan-z#99
    relationship: supersedes
    evidence: "x"
""")
    with pytest.raises(InvalidRelationshipFile, match="plan-z#99"):
        load_relationships(path, KNOWN)


def test_an_unresolvable_source_endpoint_is_fatal(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-z#99
    to: plan-a#1
    relationship: supersedes
    evidence: "x"
""")
    with pytest.raises(InvalidRelationshipFile, match="plan-z#99"):
        load_relationships(path, KNOWN)


def test_an_unknown_relationship_term_is_fatal(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-a#1
    to: plan-a#2
    relationship: sort_of_relates_to
    evidence: "x"
""")
    with pytest.raises(InvalidRelationshipFile, match="sort_of_relates_to"):
        load_relationships(path, KNOWN)


def test_a_self_edge_is_fatal(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-a#1
    to: plan-a#1
    relationship: supersedes
    evidence: "x"
""")
    with pytest.raises(InvalidRelationshipFile, match="self"):
        load_relationships(path, KNOWN)


def test_a_duplicate_triple_is_fatal(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-a#1
    to: plan-a#2
    relationship: supersedes
    evidence: "x"
  - from: plan-a#1
    to: plan-a#2
    relationship: supersedes
    evidence: "y"
""")
    with pytest.raises(InvalidRelationshipFile, match="duplicate"):
        load_relationships(path, KNOWN)


def test_the_same_pair_may_carry_two_different_relationships(tmp_path):
    path = write(tmp_path, """relationships:
  - from: plan-a#1
    to: plan-a#2
    relationship: supersedes
    evidence: "x"
  - from: plan-a#1
    to: plan-a#2
    relationship: complements
    evidence: "y"
""")
    assert len(load_relationships(path, KNOWN)) == 2


def test_malformed_yaml_is_fatal(tmp_path):
    with pytest.raises(InvalidRelationshipFile):
        load_relationships(write(tmp_path, "relationships: [oops\n"), KNOWN)


def _shipped_raw():
    import yaml
    from pathlib import Path
    return yaml.safe_load((Path(__file__).parents[1] / "action_relationships.yml")
                          .read_text(encoding="utf-8")) or {}


def _shipped_known_ids():
    """Every action id named by the shipped file itself (for its parse test)."""
    raw = _shipped_raw()
    known = set()
    for entry in raw.get("relationships") or []:
        if entry.get("from"):
            known.add(entry["from"])
        if entry.get("to"):
            known.add(entry["to"])
    for entry in raw.get("reviewed_without_successor") or []:
        known.add(entry["action_id"])
    for entry in raw.get("reviewed_candidates") or []:
        known.add(entry["action_id"])
    return known


def _shipped_candidate_pairs():
    return {(entry["action_id"], entry["report_slug"])
            for entry in _shipped_raw().get("reviewed_candidates") or []}


def test_the_shipped_file_parses_against_an_empty_corpus():
    """The committed file must always load — it is a process-fatal input."""
    from pathlib import Path
    from relationships import load_relationship_file
    shipped = Path(__file__).parents[1] / "action_relationships.yml"
    known = _shipped_known_ids()
    relationships = load_relationships(shipped, known)
    assert relationships
    assert all(e["relationship"] in VOCABULARY for e in relationships)
    loaded = load_relationship_file(shipped, known,
                                    candidates=_shipped_candidate_pairs())
    assert loaded["relationships"] == relationships


def test_the_shipped_curated_file_carries_lu_25_1_with_evidence():
    from relationships import RELATIONSHIPS_PATH
    cap23 = "climate-action-plan-2023-annex-of-actions#LU/25/1"
    cap25 = "climate-action-plan-2025-annex-of-actions#LU/25/1"
    edges = load_relationships(RELATIONSHIPS_PATH, _shipped_known_ids())
    (edge,) = [e for e in edges if e["from_action_id"] == cap23]
    assert (edge["to_action_id"], edge["relationship"], edge["family"], edge["method"]) == (
        cap25, "carried_forward_to", "lineage", "curated")
    assert "Land Use Review" in edge["evidence"]


def test_the_shipped_file_covers_the_legacy_curation_in_full():
    from relationships import RELATIONSHIPS_PATH, load_relationship_file
    loaded = load_relationship_file(RELATIONSHIPS_PATH, _shipped_known_ids(),
                                    candidates=_shipped_candidate_pairs())
    assert len(loaded["relationships"]) == 28
    assert len(loaded["late_relationships"]) == 2
    assert len(loaded["reviewed_without_successor"]) == 50
    assert all(e["evidence"] for e in loaded["relationships"])
    assert all(r["evidence"] and r["reviewed_on"] for r in loaded["reviewed_without_successor"])


def test_the_shipped_file_records_eleven_reviewed_candidates():
    from relationships import RELATIONSHIPS_PATH, load_relationship_file
    loaded = load_relationship_file(RELATIONSHIPS_PATH, _shipped_known_ids(),
                                    candidates=_shipped_candidate_pairs())
    entries = loaded["reviewed_candidates"]
    assert len(entries) == 11
    assert {(e["action_id"], e["report_slug"], e["disposition"], e["reviewed_on"])
            for e in entries} == {
        ("climate-action-plan-2023-annex-of-actions#GV/23/8",
         "climate-action-plan-2024-q1-q2-progress-report", "curated_edge", "2026-12-18"),
        ("climate-action-plan-2023-annex-of-actions#TR/23/46",
         "climate-action-plan-2025-q1-progress-report", "curated_edge", "2026-12-18"),
        ("climate-action-plan-2024-annex-of-actions#TR/24/22",
         "climate-action-plan-2026-q1-q2-legacy-progress-report", "curated_edge", "2026-12-18"),
        ("climate-action-plan-2024-annex-of-actions#TR/24/25",
         "climate-action-plan-2026-q1-q2-legacy-progress-report", "curated_edge", "2026-12-18"),
        ("climate-action-plan-2025-annex-of-actions#TR/25/3",
         "climate-action-plan-2025-q4-progress-report", "no_successor", "2026-12-18"),
        ("climate-action-plan-2025-annex-of-actions#TR/25/3",
         "climate-action-plan-2026-q1-q2-legacy-progress-report", "no_successor", "2026-12-18"),
        ("climate-action-plan-2023-annex-of-actions#EN/23/6",
         "climate-action-plan-2024-q1-q2-progress-report", "curated_edge", "2026-12-19"),
        ("sustainable-mobility-policy-action-plan-2022-2025#87",
         "sustainable-mobility-policy-action-plan-2022-2025-final-progress-report",
         "curated_edge", "2026-12-19"),
        ("climate-action-plan-2023-annex-of-actions#CZ/23/5",
         "climate-action-plan-2023-q4-progress-report", "dismissed", "2026-12-19"),
        ("climate-action-plan-2023-annex-of-actions#LU/23/20/A",
         "climate-action-plan-2023-q4-progress-report", "dismissed", "2026-12-19"),
        ("climate-action-plan-2023-annex-of-actions#AG/23/23",
         "climate-action-plan-2024-q1-q2-progress-report", "dismissed", "2026-12-19"),
    }
    assert all(e["reason"] for e in entries)


def test_the_shipped_file_carries_the_two_reviewed_supersedes_edges():
    from relationships import RELATIONSHIPS_PATH, load_relationship_file
    loaded = load_relationship_file(RELATIONSHIPS_PATH, _shipped_known_ids(),
                                    candidates=_shipped_candidate_pairs())
    edges = loaded["relationships"]
    en = [e for e in edges
          if e["from_action_id"] == "climate-action-plan-2023-annex-of-actions#EN/23/6"]
    (en_edge,) = en
    assert (en_edge["to_action_id"],
            en_edge["relationship"], en_edge["family"], en_edge["method"]) == (
        "climate-action-plan-2024-annex-of-actions#PW/24/4",
        "supersedes", "lineage", "curated")
    assert "This action has been superseded by PW/24/4" in en_edge["evidence"]
    assert "climate-action-plan-2024-q1-q2-progress-report" in en_edge["evidence"]
    assert "Reviewed 2026-12-19" in en_edge["evidence"]
    smp = [e for e in edges
           if e["from_action_id"] == "sustainable-mobility-policy-action-plan-2022-2025#87"]
    (smp_edge,) = smp
    assert (smp_edge["to_action_id"],
            smp_edge["relationship"], smp_edge["family"], smp_edge["method"]) == (
        "sustainable-mobility-policy-action-plan-2026-2030#82",
        "supersedes", "lineage", "curated")
    assert "Mobility Hubs Pilot Programme" in smp_edge["evidence"]
    assert "sustainable-mobility-policy-action-plan-2022-2025-final-progress-report" in \
        smp_edge["evidence"]
    assert "Reviewed 2026-12-19" in smp_edge["evidence"]
    assert not [e for e in edges
                if e["from_action_id"] == "sustainable-mobility-policy-action-plan-2022-2025#87"
                and e["to_action_id"] == "sustainable-mobility-policy-action-plan-2026-2030#15"]


def test_relationship_entries_with_a_review_date_are_late_curated_edges(tmp_path):
    from relationships import load_relationship_file
    body = """\
relationships:
  - from: plan-a#1
    to: plan-b#7
    relationship: carried_forward_to
    evidence: "legacy edge, emitted before redirects"
  - from: plan-a#2
    to: plan-b#7
    relationship: supersedes
    reviewed_on: "2026-12-20"
    evidence: "newer edge, emitted after redirects"
  - from: plan-a#1
    to: plan-a#2
    relationship: references
    reviewed_on: "2026-12-19"
    evidence: "older late edge, emitted first among the late edges"
"""
    loaded = load_relationship_file(write(tmp_path, body), KNOWN)
    assert len(loaded["relationships"]) == 3
    early = [e for e in loaded["relationships"]
             if e not in loaded["late_relationships"]]
    assert [(e["from_action_id"], e["relationship"]) for e in early] == [
        ("plan-a#1", "carried_forward_to")]
    assert [(e["from_action_id"], e["relationship"])
            for e in loaded["late_relationships"]] == [
        ("plan-a#1", "references"), ("plan-a#2", "supersedes")]


@pytest.mark.parametrize("reviewed_on", ["2026-12-19T00:00:00", "19/12/2026", "2026-13-01"])
def test_a_relationship_entry_requires_an_iso_review_date(tmp_path, reviewed_on):
    from relationships import load_relationship_file
    body = f"""\
relationships:
  - from: plan-a#1
    to: plan-b#7
    relationship: supersedes
    reviewed_on: "{reviewed_on}"
    evidence: "x"
"""
    with pytest.raises(InvalidRelationshipFile, match="reviewed_on"):
        load_relationship_file(write(tmp_path, body), KNOWN)


def test_a_shared_reference_term_can_be_curated_but_stays_reference_family(tmp_path):
    body = """relationships:
  - from: plan-a#1
    to: plan-b#7
    relationship: shares_reference_with
    evidence: Both print the same reference.
"""
    (edge,) = load_relationships(write(tmp_path, body), KNOWN)
    assert edge["family"] == "reference"


# --- reviewed_without_successor (change climate-action-plan-crosswalk-and-legacy-register) ---

def _review_body(extra=""):
    return """\
relationships: []
reviewed_without_successor:
  - action_id: plan-a#1
    reviewed_on: "2026-12-18"
    evidence: "Checked against every later plan action; no successor."
""" + extra


def test_reviewed_without_successor_valid_record_loads(tmp_path):
    from relationships import load_relationship_file
    loaded = load_relationship_file(write(tmp_path, _review_body()), KNOWN)
    assert loaded["relationships"] == []
    assert loaded["reviewed_without_successor"] == [{
        "action_id": "plan-a#1", "reviewed_on": "2026-12-18",
        "evidence": "Checked against every later plan action; no successor."}]


def test_review_requires_a_known_action(tmp_path):
    from relationships import load_relationship_file
    body = _review_body().replace("plan-a#1", "plan-z#99")
    with pytest.raises(InvalidRelationshipFile, match="plan-z#99"):
        load_relationship_file(write(tmp_path, body), KNOWN)


@pytest.mark.parametrize("reviewed_on", ["18/12/2026", "2026-13-01", "2026-12-18T00:00:00"])
def test_review_requires_an_iso_date(tmp_path, reviewed_on):
    from relationships import load_relationship_file
    body = _review_body().replace('"2026-12-18"', f'"{reviewed_on}"')
    with pytest.raises(InvalidRelationshipFile, match="reviewed_on"):
        load_relationship_file(write(tmp_path, body), KNOWN)


def test_review_requires_non_empty_evidence(tmp_path):
    from relationships import load_relationship_file
    body = _review_body().replace(
        '"Checked against every later plan action; no successor."', '"  "')
    with pytest.raises(InvalidRelationshipFile, match="evidence"):
        load_relationship_file(write(tmp_path, body), KNOWN)


def test_review_of_an_action_with_a_successor_is_fatal(tmp_path):
    from relationships import load_relationship_file
    body = """\
relationships:
  - from: plan-a#1
    to: plan-b#7
    relationship: carried_forward_to
    evidence: "x"
reviewed_without_successor:
  - action_id: plan-a#1
    reviewed_on: "2026-12-18"
    evidence: "y"
"""
    with pytest.raises(InvalidRelationshipFile, match="successor"):
        load_relationship_file(write(tmp_path, body), KNOWN)


def test_duplicate_review_is_fatal(tmp_path):
    from relationships import load_relationship_file
    body = _review_body("""\
  - action_id: plan-a#1
    reviewed_on: "2026-12-18"
    evidence: "again"
""")
    with pytest.raises(InvalidRelationshipFile, match="repeats"):
        load_relationship_file(write(tmp_path, body), KNOWN)


def test_load_relationships_still_returns_edges_from_a_file_with_reviews(tmp_path):
    assert load_relationships(write(tmp_path, _review_body()), KNOWN) == []


# --- reviewed_candidates ----------------------------------------------------

def _with_candidate_body(candidate=None, extra=""):
    import yaml
    entry = candidate or {
        "action_id": "plan-a#1",
        "report_slug": "report-a",
        "disposition": "curated_edge",
        "reason": "Curated edge already records the successor.",
        "reviewed_on": "2026-12-19",
    }
    text = """\
relationships:
  - from: plan-a#1
    to: plan-b#7
    relationship: carried_forward_to
    evidence: "x"
reviewed_without_successor:
  - action_id: plan-a#2
    reviewed_on: "2026-12-18"
    evidence: "y"
reviewed_candidates:
"""
    dumped = yaml.safe_dump([entry], sort_keys=False)
    text += "".join("  " + line + "\n" for line in dumped.splitlines())
    return text + extra


CANDIDATE_PAIRS = {("plan-a#1", "report-a")}


def test_a_valid_reviewed_candidate_loads(tmp_path):
    from relationships import load_relationship_file
    loaded = load_relationship_file(write(tmp_path, _with_candidate_body()),
                                    KNOWN, candidates=CANDIDATE_PAIRS)
    assert loaded["reviewed_candidates"] == [{
        "action_id": "plan-a#1", "report_slug": "report-a",
        "disposition": "curated_edge",
        "reason": "Curated edge already records the successor.",
        "reviewed_on": "2026-12-19",
    }]


def test_reviewed_candidate_with_unknown_action_is_fatal(tmp_path):
    from relationships import load_relationship_file
    body = _with_candidate_body().replace("plan-a#1\n    report_slug", "plan-z#99\n    report_slug")
    with pytest.raises(InvalidRelationshipFile, match="plan-z#99"):
        load_relationship_file(write(tmp_path, body), KNOWN,
                               candidates={("plan-z#99", "report-a")})


def test_reviewed_candidate_with_a_report_that_produced_no_candidate_is_fatal(tmp_path):
    from relationships import load_relationship_file
    body = _with_candidate_body().replace("report_slug: report-a", "report_slug: report-other")
    with pytest.raises(InvalidRelationshipFile, match="report-other"):
        load_relationship_file(write(tmp_path, body), KNOWN,
                               candidates=CANDIDATE_PAIRS)


def test_reviewed_candidate_with_unknown_disposition_is_fatal(tmp_path):
    from relationships import load_relationship_file
    body = _with_candidate_body().replace("disposition: curated_edge",
                                          "disposition: ignored")
    with pytest.raises(InvalidRelationshipFile, match="disposition"):
        load_relationship_file(write(tmp_path, body), KNOWN,
                               candidates=CANDIDATE_PAIRS)


def test_reviewed_candidate_requires_non_empty_reason(tmp_path):
    from relationships import load_relationship_file
    body = _with_candidate_body().replace(
        "reason: Curated edge already records the successor.", "reason: '  '")
    with pytest.raises(InvalidRelationshipFile, match="reason"):
        load_relationship_file(write(tmp_path, body), KNOWN,
                               candidates=CANDIDATE_PAIRS)


@pytest.mark.parametrize("reviewed_on", ["18/12/2026", "2026-13-01"])
def test_reviewed_candidate_requires_an_iso_date(tmp_path, reviewed_on):
    from relationships import load_relationship_file
    body = _with_candidate_body().replace("reviewed_on: '2026-12-19'",
                                          f"reviewed_on: '{reviewed_on}'")
    with pytest.raises(InvalidRelationshipFile, match="reviewed_on"):
        load_relationship_file(write(tmp_path, body), KNOWN,
                               candidates=CANDIDATE_PAIRS)


def test_reviewed_candidate_rejects_unknown_and_missing_fields(tmp_path):
    from relationships import load_relationship_file
    body = _with_candidate_body().replace(
        "    reason: Curated edge already records the successor.\n",
        "    evidence: not allowed\n")
    with pytest.raises(InvalidRelationshipFile, match="unknown key"):
        load_relationship_file(write(tmp_path, body), KNOWN,
                               candidates=CANDIDATE_PAIRS)


def test_curated_edge_disposition_requires_a_lineage_edge_from_or_to_the_action(tmp_path):
    from relationships import load_relationship_file
    candidate = {
        "action_id": "plan-a#2", "report_slug": "report-a",
        "disposition": "curated_edge",
        "reason": "No lineage edge touches this action.",
        "reviewed_on": "2026-12-19",
    }
    with pytest.raises(InvalidRelationshipFile, match="lineage"):
        load_relationship_file(write(tmp_path, _with_candidate_body(candidate)),
                               KNOWN, candidates={("plan-a#2", "report-a")})


def test_curated_edge_disposition_accepts_a_lineage_edge_to_the_action(tmp_path):
    from relationships import load_relationship_file
    candidate = {
        "action_id": "plan-b#7", "report_slug": "report-a",
        "disposition": "curated_edge",
        "reason": "Curated edge targets this action.",
        "reviewed_on": "2026-12-19",
    }
    loaded = load_relationship_file(
        write(tmp_path, _with_candidate_body(candidate)), KNOWN,
        candidates={("plan-b#7", "report-a")})
    assert loaded["reviewed_candidates"][0]["action_id"] == "plan-b#7"


def test_no_successor_disposition_requires_a_reviewed_without_successor_entry(tmp_path):
    from relationships import load_relationship_file
    candidate = {
        "action_id": "plan-a#1", "report_slug": "report-a",
        "disposition": "no_successor",
        "reason": "No successor exists.",
        "reviewed_on": "2026-12-19",
    }
    with pytest.raises(InvalidRelationshipFile, match="reviewed_without_successor"):
        load_relationship_file(write(tmp_path, _with_candidate_body(candidate)),
                               KNOWN, candidates=CANDIDATE_PAIRS)


def test_no_successor_disposition_accepts_a_reviewed_without_successor_entry(tmp_path):
    from relationships import load_relationship_file
    candidate = {
        "action_id": "plan-a#2", "report_slug": "report-a",
        "disposition": "no_successor",
        "reason": "Reviewed without a successor.",
        "reviewed_on": "2026-12-18",
    }
    loaded = load_relationship_file(
        write(tmp_path, _with_candidate_body(candidate)), KNOWN,
        candidates={("plan-a#2", "report-a")})
    assert loaded["reviewed_candidates"][0]["action_id"] == "plan-a#2"


def test_dismissed_disposition_needs_neither_edge_nor_review(tmp_path):
    from relationships import load_relationship_file
    candidate = {
        "action_id": "plan-a#2", "report_slug": "report-a",
        "disposition": "dismissed",
        "reason": "The phrase was a false match.",
        "reviewed_on": "2026-12-19",
    }
    loaded = load_relationship_file(
        write(tmp_path, _with_candidate_body(candidate)), KNOWN,
        candidates={("plan-a#2", "report-a")})
    assert loaded["reviewed_candidates"][0]["disposition"] == "dismissed"


def test_duplicate_reviewed_candidate_for_action_and_report_is_fatal(tmp_path):
    from relationships import load_relationship_file
    duplicate = """\
  - action_id: plan-a#1
    report_slug: report-a
    disposition: dismissed
    reason: "again"
    reviewed_on: "2026-12-19"
"""
    with pytest.raises(InvalidRelationshipFile, match="repeats"):
        load_relationship_file(write(tmp_path, _with_candidate_body(extra=duplicate)),
                               KNOWN, candidates=CANDIDATE_PAIRS)


def test_the_same_action_in_two_reports_may_each_have_a_disposition(tmp_path):
    from relationships import load_relationship_file
    second = """\
  - action_id: plan-a#1
    report_slug: report-b
    disposition: dismissed
    reason: "second report"
    reviewed_on: "2026-12-19"
"""
    loaded = load_relationship_file(
        write(tmp_path, _with_candidate_body(extra=second)), KNOWN,
        candidates={("plan-a#1", "report-a"), ("plan-a#1", "report-b")})
    assert [(e["report_slug"], e["disposition"])
            for e in loaded["reviewed_candidates"]] == [
        ("report-a", "curated_edge"), ("report-b", "dismissed")]


def test_a_stale_reviewed_candidate_is_fatal(tmp_path):
    from relationships import load_relationship_file
    with pytest.raises(InvalidRelationshipFile, match="no candidate|stale"):
        load_relationship_file(write(tmp_path, _with_candidate_body()), KNOWN,
                               candidates=set())
