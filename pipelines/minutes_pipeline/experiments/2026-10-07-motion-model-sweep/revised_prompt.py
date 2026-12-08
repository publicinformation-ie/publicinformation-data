#!/usr/bin/env python3
"""Revised prompt (verbatim wording, fewer non-motions) over the 10-file sample.

MANUAL ONLY: live LLM calls. Run from the repo root:
    uv run python .../2026-10-07-motion-model-sweep/revised_prompt.py <model> [N]
<model> is claude-haiku-5-5 (Claude Code CLI) or an opencode-go/<id>.
Results append to revised_prompt.jsonl; finished (model, file) pairs are skipped.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import claude_haiku  # sets up sys.path
from claude_haiku import HERE
from lib.llm_extract import _call_backend_with_effort
from prompt_ab import parse_motions, select_files
from steps.extract_motions.process import build_user_prompt

CLAUSE = (
    "\nCopy 'motion_text' word for word from the minutes: do not reword, summarise "
    "or complete it, and do not use an agenda heading in place of the motion's own "
    "wording. Where the motion is quoted, copy the quoted wording. If the motion is "
    "not set out in its own words, copy the sentence that records the decision. "
    "Do not include votes of sympathy or congratulations, or suggestions and "
    "discussion points that were not formally proposed to the meeting."
)
SYSTEM = claude_haiku.OLD_PROMPT + CLAUSE
OUT = HERE / "revised_prompt.jsonl"


def call(model, file):
    if model == claude_haiku.MODEL:
        return claude_haiku.call(file, SYSTEM)
    started = time.time()
    raw = None
    try:
        raw = _call_backend_with_effort(SYSTEM, build_user_prompt(file), model, None)
        motions, date, error = parse_motions(raw)
    except Exception as exc:  # fail closed into the record
        motions, date, error = None, None, f"{type(exc).__name__}: {exc}"[:300]
    return {"file_url": file["file_url"], "model": model, "motions": motions,
            "stated_date": date, "error": error,
            "elapsed_s": round(time.time() - started, 1), "raw": raw}


def main():
    model = sys.argv[1]
    sample = json.loads((HERE / "sample.json").read_text())
    files = select_files(sample, int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    done = set()
    if OUT.exists():
        done = {(r["model"], r["file_url"])
                for r in map(json.loads, OUT.read_text().splitlines())}
    todo = [f for f in files if (model, f["file_url"]) not in done]
    with ThreadPoolExecutor(max_workers=3) as pool, OUT.open("a") as fh:
        for rec in pool.map(lambda f: call(model, f), todo):
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            n = None if rec["motions"] is None else len(rec["motions"])
            print(f"{model:28} {rec['file_url'].rsplit('/', 1)[-1][:40]:42} motions={n} "
                  f"{rec['elapsed_s']}s {rec['error'] or ''}", flush=True)


if __name__ == "__main__":
    main()
