# Tasks

## 1. Registry validation (`documents.py`)

- [x] 1.1 Write failing tests in `pipelines/document_pipeline/tests/` for a valid pending companion, an unknown `kind`, an unknown `status`, a non-http `landing_url`, empty `evidence`, a bad `checked_on` date, and a non-list `companions`. Verify they fail for the right reason.
- [x] 1.2 Write failing tests for the cross-entry rules: `published` with no `doc_slug`, `published` with an unknown `doc_slug`, `pending` with a `doc_slug`. Verify they fail.
- [x] 1.2a Write failing tests for `expected_fields`: a valid list loads; an unknown value, a duplicate value or an empty list is fatal. Verify they fail.
- [x] 1.3 Add `companions` to `_OPTIONAL`, add `VALID_COMPANION_FIELDS`, add `VALID_COMPANION_KINDS` and `VALID_COMPANION_STATUSES`, and implement the checks. Cross-entry checks run after all slugs are known. Verify 1.1, 1.2 and 1.2a pass and the whole `tests/` suite still passes.
- [x] 1.4 Document the `companions` key in `pipelines/document_pipeline/README.md` next to `hold`. Say how it differs from `hold`. Verify the README example loads with `load_documents()`.

## 2. Watcher step (`check_companions`)

- [x] 2.1 Write failing pure-function tests: link extraction from a saved HTML fixture (keeps `.pdf`/`.xlsx`/`assets.gov.ie` links, makes them absolute, drops navigation links), and a stable fingerprint for the same set in a different order. Verify they fail.
- [x] 2.2 Write failing tests for outcomes with a stubbed fetcher: first success gives `unchanged` and a baseline; an added link gives `changed` and `new_links`; 403, timeout and DNS failure give `unreachable` and keep the baseline; a `published` companion is not fetched. Verify they fail.
- [x] 2.3 Implement `steps/check_companions/process.py` (one GET, 20 s timeout, generic User-Agent, no retries). Write `CompanionLandingChanged` and `CompanionUnreachable` to `errors.json`. Exit 0. Verify 2.1 and 2.2 pass.
- [x] 2.4 Register the step in `pipeline.json` (`steps` before `publish_bundles`, `input_steps: fetch_pdfs`, `always_run`). Verify with a dry pipeline listing that it runs on every invocation.
- [x] 2.5 Write `steps/check_companions/README.md` (inputs, output record, outcomes, alert names, the no-auto-ingest rule). Verify every field in the README appears in a test fixture.

## 3. Publishing (`publish_bundles`) and contract

- [x] 3.1 Write a failing test: after a document is published, editing only its `companions` makes the next run rebuild its `meta.json`. If dirty tracking does not see the edit, add `companions` to what marks a document dirty. Verify the test passes.
- [x] 3.1a Write failing tests for `expected_action_count`: with a fixture `actions.json` holding 3 `in_annex: true` actions out of 5 it is 3; with no `actions.json` it is null. Then implement. Verify they pass.
- [x] 3.2 Write failing tests: `meta.json` has `companions` with the curated fields, `expected_fields` (empty when not declared) and `expected_action_count`, and no watcher fields (empty list when there are no companions); two runs that differ only in check time give the same `bundle_sha256`. Then implement. Verify they pass.
- [x] 3.3 Write failing tests: `index.json` overlays `companions` with `last_checked_at` and `check_outcome` on cached published entries and on `failed[]` entries (a held document still lists its companions); null watcher fields when no check exists. Then implement in `_write_index_json`. Verify they pass.
- [x] 3.4 Bump `CONTRACT_VERSION` to the next 3.x minor. Update `document-bundle-contract.md` §3 field notes, §4 `meta.json` example and field table, §8 changelog and "Migration notes for consumers". Verify `pytest` for `publish_bundles` passes and the contract's JSON examples parse.

## 4. Curate CAP 2026/2027

- [x] 4.1 Use the owner-confirmed gov.ie landing page URL `https://www.gov.ie/en/department-of-climate-energy-and-the-environment/publications/climate-action-plan-20262027/` for CAP 2026/2027. Fetch it once to record the `checked_on` date; a 403 from gov.ie is acceptable and the curator records the date they checked the page by hand. Do not add any scheduled check.
- [x] 4.2 Add the `annex-of-actions` companion to `climate-action-plan-2026-2027` in `documents.yml`, with `evidence: "(Actions in bold appear in the Annex)"`, `expected_fields: [lead, deadline, output, kpi]`, that `landing_url` and `checked_on`. Verify `load_documents()` succeeds.

## 5. Integration check

- [x] 5.1 Run the pipeline for `climate-action-plan-2026-2027`. Verify, and record in the change: `public/documents/index.json` `version` is the new minor; that document's entry has exactly 1 companion with `status: "pending"`, `doc_slug: null`, `expected_fields` `["lead","deadline","output","kpi"]`, `expected_action_count` null (or, once `actions.json` exists, equal to the number of its `in_annex: true` actions) and a non-null `check_outcome` (`unchanged` or `unreachable`); its `meta.json` has the same companion with no watcher fields; every other document has `companions: []`; and the number of `documents[]` and `failed[]` entries is the same as before the change.
- [x] 5.2 Run the pipeline twice in a row. Verify the CAP 2026/2027 `bundle_sha256` is identical across the runs, while `last_checked_at` moves forward.
- [x] 5.3 Run the web seed's validate stage against the new `index.json` and a bundle. Verify it accepts the new minor version and ignores the new fields.

## Workflow follow-up

- Tell the web change `2026-12-17-document-machine-access-and-status` the final contract version and that check results are in `index.json` only.
- Archive after review. If `document-toc-and-section-titles` archived first, rebase the "Bundle layout 3.1.0" delta.
