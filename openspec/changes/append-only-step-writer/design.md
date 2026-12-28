# Append-only step writer: design

Approved in conversation on 2026-12-28.

## Why

`IncrementalWriter.append()` rewrites the whole `output.json` after every item. For a
full forced run that is about 266 GB of writes across nine FOI steps and 773 GB across
three minutes steps (calculated from the current outputs). Six of those FOI steps need
about 7 seconds of work without the rewrites. File size is not the cause: the largest
output (143 MB) loads or saves in about half a second.

## Goals

- Write each item once during a step, and `output.json` once at the end.
- See progress and errors while a step runs.
- Keep finished items after a crash, including paid LLM and OCR results.
- Leave `output.json` and `errors.json` in today's format and place.

## Non-goals

- No new storage format or database. No change to published data.
- No automatic stop after too many errors.
- Network, OCR and LLM time is unchanged.
- `document_pipeline` steps that collect errors in memory and write them at the end stay
  as they are: about 50 items per run, so there is little to gain.

## Approaches

1. **Append-only partial file, one final write (chosen).** Small change in one place;
   every reader of `output.json` is unaffected.
2. Save every N items: still quadratic, and loses up to N items in a crash.
3. SQLite or Parquet: loses readable files and diffs, and over 100 scripts read
   `output.json`, to speed up loads that already take under a second.

## Behaviour

**Files.** While a step runs, its folder holds `output.partial.ndjson` (a header line,
then one line per record) and `errors.partial.ndjson`. Both are gitignored: they can hold
unredacted source text. Lines are flushed to the operating system as they are written,
so they survive a killed process. They are not forced to disk, so a power cut can lose
the last few.

**Finish.** `finalize()` writes `output.json` and `errors.json` atomically, then deletes
the partial files.

**Resume.** An ordinary run that finds a partial file continues it when the input file is
unchanged (same size and modified time) and the scope is the same.

| Situation | What happens |
|---|---|
| Same input, same scope | Continue; finished items are not redone |
| `--force` | Start again |
| Input changed | Start again; the old partial file is kept as `output.partial.stale.ndjson` |
| Different `--public-body` or `--doc` | Stop, saying to finish the earlier run or pass `--force` |

If the interrupted run was forced, starting again after an input change also ignores the
old `output.json`; otherwise its records would look already processed. A half-written last
line is dropped; any other unreadable line stops the run.

**Staleness.** A step with a partial file is never "up to date", in `process.py` or in
`scripts/pipeline_status.py`, which shows it as `partial`. Until now a crashed step left a
half-finished `output.json` that could be skipped as current.

**Progress.** One line on stderr with items done and errors so far: updated in place in a
terminal, every 10 seconds otherwise. Each error prints as its type and message, up to 5
per type per run, then a pointer to the errors file. Context is not printed.

**Errors.** `append_error` and `append_errors` add lines while the step has an open partial
file, including from worker processes, and behave as today otherwise. On an unscoped
`--force`, the writer clears old errors. Three steps never did, so their counts are
inflated: `extract_disclosures_normalize_rows` holds 8,058 entries, 1,103 distinct.

**Also included.** `normalize_disclosure_cells` stops rewriting its 12 MB `changes.json`
per item. Header and status normalisation are cached (idea from
`scripts/replay_foi_rows.py`), which takes four FOI steps from about 17 s to 11 s.

## Relation to other work

`feat/foi-html-log-extraction` adds `keep_pending()` to `IncrementalWriter`. New logic goes
in its own module, so the overlap is small. Its `replay_foi_rows.py` replaces `append()`
with a version that skips saving; that keeps working, and becomes unnecessary once both
sides of a comparison have this change.

## Calls made while writing this up

- The stale partial file is kept rather than deleted, because it may hold paid results.
- A scope mismatch stops rather than discards, for the same reason.
- Clearing old errors on `--force`, and the 5-per-type print limit.
