#!/usr/bin/env python3
"""Decision store for the policy candidate review page."""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ALLOWED_DECISIONS = {"ok", "not_ok"}
ALLOWED_ISSUE_TYPES = {"exclusion", "code-change"}
MAX_BODY_BYTES = 1024 * 1024

REVIEW_DIR = Path(__file__).resolve().parent
DEFAULT_CANDIDATES = REVIEW_DIR.parent / "steps" / "export_inventory" / "document_candidates.json"
DEFAULT_DECISIONS = REVIEW_DIR / "decisions.json"
DEFAULT_PAGE = REVIEW_DIR / "index.html"

_DECISIONS_LOCK = threading.Lock()


class DecisionFileError(ValueError):
    """The on-disk decisions file is malformed."""


def load_candidates(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("candidate file must contain a JSON list")
    return data


def load_decisions(path: Path) -> dict[str, dict]:
    path = Path(path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DecisionFileError(f"invalid JSON in decisions file: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("decisions"), dict):
        raise DecisionFileError(
            "decisions file must be a JSON object with a 'decisions' object"
        )
    return data["decisions"]


def _write_decisions(path: Path, decisions: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"decisions": decisions}, sort_keys=True, indent=2, ensure_ascii=False)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(payload + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def save_decision(
    path: Path,
    candidate_id: str,
    decision: str,
    reason: str = "",
    issue_type: str | None = None,
    candidate: dict | None = None,
    reviewed_at: str | None = None,
) -> dict:
    if not isinstance(decision, str) or decision not in ALLOWED_DECISIONS:
        raise ValueError(f"invalid decision: {decision!r}")
    if issue_type is not None and (
        not isinstance(issue_type, str) or issue_type not in ALLOWED_ISSUE_TYPES
    ):
        raise ValueError(f"invalid issue_type: {issue_type!r}")
    if decision == "ok" and issue_type is not None:
        raise ValueError("issue_type is only allowed for not_ok")
    if decision == "not_ok":
        if issue_type not in ALLOWED_ISSUE_TYPES:
            raise ValueError("not_ok requires issue_type 'exclusion' or 'code-change'")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("not_ok requires a non-blank reason")

    path = Path(path)
    with _DECISIONS_LOCK:
        decisions = load_decisions(path)
        if candidate is None:
            if candidate_id not in decisions:
                raise ValueError(f"unknown candidate_id: {candidate_id!r}")
            existing = decisions[candidate_id]
            title = existing.get("title_as_listed", "")
            url = existing.get("url", "")
        else:
            title = candidate.get("title_as_listed", "")
            url = candidate.get("url", "")

        record = {
            "decision": decision,
            "reason": reason.strip() if decision == "not_ok" else "",
            "issue_type": issue_type if decision == "not_ok" else None,
            "reviewed_at": reviewed_at or datetime.now(timezone.utc).isoformat(),
            "title_as_listed": title,
            "url": url,
        }
        decisions[candidate_id] = record
        _write_decisions(path, decisions)
        return record


def clear_decision(path: Path, candidate_id: str) -> bool:
    path = Path(path)
    with _DECISIONS_LOCK:
        decisions = load_decisions(path)
        if candidate_id not in decisions:
            return False
        del decisions[candidate_id]
        _write_decisions(path, decisions)
        return True


def build_state(candidates_path: Path, decisions_path: Path) -> dict:
    candidates = load_candidates(candidates_path)
    decisions = load_decisions(decisions_path)
    candidate_ids = {c.get("candidate_id") for c in candidates}

    reviewed = 0
    ok = 0
    not_ok = 0
    code_change = 0
    for c in candidates:
        record = decisions.get(c.get("candidate_id"))
        if record is None:
            continue
        reviewed += 1
        if record.get("decision") == "ok":
            ok += 1
        elif record.get("decision") == "not_ok":
            not_ok += 1
        if record.get("issue_type") == "code-change":
            code_change += 1

    total = len(candidates)
    stale = sorted(cid for cid in decisions if cid not in candidate_ids)
    return {
        "candidates": candidates,
        "decisions": decisions,
        "summary": {
            "total": total,
            "reviewed": reviewed,
            "ok": ok,
            "not_ok": not_ok,
            "code-change": code_change,
            "remaining": total - reviewed,
            "stale_decision_ids": stale,
        },
    }


def _json_bytes(value) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def make_handler(candidates_path: Path, decisions_path: Path, page_path: Path):
    candidates_path = Path(candidates_path)
    decisions_path = Path(decisions_path)
    page_path = Path(page_path)

    class ReviewHandler(BaseHTTPRequestHandler):
        server_version = "PolicyCandidateReview/1.0"

        def log_message(self, fmt, *args):
            sys.stderr.write(
                "%s - %s\n" % (self.log_date_time_string(), fmt % args)
            )

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, value) -> None:
            self._send(status, "application/json; charset=utf-8", _json_bytes(value))

        def do_GET(self):
            route = urlsplit(self.path).path
            if route == "/":
                try:
                    page = page_path.read_bytes()
                except FileNotFoundError:
                    self._send_json(404, {"error": "review page not found"})
                    return
                self._send(200, "text/html; charset=utf-8", page)
            elif route == "/api/state":
                try:
                    state = build_state(candidates_path, decisions_path)
                except (OSError, ValueError) as exc:
                    self._send_json(500, {"error": str(exc)})
                    return
                self._send_json(200, state)
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self):
            route = urlsplit(self.path).path
            if route != "/api/decision":
                self._send_json(404, {"error": "not found"})
                return

            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._send_json(400, {"error": "invalid Content-Length"})
                return
            if length < 0 or length > MAX_BODY_BYTES:
                self._send_json(413 if length > MAX_BODY_BYTES else 400,
                                {"error": "invalid request body size"})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "invalid JSON body"})
                return
            if not isinstance(payload, dict):
                self._send_json(400, {"error": "body must be a JSON object"})
                return

            candidate_id = payload.get("candidate_id")
            if not isinstance(candidate_id, str) or not candidate_id:
                self._send_json(400, {"error": "candidate_id is required"})
                return
            try:
                candidates = load_candidates(candidates_path)
            except (OSError, ValueError) as exc:
                self._send_json(500, {"error": str(exc)})
                return
            candidate = next(
                (c for c in candidates if c.get("candidate_id") == candidate_id),
                None,
            )
            if candidate is None:
                self._send_json(404, {"error": "unknown candidate_id"})
                return

            reason = payload.get("reason", "")
            if reason is None:
                reason = ""
            issue_type = payload.get("issue_type")
            try:
                record = save_decision(
                    decisions_path,
                    candidate_id,
                    payload.get("decision"),
                    reason,
                    issue_type,
                    candidate=candidate,
                )
            except DecisionFileError as exc:
                self._send_json(500, {"error": str(exc)})
                return
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            self._send_json(200, record)

        def do_DELETE(self):
            parsed = urlsplit(self.path)
            if parsed.path != "/api/decision":
                self._send_json(404, {"error": "not found"})
                return
            candidate_id = parse_qs(parsed.query).get("candidate_id", [""])[0]
            if not candidate_id:
                self._send_json(400, {"error": "candidate_id is required"})
                return
            try:
                decisions = load_decisions(decisions_path)
                if candidate_id in decisions:
                    removed = clear_decision(decisions_path, candidate_id)
                    self._send_json(200, {"cleared": removed})
                    return
                candidates = load_candidates(candidates_path)
            except (OSError, ValueError) as exc:
                self._send_json(500, {"error": str(exc)})
                return
            if any(c.get("candidate_id") == candidate_id for c in candidates):
                self._send_json(200, {"cleared": False})
                return
            self._send_json(404, {"error": "unknown candidate_id"})

    return ReviewHandler


def _detect_lan_ip() -> str | None:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
        finally:
            sock.close()
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass

    for command in (["hostname", "-I"], ["ipconfig", "getifaddr", "en0"]):
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=2
            )
        except (OSError, subprocess.SubprocessError):
            continue
        for part in result.stdout.split():
            if part and not part.startswith("127."):
                return part
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Serve the policy candidate review page on the LAN."
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--decisions", type=Path, default=DEFAULT_DECISIONS)
    args = parser.parse_args(argv)

    handler = make_handler(args.candidates, args.decisions, DEFAULT_PAGE)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Serving on http://{args.host}:{args.port}", flush=True)
    if args.host == "0.0.0.0":
        lan_ip = _detect_lan_ip()
        if lan_ip:
            print(f"LAN URL: http://{lan_ip}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping review server.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
