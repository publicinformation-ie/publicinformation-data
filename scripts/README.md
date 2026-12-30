# Scripts

For guidance on *which* script to reach for, see [AGENTS.md](AGENTS.md).

## pipeline_status.py

Read-only overview of every pipeline: whether it needs running, from which step, over what volume, which paid steps the run would go through, and where its errors are. It simulates the runner's skip rule using file mtimes; it never runs or imports a step and only stats `output.json`.

### Usage

```bash
uv run python scripts/pipeline_status.py                      # all pipelines
uv run python scripts/pipeline_status.py --pipeline minutes   # one pipeline, step table + commands
uv run python scripts/pipeline_status.py --json               # machine-readable
```

Paid steps are declared in each `pipeline.json` under `paid_steps` (kinds: `llm`, `apify`).

## build_status.py

Writes `public/status.json`, the published per-dataset report of data age, refresh target, size, pipeline state and error counts (served at `https://data.publicinformation.ie/status.json`). It reads each pipeline via `pipeline_status.build_report` and the dataset-to-pipeline mapping in `status_datasets.yml`. It never runs a pipeline. If a mapped pipeline has no outputs on this machine it exits 1 and writes nothing.

Every `transform_*.py` calls it when it finishes (a failure only warns). CI cannot regenerate it, because step outputs are untracked, so `tests/test_status_json.py` verifies that the committed file still matches the dataset files in `public/`.

```bash
uv run python scripts/build_status.py          # write public/status.json and public/status-errors/
uv run python scripts/build_status.py --check  # exit 1 if they no longer match public/
uv run python scripts/build_status.py --pipelines-root /path/to/main/checkout  # read untracked outputs from another checkout
```

Version 2 of the file (`public/schemas/status.schema.json`) adds a `coverage` block and a `known_limitations` list to each dataset, and `errors.summary_url`. Version 3 adds `errors.by_category` counts for `fault`, `finding` and `review` (all three keys always present, summing to `errors.total`) and a `category` on every published error summary entry; unmapped error types count as `fault`. Coverage numbers come from named counters in `build_status.py` that read committed files only, so `--check` recomputes them in CI. A number that cannot be computed is `null` with a reason, never `0`. `public/status-errors/<dataset>.json` holds error counts by step, error type and category only, never messages, values, paths or URLs. Every dataset in `status_datasets.yml` must declare `coverage` (a denominator with a counter and a source, or a `null_reason`) and `known_limitations`.

Targets live in each `pipeline.json` as `refresh_target_days`. Add a new dataset to `status_datasets.yml`; `pipelines: []` marks a curated dataset.

## file_issues.py

Triage view of all FOI disclosure pipeline files, grouped by issue type (errors + dropped-file detection), sourced from each step's `output.json`/`errors.json`. Runs entirely against local pipeline artifacts — no database needed.

### Usage

```bash
# Default: group by issue type -> public body -> file
uv run python -m scripts.file_issues

# Group by public body -> file, to surface the files contributing the most issues
uv run python -m scripts.file_issues --by-file

# Filters (apply in both modes)
uv run python -m scripts.file_issues --step verify_disclosure_files
uv run python -m scripts.file_issues --issue UnrecognizedDecisionStatus
uv run python -m scripts.file_issues --min-errors 5
```

`--by-file` is the one to use when hunting for outliers: a file with many small issue types spread across steps can rank low in the default (issue-type-first) view but still be the single biggest contributor overall.

## audit_disclosures.py

SQL-based data-quality audit of the **exported** `foi_disclosures` table (i.e. after `export_status` has run and data has landed in the DB), ranking source files by total error count across a fixed set of checks (blank descriptions, unparseable dates, decision_status containing a date, etc).

### Usage

```bash
PYTHONPATH=src python scripts/audit_disclosures.py --top 20
python scripts/audit_disclosures.py --check invalid_decision_date
python scripts/audit_disclosures.py --min-errors 5
```

Use this instead of `file_issues.py` when you want to check the DB as actually exported/deployed, rather than the pipeline's intermediate step artifacts.

## audit_body_hierarchy.py

Checks the published public-bodies hierarchy (`public/latest/public-bodies/public-bodies.jsonld`): dangling parents, self-parents and parent cycles (hard), parent/child sponsoring-department mismatches (soft), and state-group bodies missing a `parent_id` (info). See [docs/body-hierarchy.md](../docs/body-hierarchy.md).

