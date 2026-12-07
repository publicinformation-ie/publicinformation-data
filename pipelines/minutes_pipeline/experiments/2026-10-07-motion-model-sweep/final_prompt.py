#!/usr/bin/env python3
"""Run the production extraction (prompt, guards, chunking) over the 10-file sample.

MANUAL ONLY: live LLM calls. From the repo root:
    MOTIONS_LLM_PROVIDER=claude-cli uv run python .../final_prompt.py
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE.parents[3] / "src")]

from lib.llm_extract import motions_model  # noqa: E402
from steps.extract_motions.process import extract_one  # noqa: E402


def call(file):
    started = time.time()
    out = extract_one(file)
    return {"file_url": file["file_url"], "model": motions_model(),
            "motions": out["motions"], "skip_reason": out.get("skip_reason"),
            "elapsed_s": round(time.time() - started, 1)}


files = json.loads((HERE / "sample.json").read_text())["files"][:10]
with ThreadPoolExecutor(max_workers=3) as pool, (HERE / "final_prompt.jsonl").open("w") as fh:
    for rec in pool.map(call, files):
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n = None if rec["motions"] is None else len(rec["motions"])
        print(f"{rec['file_url'].rsplit('/', 1)[-1][:40]:42} motions={n} "
              f"{rec['elapsed_s']}s {rec['skip_reason'] or ''}", flush=True)
