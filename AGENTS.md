# PublicInformation.ie - Agent Documentation

Top-level instruction file for agents working in this repository. It points to the docs that matter and flags the things most likely to trip up a new session. For human-facing context start at [README.md](README.md); for the end-to-end data flow see [pipelines/foi_pipeline/AGENTS.md](pipelines/foi_pipeline/AGENTS.md).

## Core Data-Handling Principle

**If a record cannot be reasonably and deterministically reconstructed, write an error and let a human reviewer handle it.** Forcing a manual review is always preferable to risking a false positive or silently losing information.

Concretely, in the transform and canonicalization steps (`transform_disclosure_files`, `normalize_*`, `extract_disclosures_*`):

- **Don't guess.** Don't reconstruct malformed values with elaborate or fragile heuristics/regexes. If you can't map a value confidently, classify the problem, write an error to the step's `errors.json`, and move on.
- **Never silently null or rewrite a field** to make it "fit". A confidently-wrong value (false positive) or a quietly-dropped field is worse than an explicit, reviewable error.
- **Confirmed contamination** (e.g. a date or a column header sitting in `decision_status`) may be dropped from output — but always with an error logged so a human can find it. It is fine to declare a record or file "too malformed to reconstruct".

## Redaction: Redact the Personal Data, Publish the Record

**Owner ruling, 2026-12-31. It applies to every dataset.** When a record holds personal data, remove the personal data and publish the record. Do not drop the record, and do not withhold a whole field when removing part of it is enough.

**Remove:**

- names of people, including staff and office holders (not organisations or public bodies)
- postal addresses, house names and numbers, and Eircodes
- email addresses and phone numbers
- PPS numbers and dates of birth
- personal history or circumstances that could identify someone, even with no name

**How:**

- Replace only the identifying words: `[name removed]` for a name, `[personal details removed]` for anything else. Keep the rest exactly as published by the body, including its own redaction marks.
- Text that identifies no one stays.
- Withhold the whole description only if the rest would still identify someone. The record, with its reference, dates and decision, is still published.
- The automatic PPS number and date of birth check (`src/lib/redact_personal.py`) removes the whole value. Keep that behaviour.
- Read all new, recovered or changed text for personal data before publishing it.

**Keep the removed text out of git:** no commit may add it, whether in step outputs, overrides, tests, fixtures, reason fields or commit messages. Identify it with keyed fingerprints (`src/lib/redaction_key.py`) or character positions, and keep reasons neutral. Do not repeat it in reports. Rewriting pushed history needs the owner's approval.

