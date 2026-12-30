# FOI Pipeline - Agent Documentation

This document explains how the FOI pipeline processes public body data for the publicinformation.ie project. For human-facing documentation, see README files in each directory.

## Overview

The pipeline is a series of Python steps (defined in [`pipeline.json`](pipeline.json)) that discover Irish public bodies, validate and enrich their contact information, extract disclosure data, and consolidate results into a final status output consumed by the website.

## Quick Start

**To run the full pipeline:**
```bash
uv run python process.py --force --stop-on-error
```

**To run from a specific step:**
```bash
uv run python process.py --from export_status --force --stop-on-error
```

**To run only up to a specific step (inclusive):**
```bash
uv run python process.py --to export_status --force --stop-on-error
```

**To run an inclusive window of steps:**
```bash
uv run python process.py --from find_foi_pages --to get_foi_emails --force --stop-on-error
```

> **Always use `process.py` rather than calling individual step scripts directly.** This ensures dependencies are respected and prevents redundant execution. `process.py --from <step> --force` (see above) covers running "just one step forward" — reach for direct step invocation only for isolated debugging.

**To run a single step manually (debugging only):**
```bash
cd pipelines/foi_pipeline
PYTHONPATH=".:../../src" python steps/export_status/process.py \
  --input steps/extract_disclosures_canonicalize/output.json \
  --output steps/export_status/output.json \
  --force
```
`PYTHONPATH` needs **both** the pipeline dir (`.`, for `steps.*` imports) **and** `../../src` (for `lib.*` imports) — `PYTHONPATH=.` alone fails with `ModuleNotFoundError: No module named 'lib'`.

## Pipeline Architecture

### Steps (in order)

1. `find_public_bodies` - Scrapes the master list from foi.gov.ie
2. `find_public_bodies_subject_to_foi` - Filters to bodies actually subject to FOI (removes exclusions)
3. `resolve_website_urls` - Second-pass resolution of gov.ie stub URLs
4. `validate_websites` - HTTP-checks website reachability
5. `find_foi_pages` - Crawl-only discovery of FOI pages on each website
6. `find_foi_pages_search` - Apify batch search for bodies where crawl failed (`APIFY_TOKEN` required)
7. `check_foi_pages` - Validates FOI page accessibility
8. `get_foi_emails` - Extracts FOI email addresses
9. `find_disclosure_pages` - Locates disclosure log pages (`APIFY_TOKEN` required for gov.ie bodies)
10. `fingerprint_disclosure_pages` - Hashes disclosure page file links to detect changes between runs
11. `find_disclosure_files` - Collects disclosure document links
12. `transform_disclosure_files` - Processes files into structured data
12a. `assess_table_structure` - Fail-closed gate: scores PDF table structure; unreliable PDFs are emptied (`rows: []`) and logged as `TableStructureUnreliable`; only structural checks gate (run-together text `run_together_rate` and `repeated_header_share` are recorded, not gated); xlsx/xls never gated
13. `normalize_disclosure_cells` - Normalizes string cell values
14. `filter_phantom_rows` - Drops blank rows (all file types) and merges wrapped-cell PDF fragments into their parent rows; single authoritative row-structure repair layer
15. `extract_disclosures_detect_header_row` - Detects header rows
16. `extract_disclosures_normalize_header` - Repairs null cells in detected header rows (continuation merge + forward-fill)
17. `extract_disclosures_normalize_rows` - Normalizes date values to ISO 8601 format
18. `extract_disclosures_canonicalize` - Maps columns to canonical fields
19. `extract_disclosures_canonicalize_rows` - Normalizes decision_status field values to canonical statuses
20. `extract_disclosures_deduplicate` - Removes duplicate FOI records
20a. `fill_foi_emails` - Fills missing FOI emails from foi.gov.ie and overrides (no network)
21. `export_status` - Fan-in merge of all step outputs (website data source)
22. `generate_topics` - Groups FOI records into topics
23. `db_upload` - Populates the local database (`local.db`); refuses the production database, which `publicinformation-web` owns

### Data Flow

