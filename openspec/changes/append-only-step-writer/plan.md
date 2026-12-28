# Append-only step writer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Steps write each item once, show errors live, and resume after a crash, with unchanged final files.

**Architecture:** A new `src/lib/step_journal.py` owns the partial files and progress output. `IncrementalWriter` and `append_error(s)` use it. The runner and status script treat a partial file as unfinished work.

**Tech Stack:** Python 3.14 standard library, pytest.

**Spec:** `openspec/changes/append-only-step-writer/design.md`

## Changes after review

`design.md` is current. Where the tasks below differ from it, the review replaced them: one
journal line per append (`{"records", "replaced", "dirty"}`), sha256 content fingerprints
instead of size and modified time, the scope rules for `--force`, error types only in
progress output, and recovery commands built from the partial file's header. Tests:
`test_writer_crash_safety.py` and the seeded `test_writer_random_crashes.py`.

## Global Constraints

- Final `output.json` and `errors.json`: same path, structure, indent and record order as today.
- Partial names: `<output stem>.partial.ndjson`, `errors.partial.ndjson`; stale copies `<output stem>.partial.stale-<n>.ndjson`. All gitignored.
- No new dependencies. No network or paid step is run for this work.
- Existing tests may gain a `finalize()` call or an `input_path`; their expected values do not change.
- Work only in this worktree; the main checkout is in use by another session.

## Review Focus

- Crash after a step evicted old records: resume must not publish old and new versions of one item (Task 2).
- Crash of a run that evicted upstream-dirty bodies: resume must not redo or lose them, and must still cascade the IDs (Task 2).
- Errors logged by worker processes while the parent holds the partial file (Task 3).
- An item that logged an error, then crashed before it was saved: its error must not appear twice after resume (Task 3).
- `find_foi_pages --retry` uses a temporary writer that never finalizes: no partial files left, no errors lost (Task 4).

---

### Task 1: Journal module

**Files:** Create `src/lib/step_journal.py`; Modify `.gitignore`; Test `tests/test_step_journal.py`

**Interfaces, produces:**
- `partial_path(output_path: Path) -> Path`
- `fingerprint(path: Path | None) -> list[int] | None` (`[size, mtime_ns]`)
- `class Journal`: `Journal.create(path, header: dict)`, `Journal.reopen(path)`, `.append(records: list[dict])`, `.close()`
- `read_journal(path) -> tuple[dict, list[dict]]` (header, records); raises `ValueError` naming path and line
- `class Progress(stream, interval=10.0)`: `.items(n)`, `.error(error: dict)`, `.done()`

- [ ] **Step 1: Failing tests**
  - append three records in two calls: `read_journal` returns the header and the records in order, readable before `close()`
  - last line truncated: that record is dropped, and `reopen` + `append` gives a valid file
  - corrupt middle line: `ValueError` matching the file name and `line 3`
  - records with newlines, `é` and U+2028 round-trip unchanged
  - `Progress` on a non-tty with 7 errors of one type: 5 messages, 1 pointer line, no `context` values
- [ ] **Step 2:** `uv run pytest tests/test_step_journal.py -q`; expect import error
- [ ] **Step 3:** Implement. One line-buffered write and flush per `append()`. `reopen` truncates an incomplete last line first.
- [ ] **Step 4:** Same command; expect pass. Confirm `git check-ignore` matches all three names.
- [ ] **Step 5:** Commit `feat(lib): add an append-only step journal`

### Task 2: Writer uses the journal

**Files:** Modify `src/lib/file_utils.py` (`IncrementalWriter`); Test `pipelines/foi_pipeline/tests/test_file_utils.py`

**Interfaces, produces:** `IncrementalWriter(..., input_path=None)`; `append(items)` and `finalize() -> int` as before; new `discard() -> None`.

Header: `{"version": 1, "step", "input": fingerprint, "output": fingerprint, "scope": [target_public_body, target_key], "base": "empty" | "output", "evicted_body_ids", "dirty_body_ids", "consumed_body_ids", "override_keys"}`

Control lines: evicted bodies (evictions after construction), replaced keys (a key with records that the step removed from `processed_keys` before appending it) and `finalizing` (just before `output.json` is written). The first two also drop journal records written before them.

Resume state: base records (none if `"empty"`), minus evicted bodies, the target key and replaced keys, plus the journal records. Restore the dirty IDs. Do not evict again: a dirty upstream always has a new fingerprint. If there is a `finalizing` line and `output.json`'s fingerprint differs from the header's, load `output.json` whole, ignore the journal records and start a new journal.

- [ ] **Step 1: Failing tests**
  - 100 appends call `write_json` for `output.json` once in total, and total journal bytes are under twice the records' size
  - before `finalize()` an existing `output.json` is byte-identical to before; after, the partial file is gone
  - crash (drop the writer without finalize) then new writer: finished keys are processed; final file equals an uninterrupted run's, apart from `completed_at`
  - each row of the design's resume table, including forced-then-changed-input starting from empty; scope mismatch raises `ValueError` containing `--force`
  - crash after a step removed a record from `writer.results` and appended its replacement: one copy after resume
  - crash of a dirty run: evicted body not redone, and own `dirty_ids.json` contains it after `finalize()`
  - `append([])` writes no record; an override record appears once after resume
