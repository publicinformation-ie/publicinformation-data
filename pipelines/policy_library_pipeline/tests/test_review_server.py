from pathlib import Path
import json
import pytest
from pipelines.policy_library_pipeline.review.serve_review import (
    build_state, load_candidates, load_decisions, save_decision,
)


def _candidate(cid, **overrides):
    return {"candidate_id": cid, "title_as_listed": f"Title {cid}",
            "url": f"https://example.ie/{cid}", "publisher_name": "Dept",
            "source_kind": "listing", "date_evidence": "not_stated",
            "published_date": None, "lifecycle_stage": None, "origins": []} | overrides


def test_save_decision_persists_not_ok_with_reason_and_code_change(tmp_path):
    p = tmp_path / "decisions.json"
    record = save_decision(p, "abc", "not_ok", "  generic year facet  ",
                           "code-change", candidate=_candidate("abc"),
                           reviewed_at="2026-12-24T10:00:00+00:00")
    assert record["decision"] == "not_ok"
    assert record["reason"] == "generic year facet"
    assert record["issue_type"] == "code-change"
    assert record["reviewed_at"] == "2026-12-24T10:00:00+00:00"
    assert record["title_as_listed"] == "Title abc"
    assert record["url"] == "https://example.ie/abc"
    assert load_decisions(p)["abc"] == record


def test_save_decision_ok_clears_reason_and_issue_type(tmp_path):
    p = tmp_path / "decisions.json"
    save_decision(p, "abc", "not_ok", "bad title", "exclusion", candidate=_candidate("abc"))
    record = save_decision(p, "abc", "ok", candidate=_candidate("abc"))
    assert record == {"decision": "ok", "reason": "", "issue_type": None,
                      "reviewed_at": record["reviewed_at"],
                      "title_as_listed": "Title abc", "url": "https://example.ie/abc"}


def test_save_decision_rejects_blank_reason_and_invalid_values(tmp_path):
    p = tmp_path / "decisions.json"
    with pytest.raises(ValueError):
        save_decision(p, "abc", "not_ok", "   ", "exclusion", candidate=_candidate("abc"))
    with pytest.raises(ValueError):
        save_decision(p, "abc", "maybe", "reason", candidate=_candidate("abc"))
    with pytest.raises(ValueError):
        save_decision(p, "abc", "not_ok", "reason", "other", candidate=_candidate("abc"))
    with pytest.raises(ValueError):
        save_decision(p, "unknown", "ok")
    assert not p.exists()


def test_stale_decisions_preserved_and_reported(tmp_path):
    c = tmp_path / "candidates.json"
    d = tmp_path / "decisions.json"
    c.write_text(json.dumps([_candidate("a"), _candidate("b")]), encoding="utf-8")
    save_decision(d, "a", "ok", candidate=_candidate("a"))
    save_decision(d, "gone", "not_ok", "duplicate", "exclusion", candidate=_candidate("gone"))
    c.write_text(json.dumps([_candidate("a"), _candidate("c")]), encoding="utf-8")
    state = build_state(c, d)
    assert set(load_decisions(d)) == {"a", "gone"}
    assert state["summary"]["total"] == 2
    assert state["summary"]["reviewed"] == 1
    assert state["summary"]["remaining"] == 1
    assert state["summary"]["stale_decision_ids"] == ["gone"]
