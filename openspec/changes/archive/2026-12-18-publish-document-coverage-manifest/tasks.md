# Tasks

## 1. Source facts and baseline

- [x] 1.1 Check the published bundles and PDFs for the round-2 cases and record in `docs/analysis/2026-12-document-coverage-baseline.md`: the four 2025–2026 progress reports' Appendix 1 sentences and their `status_annex` URLs; the Q4 2023 legacy report's Appendix 2; CAP24 Appendix 1 (printed contents vs sections); CAP25/CAP24 annex action counts (82/126) and Plan-only rows (85/109, from change 4); and the CAP25 annex "image placeholders" count (blank page/back cover excluded). Verify each claim is recorded with evidence, and flag any that does not reproduce.
- [x] 1.2 Write failing tests for `expected_parts` validation in `tests/test_documents.py`: valid entry with and without `absent_from_pdf`; empty label; empty evidence; wrong types; unknown keys still fatal. Add `expected_parts` to `_OPTIONAL` and validate in `documents.py`; verify tests pass.

## 2. Build coverage.json

- [x] 2.1 Write failing tests for `coverage.json` shape and metrics: `pages.expected` from `meta.json` `page_count`, `pages.extracted` from section ranges; `sections.printed_toc` from `toc.json` `printed_contents` and `sections.extracted` matched chapters; `actions.expected` from curated `expected_action_count` or null, `actions.extracted` from the release/`actions.json`, `actions.missing_ids` sorted from source action IDs not published; `image_placeholders` count from image-only cells/blocks. Verify tests fail.
- [x] 2.2 Implement a `build_coverage` step after `build_series_files` and before `publish_bundles` (or the agreed place in the pipeline), with README. It reads curated entries, `meta.json`/`toc.json`/section records and current-run action outputs, writes `coverage.json`, and is deterministic (no timestamps; two builds equal). Verify 2.1 tests pass.
- [x] 2.3 Write failing tests for part statuses: label matching a published chapter/section title → `present`; `absent_from_pdf: true` and no match → `absent-in-source` with evidence; unmatched without absence → `missing-from-extraction`; `unverified` case as defined. Implement matching (titles/headings only, normalised, never prose mentions). Verify tests pass.
- [x] 2.4 Write failing tests for `index.json` overlay: `coverage_flags` codes (`pages_gap`, `sections_missing`, `actions_missing`, `part_missing`, `part_absent_in_source`, `part_unverified`, `image_placeholders`), sorted list, empty when none, updated on a cached entry when only coverage changes, present on `failed[]` entries or empty. Implement in `_write_index_json` overlay from `build_coverage/output.json`. Verify tests pass.

## 3. Pack, contract and consumer compatibility

- [x] 3.1 Write failing tests in `publish_bundles`: `coverage.json` is packed in `bundle.tar.gz` and written loose with identical bytes; two builds give identical tar bytes; missing optional sibling files (`actions.json`, `toc.json`) still produce a valid `coverage.json` with nulls. Implement packing. Verify tests pass.
- [x] 3.2 Update `document-bundle-contract.md`: §2 URL for `coverage.json`, §3 `index.json` notes for `coverage_flags`, §4 interior list and `coverage.json` schema (pages, sections, actions, parts statuses, image_placeholders), §8 changelog and migration note. Bump `index.json` `version` to the next 3.x minor (or confirm the shared target version). Verify contract examples parse and `index.json` shows the version.
- [x] 3.3 Read the web seed validate/schema on `origin/main` and confirm unknown `coverage_flags`/new field values do not fail the build; note any needed follow-up for web change `2026-12-17-document-machine-access-and-status`. Verify by running the seed against a fixture index with the new fields (or quote the validate lines in the PR).

## 4. Curate known cases

