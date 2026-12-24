#!/usr/bin/env python3
"""Decision store for the policy candidate review page."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_DECISIONS = {"ok", "not_ok"}
ALLOWED_ISSUE_TYPES = {"exclusion", "code-change"}

_DECISIONS_LOCK = threading.Lock()


def load_candidates(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("candidate file must contain a JSON list")
    return data


def load_decisions(path: Path) -> dict[str, dict]:
    path = Path(path)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    decisions = data.get("decisions", {}) if isinstance(data, dict) else {}
    if not isinstance(decisions, dict):
        raise ValueError("decisions must be a JSON object")
    return decisions


def save_decision(
    path: Path,
    candidate_id: str,
    decision: str,
    reason: str = "",
    issue_type: str | None = None,
    candidate: dict | None = None,
    reviewed_at: str | None = None,
) -> dict:
    if decision not in ALLOWED_DECISIONS:
        raise ValueError(f"invalid decision: {decision!r}")
    if issue_type not in {None, *ALLOWED_ISSUE_TYPES}:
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
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"decisions": decisions}, sort_keys=True, indent=2, ensure_ascii=False)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_text(payload + "\n", encoding="utf-8")
        os.replace(tmp_path, path)
        return record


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
