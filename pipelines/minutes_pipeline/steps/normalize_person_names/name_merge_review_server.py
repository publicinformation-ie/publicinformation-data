#!/usr/bin/env python3
"""Localhost review server for maintainer name-merge decisions.

Serves a single self-contained keyboard-driven page and persists decisions
atomically to a JSON file. Binds 127.0.0.1 only; remote access is expected to
go through an authenticated tunnel (e.g. ngrok basic-auth traffic policy).
"""
import argparse
import html
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_BODY_BYTES = 65536


def _validate_candidates_doc(doc):
    if not isinstance(doc, dict):
        raise ValueError("candidates file must be a JSON object")
    council = doc.get("council")
    if not isinstance(council, str) or not council:
        raise ValueError("candidates file missing council")
    candidates = doc.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("candidates file missing candidates list")
    seen = set()
    for c in candidates:
        if not isinstance(c, dict):
            raise ValueError("candidate must be an object")
        cid = c.get("id")
        if not isinstance(cid, str) or not cid:
            raise ValueError("candidate missing id")
        if cid in seen:
            raise ValueError(f"duplicate candidate id {cid!r}")
        seen.add(cid)
        for field in (
            "public_body_slug", "source_key", "target_key",
            "source_display", "target_display",
        ):
            if not isinstance(c.get(field), str) or not c.get(field):
                raise ValueError(f"candidate {cid!r} missing {field}")
        for field in ("source_count", "target_count"):
            if not isinstance(c.get(field), int):
                raise ValueError(f"candidate {cid!r} has non-int {field}")
        for field in ("source_range", "target_range"):
            value = c.get(field)
            if value is not None and not (
                isinstance(value, list) and len(value) == 2
                and all(isinstance(v, str) for v in value)
            ):
                raise ValueError(f"candidate {cid!r} has invalid {field}")
    return doc


