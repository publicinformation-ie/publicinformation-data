# Haiku 5.5 vs deepseek for motion extraction (2026-12-07)

Is `claude-haiku-5-5` cheaper per file than deepseek at similar accuracy? Both run
through OpenCode Go on 30 frozen files, under the old and new system prompts, with
the new prompt repeated: 180 file runs. The answer is in `REPORT.md`.

## Commands (from the repository root)

`E=pipelines/minutes_pipeline/experiments/2026-12-07-haiku-vs-deepseek`

| Step | Command | Cost |
|---|---|---|
| Draw the sample (once; `sample.json` is frozen) | `uv run python -I $E/sample_draw.py --source-pipeline <pipelines/minutes_pipeline with extract_motions output> --work-dir "$(mktemp -d)"` | free; downloads from meath.ie |
| Check both models answer | `uv run python $E/run_arms.py --preflight` | **paid** (three tiny calls) |
| Run the arms | `uv run python $E/run_arms.py` | **paid**, about $1, stops at $3 |
| Write the report | `uv run python $E/write_report.py` | free, offline |

A rerun of `run_arms.py` resumes: recorded file runs, including failures, are never
repeated. An account or quota error (HTTP 401, 402, 403, 429, or no key) stops the
run without recording that file.

## Files

| File | What it is |
|---|---|
| `new_meath_crawl.json` | the 107 new Meath links from the 2026-12 test crawl |
| `prompts.py` | frozen copies of the old and new system prompts |
| `sample_draw.py`, `sample.json` | the seeded draw and the 30 files with their text |
| `run_arms.py` | runner, metering, resume |
| `prices.json` | gateway list prices on the day of the run |
| `results.jsonl` | one line per file run, with billed usage |
| `checks.py` | deterministic checks and one-to-one matching |
| `write_report.py`, `REPORT.md` | the decision rule and its output |
| `notes.md` | optional extra limitations, appended to the report |

Nothing here writes a pipeline step's output or anything under `public/`.