### Usage

```bash
uv run python scripts/audit_body_hierarchy.py
uv run python scripts/audit_body_hierarchy.py --json
uv run python scripts/audit_body_hierarchy.py --check   # exit 1 only on hard findings
```

## migrate_foi_ids_to_cso.py

One-time, idempotent migration that remaps all FOI/disclosure data onto the canonical CSO `public_body_id` namespace.

The FOI pipeline originally numbered public bodies by gov.ie scrape order; CSO later became the canonical body register (numbered alphabetically). Both ID ranges are 1000–1882, so old FOI IDs silently collided with different canonical CSO bodies. This script rebuilds the link by **folded name**: for every disclosure step output (and the hand-maintained `override.json` files) it rewrites each record's `public_body_id` and `name` to the canonical CSO body, then dedups the crawl artifacts.

It is **idempotent and safe to re-run**: a record that is already canonical maps to itself, and a second full run reports 0 remaps and 0 dedup removals. If any record name fails to resolve to a canonical CSO body, the script aborts with a non-zero exit and names the offending value — it never attaches records to the wrong body silently.

### Usage

```bash
# Preview the per-file plan without writing anything:
PYTHONPATH=src python scripts/migrate_foi_ids_to_cso.py --dry-run

# Apply the migration in place:
PYTHONPATH=src python scripts/migrate_foi_ids_to_cso.py
```

`PYTHONPATH=src` is required so the script can import `lib.file_utils` (shared `read_json`/`write_json`).

## transform_spc_meetings.py

Publishes the SPC meetings dataset from the SPC pipeline's export.

Reads `pipelines/spc_pipeline/steps/export_spc_meetings/output.json` and the authoritative Public Bodies data, then writes five tables (`meetings`, `people`, `attendance`, `items`, `decisions`) as JSON-LD and CSV with CSVW metadata, the verbatim minutes, a minutes index and a generated README (field tables come from `FIELD_SPECS`) to `public/v1.1.0/spc-meetings/`. It deletes any file in that directory it did not generate, and mirrors to `public/latest/spc-meetings/` only when content changes.

### Usage

```bash
uv run python scripts/transform_spc_meetings.py
```

## build_cofog_vocabulary.py

Publishes the COFOG 1999 vocabulary from the pinned SPC reference.

Reads `pipelines/spc_pipeline/reference/cofog_1999.json` (UNSD source URL, retrieval date, sha256), validates it fail closed (complete provenance, unique codes, known parents at the right level, no control characters, exactly 10 divisions / 69 groups / 109 classes), builds every distribution in memory, then writes `cofog-1999.json`, `.csv`, `.csv-metadata.json` and `.ttl` to `public/vocabularies/` through `stamp_if_changed`, which restamps `dct:modified` in `public/catalog/dataset-cofog-1999.ttl` only when content changes. It is the only writer of those files.

### Usage

```bash
uv run python scripts/build_cofog_vocabulary.py           # write (no-op when unchanged)
uv run python scripts/build_cofog_vocabulary.py --check   # compare only; exit 1 and name differing files
```

## build_transport_raci.py

Publishes the transport RACI vocabularies and dataset from the committed master.

Reads every table under `reference/transport-raci/` (including the stage anchor tables `management_functions.csv` and `stage_functions.csv`, and `crosswalk_{frameworks,terms,links}.csv`), validates fail closed (unique keys, foreign keys, COFOG codes and public-body URIs, accountability rules, one primary grouping per active activity, retired activities with no stages), then builds every output in memory and writes it through `stamp_if_changed`:

- five vocabularies in `public/vocabularies/` (`transport-stage`, `transport-activity`, `transport-raci-party`, `raci-evidence-level`, `management-function`), each as JSON, CSV with CSVW metadata, SKOS Turtle and a README, plus a resolver page at `public/ns/<vocabulary>/`;
- the dataset at `public/latest/transport-raci/` and `public/v<VERSION>/transport-raci/` (tables, wide reading view, coverage rows, nested JSON, stage crosswalk as CSV, JSON and Markdown, README, `llms.txt` and the hand-reviewed `METHODOLOGY.md`);
- the DCAT record at `public/catalog/dataset-transport-raci.ttl`.

