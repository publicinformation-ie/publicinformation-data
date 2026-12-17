# Design

## Context

- `documents.yml` is the only hand-authored input. `documents.py` validates it loudly: allowed keys are `_REQUIRED` and `_OPTIONAL` (`documents.py:22–27`), and any violation is process-fatal.
- The only status today is `hold: "<reason>"`. `fetch_pdfs` copies it into its record. `publish_bundles` turns it into an `index.json` `failed[]` entry with `reason: "held"` and removes the published directory.
- `publish_bundles` caches each document's `index.json` entry in its incremental writer. A document already processed is skipped, and `_write_index_json` rewrites the index from the cached entries.
- `fetch_status_annexes` is the only `always_run` step. It is the pattern for a step that must look at the network on every run.
- gov.ie answers 403 to many automated fetches (`pipelines/document_pipeline/README.md`). `assets.gov.ie` files download.
- Bundles must be reproducible: the same inputs give the same `bundle_sha256` (`document-bundles`, "Reproducible bundles").

## Goals / Non-Goals

**Goals:**
- One curated record of companion documents, validated like every other key.
- A machine-readable "pending" signal in `meta.json` and `index.json` that the web can show.
- A watcher that tells a maintainer when a pending companion's landing page changes.

**Non-Goals:**
- Automatic ingestion of a companion. A person adds the new `documents.yml` entry.
- Getting around a 403 (for example by pretending to be a browser).
- A scheduled CI job. The owner decided the watcher runs only whenever the pipeline runs; no weekly or other scheduled check is added.
- Web display. That is in the web change `2026-12-17-document-machine-access-and-status`.

## Decisions

### D1. `companions` lives on the source document's `documents.yml` entry

The companion belongs to the document that refers to it, so it sits on that entry. A separate file would need its own loader and its own join key.

Alternative: a top-level `pending_documents` list. Rejected. It would hold entries with no PDF, and every step assumes a `documents.yml` entry has a PDF.

### D2. Curated fields go in `meta.json`. Watcher fields go only in `index.json`

`meta.json` is inside the bundle. If it held `last_checked_at`, every run would change `bundle_sha256` and break reproducible bundles. So `meta.json` carries only the curated fields, which change only when a curator edits `documents.yml`. `index.json` already changes every run (`generated_at`), so it carries `last_checked_at` and `check_outcome` as well.

Note for the web change: read check results from `index.json`, not from `meta.json`.

### D3. The index overlays companions at write time

Cached index entries go stale when only a check result changes. `_write_index_json` will overlay `companions` on every published and failed entry from two fresh sources: the curated list from `documents.load_documents()`, and the latest `check_companions/output.json`. A held document still reports its companions in `failed[]`, so a pending annex stays visible while the plan is held.

Alternative: mark the document dirty on every check. Rejected. It would rebuild bundles for no content change.

For `meta.json`, a change to a document's `companions` must make `publish_bundles` rebuild that document. Task 3.1 tests this. If the step's dirty tracking does not see `documents.yml` edits, the companion list joins the fields that mark a document dirty.

### D4. `check_companions` is an always-run step after `fetch_pdfs`

It follows the `fetch_status_annexes` pattern. It is listed in `pipeline.json` `steps` before `publish_bundles`, its input step is `fetch_pdfs`, and it is in `always_run`. Output, one record per document with companions:

```json
{"doc_slug": "climate-action-plan-2026-2027",
 "companions": [{"kind": "annex-of-actions", "landing_url": "https://www.gov.ie/…",
   "fingerprint": "sha256…", "links": ["https://assets.gov.ie/…pdf"],
   "last_checked_at": "2026-12-17T09:00:00Z", "last_success_at": "2026-12-17T09:00:00Z",
   "check_outcome": "unchanged", "new_links": []}]}
```

A companion is keyed by `(kind, landing_url)` within its document. Editing the URL starts a new baseline.

### D5. The fingerprint is the set of document links, not the page

gov.ie pages carry dates, banners and tracking markup that change without news. The step reads the page, keeps the absolute `href`s that point to document files (`.pdf`, `.xlsx`, `.xls`, `.docx`, `.zip`, or any `assets.gov.ie/static/documents/` path), sorts them, and hashes the list. `changed` means the set of links is different. `new_links` lists the links that were added.

