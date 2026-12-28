# Steps Directory — Agent Instructions

For the top-level pipeline overview, see the parent [AGENTS.md](../AGENTS.md).

## Data-handling principle

When a step transforms or canonicalizes record data: **if a value cannot be reasonably and deterministically reconstructed, write an error to the step's `errors.json` and let a human reviewer handle it.** Do not reconstruct with fragile heuristics, and never silently null or rewrite a field to make it fit — a false positive or a silent loss of information is worse than an explicit, reviewable error. See the [Core Data-Handling Principle](../../../AGENTS.md#core-data-handling-principle) in the top-level AGENTS.md.

## Writing records and errors

Use `IncrementalWriter` and always pass `input_path`, the file the step reads (`args.input`, or the real source file if `--input` is only a folder; `None` for a temporary writer). Without it an interrupted run is resumed even after the input has changed. `tests/test_step_writer_usage.py` enforces this.

- Pass `target_public_body` / `target_key` if the step is scoped. An unscoped `--force` writer clears `errors.json`.
- To have a body processed again on the next ordinary run, call `keep_pending(body_id)` before saving its records: `append()` also saves the ID, so it survives a crash.
- Write any extra output file before the `append()` it belongs to. A resumed run does not read finished items again.
- Log errors with `append_error` / `append_errors` as they happen, before saving the item's record, so a resume neither loses nor repeats them.
- Call `writer.flush_errors()` before exiting on purpose without `finalize()`, and `writer.discard()` for a temporary writer.
- An item is done once a record with its key is appended: give each item's append at least one keyed record.
- To replace a record, remove it from `writer.results` and its key from `writer.processed_keys` before appending.

See [Interrupted runs and resuming](../AGENTS.md#interrupted-runs-and-resuming).

## Quick Start: Running Steps

**To run all steps via the process script:**
```bash
cd ..
uv run python process.py --force --stop-on-error
```

**To run from a specific step:**
```bash
cd ..
uv run python process.py --from <step_name> --force --stop-on-error
```

**To run a single step directly:**
```bash
PYTHONPATH=.. python <step_name>/process.py \
  --input ../<previous_step>/output.json \
  --output <step_name>/output.json \
  --force
```

> **Note:** Use the process script for normal operation. Direct step execution is for testing/debugging only.

## Keeping documentation in sync

**When you add, remove, or rename a pipeline step, you must update the following files:**

1. **`../pipeline.json`** — the authoritative step order. Add, remove, or reorder the step name in the `"steps"` array.
2. **`README.md`** (this directory) — update the step sequence table to match `pipeline.json` exactly. Each row should have the correct step number, a link to the step subdirectory, and a one-sentence description.
3. **`<step>/README.md`** — create a README in the new step's directory following the same format as the existing step READMEs (what it does, input, output, notable files).
4. **Run `uv run python scripts/generate_pipeline_docs.py` from the repository root** to refresh generated pipeline summaries in the top-level `AGENTS.md`.

**When you change what a step does** (its inputs, outputs, key behaviour, or notable files), update that step's `README.md` to reflect the change.

**When you add or remove a merger in `export_status/process.py`**, update the `export_status/README.md` table and the parent `AGENTS.md` merger table accordingly.

## Checklist for adding a new step

- [ ] Create `steps/<new_step>/` directory with `__init__.py` and `process.py`
- [ ] Add the step name to `../pipeline.json` in the correct position
- [ ] Write `steps/<new_step>/README.md`
- [ ] Update the sequence table in `steps/README.md`
- [ ] If the step contributes to the export status, add a merger to `export_status/process.py` and update `export_status/README.md`