It also runs the leak check (no `F` numbers, `Decision` numbers or scenario references; every internal note has a `public_note`) and refuses to write if it fails. `--check` compares without writing, names every differing file and exits non-zero.

### Usage

```bash
uv run python scripts/build_transport_raci.py           # write (no-op when unchanged)
uv run python scripts/build_transport_raci.py --check   # compare only
```

## migrate_transport_raci_handoff.py

One-off migration of the L4 RACI handoff into the committed master tables.

Parses the register's Sections 3–6 and the assignments CSV by exact rules only, writes `reference/transport-raci/`, and logs every unmappable value to `migration_errors.json` (row, variant, column, value, reason). A party token is left out until a human ruling in `migration_resolutions.csv` supplies a replacement (with optional evidence, sources and rationale, so a ruled role can carry evidence of its own); a ruling that matches no error fails the run. Prose that cites an internal reference (an assignment note, or an activity, stage or party name, definition or description) is published only through a reviewed entry in `public_text.csv` (table, key, field, original, public_text, reviewed_by, date); a missing entry is logged as `needs_public_note` / `needs_public_text`, and a stale entry (its `original` no longer matches, its key does not exist, or the source cites no internal reference) fails the run. Facts that are simply wrong are corrected in `corrections.csv` (table, key, field, original, corrected, evidence, sources, rationale, ruled_by, date), and sources the handoff lacks are added in `added_sources.csv`; both fail the run when stale or unused. Re-running with the five committed inputs reproduces the master byte for byte; `--resolutions`, `--public-text`, `--corrections`, `--added-sources` and `--review-decisions` override their default paths under `--out`. `review_decisions.csv` records a decision on a logged ambiguity that is not a role (a variant merge, an ambiguous grouping); a decided item leaves the error log, a decision on an error key that no longer exists fails the run, and a decision may not clear a role error. The handoff lives in gitignored `docs/`; after migration the master tables are the source of truth, so this script is kept for traceability and is not part of the regular build.

### Usage

```bash
uv run python scripts/migrate_transport_raci_handoff.py \
  --register docs/handoff-l4-raci/L4_Activity_Register_v0.4.md \
  --assignments docs/handoff-l4-raci/L4_RACI_Assignments_v0.1.csv \
  --sources docs/handoff-l4-raci/L4_Sources.csv \
  --out reference/transport-raci/
```

## transform_motions.py

Publishes the per-council and per-district CSV splits and manifest of the Motions dataset from the minutes pipeline's canonical output.

Reads `pipelines/minutes_pipeline/steps/export_motions/output.json` and the authoritative Public Bodies data, then writes the per-body and per-district CSVs and `manifest.json` under `public/latest/motions/` and stamps `dct:modified` only when those committed split files change. It then runs the combined build (`scripts/build_motions_combined.py`) for `public/v3.1.0/motions/` and `public/latest/motions/`, rewrites the per-authority `public/motions/<slug>.json` files, and mirrors the committed CSVW metadata and README (with absolute data links) to `public/latest/motions/`. Each motion's `public_body` URI is resolved through the same permanent slug machinery as the public-bodies dataset (`src/lib/body_refs.build_body_slug_lookup` + `slug_seed.json`) — never the motion's own `public_body_slug` — and an unresolvable `public_body_id` or a repeated `@id` aborts publication. It also stops, before writing, if the export has no motions for a body that has a CSV under `public/latest/motions/bodies/`, unless the body is listed in `export_motions/held_back.json`.

### Usage

```bash
uv run python scripts/transform_motions.py
```

### Replacing the current motions version

The combined files of the current motions version are built and gitignored; every older version keeps its final combined files committed in Git LFS. When a new version replaces the current one:

