import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from steps.normalize_person_names.name_merge_review_server import (
    ReviewApp,
    create_server,
    load_candidates,
)


def candidate(i=0, source="m gallagher", target="michael gallagher"):
    return {
        "id": f"meath:{source}->{target}", "public_body_slug": "meath",
        "source_key": source, "source_display": "M. Gallagher",
        "source_count": 1, "source_range": ["2017-05-29", "2017-05-29"],
        "target_key": target, "target_display": "Michael Gallagher",
        "target_count": 2, "target_range": ["2017-05-29", "2024-09-09"],
    }


def doc(*cands):
    return {"council": "meath", "candidates": list(cands) or [candidate()]}


def test_review_app_persists_confirm_reject_undo(tmp_path):
    path = tmp_path / "decisions.json"
    app = ReviewApp(doc(candidate()), path)
    assert app.state()["summary"] == {"total": 1, "confirm": 0, "reject": 0, "remaining": 1}
    st = app.decide("meath:m gallagher->michael gallagher", "confirm")
    assert st["summary"]["confirm"] == 1 and st["summary"]["remaining"] == 0
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["council"] == "meath"
    assert saved["decisions"]["meath:m gallagher->michael gallagher"] == {
        "decision": "confirm", "public_body_slug": "meath",
        "source_key": "m gallagher", "target_key": "michael gallagher"}
    reloaded = ReviewApp(doc(candidate()), path)
    assert reloaded.state()["summary"]["confirm"] == 1
    st = reloaded.decide("meath:m gallagher->michael gallagher", "undo")
    assert st["summary"]["remaining"] == 1
    assert json.loads(path.read_text(encoding="utf-8"))["decisions"] == {}


def test_unknown_candidate_decision_and_stale_decisions_fail(tmp_path):
    path = tmp_path / "decisions.json"
    app = ReviewApp(doc(candidate()), path)
    with pytest.raises(KeyError):
        app.decide("nope", "confirm")
    with pytest.raises(ValueError):
        app.decide("meath:m gallagher->michael gallagher", "maybe")
    path.write_text(json.dumps({"council": "meath", "decisions": {
        "stale:id": {"decision": "confirm", "public_body_slug": "meath",
                     "source_key": "a", "target_key": "b"}}}), encoding="utf-8")
    with pytest.raises(ValueError):
        ReviewApp(doc(candidate()), path)


def test_malformed_candidates_and_render(tmp_path):
    with pytest.raises(ValueError):
        load_candidates(tmp_path / "missing.json")
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"council": "meath", "candidates": [candidate(), candidate()]}))
    with pytest.raises(ValueError):
        load_candidates(p)
    app = ReviewApp(doc(candidate()), tmp_path / "d.json")
    html = app.render_html()
    assert "Meath name-merge review" in html
    assert "M. Gallagher" in html and "Michael Gallagher" in html


def test_concurrent_decisions_serialize_without_losing_any(tmp_path):
    path = tmp_path / "decisions.json"
    a = candidate(0, "a smith", "alice smith")
    b = candidate(1, "b smith", "bob smith")
    app = ReviewApp(doc(a, b), path)
    entered = threading.Event()
    release = threading.Event()
    real_save = app._save_decisions
    calls = {"n": 0}

    def blocking_save():
        calls["n"] += 1
        if calls["n"] == 1:
            entered.set()
            assert release.wait(2)
        real_save()

    app._save_decisions = blocking_save
    results = {}
    id_a = "meath:a smith->alice smith"
    id_b = "meath:b smith->bob smith"

    def do(cid):
        results[cid] = app.decide(cid, "confirm")

    t1 = threading.Thread(target=do, args=(id_a,))
    t1.start()
    assert entered.wait(2)
    t2 = threading.Thread(target=do, args=(id_b,))
    t2.start()
    t2.join(0.2)
    assert t2.is_alive(), "second decision must wait for the first save"
    release.set()
    t1.join(2)
    t2.join(2)
    assert set(app.state()["decisions"]) == {id_a, id_b}
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert set(saved["decisions"]) == {id_a, id_b}


def test_http_rejects_non_json_and_cross_site_posts(tmp_path):
    path = tmp_path / "decisions.json"
    app = ReviewApp(doc(candidate()), path)
    server = create_server(app, 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        body = json.dumps({
            "candidate_id": "meath:m gallagher->michael gallagher",
            "decision": "confirm",
        }).encode()
        for headers, expected in (
            ({"Content-Type": "text/plain"}, 400),
            ({"Content-Type": "application/json",
              "Sec-Fetch-Site": "cross-site"}, 403),
        ):
            req = urllib.request.Request(
                base + "/api/decision", method="POST", headers=headers,
                data=body)
            with pytest.raises(urllib.error.HTTPError) as exc:
                urllib.request.urlopen(req)
            assert exc.value.code == expected
        assert not path.exists()
        assert app.state()["summary"]["remaining"] == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_http_routes_and_save(tmp_path):
    path = tmp_path / "decisions.json"
    app = ReviewApp(doc(candidate()), path)
    server = create_server(app, 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(base + "/") as r:
            assert r.status == 200
            assert r.headers["Cache-Control"] == "no-store"
            assert b"Meath name-merge review" in r.read()
        with urllib.request.urlopen(base + "/api/state") as r:
            assert json.load(r)["summary"]["remaining"] == 1
        req = urllib.request.Request(
            base + "/api/decision", method="POST", headers={"Content-Type": "application/json"},
            data=json.dumps({"candidate_id": "meath:m gallagher->michael gallagher",
                             "decision": "confirm"}).encode())
        with urllib.request.urlopen(req) as r:
            assert json.load(r)["summary"]["confirm"] == 1
        assert json.loads(path.read_text())["decisions"]
        bad = urllib.request.Request(
            base + "/api/decision", method="POST", headers={"Content-Type": "application/json"},
            data=json.dumps({"candidate_id": "nope", "decision": "confirm"}).encode())
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(bad)
        assert exc.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/nope")
        assert exc.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