```
find_public_bodies -> find_public_bodies_subject_to_foi -> resolve_website_urls -> validate_websites
    -> find_foi_pages -> find_foi_pages_search -> check_foi_pages
    -> get_foi_emails -> find_disclosure_pages -> fingerprint_disclosure_pages -> find_disclosure_files
    -> transform_disclosure_files -> assess_table_structure -> normalize_disclosure_cells -> filter_phantom_rows
    -> extract_disclosures_detect_header_row -> extract_disclosures_normalize_header
    -> extract_disclosures_normalize_rows -> extract_disclosures_canonicalize
    -> extract_disclosures_canonicalize_rows -> extract_disclosures_deduplicate
    -> fill_foi_emails -> export_status -> generate_topics -> db_upload -> local.db
```

## Running the Pipeline

### From the process script

The `process.py` script runs steps in order from `pipeline.json`, skipping stale steps unless `--force` is specified.

```bash
# Full pipeline from first step
uv run python process.py --force --stop-on-error

# Resume from a specific step
uv run python process.py --from export_status --force --stop-on-error

# Run only up to a specific step (inclusive)
uv run python process.py --to export_status --force --stop-on-error

# Run an inclusive window of steps
uv run python process.py --from find_foi_pages --to get_foi_emails --force --stop-on-error

# Scope to one public body
uv run python process.py --public-body 1001 --stop-on-error
```

### Single step execution (debugging only — prefer `process.py --from <step>` above)

```bash
cd pipelines/foi_pipeline
PYTHONPATH=".:../../src" python steps/<step>/process.py \
  --input steps/<previous>/output.json \
  --output steps/<step>/output.json \
  --force
```

## Interrupted runs and resuming

While a step runs, its folder holds `output.partial.ndjson` (one line per append) and `errors.partial.ndjson`; `normalize_disclosure_cells` also has `changes.partial.ndjson`. `output.json` is written once, at the end. The partial files are gitignored and can hold unredacted source text. To watch a step:

```bash
tail -f steps/<step>/errors.partial.ndjson
```

The step also prints one progress line (items done, errors so far) to stderr, and each error type once. Messages and context are not printed: they can quote source text.

**Recovering.** A step with a partial file is never "up to date", and `scripts/pipeline_status.py` shows it as `partial` and prints the commands. Finish the step without `--force`, then run the later ones:

```bash
uv run python process.py --from <step> --to <step> --stop-on-error
uv run python process.py --from <next step> --stop-on-error   # omit if <step> is last
```

Add the interrupted run's `--public-body` or `--doc` to both. Add `--force` to the second command if the interrupted run was an unscoped forced one (it marks nothing dirty, so later steps would keep old results), and always with `--doc`. Check for paid steps first.

- Resuming keeps items finished by the old code. After fixing a bug that affects finished items, use `--force`.
- `--force` starts again, losing the partial file's progress, including paid results. An unscoped one sets the file aside as `output.partial.stale-<n>.ndjson` until it finishes successfully. A scoped one is refused if the partial file has another scope.
- If the input content has changed, the step starts again and sets the old file aside in the same way.
- If `output.json` was changed or removed since the crash, the step stops: restore it, or use an unscoped `--force`.
- `find_foi_pages --retry` refuses to run while that step has a partial file.
- `errors.json` is complete after a crash or an error exit. After `SIGKILL` or `SIGTERM` the errors are still in `errors.partial.ndjson` and are added when the step is finished. A step that prunes or retries from `errors.json` can leave a stale entry until the next run.

## Python Environment

The project uses `uv` for dependency management. From the `foi_pipeline` directory:

```bash
# Run tests
uv run pytest tests/ -q
```

## Override System

Steps can include manually-curated records in `override.json` that are never overwritten by automation. Records must have `"source_method": "manual"` and `"overridden": true`. When `IncrementalWriter` is constructed, it pre-loads override records and skips processing for those bodies.