1. Run `uv run python scripts/build_motions_combined.py` one last time on the old current version, so its combined files hold the final data and row order.
2. Create the new version folder, for example `public/v3.2.0/motions/`, with its own `README.md` and `motions.csv-metadata.json` copied and updated from the old version, before running the build.
3. Change `OUTPUT_DIR` in `scripts/transform_motions.py`, the four motions paths in `MOTIONS_BUILT_FILES` in `src/lib/site_files.py`, and the four explicit motions paths in `.gitignore` to the new version. `LATEST_DIR` stays `public/latest/motions`.
4. Update the versioned paths and version in `public/catalog/dataset-motions.ttl` (`downloadURL`, `dct:conformsTo`, `owl:versionInfo`) and add the `public/CHANGELOG.md` entry, as `AGENTS.md` "Dataset Version Bumps" requires.
5. `git add` the old version's two combined files, `public/v<old>/motions/motions.csv` and `public/v<old>/motions/motions.jsonld`. They are no longer ignored, so `.gitattributes` stores them in Git LFS. Commit them once and never change them again.
6. Run `uv run python scripts/build_motions_combined.py` for the new version. Mirror the new version's committed `README.md` and `motions.csv-metadata.json` to `public/latest/motions/` with `uv run python -c "from scripts.transform_motions import copy_to_latest; copy_to_latest()"` (a full `uv run python scripts/transform_motions.py` run also calls `copy_to_latest` after building).
7. Run `uv run pytest tests/test_motions_built_files.py tests/test_transform_motions.py -q`. The test checks that every older version's combined files are tracked with `filter: lfs` and not ignored, that the current version and `latest/` have neither tracked, and that `latest/` mirrors the new README and metadata.

## absolutize_public_links.py

Makes the data-file links in the published documentation absolute.

Every `public/**/*.csv`, `*.json`, `*.jsonld` and `*.xlsx` file is stored in Git LFS, so a *relative* link to one serves a ~130-byte pointer file when the repository is browsed on GitHub. This script rewrites those links as `https://data.publicinformation.ie/<path from public/>`, resolving each against the linking file's own directory (`src/lib/public_links.py`), and leaves `.md`, `.ttl`, directory and already-absolute links alone.

By default it covers the mutable docs only: `public/*.md`, `public/*.html` and `public/latest/*/README.md`. Versioned snapshots are never touched by default because they are documented as immutable; pass a new snapshot's README explicitly when cutting it, and its links are pinned to that `vX.Y.Z` path:

```bash
uv run python scripts/absolutize_public_links.py                       # rewrite
uv run python scripts/absolutize_public_links.py --check                # verify only
uv run python scripts/absolutize_public_links.py public/v3.3.0/motions/README.md
```

Every `transform_*.py` that mirrors a dataset into `latest/` calls the same helper, as does `build_transport_raci.py`, so a re-run cannot reintroduce relative links.

## transform_consultation_feeds.py

Publishes the Consultation Feeds dataset from the hand-kept register `reference/consultation-feeds/feeds.csv` (one row per council that publishes a working consultation RSS feed).

Validates each register slug against the slugs published in the Public Bodies dataset and fails closed — an unknown slug, a duplicate council or feed, an empty field, a non-HTTPS URL, an invalid `checked_on` date, or an unknown platform stops the transform. Writes JSON-LD, CSV and an OPML subscription list to `public/v1.0.0/consultation-feeds/`, mirrors the directory to `public/latest/consultation-feeds/` only when the payload content changes, and stamps `dct:modified` only on a change (the CSVW metadata and README in the versioned directory are hand-kept and committed alongside).

### Usage

```bash
uv run python scripts/transform_consultation_feeds.py
```

## check_consultation_feeds.py

