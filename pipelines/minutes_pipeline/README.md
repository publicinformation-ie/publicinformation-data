# minutes_pipeline

Ingests Irish local-authority council meeting minutes (MVP: Meath County Council) and extracts the **motions** from each minutes document — a motion being a formal proposal put to a vote. Discovery mirrors the FOI pipeline's shape (authorities → minutes pages → minutes PDFs → text), but motion extraction is **prose**: an LLM reads each document and returns structured JSON, which the pipeline then canonicalises into stable, deduplicated motion records exported under `public/motions/`.

The authoritative step order is defined in [`pipeline.json`](pipeline.json). Steps run sequentially; each writes its output to `steps/<step>/output.json`. Coverage status, the gap register and the proposed OpenSpec breakdown are in [`STATUS.md`](STATUS.md).

## Step sequence

| # | Step | What it does |
|---|---|---|
| 1 | [`find_local_authorities`](steps/find_local_authorities/) | Joins the committed hand-authored authority name list to the CSO `resolve_website_urls` output, emitting the 31 local authorities with their `public_body_id`, `slug`, and municipal districts. This is the pipeline's `body_list_step` (`--public-body` validates against its output). |
| 2 | [`find_meeting_minutes_pages`](steps/find_meeting_minutes_pages/) | Resolves the minutes-publishing page per body/district: committed `override.json` URLs first (no HTTP), crawl-scoring fallback over the homepage otherwise. |
| 3 | [`find_meeting_minutes_pages_search`](steps/find_meeting_minutes_pages_search/) | Apify batch search for bodies where crawl failed (`APIFY_TOKEN` required); passes crawl successes through unchanged. |
| 4 | [`find_minutes_files`](steps/find_minutes_files/) | Crawls each minutes page (following year links one level deep), collecting links to minutes PDFs with a deterministic `meeting_date` where derivable. |
| 5 | [`transform_minutes_files`](steps/transform_minutes_files/) | Downloads each PDF and extracts prose text with pdfplumber (image-only scans yield empty text). |
| 6 | [`ocr_minutes_files`](steps/ocr_minutes_files/) | OCRs empty-text records with Tesseract (pymupdf render + pytesseract); passes the rest through unchanged. |
| 7 | [`extract_motions`](steps/extract_motions/) | One LLM request per chunk (documents ≤ 80,000 characters are one chunk) via the shared `src/lib/llm_extract.py`, returning `{"motions": [{motion_text, proposer, seconder, status_label}, …], "meeting_date": <LLM guess or null>}`; chunk results merge in order and the LLM's first non-null date is carried forward as `stated_date`. A two-stage guard skips extreme CE-recommendation schedules before the LLM call and quarantines procedural acceptance dumps after extraction (`motions: null`, `skip_reason`, `guard_evidence`). Reads `ocr_minutes_files/output.json`. |
| 8 | [`resolve_meeting_date`](steps/resolve_meeting_date/) | Deterministic per-document date resolution: a full date from `find_minutes_files`, else an LLM `stated_date` that parses to a full day, else a `<day> <Month>` from the document header combined with the `<Month> <YYYY>` in the link text (month cross-checked; the URL folder is never a year source). Unresolvable + has motions → `UnresolvedMeetingDate`. A date that the heading contradicts is held (`ConflictingMeetingDate`) until it is checked by hand in `override.json`. A file that holds a whole year of meetings becomes one record per meeting (`yearbook.py`). |
| 9 | [`dedupe_minutes_files`](steps/dedupe_minutes_files/) | Free. Drops repeated copies of one minutes document within a body: the same URL, identical text, or the same file name with near-identical text. It keeps the latest upload. Each dropped copy is a `DuplicateDocument` note in the `metadata` of its `output.json`. |
| 10 | [`classify_meeting_scope`](steps/classify_meeting_scope/) | Free. Labels each document `council`, `municipal_district` or `committee` from the link text, the file name and the first-page heading, and names the district or committee. It drops no record. |
| 11 | [`canonicalize_motions`](steps/canonicalize_motions/) | Deterministic fan-in: maps status to the closed set, resolves the composite id `<slug>/[<district or committee slug>/]<meeting_date>/m<NNN>`, dedupes motion text, and sets `meeting_type` from the scope label. |
| 12 | [`keep_published_motions`](steps/keep_published_motions/) | Free. Reads the published motions from the last commit and keeps them as they are; adds motions only from files that were never published, numbered after the published ones. A new extraction can therefore not remove, reword or renumber a published motion. Motions that a person should check are listed in its `errors.json`. |
| 13 | [`normalize_person_names`](steps/normalize_person_names/) | Rewrites `proposer`/`seconder` to one bare display form per person per council, using the committed reviewed registry `persons.json`; unregistered names are tidied and counted, comma lists and role-only values are left unmerged. |
| 14 | [`export_motions`](steps/export_motions/) | Groups by authority and writes `public/motions/<slug>.json` plus `public/motions/index.json`. Bodies listed in `steps/export_motions/held_back.json` are extracted but withheld from all published outputs. |

> **Note:** `find_meeting_minutes_pages` and `extract_motions` write `dirty_ids.json` files that no downstream step reads (`find_meeting_minutes_pages_search` does not read its upstream, and `resolve_meeting_date` does not use the dirty file), so those files only grow and are not pending work.

## Committed inputs (source of truth)