**Always verify `public_body_id` against the canonical source before writing an override entry.** Look it up in `steps/find_public_bodies/output.json` (or `data/public_bodies.csv`) by name — never type an id from memory or infer it from a nearby/similar id. A wrong id silently attaches the record to whatever unrelated body happens to hold that id in the canonical map. If that body isn't in `find_public_bodies_subject_to_foi/output.json`'s inclusions, `export_status` will fail loudly with an "orphan" `ValueError` (recoverable — see the incident below); if it *is* in the inclusions, the record merges into the wrong body's data with **no error at all**. (Incident: commit `7638972` added override entries for 4 departments using wrong ids that happened to belong to unrelated bodies — Adare Heritage Trust, An Foras Teanga, An Grianán Theatre, An Post GeoDirectory — none of which are FOI-subject-inclusions bodies, so it surfaced as an export_status orphan error rather than silent corruption. Fixed 2026-07-23 by correcting the ids in the override files and surgically patching every downstream `output.json`/`errors.json` that had already baked in the wrong id.)

**File exclusions.** `steps/verify_disclosure_files/excluded_files.json` maps a `file_url` to `{"reason": <non-empty text>, "class": "not_foi_log", "date": "YYYY-MM-DD"}`. Listed files are recorded as `rejected` with signal `manual_exclusion` (no download, no `errors.json` entry), which `transform_disclosure_files` skips, and their bodies are marked dirty. Deleting an entry reverses it: the record is dropped and the file is verified again. The runner's staleness check compares only output mtimes and does not notice an edit to `excluded_files.json`, so a plain `process.py` prints "Skipping verify_disclosure_files (up to date)" and nothing happens. Adding or removing an entry takes effect only when the step is run explicitly: `process.py --from verify_disclosure_files --to extract_disclosures_deduplicate` (never `--force`, and not past `extract_disclosures_deduplicate` without the user's permission). A listed URL that is not in the input prints a warning (skipped on `--public-body` runs). Entries come from a source-file triage round; do not add them ad hoc.

The `extract_disclosures_canonicalize` step additionally supports **file-level column mapping overrides** via `steps/extract_disclosures_canonicalize/column_mappings.json`. Each entry maps a `file_url` to a manual column mapping that bypasses automated header detection. Keys are string column indices (`"0"`, `"1"`, …); values are a canonical field name (string), an array of field names (splits cell by whitespace), or `null` (skip column). Add an entry when a file's headers cannot be resolved automatically (e.g. bilingual Irish PDFs). See `steps/extract_disclosures_canonicalize/README.md` for full details.

For the full documentation sync workflow, see [steps/AGENTS.md](steps/AGENTS.md).

## HTML disclosure logs

Some bodies publish their log as tables on a web page. Only bodies listed in `steps/find_disclosure_files/html_logs.json`, keyed by `public_body_id`, are read this way; rows get `file_type` `html` and the page URL as `file_url`. An entry is `"action": "extract"` (with `page_url`, `identity` and optional settings) or `"action": "ignore"` (with a `reason`). The settings are described in `steps/find_disclosure_files/README.md`. A body whose `disclosure_page_url` must not drift also has a `find_disclosure_pages` override, because row ids depend on the URL.

- **Holds.** When an update would lose a published row, or a page cannot be read safely, `transform_disclosure_files` keeps the previous record (`held: true`) and logs `HtmlLogHeld`. A held page gets no new rows until someone reviews it: see "Held pages" in `steps/transform_disclosure_files/README.md`.
- **Candidates.** `steps/find_disclosure_files/html_candidates.json` lists unlisted bodies whose disclosure page holds a log-like table. Review them and add each to the list as `extract` or `ignore`. `scripts/find_html_logs.py` does a wider survey on demand.
- **Names.** A requester value that is not wholly a known category is stored as `[name removed]`. Read a new body's rows for names in descriptions before publishing, and remove them with `redactions` in `html_logs.json`.

## Scoping to One Public Body

The `--public-body <ID>` flag reprocesses only that body end-to-end, leaving others unchanged:

```bash
uv run python process.py --public-body 1001 --stop-on-error
uv run python process.py --from validate_websites --public-body 1001 --stop-on-error
```

> **Note:** `--public-body` never forces. Combining with `--force` does **not** reduce output to the single body: `IncrementalWriter` loads the existing output whenever `target_public_body` is set (even with `force`), so other bodies' records are preserved and only the target is reprocessed.

### Dirty-state lifecycle (`dirty_ids.json`)

