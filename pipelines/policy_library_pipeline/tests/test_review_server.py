from pathlib import Path
import json
import pytest
from pipelines.policy_library_pipeline.review.serve_review import (
    build_state, clear_decision, load_candidates, load_decisions, save_decision,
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


import http.client
import threading
from http.server import ThreadingHTTPServer
from pipelines.policy_library_pipeline.review.serve_review import make_handler


@pytest.fixture
def live_server(tmp_path):
    c = tmp_path / "candidates.json"
    d = tmp_path / "decisions.json"
    page = tmp_path / "index.html"
    c.write_text(json.dumps([_candidate("a"), _candidate("b")]), encoding="utf-8")
    page.write_text("<html><body>OK Not OK</body></html>", encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(c, d, page))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_port, d
    server.shutdown()
    server.server_close()


def _request(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json"} if body is not None else {}
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    res = conn.getresponse()
    payload = res.read().decode("utf-8")
    conn.close()
    return res.status, payload


def test_get_state_returns_candidates_and_summary(live_server):
    port, _ = live_server
    status, body = _request(port, "GET", "/api/state")
    assert status == 200
    data = json.loads(body)
    assert len(data["candidates"]) == 2
    assert data["summary"]["total"] == 2
    assert data["summary"]["reviewed"] == 0
    assert data["summary"]["remaining"] == 2


def test_post_decision_persists_and_reappears_in_state(live_server):
    port, decisions_path = live_server
    status, _ = _request(port, "POST", "/api/decision",
                         {"candidate_id": "a", "decision": "not_ok",
                          "reason": "facet link", "issue_type": "code-change"})
    assert status == 200
    assert json.loads(decisions_path.read_text())["decisions"]["a"]["reason"] == "facet link"
    status, body = _request(port, "GET", "/api/state")
    assert json.loads(body)["decisions"]["a"]["issue_type"] == "code-change"
    assert json.loads(body)["summary"]["code-change"] == 1


def test_not_ok_requires_reason(live_server):
    port, decisions_path = live_server
    status, _ = _request(port, "POST", "/api/decision",
                         {"candidate_id": "a", "decision": "not_ok", "reason": " \n "})
    assert status == 400
    assert not decisions_path.exists()


def test_unknown_candidate_returns_404(live_server):
    port, _ = live_server
    status, _ = _request(port, "POST", "/api/decision",
                         {"candidate_id": "zzz", "decision": "ok"})
    assert status == 404


def test_sequential_decisions_on_same_candidate(live_server):
    port, decisions_path = live_server
    for decision, reason in [("not_ok", "first"), ("ok", ""), ("not_ok", "second")]:
        status, _ = _request(port, "POST", "/api/decision",
                             {"candidate_id": "a", "decision": decision, "reason": reason,
                              "issue_type": "exclusion" if reason else None})
        assert status == 200
        assert json.loads(decisions_path.read_text())["decisions"]["a"]["decision"] == decision
    assert json.loads(decisions_path.read_text())["decisions"]["a"]["reason"] == "second"


def test_get_root_serves_page(live_server):
    port, _ = live_server
    status, body = _request(port, "GET", "/")
    assert status == 200
    assert "OK Not OK" in body


def test_page_hydrates_decisions_from_disk(live_server):
    port, decisions_path = live_server
    status, _ = _request(port, "POST", "/api/decision",
                         {"candidate_id": "a", "decision": "not_ok",
                          "reason": "bad link", "issue_type": "exclusion"})
    assert status == 200
    assert _request(port, "GET", "/")[0] == 200
    status, body = _request(port, "GET", "/api/state")
    assert json.loads(body)["decisions"]["a"]["reason"] == "bad link"


def test_page_renders_user_text_without_inner_html():
    page = (Path("pipelines/policy_library_pipeline/review/index.html")
            .read_text(encoding="utf-8"))
    assert "OK" in page and "Not OK" in page
    assert "code-change" in page and "exclusion" in page
    assert "/api/decision" in page and "/api/state" in page
    assert "Clear" in page
    assert "textContent" in page
    assert "innerHTML" not in page


def test_page_keeps_drafts_and_lists_stale_decisions_outside_header():
    page = (Path("pipelines/policy_library_pipeline/review/index.html")
            .read_text(encoding="utf-8"))
    assert "drafts" in page
    assert "stale-list" in page
    assert "stale_decision_ids.join" not in page


def test_clear_decision_removes_record_and_persists(tmp_path):
    p = tmp_path / "decisions.json"
    save_decision(p, "abc", "ok", candidate=_candidate("abc"))
    assert clear_decision(p, "abc") is True
    assert load_decisions(p) == {}
    assert clear_decision(p, "abc") is False


def test_delete_decision_clears_and_updates_state(live_server):
    port, decisions_path = live_server
    status, _ = _request(port, "POST", "/api/decision",
                         {"candidate_id": "a", "decision": "ok"})
    assert status == 200
    status, _ = _request(port, "DELETE", "/api/decision?candidate_id=a")
    assert status == 200
    assert "a" not in json.loads(decisions_path.read_text())["decisions"]
    status, body = _request(port, "GET", "/api/state")
    data = json.loads(body)
    assert "a" not in data["decisions"]
    assert data["summary"]["reviewed"] == 0
    assert data["summary"]["remaining"] == 2
    status, _ = _request(port, "DELETE", "/api/decision?candidate_id=zzz")
    assert status == 404


def test_delete_accepts_stale_decision_id(live_server):
    port, decisions_path = live_server
    save_decision(decisions_path, "gone", "not_ok", "duplicate", "exclusion",
                  candidate=_candidate("gone"))
    status, _ = _request(port, "DELETE", "/api/decision?candidate_id=gone")
    assert status == 200
    assert "gone" not in json.loads(decisions_path.read_text())["decisions"]


@pytest.mark.parametrize("text", ["[]", '{"other": {}}', '{"decisions": []}'])
def test_load_decisions_rejects_wrong_shape_without_changing_file(tmp_path, text):
    p = tmp_path / "decisions.json"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_decisions(p)
    assert p.read_text(encoding="utf-8") == text


def test_malformed_decisions_file_returns_500_and_is_not_overwritten(live_server):
    port, decisions_path = live_server
    decisions_path.write_text("[]", encoding="utf-8")
    status, _ = _request(port, "POST", "/api/decision",
                         {"candidate_id": "a", "decision": "ok"})
    assert status == 500
    assert decisions_path.read_text(encoding="utf-8") == "[]"
    status, _ = _request(port, "GET", "/api/state")
    assert status == 500
