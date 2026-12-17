"""The published missingness scheme: nine states, each defined and scoped."""
import json
from pathlib import Path

import pytest

from scripts import build_semantics as bs
from src.lib import vocabulary_publish as vp

REPO = Path(__file__).resolve().parents[1]
NOTATIONS = {"not_recorded", "not_assessed", "not_stated", "unknown", "unmatched", "withheld", "held", "failed", "not_applicable"}


@pytest.fixture(scope="module")
def scheme():
    return {s.id: s for s in bs.load_schemes(REPO, require_review=False)}["missingness"]


def test_exactly_nine_notations_each_defined(scheme):
    assert {c.notation for c in scheme.concepts} == NOTATIONS
    assert len(scheme.concepts) == 9 and all(c.definition for c in scheme.concepts)


def test_unmatched_is_unverified_and_says_link_failed(scheme):
    c = next(c for c in scheme.concepts if c.notation == "unmatched")
    assert c.absence_verified is False
    assert "linkage" in c.definition and "failed" in c.definition and "no matching entity exists" in c.definition


def test_not_recorded_scope_note(scheme):
    c = next(c for c in scheme.concepts if c.notation == "not_recorded")
    assert "must not be counted as carried or as not carried" in c.scope_note


def test_every_scope_note_says_never_zero(scheme):
    for c in scheme.concepts:
        assert "Exclude from totals and averages" in c.scope_note and "zero" in c.scope_note, c.notation


def test_published_files_match_source():
    assert bs.check(REPO, require_review=False) == []
    data = json.loads((REPO / "public/vocabularies/missingness.json").read_text())
    assert {c["notation"] for c in data["concepts"]} == NOTATIONS
    assert (REPO / "public/ns/missingness/index.html").exists()
    assert (REPO / "public/catalog/dataset-missingness.ttl").exists()


@pytest.mark.xfail(strict=True, reason="awaiting the user's review of the missingness definitions (task 2.2); "
                   "remove this marker once review.reviewed_by/reviewed_on are recorded")
def test_scheme_is_reviewed():
    vp.load_scheme(REPO / "reference/semantics/schemes/missingness.yml", require_review=True)