Hand-run health check for the Consultation Feeds register: fetches every feed and reports whether it loads, parses as RSS, and how many items it carries. Never run in CI — it makes live requests to council sites. An empty feed is reported as `EMPTY` (look at the council's page; it may genuinely have nothing open), not a failure; exit code is 1 only if a feed fails to load or is not RSS.

### Usage

```bash
uv run python scripts/check_consultation_feeds.py
```

## trace_file.py

Trace a single disclosure file URL through the FOI pipeline.

### Usage

```bash
python scripts/trace_file.py --url "https://example.gov.ie/disclosures.xlsx"
```

### Description

Traces a file through 8 pipeline steps from `transform_disclosure_files` to `extract_disclosures_deduplicate`.

For each step, outputs:
- Step name (35 chars, left-aligned)
- Percentage (4 chars, right-aligned)
- Status: SUCCESS (100%), PARTIAL (0% < p < 100%), or FAILED (0%)

### Exit Codes

- `0`: Success (file traced through all steps)
- `1`: File URL not found in first step output
- `2`: Invalid arguments

### Example

```bash
$ python scripts/trace_file.py --url "https://health.gov.ie/foi-disclosures-2024.xlsx"
transform_disclosure_files             100% SUCCESS
normalize_disclosure_cells              100% SUCCESS
extract_disclosures_detect_header_row  100% SUCCESS
extract_disclosures_normalize_header   100% SUCCESS
extract_disclosures_normalize_rows      100% SUCCESS
extract_disclosures_canonicalize       100% SUCCESS
extract_disclosures_canonicalize_rows   100% SUCCESS
extract_disclosures_deduplicate        100% SUCCESS
```

## audit_text_artefacts.py

Scans the resolved `public-body-actions` data (`pipelines/actions_pipeline/steps/resolve_action_identity/output.json`) for confirmed PDF text-extraction artefacts using `lib.text_repairs` (`find_repairs` for mapped artefacts, `find_suspicious` for a review list of unmapped look-alikes). Clean fields (`action_text_clean`, `original_deadline_milestones`, `progress_text_clean`) must contain no mapped artefact and must be present; raw-only fields (`original_deadline_raw`, `original_timeline_raw`, `reported_deadline_raw`, `lead`, `support`, `output`) report artefacts as `flagged` and never fail.

### Usage

```bash
uv run python scripts/audit_text_artefacts.py            # summary
uv run python scripts/audit_text_artefacts.py --json     # full report
uv run python scripts/audit_text_artefacts.py --check    # exit 1 on clean-field residue
```

## build_semantics.py

Builds every published semantics file from the reviewed sources in `reference/semantics/`: the project-owned SKOS vocabularies (`schemes/*.yml`), `public/semantics/bindings.json` (from `bindings.yml`), `public/semantics/metrics.json` (from `metrics/*.yml`, with worked examples computed from the published CSVs), `public/vocabularies/registry.json` and `public/vocabularies/glossary.md`. Output is a pure function of the sources, the committed `public/` data and the code maps. A source without a review record (`review.reviewed_by` and `reviewed_on`) is not published. See `reference/semantics/README.md`.

### Usage

```bash
uv run python scripts/build_semantics.py                     # write changed files under public/
uv run python scripts/build_semantics.py --check             # exit 1 if a committed file differs; never writes
uv run python scripts/build_semantics.py --allow-unreviewed  # draft run that skips the review gate
```

Run it after any `transform_*` refresh and after any scheme, bindings or metrics edit.

## build_homepage.py

Writes `public/index.html`, the homepage at `https://data.publicinformation.ie/`, from `public/README.md`. The page is committed, so run it after every README edit and commit both files. PR CI runs `--check`, which exits 1 when the page is stale.

It renders only the Markdown the README uses (headings to level 3, paragraphs, pipe tables, `-` lists with one level of nesting, links and code spans) and stops with an error on anything else, so content is never silently dropped. A relative link must point to a file under `public/`, because the site serves no directory listings; `tests/test_public_navigation.py` checks this.

### Usage

```bash
uv run python scripts/build_homepage.py
uv run python scripts/build_homepage.py --check
```

## check_site_files.py

Fails when the built `public/` tree is not fit to publish: a built FOI file, document archive or combined motions file is missing, or a file is still a Git LFS pointer. A failure prints `error:` with the reason and exits 1; otherwise it prints the total size of `public/`, for information. PR CI runs it.

The missing built files are written by `scripts/build_foi_combined.py` (combined FOI forms), `scripts/build_document_bundles.py` (document archives; it needs the LFS files present and no network) and `scripts/build_motions_combined.py` (combined motions files; no network); a pointer file is replaced by `git lfs pull`.

### Usage

```bash
uv run python scripts/check_site_files.py
uv run python scripts/check_site_files.py --root .
```

## deploy_site.py

Publishes the built `public/` tree to two storage zones, one per part: `data` holds every site path outside `documents/`, and `documents` holds paths under `documents/`.

**The live site is served by Bunny.** `--target bunny` publishes to its `data` and `documents` storage zones, which is what `deploy-bunny.yml` runs. Use `--target local:<dir>` for a trial: `<dir>/data` and `<dir>/documents` act as the two zones, and no CDN URLs are purged.

A run plans first and writes nothing to a zone until the plan has no refusals. Before planning it builds the selected parts' generated files: `scripts/build_foi_combined.py` and `scripts/build_motions_combined.py` for `data`, and `scripts/build_document_bundles.py` for `documents` (the document build needs the LFS files present and no network). A build error prints `error: ...` and exits 1 without writing to a zone. It lists the local site files (tracked, untracked and built), reads each part's `.deploy-manifest.json` from its zone (or lists the zone when the manifest is absent), and compares hashes and content types to choose uploads and deletions. `--dry-run` prints the plan (every path to upload, delete or exclude, with counts and bytes) and exits 0; it still reads remote state, so a `bunny` dry run still needs the credentials below. A refused plan prints the refusals (with per-part counts) and exits 1 without writing to the zone.

Without `--dry-run`, each selected part is published in turn; `all` publishes `documents` before `data`. For each part the script writes a pending manifest, uploads in batches (plain files first, then index and manifest files deepest folder first, `llms.txt` last), purges the uploaded URLs, deletes paths that are no longer in the checkout, purges those URLs, and writes the final manifest.

Each changed file is purged by its own URL, about four a second after the first 100, because one purge of the whole folder left old copies being served until they expired. Above 1,000 URLs the script falls back to a single wildcard purge.

After each part it fetches up to 20 changed files (5 MB or smaller) and up to 20 deleted ones from the live site, and compares them with what was published. It fetches the same files before uploading, so that old copies are in the cache and the check tests the purge. If an old copy is still served after about 5 minutes of retries, the run exits 1 and names it. The new files are already published by then, so running the command again does not help: wait for the copies to expire (about 10 minutes) or purge the pull zone in Bunny. The check sees only the CDN location nearest to the machine that runs it.

If a run fails (exit 1) or is interrupted (exit 130), run the same command again: the pending manifest marks its paths as having unknown content, so the next run uploads every path listed as pending again (not only the ones not yet uploaded) and retries pending deletions. A deletion that fails prints a warning and leaves the file in place; the manifest keeps it, so the next run tries the deletion again (the run still exits 0).

It runs on any machine from a git checkout (no CI or GitHub credentials are needed) and needs full git history: a commit recorded in the manifest that is not in the clone is refused.

Refusals and the flag that allows each:

| Refusal | Flag |
|---|---|
| uncommitted or untracked changes under `public/` | `--allow-uncommitted` |
| tracked files missing from disk under `public/` | `--allow-uncommitted` |
| a recorded or pending commit is missing from the clone, or `HEAD` does not descend from it | `--allow-older-commit` (tick `allow_older_commit` when starting the workflow by hand) |
| deletions would remove more than 10% of the files in the zone | `--allow-mass-delete` |
| a file in a selected part under `public/` is a Git LFS pointer | none |
| a file in a selected part under `public/` has an unknown content type | none |
| a zone holds a path that belongs to the other part | none |
| a manifest or zone listing is malformed | none |
| a selected part has no local files | none |

Missing environment variables, an unknown target, and a `local:` target without a directory stop with an error before planning. A `SITE_BASE_URL` that is not `https://` stops a real `--target bunny` publish before planning; dry runs and `local:` targets do not check it. `--workers N` sets upload threads per batch (default 8); `--root DIR` selects the checkout (default this one).

Environment variables for `--target bunny` (only the selected parts' zone and key are required; `BUNNY_PURGE_KEY` is required unless `--dry-run` is set; `SITE_BASE_URL` is optional and defaults to `https://data.publicinformation.ie`):

| Purpose | Variables |
|---|---|
| `data` part | `BUNNY_DATA_STORAGE_ZONE`, `BUNNY_DATA_STORAGE_KEY` |
| `documents` part | `BUNNY_DOCUMENTS_STORAGE_ZONE`, `BUNNY_DOCUMENTS_STORAGE_KEY` |
| CDN purge | `BUNNY_PURGE_KEY` |
| purge URL base | `SITE_BASE_URL` |

### Usage

```bash
uv run python scripts/deploy_site.py all --target "local:$TMPDIR/site-trial" --dry-run
uv run python scripts/deploy_site.py all --target "local:$TMPDIR/site-trial"
uv run python scripts/deploy_site.py documents --target bunny --dry-run
```

## check_site_parity.py

Compares two copies of the public site, or the live site with this checkout, and lists every difference. `deploy-bunny.yml` runs it with `--sample 100` after each publish.

The reference is a base URL (`https://...`) or `build`, which reads the local `public/` tree (run `scripts/build_foi_combined.py`, `scripts/build_document_bundles.py` and `scripts/build_motions_combined.py` first if its built files are missing). The candidate must be a base URL.

For each site file it compares:

- HTTP status (both must be 200)
- SHA-256 of the whole body
- `Content-Type`, ignoring case and whitespace around parameters (a missing type is a difference)
- `Access-Control-Allow-Origin` (must be `*` on both)
- a Range request for bytes 1-100: status 206, matching `Content-Range` and matching bytes
- for each `index.html`: the directory URL with and without a trailing slash (the slash form serves the file; the no-slash form redirects to it on the same host)
- three missing paths (`parity-check-missing`, `documents/parity-check-missing/meta.json`, `latest/parity-check-missing/`), which must return 404 on both sides

Transient failures (network errors, 429 and 5xx) are retried, up to 3 attempts in total; a remaining network failure is reported as a difference.

The output gives counts per difference kind, up to 20 paths per kind, and `Content-Type` differences grouped by file extension; with no differences it prints one line saying so. `--report FILE` also writes the report as JSON (reference, candidate, `commit`, `started_at`, `only`, `files_checked`, differences, counts and `type_counts`). `--only PREFIX` limits the check to site paths starting with `PREFIX`; `--sample N` checks the entry points (homepage, main indexes, status) and `N` other files chosen by commit, and cannot be combined with `--only`; `--workers N` sets parallel requests (default 8).

Exit codes: 0 no differences; 1 differences found; 2 usage or setup error (bad URL, `--only` matching no files, tracked files missing from disk under `public/`, cannot read `HEAD` or write the report).

A full run downloads the whole site from both hosts: comparing all 3,159 files takes about 3 minutes with `--workers 12` and downloads about 2 GB. Use `--only` while iterating.

### Usage

```bash
uv run python scripts/check_site_parity.py https://data.publicinformation.ie https://data.publicinformation.ie --only LICENSE
uv run python scripts/check_site_parity.py build https://data.publicinformation.ie --only LICENSE --report "$TMPDIR/parity.json"
```

## legacy_successor_candidates.py

Review aid for the Climate Action Plan legacy action curation. Reads the derived `action-register.json`, `crosswalk.json` and the newer edition's `actions.json`; lists every action with `reconciliation: "open"` and up to three candidate successors from chapters mapped by the crosswalk, ranked by token overlap. An explicit `In addition to <ref>` citation is always included and flagged `complements`. Candidates are never published in any dataset table or bundle, and the script refuses to write its report under `public/`.

```bash
uv run python scripts/legacy_successor_candidates.py --output docs/analysis/2026-12-cap-legacy-successor-candidates.md
```

## compare_foi_rows.py

Compares two folders of per-body FOI files (`<public_body_id>.ndjson`) by `row_id`. Added rows are listed per file. Exits 1 when a row changed or disappeared, and 2 when a folder is missing, empty or repeats a `row_id`.

### Usage

```bash
old=$(mktemp -d)
git archive main public/latest/foi-disclosures/bodies | tar -x -C "$old"
uv run python scripts/compare_foi_rows.py "$old/public/latest/foi-disclosures/bodies" public/latest/foi-disclosures/bodies
```

## replay_foi_rows.py

Row replay. Takes the committed `transform_disclosure_files` output and runs `assess_table_structure` to `extract_disclosures_deduplicate` with two versions of the code in temporary directories, writes the per-body files each would publish, and compares them byte for byte. The checkout is not written to and nothing uses the network. Each step runs as the pipeline runs it, with `--force`. Exit 0 when identical, 1 when not. A run takes about a minute and a half.

### Usage

```bash
uv run python scripts/replay_foi_rows.py                      # origin/main against the working tree
uv run python scripts/replay_foi_rows.py --new origin/main    # old against old
```

`--old`, `--new` and `--input-ref` take any git ref (`--new worktree` is the default); `--work DIR` keeps the run, including `run.log`, in a new folder.

## replay_foi_discovery.py

Discovery replay. Runs old and new `fingerprint_disclosure_pages` and `find_disclosure_files` on the same saved page bytes and compares records, hashes and errors for every body that `html_logs.json` does not list to extract. `--save` fetches (plain GETs, no paid calls) only the pages the folder does not have. Keep that folder outside the repository. Exit 0 when identical, 1 when not, 2 when a page was never saved.

### Usage

```bash
uv run python scripts/replay_foi_discovery.py --pages /path/to/pages --save   # first time
uv run python scripts/replay_foi_discovery.py --pages /path/to/pages
uv run python scripts/replay_foi_discovery.py --pages /path/to/pages --html-logs full_list.json --save
```

## find_html_logs.py

Survey for FOI disclosure logs published as HTML tables. `find_disclosure_files` reports candidates from the start page it already fetches (`html_candidates.json`); this looks wider, following year and FOI links up to two clicks from each disclosure page on the same site, 18 pages per body at most. Bodies already in `find_disclosure_files/html_logs.json` are left out unless named with `--public-body`. Plain GETs, no paid calls, nothing written.

```bash
uv run python scripts/find_html_logs.py
uv run python scripts/find_html_logs.py --public-body 1643
uv run python scripts/find_html_logs.py --saved pipelines/foi_pipeline/steps/find_foi_email_pages/eval/fixtures
```

Each line of the report is one page with a log table (`tables`, and `rows` read from them; a page that would be held shows 0 rows). Check a page by hand before adding its body to the list.

## check_foi_coverage.py

Is there an FOI disclosure log for a year that we have not processed? A body is only `nothing_new` on positive evidence. It reads each body's disclosure page live (plain GETs, about 10 at a time, one retry, no paid calls) and compares it with the committed step outputs and per-body rows. It writes only into `--out`: `ledger.json` and `ledger.md`.

```bash
uv run python scripts/check_foi_coverage.py --year 2026 --out /path/to/new/folder
uv run python scripts/check_foi_coverage.py --out DIR --public-body 1555 --public-body 1438
uv run python scripts/check_foi_coverage.py --out DIR --claims claims.json
```

| State | Meaning |
|---|---|
| `published` | Page read, every link known, and a log or row from the year is held. |
| `nothing_new` | Page read, every link known, it links a log we hold rows for, and no log or row is from the year. |
| `no_log_online_unquoted` | A `no_log_online` claim with no quote (the site has nothing to quote), whose `evidence_url` loads and which has a note. A done state. |
| `unprocessed` | A link, HTML row or table we have not processed, or a likely log in a format we do not read. |
| `failed_files` | A known log that may hold the year has no published rows. Listed under `failed_files`; files named only for earlier years are listed under `older_failed` and do not decide the state. |
| `unreadable` / `no_page` | Bot challenge, error or empty page / no disclosure page known. |
| `unconfirmed` | Read, but not enough to say: no file links, none of our logs linked, or the newest log may be updated in place. |

A file with `nil_log` in the `assess_table_structure` output states there were no requests: it is read, and is a log for its period. A file without rows can fail a body only if its name or link text looks like a log, or it is in `find_disclosure_files/override.json`. Everything else is listed apart in `ledger.json` and does not set the state: `other_files_without_rows`, `download_failed` (HTTP 404 in the verify errors), `other_new_links` (diaries, payments, procurement and the like) and `aie_links` (AIE logs, which are not FOI logs). A format we do not read is ignored when a file we did read covers the same period.

A file whose rows were all removed as duplicates is not a failure. That needs the gitignored `extract_disclosures_canonicalize_rows/output.json`; without it such files count as failed, and `reason` says so.

`--claims` takes a JSON file (or a folder of them), a list of `{"public_body_id", "finding", "evidence_url", "evidence_quote", "files": [{"file_url"}], "newest_period"}`, with `finding` one of `log_found`, `nothing_new`, `no_log_online`, `blocked`, `unsure`. It is repeatable and a later claim for a body wins. A `no_log_online` claim may omit the quote if it has `notes`. Each quote must be on its page and each file must download and not be HTML. A verified `nothing_new` or `no_log_online` gives that state; a `log_found` file we do not hold makes the body `unprocessed`; a failed, `blocked` or `unsure` claim gives `needs_user`. No claim changes `unprocessed` or `failed_files`.

Exit 0 when every body checked is `published`, `nothing_new`, `no_log_online` or `no_log_online_unquoted`; 1 otherwise; 2 on bad input.

## capture_department_units.py, transform_department_units.py, report_department_units.py

The `department-units` dataset. `capture_department_units.py departments|roles --retrieved DATE`
reduces saved gov.ie pages to committed JSON without officials' names;
`transform_department_units.py` publishes; `report_department_units.py [--department SLUG] [--json]`
lists each department's units, links and bodies with no unit. See
[pipelines/departmentunits_pipeline/README.md](../pipelines/departmentunits_pipeline/README.md).