Alternative: hash the whole page. Rejected: false alerts.

### D6. Polite single request; failure is `unreachable`

One GET per companion per run, a 20-second timeout, a generic client name in the User-Agent, no retries, no browser impersonation. HTTP 4xx/5xx, timeouts and DNS failures all give `unreachable`. The baseline and the curated `checked_on` are kept. `unreachable` is informational (`CompanionUnreachable`) and never fails the run.

### D7. Alerts use the existing error triage

A `changed` outcome writes a `CompanionLandingChanged` entry to `check_companions/errors.json` and prints a one-line summary. That is where maintainers already look (`errors.json`, `pipeline-status.json`). The step exits 0. A check never edits `documents.yml`.

### D8. Contract: additive minor bump

`CONTRACT_VERSION` goes to the next minor (3.2.0 if this change lands first). `document-bundle-contract.md` §3 and §4 document the new fields. §8 gets a changelog entry and a short consumer migration note: accept the new minor and ignore unknown fields. Three data changes now bump the contract and modify "Bundle layout 3.1.0": this one, `document-toc-and-section-titles` and `publish-document-coverage-manifest`. Each takes the next free minor when it lands. Each one that archives after another rebases its "Bundle layout 3.1.0" delta onto the archived text.

### D9. Expected fields are curated; the action count is derived (round 2)

The round-2 review (#1) asks the placeholder to list the details the annex will add for the bold-marked actions: lead, deadline, output and KPI. The list of fields is a curation fact (it comes from the CAP25 annex's columns and the gov.ie text), so it is a curated `expected_fields` list with a small fixed vocabulary: `lead`, `deadline`, `output`, `kpi`, `steps` and `stakeholders`. The web turns these codes into words.

The number of actions that need those details is not curated. `publish_bundles` counts the actions in the document's `actions.json` (change `publish-climate-action-plan-chapter-actions`) whose `in_annex` is true. For CAP26/27 that is the bold-marked actions (`in_annex_source: bold-marker`). When `actions.json` is absent, the count is null and nothing fails, so this change does not wait for change 4. The count is deterministic for a given build, so it may sit in `meta.json` without breaking reproducible bundles.

Alternative: list the bold-marked action ids on the companion. Rejected. They already live in `actions.json`, and copying them would create a second source of truth.

This does not contradict any earlier decision.

## Risks / Trade-offs

- [gov.ie returns 403 on every check, so the watcher never sees a change] → `unreachable` is visible in `index.json`, and the curated `checked_on` still dates the last human check. A curator re-checks by hand and updates `checked_on`. Open question below on a fallback source.
- [A page redesign changes every link and raises a false alert] → The alert lists the new links. A maintainer dismisses it in seconds. No data changes.
- [A companion is edited but the bundle is not rebuilt, so `meta.json` lags `index.json`] → D3 and task 3.1.
- [Two in-flight changes bump the same contract version] → D8.

## Migration Plan

1. Land validation and the new step with no `companions` declared. Output is unchanged apart from empty lists and the version.
2. Add the CAP 2026/2027 companion. Run the pipeline. Check `index.json` and `meta.json`.
3. Rollback: remove the `companions` key and the step from `pipeline.json`. Consumers ignore the missing fields.

## Open Questions

- Resolved by the owner: the CAP 2026/2027 landing URL is `https://www.gov.ie/en/department-of-climate-energy-and-the-environment/publications/climate-action-plan-20262027/`. No scheduled check is added; `check_companions` runs on each pipeline run only.
- Resolved in round 2: "Appendix 1" in the 2025–2026 progress reports is not in the source PDFs. The PDF text layer mentions it only in references ("…is contained at Appendix 1"), and each report's detail is in its separately published XLSX, which we already ingest as `status_annex`. That makes it a part of the document, reported by `publish-document-coverage-manifest`, not a companion. One case stays open: the Q4 2023 report's "Appendix 2" (the legacy exercise) is not in its PDF, and its single-sheet XLSX does not obviously hold it. If gov.ie publishes it as a separate file, it becomes an `appendix` companion.
