"""Bindings: validation rules, and that the committed bindings cover the published data."""
import json
from pathlib import Path

import pytest
import yaml

from scripts import build_semantics as bs
from src.lib import semantic_bindings as sb
from src.lib import vocab_registry as vr
from src.lib import vocabulary_publish as vp

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def vocabs():
    return vr.load_vocabs(REPO, bs.load_schemes(REPO, require_review=False))


@pytest.fixture(scope="module")
def committed():
    return sb.parse_bindings(sb.load_source(REPO))


def one(**kw):
    base = {"dataset": "motions", "field": "status", "match": "scheme", "target": {"scheme": "motion-status"}}
    base.update(kw)
    return sb.parse_bindings({"bindings": [base]})


def test_committed_bindings_validate(committed, vocabs):
    sb.validate_bindings(REPO, committed, vocabs)


def test_invalid_match_level_is_rejected(vocabs):
    with pytest.raises(vp.SchemeError, match="match level 'sort-of'"):
        sb.validate_bindings(REPO, one(match="sort-of"), vocabs)


def test_dangling_scheme_target_is_rejected(vocabs):
    with pytest.raises(vp.SchemeError, match="no-such-scheme"):
        sb.validate_bindings(REPO, one(target={"scheme": "no-such-scheme"}), vocabs)


def test_dangling_concept_target_is_rejected(vocabs):
    with pytest.raises(vp.SchemeError, match="missingness:nonsense"):
        sb.validate_bindings(REPO, one(match="exact", value="x", evidence="e", target={"concept": "missingness:nonsense"}), vocabs)


def test_exact_without_evidence_is_rejected(vocabs):
    with pytest.raises(vp.SchemeError, match="needs evidence"):
        sb.validate_bindings(REPO, one(match="exact", value="not_recorded", target={"concept": "missingness:not_recorded"}), vocabs)


def test_close_without_evidence_is_rejected(vocabs):
    with pytest.raises(vp.SchemeError, match="needs evidence"):
        sb.validate_bindings(REPO, one(match="close", value="not_recorded", target={"concept": "missingness:not_recorded"}), vocabs)


def test_unbound_needs_a_caveat(vocabs):
    with pytest.raises(vp.SchemeError, match="needs a caveat"):
        sb.validate_bindings(REPO, one(match="unbound", target=None), vocabs)


def test_unknown_dataset_is_rejected(vocabs):
    with pytest.raises(vp.SchemeError, match="unknown dataset"):
        sb.validate_bindings(REPO, one(dataset="nope"), vocabs)


def test_unknown_field_is_rejected(vocabs):
    with pytest.raises(vp.SchemeError, match="not a column"):
        sb.validate_bindings(REPO, one(field="no_such_column"), vocabs)


def test_duplicate_binding_is_rejected(vocabs):
    twice = one() + one()
    with pytest.raises(vp.SchemeError, match="duplicate"):
        sb.validate_bindings(REPO, twice, vocabs)


def test_every_schema_enum_field_of_the_fully_bound_datasets_has_a_binding(committed):
    assert sb.completeness_problems(REPO, committed) == []


def test_every_value_of_a_scheme_bound_field_resolves(committed, vocabs):
    assert sb.value_problems(REPO, committed, vocabs) == []


def test_every_missingness_enum_value_has_a_binding(committed):
    assert sb.missingness_problems(REPO, committed) == []


def test_value_check_catches_a_value_outside_the_scheme(vocabs, tmp_path):
    # a scheme binding on a field whose data holds a value the scheme lacks must be reported
    repo = tmp_path
    latest = repo / "public/latest/motions"
    bodies = latest / "bodies"
    bodies.mkdir(parents=True)
    (bodies / "a-council.csv").write_text("status\ncarried\nbogus\n", encoding="utf-8")
    (latest / "manifest.json").write_text(json.dumps({
        "total_motions": 2,
        "files": [{"kind": "body", "path": "bodies/a-council.csv",
                   "row_count": 2, "sha256": "a" * 64}],
    }), encoding="utf-8")
    problems = sb.value_problems(repo, one(), vocabs)
    assert len(problems) == 1 and "'bogus'" in problems[0]


def test_flagged_foi_rows_are_exempt(vocabs, tmp_path):
    body = tmp_path / "public/latest/foi-disclosures/bodies"
    body.mkdir(parents=True)
    rows = [{"decision_status": "Granted", "known_issues": []},
            {"decision_status": "26/010/2022", "known_issues": [{"field": "decision_status", "issue_type": "UnrecognizedDecisionStatus", "raw_value": "26/010/2022"}]}]
    (body / "1.ndjson").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    b = one(dataset="foi-disclosures", field="decision_status", target={"scheme": "foi-decision-status"})
    assert sb.value_problems(tmp_path, b, vocabs) == []


def test_built_document_has_the_documented_fields(committed, vocabs):
    doc = sb.build_bindings_doc(committed, vocabs, reviewed_by=None, last_verified="2026-12-17")
    keys = {"dataset", "field", "source_value", "target", "match_level", "vocabulary_version", "caveat", "evidence", "reviewer", "last_verified"}
    assert all(keys <= set(e) for e in doc["bindings"])
    assert {e["match_level"] for e in doc["bindings"]} <= set(sb.MATCH_LEVELS)


def test_published_bindings_json_is_current():
    assert bs.check(REPO, require_review=False) == []


def test_bindings_are_reviewed():
    raw = yaml.safe_load((REPO / sb.BINDINGS_PATH).read_text(encoding="utf-8"))
    assert raw.get("review", {}).get("reviewed_by"), "bindings.yml has no review record yet (task 4.5)"