- [x] 4.1 Add `expected_parts` to the four 2025–2026 progress-report entries in `documents.yml` for Appendix 1 with the quoted sentence, `absent_from_pdf: true`; add the Q4 2023 legacy report's Appendix 2 entry after confirming its status; add CAP24 Appendix 1 entry per the task 1.1 finding. Verify `load_documents()` succeeds.
- [x] 4.2 Owner reviews the curated entries, evidence, computed statuses and `coverage_flags` for the affected documents; record the review date in the change. Verify the progress reports show `part_absent_in_source` and no invented parts.

## 5. Integration check

- [x] 5.1 Run the pipeline after sibling changes publish and verify, recording in the change: every document has `coverage.json` loose and in its tar with equal sha256; the four progress reports show Appendix 1 `absent-in-source` and flagged; CAP25/CAP24 annexes have `actions.missing_ids: []` and expected/extracted 82/82 and 126/126; CAP26/27 lists its expected/actual 107; `index.json` `coverage_flags` equals the derived codes for each document; a document with no gaps has empty flags and still has a `coverage.json` with zero counts.
- [x] 5.2 Re-run the coverage build and confirm identical bytes and identical `coverage_flags`. Run the full test suites (`uv run pytest` document pipeline, actions pipeline, root `tests/`, `pyright` 0 errors).

## Workflow follow-up

- Tell web change `2026-12-17-document-machine-access-and-status` the final contract minor version, the `coverage.json` shape/URL and the `coverage_flags` code list/wording.
- Archive the change after owner review and publication; merge the "Bundle layout 3.1.0" optional-file union if another change archived first.

## Review record

- Owner reviewed the six curated `expected_parts` entries and their computed statuses and `coverage_flags` on 2026-12-18 via the LAN review page; decisions are in `docs/analysis/document-coverage-review/decisions.json`.
- CAP 2024: label corrected to `Appendix 1 Sectoral Emissions Graphics`; owner confirmed it is present at page 402 with its heading broken across a newline after "Appendix 1"; computed status `present`, no part flag (separate `pages_gap`/`sections_missing` flags remain for the other metrics).
- Q4 2023 progress report: `Appendix 2` approved as `absent-in-source`, with owner note that the legacy exercise is published as a separate workbook at https://assets.gov.ie/static/documents/legacy-actions-from-climate-action-plan-2023.xlsx (not an in-PDF part; not ingested by this change).
- The four 2025–2026 progress reports: `Appendix 1` approved as `absent-in-source`, with the report's `status_annex` URL recorded in the baseline and owner notes; flags `["part_absent_in_source"]`; no invented parts.

## Integration check

- Ran the document pipeline window `build_action_files` -> `publish_bundles` with `--force --stop-on-error`: 8 `actions.json`, 3 Plan target/glossary editions, 49 `coverage.json`, 49 of 51 bundles published (2 held).
- All 49 published documents have `coverage.json` loose and inside the bundle with equal sha256; every `index.json` `coverage_flags` equals `coverage_flags(coverage.json)`; both failed entries have `coverage_flags: []`; `index.json` version is 3.7.0.
- Four 2025–2026 progress reports show `Appendix 1` `absent-in-source` and `["part_absent_in_source"]`; Q4 2023 report shows `Appendix 2` `absent-in-source`; CAP 2024 shows `Appendix 1 Sectoral Emissions Graphics` `present` (and its separate `pages_gap`/`sections_missing` metrics flags).
- CAP25 annex actions expected/extracted 82/82, CAP24 annex 126/126, both `missing_ids: []`; CAP26/27 107/107; CAP25 annex `image_placeholders: 0`.
- No-gap example: `all-island-strategic-rail-review-final-report` has empty `coverage_flags`, `pages 162/162`, `sections 11/11`, actions expected null / extracted 0 / missing [], parts [], image_placeholders 0.

## Verification

- Re-ran `build_coverage` and confirmed all 49 `coverage.json` sha256 values and all `coverage_flags` are identical.
- `uv run pytest pipelines/document_pipeline/tests -q`: 1325 passed, 1 xfailed.
- `uv run pytest pipelines/actions_pipeline/tests -q`: 252 passed.
- `uv run pytest tests/ -q`: 1109 passed.
- `uv run pyright`: 0 errors.
