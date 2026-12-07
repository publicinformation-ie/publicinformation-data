#!/usr/bin/env python3
"""Run Claude Haiku (Claude Code CLI, no tools) over the prompt A/B sample.

Same production system prompt, user prompt, files and parser as prompt_ab.py.
Differences: temperature cannot be set, and elapsed time includes CLI start-up.
MANUAL ONLY: uses the logged-in Claude account. Run from the repo root:
    uv run python pipelines/minutes_pipeline/experiments/2026-10-07-motion-model-sweep/claude_haiku.py [N]
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE.parents[3] / "src"), str(HERE)]

from prompt_ab import parse_motions, select_files  # noqa: E402
from steps.extract_motions.process import build_user_prompt  # noqa: E402

# The production prompt at the time of these runs, frozen so reruns match.
OLD_PROMPT = (
    "Return ONLY valid JSON. No markdown, no extra text, no code fences.\n"
    "Schema: {\"meeting_date\": \"YYYY-MM-DD\" or null, "
    "\"motions\": [{\"motion_text\": \"string\", \"proposer\": \"string or null\", "
    "\"seconder\": \"string or null\", \"status_label\": "
    "\"carried|carried_as_amended|not_carried|withdrawn|deferred|not_recorded\"}]}"
    "\nExtract motions from Irish local-authority council meeting minutes. "
    "A motion is a formal proposal put to a vote (often starting "
    "'That the council…' or 'Proposed by…'). "
    "'meeting_date' is the ISO date (YYYY-MM-DD) when stated in the document "
    "(full calendar date only), otherwise null."
)
MODEL = "claude-haiku-5-5"
OUT = HERE / "claude_haiku.jsonl"
# Force the logged-in account rather than any API key or alternative backend.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}


def call(file, system=OLD_PROMPT):
    with tempfile.TemporaryDirectory() as empty:
        started = time.time()
        try:
            run = subprocess.run(
                ["claude", "-p", "--model", MODEL, "--system-prompt", system,
                 "--tools", "", "--safe-mode", "--strict-mcp-config",
                 "--no-session-persistence", "--output-format", "json"],
                input=build_user_prompt(file), capture_output=True, text=True,
                cwd=empty, env=ENV, timeout=600)
            out = json.loads(run.stdout)
            if out.get("is_error"):
                raise RuntimeError(str(out.get("result"))[:200])
            motions, date, error = parse_motions(out["result"])
        except Exception as exc:  # fail closed into the record
            out, motions, date, error = {}, None, None, f"{type(exc).__name__}: {exc}"[:300]
    return {"file_url": file["file_url"], "model": MODEL, "motions": motions,
            "stated_date": date, "error": error, "elapsed_s": round(time.time() - started, 1),
            "usage": out.get("usage"), "model_usage": out.get("modelUsage"),
            "turns": out.get("num_turns"), "stop_reason": out.get("stop_reason"),
            "raw": out.get("result")}


def main():
    sample = json.loads((HERE / "sample.json").read_text())
    files = select_files(sample, int(sys.argv[1]) if len(sys.argv) > 1 else 10)
    done = set()
    if OUT.exists():
        done = {json.loads(line)["file_url"] for line in OUT.read_text().splitlines()}
    with ThreadPoolExecutor(max_workers=3) as pool, OUT.open("a") as fh:
        for rec in pool.map(call, [f for f in files if f["file_url"] not in done]):
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            n = None if rec["motions"] is None else len(rec["motions"])
            print(f"{rec['file_url'].rsplit('/', 1)[-1][:50]:52} motions={n} "
                  f"{rec['elapsed_s']}s turns={rec['turns']} {rec['stop_reason']} "
                  f"models={list(rec['model_usage'] or {})} {rec['error'] or ''}")


if __name__ == "__main__":
    main()
