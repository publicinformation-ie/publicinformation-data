"""FOI vocabularies agree with the pipeline's code maps and with published rows."""
import copy
import json
from pathlib import Path

import pytest

from scripts import build_semantics as bs
from src.lib import foi_vocab_sync as fvs
from src.lib import requester_type_map as rtm
from src.lib import status_map as sm
from src.lib import vocabulary_publish as vp

REPO = Path(__file__).resolve().parents[1]
BODIES = REPO / "public/latest/foi-disclosures/bodies"


@pytest.fixture(scope="module")
def schemes():
    return {s.id: s for s in bs.load_schemes(REPO, require_review=False)}


def test_status_scheme_matches_code(schemes):
    s = schemes["foi-decision-status"]
    assert [c.label for c in s.concepts] == sm.CANONICAL_STATUSES and len(s.concepts) == 9
    fvs.check_canonical_agreement(s, sm.get_canonical_statuses())


def test_requester_scheme_matches_code(schemes):
    s = schemes["foi-requester-type"]
    assert {c.label for c in s.concepts} == set(rtm.CANONICAL_REQUESTER_TYPES) and len(s.concepts) == 16
    fvs.check_canonical_agreement(s, list(rtm.CANONICAL_REQUESTER_TYPES))


def test_injected_extra_canonical_value_fails_naming_it(schemes):
    with pytest.raises(vp.SchemeError, match="Quarantined"):
        fvs.check_canonical_agreement(schemes["foi-decision-status"], sm.get_canonical_statuses() + ["Quarantined"])
    with pytest.raises(vp.SchemeError, match="Solicitor"):
        fvs.check_canonical_agreement(schemes["foi-requester-type"], [v for v in rtm.CANONICAL_REQUESTER_TYPES if v != "Solicitor"])


def test_alias_lookup_resolves_to_part_granted(schemes):
    s = schemes["foi-decision-status"]
    by_label: dict[str, str] = {}
    for c in s.concepts:
        for lab in (c.label, *c.alt_labels, *c.hidden_labels):
            by_label[vp.fold(lab)] = c.notation
    assert by_label[vp.fold("Part Grant")] == "part-granted"
    assert by_label[vp.fold("partially granted")] == "part-granted"
    # every raw string published as an alias resolves through the code to the same concept
    for c in s.concepts:
        for lab in c.hidden_labels:
            assert sm.canonicalize_status(lab) == next(x.label for x in s.concepts if x.notation == c.notation), lab


def test_sentinels_are_not_requester_labels(schemes):
    s = schemes["foi-requester-type"]
    labels = {vp.fold(l) for c in s.concepts for l in (c.label, *c.alt_labels, *c.hidden_labels)}
    for sentinel in rtm.REQUESTER_NO_DATA_SENTINELS:
        assert vp.fold(sentinel) not in labels, sentinel
    for c in s.concepts:
        for lab in c.hidden_labels:
            assert rtm.canonicalize_requester_type(lab) == c.label


def issue_entries():
    for path in sorted(BODIES.glob("*.ndjson")):
        for line in path.read_text().splitlines():
            if line.strip():
                for k in json.loads(line).get("known_issues") or []:
                    if isinstance(k, dict):
                        yield path.name, k


def check_issue_types(concepts: dict[str, str], entries):
    problems = []
    for name, k in entries:
        if k["issue_type"] not in concepts:
            problems.append(f"issue_type '{k['issue_type']}' (e.g. {name}) is not a foi-known-issue concept")
    return sorted(set(problems))


def test_known_issue_types_cover_published_data(schemes):
    concepts = {c.notation: c.scope_note for c in schemes["foi-known-issue"].concepts}
    entries = list(issue_entries())
    assert entries, "expected published known_issues entries"
    assert check_issue_types(concepts, entries) == []
    # scope notes list exactly the fields each issue occurs on
    fields: dict[str, set[str]] = {}
    for _, k in entries:
        fields.setdefault(k["issue_type"], set()).add(k["field"])
    for issue, flds in fields.items():
        assert all(f in concepts[issue] for f in flds), issue


def test_unknown_issue_type_fails_on_fixture(schemes):
    concepts = {c.notation: c.scope_note for c in schemes["foi-known-issue"].concepts}
    bad = [("fixture.ndjson", {"field": "decision_date", "issue_type": "Mystery", "raw_value": "x"})]
    problems = check_issue_types(concepts, bad)
    assert problems and "Mystery" in problems[0] and "fixture.ndjson" in problems[0]


def test_published_files_match_sources():
    assert bs.check(REPO, require_review=False) == []
    for sid in ("foi-decision-status", "foi-requester-type", "foi-known-issue"):
        assert (REPO / f"public/vocabularies/{sid}.ttl").exists()
        assert (REPO / f"public/ns/{sid}/index.html").exists()
        assert (REPO / f"public/catalog/dataset-{sid}.ttl").exists()


def test_overlapping_requester_scope_notes(schemes):
    j = next(c for c in schemes["foi-requester-type"].concepts if c.notation == "journalist")
    assert "Media" in j.scope_note and "disjoint" in j.scope_note
    i = next(c for c in schemes["foi-requester-type"].concepts if c.notation == "individual")
    assert "Member of the Public" in i.scope_note


@pytest.mark.xfail(strict=True, reason="awaiting the user's review of the FOI definitions (task 3.4); "
                   "remove once review.reviewed_by/reviewed_on are recorded in all three FOI sources")
def test_foi_schemes_are_reviewed():
    for sid in ("foi-decision-status", "foi-requester-type", "foi-known-issue"):
        vp.load_scheme(REPO / f"reference/semantics/schemes/{sid}.yml", hidden_labels=fvs.hidden_labels(sid))
