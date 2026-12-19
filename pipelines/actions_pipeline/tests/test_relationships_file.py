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


def _shipped_known_ids():
    """Every action id named by the shipped file itself (for its parse test)."""
    import yaml
    from pathlib import Path
    raw = yaml.safe_load((Path(__file__).parents[1] / "action_relationships.yml")
                         .read_text(encoding="utf-8")) or {}
    known = set()
    for entry in raw.get("relationships") or []:
        if entry.get("from"):
            known.add(entry["from"])
        if entry.get("to"):
            known.add(entry["to"])
    for entry in raw.get("reviewed_without_successor") or []:
        known.add(entry["action_id"])
    return known


def test_the_shipped_file_parses_against_an_empty_corpus():
    """The committed file must always load — it is a process-fatal input."""
    from pathlib import Path
    shipped = Path(__file__).parents[1] / "action_relationships.yml"
    known = _shipped_known_ids()
    relationships = load_relationships(shipped, known)
    assert relationships
    assert all(e["relationship"] in VOCABULARY for e in relationships)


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
    loaded = load_relationship_file(RELATIONSHIPS_PATH, _shipped_known_ids())
    assert len(loaded["relationships"]) == 26
    assert len(loaded["reviewed_without_successor"]) == 50
    assert all(e["evidence"] for e in loaded["relationships"])
    assert all(r["evidence"] and r["reviewed_on"] for r in loaded["reviewed_without_successor"])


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