- [`steps/find_local_authorities/local_authorities.json`](steps/find_local_authorities/local_authorities.json) — the 31-authority name list. Names must match the CSO output exactly; a name missing there is **fatal**.
- [`steps/resolve_meeting_date/override.json`](steps/resolve_meeting_date/override.json) — meeting dates checked by hand, each with its reason.
- [`steps/classify_meeting_scope/district_names.json`](steps/classify_meeting_scope/district_names.json) — the municipal district names that may be used. A district that is not listed is held, not guessed.
- [`steps/find_meeting_minutes_pages/override.json`](steps/find_meeting_minutes_pages/override.json) — curated `minutes_page_url` per body/district; wins over crawling, no HTTP. **MVP caveat:** the Meath URLs are placeholders — verify/fill them before the first real run (see the override file's commit note).

## Running it

Run from the repo root, passing the pipeline directory explicitly (the shared runner's pipeline directory defaults to your current working directory):

```bash
# Full pipeline
uv run python pipelines/minutes_pipeline/process.py pipelines/minutes_pipeline --force --stop-on-error

# Collect minutes for Meath only; stops before any paid extraction
uv run python pipelines/minutes_pipeline/process.py pipelines/minutes_pipeline --public-body 1511 --to ocr_minutes_files --force --stop-on-error
```

Do not publish from a `--public-body` run. With `--force`, a step writes only that body's records, and `export_motions` writes only that body even without it (including `public/motions/index.json`). Before you publish, run from `resolve_meeting_date` without `--public-body`. `scripts/transform_motions.py` stops if a published body is missing from the export.

Warning: if a run reaches `extract_motions`, do not scope it with `--public-body` when that body already has extracted records. You pay for every file again. A scoped run deletes all of the body's records in `extract_motions/output.json` and extracts them again, with or without `--force`. The published motions of those files do not change (see `keep_published_motions`), so the new output is not used. To extract only the new files of some bodies, run the step directly and unscoped. Give it an input file with only those bodies' `ocr_minutes_files` records:

```bash
P=pipelines/minutes_pipeline
# <scratch>/input.json: ocr_minutes_files/output.json with "results" filtered to the chosen bodies.
# Keep it outside the steps folder, so that no dirty_ids.json sits next to it.
PYTHONPATH=$P:src uv run python $P/steps/extract_motions/process.py \
  --input <scratch>/input.json --output $P/steps/extract_motions/output.json
```

The step skips each `file_url` that already has a record, so it calls the model only for new files. A file whose extraction failed also has a record, so it is not retried.

`find_meeting_minutes_pages`, `find_meeting_minutes_pages_search` (Apify credits), `find_minutes_files`, `transform_minutes_files` and `extract_motions` make live HTTP / LLM calls; `extract_motions` requires the `MOTIONS_LLM_*` env config (see `src/lib/llm_extract.py`). Run the test suite with `uv run pytest pipelines/minutes_pipeline/tests -q`.

## Status script

Per the repo norm (see root `AGENTS.md`), triage via [`status.py`](status.py) before digging into step outputs. It walks one authority through every step — record counts per stage, that body's errors per step, and a verdict naming where the pipeline runs dry:

```bash
# By id or slug
uv run python pipelines/minutes_pipeline/status.py --public-body 1456
uv run python pipelines/minutes_pipeline/status.py --public-body carlow

# Bodies x steps matrix (rollout overview); --csv for spreadsheets
uv run python pipelines/minutes_pipeline/status.py --all
uv run python pipelines/minutes_pipeline/status.py --all --csv
```

Columns: per-step body record count, step completion time, body error count, plus stage signals (`website=MISSING`, `empty_text=`, `motions_null=`/`skipped=`/`motions_extracted=`, `date_unresolved=`). Errors are attributed via `errors.json → context.public_body_id`, grouped by type with an example `file_url` each.

Exit codes: `0` = flows end to end (≥1 motion exported), `1` = runs dry (first zero-record step is named — fix there first), `2` = unknown body or missing authority output. Drop-offs between consecutive stages (e.g. files found but none transformed) are flagged as warnings. `--all` always exits `0` on success (`2` on data error); its `DRY_AT` column carries the per-body verdict (`flowing` or the short step label).

## Motion status closed set

`carried`, `carried_as_amended`, `not_carried`, `withdrawn`, `deferred`, `not_recorded`.

## Fail-closed error policy

Aligns with the repo-wide data-handling principle — never guess, silently null, or silently drop:

- Unmappable `status_label` → `not_recorded` **plus** an `errors.json` entry.
- Unresolvable `meeting_date` on a document that carried motions → `UnresolvedMeetingDate` in `resolve_meeting_date/errors.json` (motion still excluded downstream — no stable id). Such a document's `file_url` also appears in `canonicalize_motions/errors.json` as `MissingMeetingDate` (a defensive second guard), so the same URL is recorded in two steps' error files.
- A document that produced no motions → `NoMotionsExtracted` in `canonicalize_motions/errors.json` (no `MissingMeetingDate` noise for motion-less scans).
- Failed/unparseable LLM response → whole document gets `motions: null` **plus** a per-document error (no partial guess).
- Guard quarantine → `MotionExtractionSkipped` in `extract_motions/errors.json` and `SkippedDocument` in `canonicalize_motions/errors.json`; `motions: null` means nothing is published.
- A committed authority name missing from the CSO output → **fatal**, not a silent drop.

A run with unresolved reconstruction errors requires human review before publication. The MVP public output under `public/motions/` must be reviewed before merging to `main` (merging is what publishes).
