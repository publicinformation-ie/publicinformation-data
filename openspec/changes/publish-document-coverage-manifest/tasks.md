# Tasks

## 1. Source facts and baseline

- [ ] 1.1 Check the published bundles and PDFs for the round-2 cases and record in `docs/analysis/2026-12-document-coverage-baseline.md`: the four 2025–2026 progress reports' Appendix 1 sentences and their `status_annex` URLs; the Q4 2023 legacy report's Appendix 2; CAP24 Appendix 1 (printed contents vs sections); CAP25/CAP24 annex action counts (82/126) and Plan-only rows (85/109, from change 4); and the CAP25 annex "image placeholders" count (blank page/back cover excluded). Verify each claim is recorded with evidence, and flag any that does not reproduce.
- [ ] 1.2 Write failing tests for `expected_parts` validation in `tests/test_documents.py`: valid entry with and without `absent_from_pdf`; empty label; empty evidence; wrong types; unknown keys still fatal. Add `expected_parts` to `_OPTIONAL` and validate in `documents.py`; verify tests pass.

## 2. Build coverage.json

- [ ] 2.1 Write failing tests for `coverage.json` shape and metrics: `pages.expected` from `meta.json` `page_count`, `pages.extracted` from section ranges; `sections.printed_toc` from `toc.json` `printed_contents` and `sections.extracted` matched chapters; `actions.expected` from curated `expected_action_count` or null, `actions.extracted` from the release/`actions.json`, `actions.missing_ids` sorted from source action IDs not published; `image_placeholders` count from image-only cells/blocks. Verify tests fail.
- [ ] 2.2 Implement a `build_coverage` step after `build_series_files` and before `publish_bundles` (or the agreed place in the pipeline), with README. It reads curated entries, `meta.json`/`toc.json`/section records and current-run action outputs, writes `coverage.json`, and is deterministic (no timestamps; two builds equal). Verify 2.1 tests pass.
- [ ] 2.3 Write failing tests for part statuses: label matching a published chapter/section title → `present`; `absent_from_pdf: true` and no match → `absent-in-source` with evidence; unmatched without absence → `missing-from-extraction`; `unverified` case as defined. Implement matching (titles/headings only, normalised, never prose mentions). Verify tests pass.
- [ ] 2.4 Write failing tests for `index.json` overlay: `coverage_flags` codes (`pages_gap`, `sections_missing`, `actions_missing`, `part_missing`, `part_absent_in_source`, `part_unverified`, `image_placeholders`), sorted list, empty when none, updated on a cached entry when only coverage changes, present on `failed[]` entries or empty. Implement in `_write_index_json` overlay from `build_coverage/output.json`. Verify tests pass.

## 3. Pack, contract and consumer compatibility

- [ ] 3.1 Write failing tests in `publish_bundles`: `coverage.json` is packed in `bundle.tar.gz` and written loose with identical bytes; two builds give identical tar bytes; missing optional sibling files (`actions.json`, `toc.json`) still produce a valid `coverage.json` with nulls. Implement packing. Verify tests pass.
- [ ] 3.2 Update `document-bundle-contract.md`: §2 URL for `coverage.json`, §3 `index.json` notes for `coverage_flags`, §4 interior list and `coverage.json` schema (pages, sections, actions, parts statuses, image_placeholders), §8 changelog and migration note. Bump `index.json` `version` to the next 3.x minor (or confirm the shared target version). Verify contract examples parse and `index.json` shows the version.
- [ ] 3.3 Read the web seed validate/schema on `origin/main` and confirm unknown `coverage_flags`/new field values do not fail the build; note any needed follow-up for web change `2026-12-17-document-machine-access-and-status`. Verify by running the seed against a fixture index with the new fields (or quote the validate lines in the PR).

## 4. Curate known cases

- [ ] 4.1 Add `expected_parts` to the four 2025–2026 progress-report entries in `documents.yml` for Appendix 1 with the quoted sentence, `absent_from_pdf: true`; add the Q4 2023 legacy report's Appendix 2 entry after confirming its status; add CAP24 Appendix 1 entry per the task 1.1 finding. Verify `load_documents()` succeeds.
- [ ] 4.2 Owner reviews the curated entries, evidence, computed statuses and `coverage_flags` for the affected documents; record the review date in the change. Verify the progress reports show `part_absent_in_source` and no invented parts.

## 5. Integration check

- [ ] 5.1 Run the pipeline after sibling changes publish and verify, recording in the change: every document has `coverage.json` loose and in its tar with equal sha256; the four progress reports show Appendix 1 `absent-in-source` and flagged; CAP25/CAP24 annexes have `actions.missing_ids: []` and expected/extracted 82/82 and 126/126; CAP26/27 lists its expected/actual 107; `index.json` `coverage_flags` equals the derived codes for each document; a document with no gaps has empty flags and still has a `coverage.json` with zero counts.
- [ ] 5.2 Re-run the coverage build and confirm identical bytes and identical `coverage_flags`. Run the full test suites (`uv run pytest` document pipeline, actions pipeline, root `tests/`, `pyright` 0 errors).

## Workflow follow-up

- Tell web change `2026-12-17-document-machine-access-and-status` the final contract minor version, the `coverage.json` shape/URL and the `coverage_flags` code list/wording.
- Archive the change after owner review and publication; merge the "Bundle layout 3.1.0" optional-file union if another change archived first.