- **Scoped runs defer other dirty bodies.** A scoped run (`--public-body N`) reprocesses only `N`. Other bodies listed in the upstream `dirty_ids.json` are *deferred*: their records are not evicted and their IDs stay in the upstream file. The step prints a `WARNING` naming them and the command that drains them: `process.py --from <step> --stop-on-error`.
- **Why a warning, not auto-scheduling.** The runner's staleness check is mtime-only, so a later unscoped run may skip the step as up to date. (`fingerprint_disclosure_pages` is always-run and rewrites its output, so `find_disclosure_files` does become stale and drains its queue on the next run; pipelines without an always-run step rely on the warning alone.)
- **`dirty_ids.json` accumulates.** Each run writes `previous ∪ marked this run ∪ consumed upstream IDs`. It is drained only by the *next* step, and only if that step passes `upstream_dirty_path` to `IncrementalWriter`. Single-consumer invariant: each `dirty_ids.json` must be read by exactly one consumer; if two steps read the same file, whichever finalizes first drains it for both.
- **Unread files grow.** Steps whose successor does not opt in (`resolve_website_urls`, `validate_websites`, `find_foi_pages`, `find_foi_pages_search`, `check_foi_pages`, `find_disclosure_pages`, `extract_disclosures_normalize_rows`) keep a `dirty_ids.json` that is never read and grows over time. That is not pending work; do not use it for triage.
- **Unscoped forced runs neither evict nor consume.** Forced steps mark nothing dirty and drain nothing, so a windowed `--from A --to B --force` run does not signal its reprocessed bodies to steps after B (run a forced window through to the end of the pipeline), and any pending dirty IDs stay pending. This is the safe direction: work is redone, none is lost.
- **After a full `process.py --force` run, the next ordinary run re-crawls EVERY body.** A forced `fingerprint_disclosure_pages` marks every fetched body dirty, and a forced `find_disclosure_files` neither consumes nor evicts, so the whole list is cascaded on the next ordinary run. Nothing is lost; the cost is one redundant full network crawl.
- **`fingerprint_disclosure_pages`** keeps pending dirty IDs and other bodies' records and hashes on scoped runs (it previously overwrote both).
- A corrupt or non-list `dirty_ids.json` raises `ValueError` naming the path rather than being silently reset.

**Migration note.** `dirty_ids.json` files written by older code were overwritten on every run and had already been consumed. Under the accumulate/consume rules above they are treated as pending, so the first run after this change redundantly re-crawls/reprocesses the bodies they list (roughly 52 for `fingerprint_disclosure_pages`, 27-38 per downstream step in the maintainer's checkout). This is safe: redundant work, not lost work. An operator who has confirmed the last unscoped run completed may reset those files to `[]` to skip the redundant pass; this is never done automatically.

## Environment Variables

| Variable | Required by | Description |
|----------|------------|-------------|
| `APIFY_TOKEN` | `find_foi_pages_search`, `find_disclosure_pages` | Apify API token for batch search Actor runs. |

## Key Concepts

| Concept | Location | Description |
|---------|----------|-------------|
| export_status | [steps/export_status/AGENTS.md](steps/export_status/AGENTS.md) | Fan-in merge of all step outputs (website data source) |
| Database | [steps/db_upload/AGENTS.md](steps/db_upload/AGENTS.md) | Local database upload, and why production is refused |
| Evaluation | [evaluation/AGENTS.md](evaluation/AGENTS.md) | Step evaluation framework with LLM judging |
| Step Management | [steps/AGENTS.md](steps/AGENTS.md) | Adding/removing steps, documentation sync |
| Experiments | [experiments/README.md](experiments/README.md) | Index of past experiments, learnings, and guidance for running new ones |

## Troubleshooting

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for common issues including:
- export_status/output.json not generated
- Data not appearing on website
- short_name missing
- Pipeline output locations

## Data quality tasks

After completing any data quality task, run the pipeline before marking the task complete:

```bash
cd pipelines/foi_pipeline && uv run python status.py --assert-fresh
```

If stale, run the pipeline first:

```bash
cd pipelines/foi_pipeline && uv run python process.py --stop-on-error
```