**Tools today:** HTML logs take character spans in `html_logs.json` `redactions` ([how](pipelines/foi_pipeline/steps/transform_disclosure_files/README.md#names-in-descriptions)). PDF, spreadsheet and Word logs have no span redaction yet; add it rather than withholding the whole description.

**Ask the owner** about a public figure named in their public role, or any case this ruling does not clearly cover. Whole descriptions withheld before this ruling stay as they are unless the owner says otherwise.

## OCR: Always Tesseract

**All image OCR in this repository uses Tesseract.** This covers pipeline steps, one-off recovery work and hand checks. It is free and runs locally, so do not ask to make a paid OCR call, and do not add another OCR engine.

- From code, use `src/lib/ocr.py` (fixed settings, word boxes and confidences).
- Never pass `--allow-paid-ocr` to `transform_disclosure_files`.
- Tesseract returns words, not tables. Rebuild columns from the page layout, check the result against the page image, and log an error for anything you cannot confirm (see the Core Data-Handling Principle above).

Two older paths still use other engines. Do not extend them or copy them:

- `transform_disclosure_files` has a paid Mistral OCR path behind `--allow-paid-ocr`. Mistral results already in `ocr_cache/` are still read as one table-extraction candidate.
- `document_pipeline`'s `convert_pdfs` step uses the converter's built-in OCR (Marker uses Surya).

## Running the Pipeline — Read This First

`process.py` in every pipeline uses the **shared runner** `src/lib/pipeline_runner.py`, and **its pipeline directory defaults to your current working directory, not the script's location.** Running `python pipelines/foi_pipeline/process.py --force` from the repo root fails with `FileNotFoundError: pipeline.json`.

Do this instead:

```bash
# From the repo root — pass the pipeline dir explicitly:
uv run python pipelines/foi_pipeline/process.py pipelines/foi_pipeline --force

# Or cd into the pipeline dir (runner then defaults to cwd):
cd pipelines/foi_pipeline && uv run python process.py --force --stop-on-error
```

- Always run through `process.py`, never a step's own `process.py` — it resolves dependencies, staleness, and `--from`. Invoke individual steps only for isolated debugging.
- `--force` bypasses the mtime-based staleness check; `--from <step>` resumes from that step on; `--to <step>` stops after that step (inclusive); `--from <a> --to <b>` runs only the inclusive window; `--stop-on-error` halts on the first failing step.
- Include `--stop-on-error` in normal and production runs. Without it, the runner continues after a failed step and may produce misleading downstream artifacts.
- `--public-body <id>` scopes a run to one body; `--doc <slug>` scopes the document pipeline to one document.
- **document_pipeline: `--doc` must be paired with `--force`** — the staleness check is mtime-based and doesn't know about per-document freshness, so a scoped run without `--force` may skip everything as "up to date".

**Interrupted steps.** A step writes `output.partial.ndjson` as it runs and `output.json` once at the end. An ordinary run resumes it; `--force` discards it. Finish an interrupted step with `--from <step> --to <step>` (no `--force`), then run the later steps; after an unscoped forced run, or with `--doc`, force them. `scripts/pipeline_status.py` prints both commands. Details: [Interrupted runs and resuming](pipelines/foi_pipeline/AGENTS.md#interrupted-runs-and-resuming).

## Step Sequences

<!-- BEGIN GENERATED: pipeline-overviews -->

### `actions_pipeline` (5 steps)

| # | Step |
|---:|---|
| 1 | `/pipelines/document_pipeline/steps/extract_actions` |
| 2 | `resolve_action_identity` |
| 3 | `extract_relationships` |
| 4 | `extract_milestones` |
| 5 | `extract_stated_deadlines` |

Paid steps: `extract_stated_deadlines` (llm).

### `activetravel_pipeline` (10 steps)

| # | Step |
|---:|---|
| 1 | `fetch_grant_documents` |
| 2 | `extract_grant_tables` |
| 3 | `classify_grant_rows` |
| 4 | `normalize_grant_amounts` |
| 5 | `segment_funding_streams` |
| 6 | `resolve_recipients` |
| 7 | `reconcile_sections` |
| 8 | `reconcile_summary` |
| 9 | `canonicalize_allocations` |
| 10 | `export_allocations` |

### `councillors_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `/pipelines/minutes_pipeline/steps/find_local_authorities` |
| 2 | `fetch_councillor_roster` |
| 3 | `canonicalize_roster` |

### `cso_pipeline` (6 steps)

| # | Step |
|---:|---|
| 1 | `parse_cso_bodies` |
| 2 | `normalize_cso_fields` |
| 3 | `match_gov_urls` |
| 4 | `search_websites_llm` |
| 5 | `search_websites_apify` |
| 6 | `resolve_website_urls` |

Paid steps: `search_websites_apify` (apify), `search_websites_llm` (llm).

### `datacatalogue_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `fetch_datacatalogue_orgs` |
| 2 | `match_public_bodies` |
| 3 | `apply_overrides` |

### `datagovie_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `fetch_datagovie_orgs` |
| 2 | `match_public_bodies` |
| 3 | `apply_overrides` |

### `departmentunits_pipeline` (4 steps)

| # | Step |
|---:|---|
| 1 | `parse_unit_roles` |
| 2 | `resolve_units` |
| 3 | `propose_body_links` |
| 4 | `apply_links` |

### `document_pipeline` (21 steps)

| # | Step |
|---:|---|
| 1 | `fetch_pdfs` |
| 2 | `extract_pages` |
| 3 | `ocr_pages` |
| 4 | `detect_structure` |
| 5 | `extract_figures` |
| 6 | `clean_text` |
| 7 | `extract_actions` |
| 8 | `extract_action_status` |
| 9 | `fetch_status_annexes` |
| 10 | `extract_annex_status` |
| 11 | `convert_pdfs` |
| 12 | `detect_graphic_pages` |
| 13 | `rasterise_graphic_pages` |
| 14 | `assemble_sections` |
| 15 | `assemble_html` |
| 16 | `check_companions` |
| 17 | `build_action_files` |
| 18 | `extract_targets_glossary` |
| 19 | `build_series_files` |
| 20 | `build_coverage` |
| 21 | `publish_bundles` |

Always-run steps: `fetch_status_annexes`, `check_companions`, `build_action_files`, `build_series_files`, `build_coverage`.

### `foi_pipeline` (29 steps)

| # | Step |
|---:|---|
| 1 | `/pipelines/cso_pipeline/steps/resolve_website_urls` |
| 2 | `find_public_bodies` |
| 3 | `find_public_bodies_subject_to_foi` |
| 4 | `validate_websites` |
| 5 | `find_foi_pages` |
| 6 | `find_foi_pages_search` |
| 7 | `check_foi_pages` |
| 8 | `get_foi_emails` |
| 9 | `find_foi_email_pages` |
| 10 | `find_disclosure_pages` |
| 11 | `fingerprint_disclosure_pages` |
| 12 | `find_disclosure_files` |
| 13 | `verify_disclosure_files` |
| 14 | `transform_disclosure_files` |
| 15 | `assess_table_structure` |
| 16 | `normalize_disclosure_cells` |
| 17 | `filter_phantom_rows` |
| 18 | `extract_disclosures_detect_header_row` |
| 19 | `extract_disclosures_normalize_header` |
| 20 | `extract_disclosures_split_combined_columns` |
| 21 | `extract_disclosures_normalize_rows` |
| 22 | `extract_disclosures_canonicalize` |
| 23 | `extract_disclosures_canonicalize_rows` |
| 24 | `extract_disclosures_deduplicate` |
| 25 | `fill_foi_emails` |
| 26 | `export_status` |
| 27 | `generate_topics` |
| 28 | `db_upload` |
| 29 | `sync_backlog` |

Always-run steps: `fingerprint_disclosure_pages`, `fill_foi_emails`.

Paid steps: `find_foi_pages_search` (apify), `find_disclosure_pages` (apify), `transform_disclosure_files` (llm).

### `foigovie_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `fetch_foigovie_bodies` |
| 2 | `match_public_bodies` |
| 3 | `apply_overrides` |

### `lobbying_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `fetch_lobbying_bodies` |
| 2 | `match_public_bodies` |
| 3 | `apply_overrides` |

### `minutes_pipeline` (14 steps)

| # | Step |
|---:|---|
| 1 | `find_local_authorities` |
| 2 | `find_meeting_minutes_pages` |
| 3 | `find_meeting_minutes_pages_search` |
| 4 | `find_minutes_files` |
| 5 | `transform_minutes_files` |
| 6 | `ocr_minutes_files` |
| 7 | `extract_motions` |
| 8 | `resolve_meeting_date` |
| 9 | `dedupe_minutes_files` |
| 10 | `classify_meeting_scope` |
| 11 | `canonicalize_motions` |
| 12 | `keep_published_motions` |
| 13 | `normalize_person_names` |
| 14 | `export_motions` |

Always-run steps: `keep_published_motions`.

Paid steps: `find_meeting_minutes_pages_search` (apify), `extract_motions` (llm).

### `policy_library_pipeline` (11 steps)

| # | Step |
|---:|---|
| 1 | `build_cofog_nace_crosswalk` |
| 2 | `enumerate_sources` |
| 3 | `import_research_seed` |
| 4 | `fetch_listings` |
| 5 | `extract_candidates` |
| 6 | `normalize_candidates` |
| 7 | `apply_exclusion_rules` |
| 8 | `map_domains` |
| 9 | `link_motion_topics` |
| 10 | `audit_lifecycle` |
| 11 | `export_inventory` |

### `spc_pipeline` (10 steps)

| # | Step |
|---:|---|
| 1 | `/pipelines/minutes_pipeline/steps/find_local_authorities` |
| 2 | `find_spc_pages` |
| 3 | `find_spc_pages_search` |
| 4 | `find_spc_minutes_files` |
| 5 | `fetch_spc_minutes` |
| 6 | `parse_meeting_header` |
| 7 | `resolve_attendees` |
| 8 | `render_spc_minutes` |
| 9 | `extract_spc_items` |
| 10 | `export_spc_meetings` |

Paid steps: `find_spc_pages_search` (apify), `extract_spc_items` (llm).

### `staffnumbers_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `fetch_staff_numbers` |
| 2 | `match_public_bodies` |
| 3 | `apply_overrides` |

### `statespend_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `fetch_statespend_bodies` |
| 2 | `match_public_bodies` |
| 3 | `apply_overrides` |

### `wdw_pipeline` (3 steps)

| # | Step |
|---:|---|
| 1 | `parse_wdw_bodies` |
| 2 | `match_public_bodies` |
| 3 | `apply_overrides` |

<!-- END GENERATED: pipeline-overviews -->

## Tests

Separate suites, all via `uv run pytest`:

| Suite | Command |
|---|---|
| FOI pipeline steps + eval | `cd pipelines/foi_pipeline && uv run pytest tests/ -q` |
| Document pipeline | `uv run pytest pipelines/document_pipeline/tests -q` |
| SPC pipeline steps | `uv run pytest pipelines/spc_pipeline/tests -q` |
| Councillors pipeline | `uv run pytest pipelines/councillors_pipeline/tests -q` |
| Department units pipeline | `uv run pytest pipelines/departmentunits_pipeline/tests -q` |
| Policy library pipeline | `uv run pytest pipelines/policy_library_pipeline/tests -q` |
| Scripts / transforms (repo root) | `uv run pytest tests/ -q` |
| Type checking | `uv run pyright` (shared `src/` library) |

CI currently enforces these test suites, `pyright`, and generated-document consistency. No formatter or linter is enforced.

## Pipeline Status

Run `uv run python scripts/pipeline_status.py` first. It is read-only and covers every pipeline: whether it needs running, from which step, over what volume, through which paid steps, and where its errors are. Add `--pipeline <name>` for one pipeline's step table and suggested commands, or `--json` for agents. A command that goes through a paid step is labelled `PAID: <steps>`, and the bounded `--to` command is listed first.

For a per-item view, some pipelines also ship a `status.py` next to `process.py`:

| Pipeline | Command | View |
|---|---|---|
| `foi_pipeline` | `cd pipelines/foi_pipeline && uv run python status.py` | per-step completion, record counts, staleness, errors |
| `minutes_pipeline` | `uv run python pipelines/minutes_pipeline/status.py --public-body <id\|slug>` | per-body funnel: record counts per step, body errors, dry-step verdict |
| `activetravel_pipeline` | `uv run python pipelines/activetravel_pipeline/status.py --all` (or `--document <id\|year>`) | per-document funnel: rows per step, per-document errors, dry-step verdict |
| `spc_pipeline` | `uv run python pipelines/spc_pipeline/status.py` | per-meeting funnel in `pipeline.json` order (authorities → discovered → … → exported), joined through `source_url`, with each meeting's errors and a dry-step verdict |

A new pipeline is covered by `scripts/pipeline_status.py` automatically. Add a pipeline-specific `status.py` only for a per-item view (same contract: read step outputs in `pipeline.json` order, report counts + errors, zero new dependencies) and document its specifics in that pipeline's `README.md`.

**Any step that spends money must be listed in `paid_steps` in its `pipeline.json`** (kinds: `llm`, `apify`), so the status tool can flag it.

## Instruction Scope

Instructions apply from the repository root downward. A nested `AGENTS.md` adds or narrows guidance for its directory; follow the deepest applicable file when instructions conflict. `CLAUDE.md` delegates to this file. Configuration files such as `pipeline.json` and `pyrightconfig.json` are authoritative over explanatory prose.

## Safe Operations

Before running a live pipeline:

1. Inspect `git status --short` and preserve unrelated user changes.
2. Confirm required upstream outputs and environment variables.
3. Check whether the run uses network services, Apify/LLM calls, database writes, or publishing.
4. Prefer a scoped run and include `--stop-on-error`.
5. Review generated diffs and error counts before committing or publishing.

Full pipeline runs can modify many generated artifacts. They may also consume API quota and update the local database. Do not merge a `public/` change to `main` until the generated public-data diff has been reviewed — merging is what publishes (see `## Data site hosting` below).

## Subagent Dispatch (cost control)

Dispatch the cheapest agent tier that can do the job and escalate deliberately — a rule that is cheap for one call gets expensive across an N-way fan-out. As a default: search/locate/triage → haiku; implementation and research → sonnet/medium; one final review per branch → top tier. The agent names depend on the harness:

- **OpenCode, Claude models:** `claude-explorer` (haiku), `claude-implementer` (sonnet) and `claude-reviewer` (opus, once per branch rather than after every task). Do not use `general` or `explore`: they inherit the session's model, so an Opus session gets Opus subagents. These agents live in the user's global OpenCode config (`~/.config/opencode/agents/`), not in this repository; if they are missing, say so rather than silently falling back.
- **OpenCode, other providers:** `general` and `explore`, which stay on the session's own model.
- **Claude Code:** the named agents below.

Claude Code sessions have named agents in `.claude/agents/` (`explorer`, `implementer`, `reviewer`, `final-reviewer`) and a `PreToolUse` hook that auto-downgrades non-compliant `model: opus` dispatches — keep passing explicit `model` + `subagent_type` when dispatching from Claude Code.

## Repository Structure

```
pipelines/
  foi_pipeline/        # Main FOI pipeline (29 steps) — deep-dive in pipelines/foi_pipeline/AGENTS.md
  document_pipeline/   # PDF → per-section markdown + figures → local bundle output (not published)
  actions_pipeline/    # Cross-document action identity + relationships → public-body-actions
  activetravel_pipeline/  # NTA Active Travel grant allocation PDFs → active-travel-allocations
  cso_pipeline/        # CSO Register ingestion; resolve_website_urls reused by foi_pipeline
  councillors_pipeline/  # Current councillor roster from contactyourtd.ie (unofficial); settles minutes proposer/seconder names
  wdw_pipeline/        # "Who Does What" plain-English descriptions
  departmentunits_pipeline/  # Department divisions and units, and their links to public bodies → department-units
  datagovie_pipeline/  # data.gov.ie organisation links
  datacatalogue_pipeline/  # datacatalogue.gov.ie organisation links
  foigovie_pipeline/   # foi.gov.ie body matching
  lobbying_pipeline/   # Lobbying Register body matching
scripts/               # Helper/admin tools — which script for which question: scripts/AGENTS.md
reference/             # Hand-authored registers; reference/transport-raci/ is the transport RACI master and its coverage research
reports/               # Deep-research reports (agent-written syntheses). Inputs to rulings, not evidence
research_notes/        # Per-topic notes behind each report, one folder per report. Same status as reports/
src/lib/               # Shared library: pipeline_runner.py, dataset_publish.py, apify_search.py, ...
tests/                 # Root tests for scripts/ transform_*.py
public/                # Published output, served by Bunny (deploy-bunny.yml)
```

Each step lives in `<pipeline>/steps/<step>/` with `README.md` and `process.py`; generated outputs such as `output.json`, `errors.json`, and status files are usually gitignored. Some steps define `output_schema.json`; where present, it is the validation contract. Outputs are human-readable JSON and should be reviewed rather than hand-edited.

## Override System

A step's `override.json` holds manually-curated records marked `"source_method": "manual"` and `"overridden": true`. They are **never overwritten** by automated re-runs, bypass normal processing (no HTTP calls), and are committed to git as source of truth. `document_pipeline` uses a different, node-level override in `steps/detect_structure/override.json` keyed by `doc_slug` — see [`pipelines/document_pipeline/README.md`](pipelines/document_pipeline/README.md).

## Hosting & service providers

> **Project principle: prefer EU-based service providers.** GitHub (US-based) is a
> deliberate, temporary interim host for source control and CI
> while an acceptable EU alternative is evaluated. Any replacement must keep
> `https://data.publicinformation.ie` as the canonical base URI, so published dataset
> identifiers do not change again.

UptimeRobot monitors the domain (an HTTP(s) keyword monitor on a real dataset artifact plus an SSL monitor) — see the spec's monitoring section; the hosting itself stays temporary pending an EU alternative.

## Data site hosting

`data.publicinformation.ie` is served by Bunny, from the `public/` tree published by `.github/workflows/deploy-bunny.yml` on every push to `main` and by manual dispatch. Settings, credentials and rollback are in [HOSTING.md](HOSTING.md).

The homepage `public/index.html` is generated from `public/README.md` and committed. After any edit to that README, run `uv run python scripts/build_homepage.py` and commit both files; CI fails when the page is stale.

Large data files are stored with Git LFS: run `git lfs install` once per clone (`GIT_LFS_SKIP_SMUDGE=1` for code-only clones), and `git lfs pull` before running tests that read `pipelines/**/eval/input.json` (those tests fail with a JSON decode error on a pointer file). The document archive build (`scripts/build_document_bundles.py`) also needs the LFS files present and no network. CI, release and deploy workflows restore a cache of `.git/lfs/objects` keyed on the LFS file list, then run `git lfs pull`, so they download only changed objects.

`scripts/check_site_files.py` fails CI when a combined FOI form, document archive or combined motions file is missing or a file under `public/` is still a Git LFS pointer. Locally, run `uv run python scripts/build_foi_combined.py && uv run python scripts/build_document_bundles.py && uv run python scripts/build_motions_combined.py && uv run python scripts/check_site_files.py`.

FOI disclosure data is ordinary git, not LFS: the per-body files `public/latest/foi-disclosures/bodies/<public_body_id>.ndjson`, `public/disclosure-files.json` and the `transform_disclosure_files` output (see `.gitattributes`; a test fails if a committed FOI file passes 45 MB). The combined JSON/CSV/JSON-LD/XLSX and `bodies/manifest.json` are gitignored and built from the per-body files by `scripts/build_foi_combined.py`, which `export_status`, the deploy workflows and CI run. Climate Action Plan annexes are a gitignored cache verified against the `sha256` in `documents.yml`.

Document archives `public/documents/<doc_slug>/bundle.tar.gz` are also gitignored and built by `scripts/build_document_bundles.py` from the committed loose files and `pipelines/document_pipeline/bundle_assets/<doc_slug>/` (LFS); it needs the LFS files present and no network. A fresh checkout has no archives: tests, the site files check and the publish fail naming the missing `bundle.tar.gz` and this command.

The combined motions files `public/v3.1.0/motions/motions.csv` and `motions.jsonld` (and their `public/latest/motions/` mirrors) are gitignored for the current version and built by `scripts/build_motions_combined.py` from the committed per-council CSVs under `public/latest/motions/bodies/` (no network). A fresh checkout has none: tests, the site files check and the status check fail naming the missing file and this command. A replaced version keeps its final combined files committed in LFS; the exact version-replacement steps are under "Replacing the current motions version" in [scripts/README.md](scripts/README.md#replacing-the-current-motions-version).

## FOI disclosures dataset

Start from `public/latest/foi-disclosures/bodies/manifest.json` (run `python scripts/build_foi_combined.py` first if it is missing) to find a body's file and row count, then `grep` or slice that body's `.ndjson`. Never read the combined JSON or CSV into context. After editing per-body files by hand, rerun the build. Releases are immutable folders at `releases.publicinformation.ie/foi-disclosures/v<schema>/<build>/` with `SHA256SUMS`, published by pushing a `foi-disclosures-v<schema>+<YYYYMMDD>` tag.

## Dataset Version Bumps

Each catalogued dataset (one `public/catalog/dataset-*.ttl` per dataset) carries two independent signals: `owl:versionInfo` (SemVer schema contract, bumped by hand) and `dct:modified` (content freshness, stamped automatically by `src/lib/dataset_publish.py`'s `stamp_if_changed`).

Bump `owl:versionInfo` by hand only for a breaking (MAJOR) or additive (MINOR) change to field names/types/vocabularies: edit the `OUTPUT_DIR` constant in the dataset's `transform_*.py` (`foi-disclosures` is the exception — `latest/`-only, bump `DATASET_VERSION` instead, which stays the schema version across many builds, and release by tagging `foi-disclosures-v<schema>+<YYYYMMDD>` (see `scripts/publish_artifacts.py`); `public-bodies` lives in `src/lib/publish_public_bodies.py`, not a `scripts/transform_*.py`, and is regenerated by the FOI pipeline's `export_status` step), edit the `.ttl` to match, add a `public/CHANGELOG.md` entry, then run the script once. Fixing bad data in an existing field is just a content refresh — run the transform and let `stamp_if_changed` update `dct:modified`. The one-time host migration (2026-10-06) was a content change recorded in `public/CHANGELOG.md` with no `owl:versionInfo` bump; the versioned snapshots were rewritten once for the host move.

For `motions`, the current version's combined `motions.csv` and `motions.jsonld` are built and not committed. When a new version replaces the current one, follow the version-replacement steps in [scripts/README.md](scripts/README.md#replacing-the-current-motions-version): run the build one last time on the old version; create the new version folder with its own `README.md` and `motions.csv-metadata.json`; change `OUTPUT_DIR`, `MOTIONS_BUILT_FILES` and `.gitignore` to the new version; update the `.ttl` paths and version; `git add` the old version's two combined files once in LFS; rebuild the new version; and mirror its README and metadata to `latest/` with `transform_motions.copy_to_latest()`. Never change the old combined files again.

## Common Commands

| Task | Command |
|---|---|
| Run foi_pipeline (full) | `uv run python pipelines/foi_pipeline/process.py pipelines/foi_pipeline --force --stop-on-error` |
| Resume from a step | `uv run python pipelines/foi_pipeline/process.py pipelines/foi_pipeline --from export_status --force --stop-on-error` |
| Run a window of steps | `uv run python pipelines/foi_pipeline/process.py pipelines/foi_pipeline --from find_foi_pages --to get_foi_emails --force --stop-on-error` |
| Run document_pipeline (full) | `cd pipelines/document_pipeline && uv run python process.py --force --stop-on-error` |
| Run document_pipeline (one doc) | `cd pipelines/document_pipeline && uv run python process.py --force --stop-on-error --doc <doc_slug>` |
| FOI pipeline tests | `cd pipelines/foi_pipeline && uv run pytest tests/ -q` |
| Document pipeline tests | `uv run pytest pipelines/document_pipeline/tests -q` |
| Root (transform) tests | `uv run pytest tests/ -q` |
| Publish site to Bunny (normal manual publish) | `gh workflow run deploy-bunny.yml --ref main` |
| One-time LFS setup | `git lfs install` |
| Build document archives (needs LFS files; no network) | `uv run python scripts/build_document_bundles.py` |
| Build combined motions files (no network) | `uv run python scripts/build_motions_combined.py` |
| Run activetravel_pipeline | `uv run python pipelines/activetravel_pipeline/process.py pipelines/activetravel_pipeline --force --stop-on-error` |
| Triage activetravel_pipeline | `uv run python pipelines/activetravel_pipeline/status.py --all` |
| Inspect consolidated output | `python3 -c "import json; d=json.load(open('pipelines/foi_pipeline/steps/export_status/output.json')); print(f'Bodies: {len(d[\"public_bodies\"])}')"` |

## Environment / Secrets

- The redaction lists hold keyed fingerprints, never plain hashes. FOI transforms and the published-file checks need the key: `REDACTION_KEY`, or `~/.config/publicinformation/redaction.key` (see `src/lib/redaction_key.py`). Keep a backup; with no key or the wrong one, redaction stops with an error.
- `db_upload` fills the local `local.db` (SQLite) and never production. `publicinformation-web` owns the production database: to update it, publish the data, then run `bash scripts/deploy-local.sh` in that repo. `db_upload` refuses a database whose `foi_disclosures` has `page_id`, with or without `--force`, and the pipeline runner ignores a remote `DATABASE_URL`. `.env.admin` (never committed, not loaded automatically) should not hold the production `DATABASE_URL`.
- Optional LLM-judge backends for evaluation steps: `EVAL_JUDGE_PROVIDER` (`anthropic` / `openai` / `mistral`), `EVAL_JUDGE_MODEL`, `EVAL_JUDGE_BASE_URL` — see the README.
- `document_pipeline`/`documents.yml` is the pipeline's only hand-authored input; a malformed entry is process-fatal. `doc_slug` is a permanent public identifier — never change it once published, and never guess `title`/`public_body_id` (read the PDF / look the id up).

### Environment and Side Effects

| Pipeline/step | Requirement or side effect |
|---|---|
| FOI discovery/search | Network access; `APIFY_TOKEN` for Apify-backed search steps |
| FOI database upload | Clears and refills the local `local.db`. Refuses the production database, which `publicinformation-web` owns |
| FOI evaluation | Optional provider credentials and model settings; may incur LLM cost |
| Document discovery/fetch | Network access to download PDFs listed in `documents.yml`; cached PDFs are reused where possible |
| Publishing and hosting | Bunny serves `data.publicinformation.ie`; merge to `main` only after reviewing `public/` changes. Pages deploys only by manual dispatch as a rollback until retired. See [HOSTING.md](HOSTING.md) |

## Data Quality and Artifacts

Transform and canonicalization steps must fail closed: preserve source values when they map confidently, log an explicit error when they do not, and never guess, silently null, or silently drop a value. Confirmed contamination may be excluded only when the exclusion is recorded in `errors.json`.

Every review should check source provenance, duplicate counts, missing required fields, unexpected record-count changes, and error types. A run with unresolved reconstruction errors requires human review before publication.

Hand-authored inputs and overrides are the source of truth. `pipeline.json`, `documents.yml`, override files, schemas, and configuration are committed inputs. Step outputs, status files, downloaded assets, local databases, and `public/documents/` are generated or local artifacts unless a dataset workflow explicitly says otherwise. Never overwrite unrelated worktree changes.

## Maintenance

Documentation owner: repository maintainers. Last reviewed: 2026-08-14. Re-run `uv run python scripts/generate_pipeline_docs.py` after changing any `pipeline.json`; CI rejects stale generated sections. Revisit this file when runner flags, pipeline steps, schemas, publishing, credentials, or artifact policy change.

## When to Use Which Documentation

| Scenario | Start Here |
|---|---|
| New to the project | This file → [pipelines/foi_pipeline/AGENTS.md](pipelines/foi_pipeline/AGENTS.md) |
| Deep-dive on FOI pipeline architecture | [pipelines/foi_pipeline/AGENTS.md](pipelines/foi_pipeline/AGENTS.md) |
| Adding a new step | [pipelines/foi_pipeline/steps/AGENTS.md](pipelines/foi_pipeline/steps/AGENTS.md) |
| Running / triaging document_pipeline | [pipelines/document_pipeline/README.md](pipelines/document_pipeline/README.md) |
| Which script answers a data-quality question | [scripts/AGENTS.md](scripts/AGENTS.md) — check before writing a new one-off script |
| Which body plans, funds, consents, operates or enforces a local transport matter | [.claude/skills/transport-governance/SKILL.md](.claude/skills/transport-governance/SKILL.md) |
| Continuing transport RACI coverage research | [reference/transport-raci/handoff_funder_followup.md](reference/transport-raci/handoff_funder_followup.md), then [coverage_open_items.md](reference/transport-raci/coverage_open_items.md) |
| Background research behind a RACI or other ruling | [reports/](reports/) (synthesis) and [research_notes/](research_notes/) (per-topic notes, one folder per report). Drafts only: verify against the primary source before ruling |
| Data model evolution | [pipelines/foi_pipeline/AGENTS.md#key-concepts](pipelines/foi_pipeline/AGENTS.md#key-concepts) |
| Troubleshooting data issues | [pipelines/foi_pipeline/AGENTS.md#troubleshooting](pipelines/foi_pipeline/AGENTS.md#troubleshooting) |