- [ ] **Step 2:** `cd pipelines/foi_pipeline && uv run pytest tests/test_file_utils.py -q`; expect the new tests to fail
- [ ] **Step 3:** Implement. Create the journal in the constructor, after evictions are known.
- [ ] **Step 4:** Same command; expect pass
- [ ] **Step 5:** Commit `perf(lib): write each item once and output.json at the end`

### Task 3: Errors use the journal

**Files:** Modify `src/lib/file_utils.py` (`append_error`, `append_errors`, `finalize`); Test `test_file_utils.py`

**Rule:** if `errors.partial.ndjson` exists in the step folder, append to it under the existing lock; otherwise rewrite `errors.json` as today. The constructor creates it; `finalize()` and `discard()` fold it into `errors.json` and delete it. `flush_errors()` folds and keeps both partial files; call it before a deliberate error exit (`publish_bundles` guard, `find_local_authorities`). Each open writer registers an `atexit` hook that does the same.

- [ ] **Step 1: Failing tests**
  - 100 errors with an open writer: `errors.json` written once, all 100 present in order
  - no open writer: `errors.json` updated immediately
  - errors from 4 processes with the parent's writer open: all present after `finalize()`
  - crash and resume: errors from before the crash kept; one repeated with a different timestamp appears once
  - unscoped `force=True` clears earlier errors; a scoped or ordinary run keeps them
- [ ] **Step 2:** Run; expect failures. **Step 3:** Implement. **Step 4:** Run; expect pass
- [ ] **Step 5:** Commit `perf(lib): append errors during a step and write errors.json once`

### Task 4: Update the steps

**Files:** every `pipelines/*/steps/*/process.py` that builds an `IncrementalWriter`; Test `tests/test_step_writer_usage.py`

- [ ] **Step 1: Failing test:** parse each `process.py` with `ast`; every `IncrementalWriter(` call passes `input_path`. The `find_foi_pages` retry writer passes `None`.
- [ ] **Step 2:** Pass `input_path=args.input` at each call
- [ ] **Step 3:** `find_foi_pages.retry()`: call `retry_writer.discard()` in its `finally`. Test: no `*.partial.ndjson` left and its errors are in `errors.json`.
- [ ] **Step 4:** `extract_disclosures_normalize_header` and `extract_disclosures_split_combined_columns`: replace the in-memory error list with `append_errors(step_dir, ...)` per file, after clearing `errors.json` at the start. Test: an error logged before a crash survives resume.
- [ ] **Step 5:** `normalize_disclosure_cells`: journal changes to `changes.partial.ndjson` and write `changes.json` once. Test: same final `changes.json` as before for its fixture.
- [ ] **Step 6:** `ocr_minutes_files._evict_thin_output_records`: remove its direct write of `output.json`; `finalize()` follows immediately.
- [ ] **Step 7:** Run every suite in `AGENTS.md` "Tests", plus each other `pipelines/*/tests`; expect pass
- [ ] **Step 8:** Commit `perf(pipelines): move steps to the append-only writer`

### Task 5: Runner and status

**Files:** Modify `src/lib/pipeline_runner.py` (`is_stale`), `scripts/pipeline_status.py` (`read_steps`); Test their existing test files

- [ ] **Step 1: Failing tests:** `is_stale` is True for an output newer than its input with a partial file beside it; `read_steps` gives state `partial`, and the suggested commands are `--from <step> --to <step>` without `--force`, then `--from <next step> --force` (omitted when the partial step is last), paid steps labelled
- [ ] **Step 2:** Run; expect failures. **Step 3:** Implement. **Step 4:** Run; expect pass
- [ ] **Step 5:** Commit `fix(runner): never skip an interrupted step`

### Task 6: Cache header and status lookups

**Files:** Modify `src/lib/text_utils.py` (`normalize_header`), `src/lib/status_map.py` (`_canonicalize_status_once`)

- [ ] **Step 1: Test:** `normalize_header` still returns a list, `None` and an int unchanged
- [ ] **Step 2:** Move the string branch to `_normalize_header_text(value: str) -> str` with `functools.lru_cache(maxsize=None)`; add the same decorator to `_canonicalize_status_once`
- [ ] **Step 3:** Run root and FOI suites; commit `perf(foi): cache header and status normalisation`

### Task 7: Prove it and document it

**Files:** Modify `pipelines/foi_pipeline/AGENTS.md`, `pipelines/foi_pipeline/steps/AGENTS.md`, `AGENTS.md`

- [ ] **Step 1:** Baseline: run `assess_table_structure` to `extract_disclosures_deduplicate` on `origin/main` code in a temporary tree, from the committed transform output, with `append()` patched not to save (as `replay_foi_rows.py` does, to avoid about 230 GB of writes)
- [ ] **Step 2:** Run the same window through the real `process.py --force --stop-on-error` in this worktree. Every step's `output.json` must match the baseline, ignoring `metadata.completed_at`. Record elapsed time and bytes written.
- [ ] **Step 3:** Kill a real step mid-run with `kill -9`, rerun without `--force`, and compare with the baseline again
- [ ] **Step 4:** Document partial files, `tail -f`, resuming, and the `input_path` rule for new steps
- [ ] **Step 5:** Run all suites, `uv run pyright` and `generate_pipeline_docs.py --check`; commit `docs(pipelines): describe partial files and resuming`