def load_candidates(path):
    """Load and validate a candidates JSON document."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read candidates {path}: {exc}") from exc
    return _validate_candidates_doc(data)


class ReviewApp:
    """Review state + atomic persistence of decisions."""

    def __init__(self, candidates_doc, decisions_path):
        _validate_candidates_doc(candidates_doc)
        self.council = candidates_doc["council"]
        self.candidates = candidates_doc["candidates"]
        self.by_id = {c["id"]: c for c in self.candidates}
        self.decisions_path = Path(decisions_path)
        self.decisions = {}
        self._lock = threading.RLock()
        self._load_decisions()

    def _load_decisions(self):
        if not self.decisions_path.exists():
            return
        try:
            raw = json.loads(self.decisions_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(
                f"cannot read decisions {self.decisions_path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("decisions file must be a JSON object")
        decisions = raw.get("decisions")
        if not isinstance(decisions, dict):
            raise ValueError("decisions file missing decisions mapping")
        for cid, rec in decisions.items():
            if cid not in self.by_id:
                raise ValueError(f"decision for unknown candidate {cid!r}")
            if not isinstance(rec, dict):
                raise ValueError(f"decision {cid!r} is not an object")
            if rec.get("decision") not in ("confirm", "reject"):
                raise ValueError(f"decision {cid!r} has invalid value")
            cand = self.by_id[cid]
            for field in ("public_body_slug", "source_key", "target_key"):
                if rec.get(field) != cand[field]:
                    raise ValueError(
                        f"decision {cid!r} does not match candidate {field}")
            self.decisions[cid] = {
                "decision": rec["decision"],
                "public_body_slug": rec["public_body_slug"],
                "source_key": rec["source_key"],
                "target_key": rec["target_key"],
            }

    def _save_decisions(self):
        parent = self.decisions_path.parent
        parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "council": self.council,
            "decisions": {
                cid: self.decisions[cid] for cid in sorted(self.decisions)
            },
        }
        text = json.dumps(payload, indent=1, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            dir=str(parent), prefix=".decisions-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, self.decisions_path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def state(self):
        with self._lock:
            confirm = sum(
                1 for d in self.decisions.values() if d["decision"] == "confirm")
            reject = sum(
                1 for d in self.decisions.values() if d["decision"] == "reject")
            return {
                "council": self.council,
                "candidates": self.candidates,
                "decisions": {
                    cid: self.decisions[cid] for cid in sorted(self.decisions)
                },
                "summary": {
                    "total": len(self.candidates),
                    "confirm": confirm,
                    "reject": reject,
                    "remaining": len(self.candidates) - confirm - reject,
                },
            }

    def decide(self, candidate_id, decision):
        with self._lock:
            if candidate_id not in self.by_id:
                raise KeyError(candidate_id)
            if decision not in ("confirm", "reject", "undo"):
                raise ValueError(f"unknown decision {decision!r}")
            updated = dict(self.decisions)
            if decision == "undo":
                updated.pop(candidate_id, None)
            else:
                cand = self.by_id[candidate_id]
                updated[candidate_id] = {
                    "decision": decision,
                    "public_body_slug": cand["public_body_slug"],
                    "source_key": cand["source_key"],
                    "target_key": cand["target_key"],
                }
            previous = self.decisions
            self.decisions = updated
            try:
                self._save_decisions()
            except BaseException:
                self.decisions = previous
                raise
            return self.state()

    def render_html(self):
        title = html.escape(self.council.replace("-", " ").title())
        state_json = json.dumps(self.state(), ensure_ascii=False)
        state_json = state_json.replace("</", "<\\/")
        return (HTML_TEMPLATE
                .replace("__TITLE__", title)
                .replace("__STATE__", state_json))


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>__TITLE__ name-merge review</title>
<style>
  :root {
    color-scheme: light;
    --bg: #f4f6f8;
    --card: #ffffff;
    --text: #17212b;
    --muted: #5a6875;
    --line: #d9e0e7;
    --accent: #0b6bcb;
    --confirm: #1b7f4b;
    --confirm-bg: #e7f7ee;
    --reject: #b42318;
    --reject-bg: #fdecea;
    --warn: #8a5a00;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      color-scheme: dark;
      --bg: #12171d;
      --card: #1b232c;
      --text: #eef3f7;
      --muted: #a3b1bf;
      --line: #33414f;
      --accent: #6cb6ff;
      --confirm: #6fd39c;
      --confirm-bg: #173326;
      --reject: #ff8f85;
      --reject-bg: #3b1c1a;
      --warn: #ffd07a;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font: 16px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  main { max-width: 820px; margin: 0 auto; padding: 24px 16px 48px; }
  h1 { font-size: 1.45rem; margin: 0 0 8px; }
  #summary { color: var(--muted); font-size: 0.95rem; }
  #progress {
    height: 8px; background: var(--line); border-radius: 999px;
    overflow: hidden; margin: 12px 0 20px;
  }
  #progress-bar {
    height: 100%; width: 0%; background: var(--accent);
    transition: width 120ms ease;
  }
  #card {
    background: var(--card); border: 1px solid var(--line);
    border-radius: 12px; padding: 20px; box-shadow: 0 1px 3px rgba(0,0,0,.06);
  }
  .topline {
    display: flex; justify-content: space-between; align-items: center;
    gap: 12px; margin-bottom: 16px;
  }
  .badge {
    display: inline-block; padding: 3px 10px; border-radius: 999px;
    font-size: 0.82rem; font-weight: 600; border: 1px solid var(--line);
    color: var(--muted);
  }
  .badge.confirmed { color: var(--confirm); background: var(--confirm-bg); border-color: currentColor; }
  .badge.rejected { color: var(--reject); background: var(--reject-bg); border-color: currentColor; }
  #position { color: var(--muted); font-size: 0.9rem; }
  .names {
    display: grid; grid-template-columns: 1fr auto 1fr; gap: 14px;
    align-items: center; margin: 10px 0 20px;
  }
  .namebox { min-width: 0; }
  .label { color: var(--muted); font-size: 0.8rem; text-transform: uppercase; letter-spacing: .04em; }
  .name { font-size: 1.35rem; font-weight: 700; overflow-wrap: anywhere; margin-top: 4px; }
  .meta { color: var(--muted); font-size: 0.9rem; margin-top: 6px; }
  .arrow { font-size: 1.8rem; color: var(--muted); }
  .buttons { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; }
  button {
    font: inherit; font-weight: 600; border: 1px solid var(--line);
    background: var(--card); color: var(--text); padding: 10px 16px;
    border-radius: 8px; cursor: pointer; min-height: 44px;
  }
  button:hover:not(:disabled) { border-color: var(--accent); }
  button:disabled { opacity: .45; cursor: default; }
  button.confirm { color: var(--confirm); border-color: var(--confirm); background: var(--confirm-bg); }
  button.reject { color: var(--reject); border-color: var(--reject); background: var(--reject-bg); }
  #hint { color: var(--muted); font-size: 0.86rem; margin-top: 14px; }
  #error { color: var(--warn); font-weight: 600; margin-top: 12px; min-height: 1.2em; }
  @media (max-width: 620px) {
    .names { grid-template-columns: 1fr; }
    .arrow { transform: rotate(90deg); justify-self: start; }
    button { flex: 1 1 auto; }
  }
</style>
</head>
<body>
<main>
  <h1>__TITLE__ name-merge review</h1>
  <div id="summary"></div>
  <div id="progress"><div id="progress-bar"></div></div>
  <section id="card">
    <div class="topline">
      <span id="status" class="badge">Undecided</span>
      <span id="position"></span>
    </div>
    <div class="names">
      <div class="namebox">
        <div class="label">Merge this form</div>
        <div id="source-name" class="name"></div>
        <div id="source-meta" class="meta"></div>
      </div>
      <div class="arrow" aria-hidden="true">→</div>
      <div class="namebox">
        <div class="label">Into this form</div>
        <div id="target-name" class="name"></div>
        <div id="target-meta" class="meta"></div>
      </div>
    </div>
    <div class="buttons">
      <button id="prev" type="button">← Previous</button>
      <button id="confirm" type="button" class="confirm">Confirm (Y)</button>
      <button id="reject" type="button" class="reject">Reject (N)</button>
      <button id="undo" type="button">Undo (U)</button>
      <button id="next" type="button">Next →</button>
    </div>
    <div id="hint">Keyboard: Y or Enter = confirm · N = reject · U = undo · ←/→ = navigate</div>
    <div id="error" role="alert"></div>
  </section>
</main>
<script id="initial-state" type="application/json">__STATE__</script>
<script>
let state = JSON.parse(document.getElementById('initial-state').textContent);
let index = 0;
let busy = false;
let errorMessage = '';

const el = (id) => document.getElementById(id);

function firstUndecided() {
  const i = state.candidates.findIndex((c) => !state.decisions[c.id]);
  return i === -1 ? 0 : i;
}

function formatRange(range) {
  if (!range || range.length !== 2 || !range[0] || !range[1]) return 'undated';
  return range[0] === range[1] ? range[0] : `${range[0]} – ${range[1]}`;
}

function occurrences(n) {
  return `${n} occurrence${n === 1 ? '' : 's'}`;
}

function render() {
  const total = state.candidates.length;
  const s = state.summary;
  el('summary').textContent =
    `${s.total - s.remaining} of ${s.total} decided · ` +
    `${s.confirm} confirmed · ${s.reject} rejected · ${s.remaining} remaining`;
  el('progress-bar').style.width = total ? `${100 * (s.total - s.remaining) / total}%` : '0%';
  el('error').textContent = errorMessage;

  if (!total) {
    el('status').textContent = 'No candidates';
    el('position').textContent = '0 / 0';
    el('source-name').textContent = '';
    el('target-name').textContent = '';
    el('source-meta').textContent = '';
    el('target-meta').textContent = '';
    for (const id of ['prev', 'confirm', 'reject', 'undo', 'next']) el(id).disabled = true;
    return;
  }

  index = ((index % total) + total) % total;
  const c = state.candidates[index];
  const decision = (state.decisions[c.id] || {}).decision || null;
  const status = el('status');
  status.textContent = decision === 'confirm' ? 'Confirmed' :
    decision === 'reject' ? 'Rejected' : 'Undecided';
  status.className = 'badge' + (decision === 'confirm' ? ' confirmed' :
    decision === 'reject' ? ' rejected' : '');
  el('position').textContent = `${index + 1} / ${total}`;
  el('source-name').textContent = c.source_display;
  el('source-meta').textContent =
    `${occurrences(c.source_count)} · ${formatRange(c.source_range)}`;
  el('target-name').textContent = c.target_display;
  el('target-meta').textContent =
    `${occurrences(c.target_count)} · ${formatRange(c.target_range)}`;

  el('prev').disabled = busy || total <= 1;
  el('next').disabled = busy || total <= 1;
  el('confirm').disabled = busy;
  el('reject').disabled = busy;
  el('undo').disabled = busy || !decision;
}

function move(delta) {
  if (busy || !state.candidates.length) return;
  index += delta;
  errorMessage = '';
  render();
}

function nextUndecidedFrom(start) {
  const total = state.candidates.length;
  for (let step = 1; step <= total; step++) {
    const i = (start + step) % total;
    if (!state.decisions[state.candidates[i].id]) return i;
  }
  return start;
}

async function decide(action) {
  if (busy || !state.candidates.length) return;
  const candidate = state.candidates[index];
  busy = true;
  errorMessage = '';
  render();
  try {
    const res = await fetch('/api/decision', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({candidate_id: candidate.id, decision: action}),
    });
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      throw new Error((data && data.error) || `Save failed (${res.status})`);
    }
    state = data;
    if (action === 'confirm' || action === 'reject') {
      index = nextUndecidedFrom(index);
    }
  } catch (err) {
    errorMessage = err && err.message ? err.message : 'Save failed';
  } finally {
    busy = false;
    render();
  }
}

el('prev').addEventListener('click', (e) => { e.currentTarget.blur(); move(-1); });
el('next').addEventListener('click', (e) => { e.currentTarget.blur(); move(1); });
el('confirm').addEventListener('click', (e) => { e.currentTarget.blur(); decide('confirm'); });
el('reject').addEventListener('click', (e) => { e.currentTarget.blur(); decide('reject'); });
el('undo').addEventListener('click', (e) => { e.currentTarget.blur(); decide('undo'); });

document.addEventListener('keydown', (ev) => {
  if (ev.metaKey || ev.ctrlKey || ev.altKey || ev.repeat) return;
  if (ev.key === ' ') return;
  if (ev.key === 'Enter' && document.activeElement &&
      document.activeElement.tagName === 'BUTTON') return;
  const key = ev.key;
  if (key === 'y' || key === 'Y' || key === 'Enter') {
    ev.preventDefault(); decide('confirm');
  } else if (key === 'n' || key === 'N') {
    ev.preventDefault(); decide('reject');
  } else if (key === 'u' || key === 'U') {
    ev.preventDefault(); decide('undo');
  } else if (key === 'ArrowLeft') {
    ev.preventDefault(); move(-1);
  } else if (key === 'ArrowRight') {
    ev.preventDefault(); move(1);
  }
});

index = firstUndecided();
render();
</script>
</body>
</html>
"""


