# check_companions

Watches the landing page of every **pending companion document** declared in `documents.yml`, and tells a maintainer when the page's set of document links changes. A companion is a separate document that a source document refers to but that its publisher may not have released yet, for example the Climate Action Plan 2026/2027 Annex of Actions. See `companions` in the pipeline [README](../../README.md).

## Rule: a check never adds anything

The registry is curated. This step never adds a document to `documents.yml`, never changes a companion's `status`, and never publishes a bundle. When a companion appears, a person adds its own `documents.yml` entry and changes the companion to `status: published` with that `doc_slug`, in the same edit.

## Inputs

- `documents.yml`, through `load_documents()`. Only companions with `status: pending` are fetched; `published` companions are skipped.
- This step's own previous `output.json`, which holds the baseline. The baseline is state, not a cache: `--force` keeps it.

`pipeline.json` lists `fetch_pdfs` as its input step and the step in `always_run`, because `documents.yml` is not a step output the runner can compare mtimes against. It runs before `publish_bundles`, which reads its output to fill `index.json`.

## Request

One GET of `landing_url` per pending companion per run: 20-second timeout, User-Agent `PublicInformation-CompanionCheck/1.0`, no retries, no browser impersonation. gov.ie often answers automated clients with HTTP 403; that is recorded as `unreachable`, not worked around.

## Fingerprint

The page is reduced to the sorted, de-duplicated absolute `href`s that point to document files: a path ending in `.pdf`, `.xlsx`, `.xls`, `.docx` or `.zip` (any case), or any `assets.gov.ie/static/documents/` path. Fragments are dropped; queries are kept. The fingerprint is the sha256 of that list. Dates, banners and tracking markup therefore do not raise alerts.

## Output record

`output.json` `results` has one record per document with at least one pending companion, sorted by `doc_slug`:

```json
{"doc_slug": "climate-action-plan-2026-2027",
 "companions": [{
   "kind": "annex-of-actions",
   "title": "Climate Action Plan 2026/2027 Annex of Actions",
   "landing_url": "https://www.gov.ie/en/department-of-climate-energy-and-the-environment/publications/climate-action-plan-20262027/",
   "fingerprint": "<sha256 of the sorted links, or null before the first successful check>",
   "links": ["https://assets.gov.ie/static/documents/9ea4ee83/Climate_Action_Plan_2026-2027_Publication.pdf"],
   "last_checked_at": "2026-12-17T09:00:00+00:00",
   "last_success_at": "2026-12-17T09:00:00+00:00",
   "check_outcome": "unchanged",
   "new_links": []}]}
```

| Field | Meaning |
|---|---|
| `doc_slug` | The source document that declares the companion. |
| `companions` | One state object per pending companion of that document, with the fields below. |
| `kind`, `title`, `landing_url` | Copied from the curated companion. `(kind, landing_url)` is the key: editing the URL starts a new baseline. |
| `fingerprint` | sha256 of `links`; null until the first successful check. |
| `links` | The document links seen at the last successful check. |
| `last_checked_at` | When this run checked, successful or not. |
| `last_success_at` | When the page last loaded; null if it never has. |
| `check_outcome` | `unchanged`, `changed` or `unreachable` (below). |
| `new_links` | Links added since the previous successful check; empty unless `changed`. |

A scoped run (`--doc <slug>`) replaces only that document's record. A document that no longer has pending companions loses its record on an unscoped run.

## Outcomes

| Outcome | When | Baseline |
|---|---|---|
| `unchanged` | The link set matches the last successful check, or this is the first successful check. | Stored or refreshed. |
| `changed` | The link set differs from the last successful check. `new_links` lists the additions. | Replaced by the new set, so the next run is `unchanged` unless the page changes again. |
| `unreachable` | HTTP 4xx/5xx, a timeout, a DNS failure or a bot challenge. | Kept. The curated `checked_on` is never touched. |

## Alerts (`errors.json`)

`errors.json` shows the latest run's alerts for the documents the run checked. An unscoped run rewrites them; a `--doc` run replaces only the scoped document's entries and keeps other eligible documents' entries. A document with no pending companion is not eligible and drops its previous entries. Act on an alert in the run that raised it.

- `CompanionLandingChanged`: the alert. The message and `context` name the document (`doc_slug`), the companion (`kind`, `title`, `landing_url`), `new_links` and `removed_links`. The step also prints a one-line `ALERT` summary. A maintainer opens the page, and if the companion is out, curates it.
- `CompanionUnreachable`: informational. It names the document, the companion and the failure. It is not an alert and does not fail the run.

The step always exits 0.