def _make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "NameMergeReview/1.0"

        def log_message(self, fmt, *args):
            pass

        def _send(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _send_html(self, status, text):
            self._send(status, text.encode("utf-8"), "text/html; charset=utf-8")

        def do_GET(self):
            if self.path == "/":
                self._send_html(200, app.render_html())
            elif self.path == "/api/state":
                self._send_json(200, app.state())
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/decision":
                self._send_json(404, {"error": "not found"})
                return
            content_type = (self.headers.get("Content-Type") or "")
            if content_type.split(";", 1)[0].strip().lower() != "application/json":
                self._send_json(400, {"error": "Content-Type must be application/json"})
                return
            site = self.headers.get("Sec-Fetch-Site")
            if site and site not in ("same-origin", "none"):
                self._send_json(403, {"error": "cross-site request rejected"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except (TypeError, ValueError):
                self._send_json(400, {"error": "invalid content length"})
                return
            if length < 0 or length > MAX_BODY_BYTES:
                self._send_json(400, {"error": "request body too large"})
                return
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                self._send_json(400, {"error": "invalid JSON"})
                return
            if not isinstance(payload, dict):
                self._send_json(400, {"error": "body must be a JSON object"})
                return
            candidate_id = payload.get("candidate_id")
            decision = payload.get("decision")
            if not isinstance(candidate_id, str) or not candidate_id:
                self._send_json(400, {"error": "candidate_id required"})
                return
            if decision not in ("confirm", "reject", "undo"):
                self._send_json(400, {"error": "invalid decision"})
                return
            try:
                state = app.decide(candidate_id, decision)
            except KeyError:
                self._send_json(404, {"error": "unknown candidate"})
                return
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except OSError as exc:
                self._send_json(500, {"error": str(exc)})
                return
            self._send_json(200, state)

        def _method_not_allowed(self):
            self._send_json(405, {"error": "method not allowed"})

        def do_PUT(self):
            self._method_not_allowed()

        def do_DELETE(self):
            self._method_not_allowed()

        def do_PATCH(self):
            self._method_not_allowed()

        def do_OPTIONS(self):
            self._method_not_allowed()

    return Handler


class ReviewServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_server(app, port=0):
    return ReviewServer(("127.0.0.1", port), _make_handler(app))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Local review server for name-merge decisions")
    parser.add_argument("--candidates", required=True)
    parser.add_argument("--decisions", required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    try:
        doc = load_candidates(args.candidates)
        app = ReviewApp(doc, args.decisions)
        server = create_server(app, args.port)
    except (ValueError, OSError) as exc:
        print(f"Fatal: {exc}", file=sys.stderr)
        return 1
    print(f"Serving http://127.0.0.1:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
