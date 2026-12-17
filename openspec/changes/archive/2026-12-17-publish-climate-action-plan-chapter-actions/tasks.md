# Tasks

## 1. Preconditions and PDF evidence (review #7)

- [x] 1.1 Confirm `feat/climate-action-plan-2026-2027` (incl. a76a55c2) is merged, and rebase onto it. Verify: `git log --oneline | grep a76a55c2` (or its merged equivalent) on the working branch.
- [x] 1.2 Re-run the font and reference probe on the CAP25 annex, CAP25 Plan, CAP26/27 Plan, CAP24 annex and CAP24 Plan PDFs. Record in `docs/analysis/2026-12-cap25-annex-completeness.md` (or a new dated note): CAP25 annex 82 distinct `/25/` refs = the 82 published; CAP25 Plan 167 refs (82 `Lato-Heavy` = annex, 85 `Lato-Semibold`); CAP26/27 107 refs (103 `Arial-BoldMT`, 4 `ArialMT`, `BE/26/12` absent); CAP24 annex 126 refs = the 126 published and CAP24 Plan 109 plan-only refs with TR/24/8, 10, 23, 26 printed only in the Plan; EL/24/5 and IN/24/3 annex-only; the CAP25 annex closing "image placeholders" are a blank page and back cover.
- [x] 1.3 State in the analysis file that review #7 is closed as "both annexes complete; the gaps were Plan-only chapter actions" and that the CAP24-annex-loss claim was the same misreading. Verify the file lists the per-sector Plan maxima and the counts 85/109/107.

## 2. Curation keys

- [x] 2.1 Write failing tests in `tests/test_documents.py` for `action_anchor`, `annex_marker_font` and the sector declarations: valid anchor, anchor in another edition, anchor of another policy, anchor that is not a source. Verify tests fail.
- [x] 2.2 Add the keys to the allowed keys and validation in `documents.py`; implement. Verify the 2.1 tests pass.
- [x] 2.3 Write failing tests in `tests/test_documents.py` and `test_extract_actions.py`: a `primary` Plan that declares `table_format` is accepted and is an action source; a `primary` Plan without it yields no rows; `action_table_layout` on a `primary` Plan without an explicit declaration is still rejected. Relax the gate in `documents.py` and `extract_actions/process.py:572–576`. Verify the tests pass and the CAP23/CAP24 Plans yield 0 rows unless curated as sources.
- [x] 2.4 Add a failing test in `test_action_references.py` that `edition_year()` accepts `climate-action-plan-2025`, `climate-action-plan-2026-2027` and annex slugs, then extend `_SLUG_YEAR_RE`. Verify existing cases still pass.
- [x] 2.5 Update `documents.yml`: CAP25 Plan (`table_format: cap-further-actions`, `action_anchor`, `annex_marker_font: Lato-Heavy`, `expected_action_count: 85`); CAP24 Plan (`table_format: cap-further-actions`, `action_anchor: climate-action-plan-2024-annex-of-actions`, `expected_action_count: 109`); CAP26/27 Plan (`policy_role: primary` per owner decision, `table_format: cap-further-actions`, `annex_marker_font: Arial-BoldMT`, `expected_action_count: 107`). Verify `uv run pytest pipelines/document_pipeline/tests/test_documents.py` passes.

## 3. Parser: reference font and the CAP25/CAP24 layouts

- [x] 3.1 Add failing tests in `test_cap_further_actions.py`: each action carries `columns["Reference Font"]`; a three-column `Action Number | Action | (empty)` header is accepted; the CAP24 annex table layout either parses 109 rows or gets its own declared layout. Verify tests fail.
- [x] 3.2 Extend `cap_further_actions.py` to read span fonts for the reference and accept the empty third column (and any CAP24 layout adjustment). Verify the tests pass and CAP26/27 still gives 107 rows.
- [x] 3.3 Run `extract_actions` for the CAP24 and CAP25 Plans. Verify: CAP25 167 rows, CAP24 109 plan-only plus its joined annex rows, with no unexplained `CapActionTextMissing`/`CapContinuationWithoutAction` errors.

## 4. Identity anchoring and annex membership

- [x] 4.1 Write failing tests in the `resolve_action_identity` tests: an anchored Plan row is kept as a joined row, a plan-only row is minted under the Plan slug, the anchor works in either order. Verify tests fail.
- [x] 4.2 Implement anchoring. Verify the tests pass; CAP25 mints 85 and CAP24 mints 109 `climate-action-plan-…` actions; CAP26/27 mints 107.
- [x] 4.3 Write failing tests for `in_annex` precedence (annex document, anchored Plan, marker-only Plan, not-applicable, marker marking all or none) and `AnnexMembershipDisagreement`. Verify tests fail.
- [x] 4.4 Implement `in_annex`/`in_annex_source`. Verify the tests pass; CAP25 gives 0 disagreements, CAP26/27 gives 103 true and 4 false.
- [x] 4.5 Update `steps/resolve_action_identity/README.md` with anchor and membership rules and the new output fields.

## 5. ID grammar, flags, sector taxonomy and deadlines

- [x] 5.1 Write failing tests in `test_action_references.py` for the canonical ID grammar: `(TF)`, `TF`, `(NR)`, `*`, `**` become flags removed from `id`; spaces removed; `CP/23/4`, `CP/23/4/A`, `CP/23/4/B` remain distinct; `id_variants` lists printed forms; same reference across editions is resolved by plan-scoped identity with no overwrite. Verify tests fail; implement.
- [x] 5.2 Write failing tests for the `shares_reference_with` edge: the colliding references (10, including `AD/25/1`, `AD/25/2`, `RE/24/1–3`, `RE/25/1`) produce a reference-family edge and no automatic lineage; the 6 incorrect automatic `carried_forward_to` edges are removed; `LU/25/1` is curated with evidence. Verify tests fail; implement.
- [x] 5.3 Create the curated `cap_sectors.yml` vocabulary mapping each edition's prefixes (22, including CAP23 `EN`, `CN`, `PD`) and section headings (including CAP24 "TR │Transport") to stable sector codes; publish `public/vocabularies/cap-sectors.csv` with CSVW and data dictionary; add tests for an unknown prefix logged with null `sector` and for the box-drawing heading mapping. Verify the test suite passes.
- [x] 5.4 Write failing tests for deadlines: "Q 4 2024" parses to Q4 2024; "Q1 and Q3" parses as a recurring annual schedule; "Q2 and Q4 Annually" sets `recurring: true`; `EL/24/3` keeps both "Q3 2024" (original) and "Q2 2024" (reprint stated due) and lists the disagreement in release check output. Implement; verify tests pass.
- [x] 5.5 Publish the corrected relationships, one corrected deadline and updated sector fields in the dataset changelog; verify every removed edge and kept curated edge is named.

## 6. Chapter placement

- [x] 6.1 Write failing tests for placement from `meta.json` `source_pages`: single match; shared page decided by the reference in the section text; undecidable gives null plus an error. Verify tests fail.
- [x] 6.2 Implement placement once in a module `build_action_files` calls; the transform reads `chapter_slug`/`section_slug` from that output. Verify `climate-action-plan-2025#AG/25/6` → `chapter-15-agriculture`, `climate-action-plan-2026-2027#TR/26/1` → `chapter-6-transport`, CAP24 plan-only rows placed.

## 7. Dataset 3.4.0

- [x] 7.1 Write failing tests in `tests/test_transform_public_body_actions.py` and `tests/test_public_body_actions_schema.py`: new columns `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector`, `recurring` in CSV, CSVW, JSON Schema and JSON-LD; every 3.3.0 row unchanged in existing columns apart from the listed corrections; count pins; `shares_reference_with` term and curated lineage only; `replaces` never lists a reference-family edge. Verify tests fail.
- [x] 7.2 Implement the columns, rows, pins and vocabulary references. Bump `OUTPUT_DIR` to `public/v3.4.0/...`. Update the catalog TTL `owl:versionInfo`, dataset README, `public/CHANGELOG.md` and new-column definitions. Verify 7.1 tests pass.

## 8. actions.json in the bundle

- [x] 8.1 Decide how the run is ordered: a cross-pipeline `input_steps` entry for `build_action_files`, or a split run in the deploy script. Write it down in `steps/build_action_files/README.md`. Verify a dry run lists actions pipeline before `build_action_files` and `publish_bundles`.
- [x] 8.2 Write a failing test that `resolve_action_identity` metadata records the sha256 of its `extract_actions` input and `build_action_files` refuses a mismatch. Implement; verify pass.
- [x] 8.3 Write failing tests for `build_action_files` covering the full shape (`status`, `status_as_of`, `status_source_doc`, `original_due`, `stated_due`, `due_raw`, `recurring`, `sector`, `id_variants`, `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `replaces`, …): one file per published action-source document plus the CAP25 Plan/CAP24 Plan with joined rows, none for reports or held documents; latest status from observations; `replaces` only curated lineage. Implement; verify pass.
- [x] 8.4 Write failing tests in `publish_bundles`: `actions.json` is in the tar and loose with identical bytes; `toc.json` `action_count` and `action_count_by_theme` follow the `document-toc-and-section-titles` shape and `cap-sectors`; null without the file; two builds give identical tar bytes. Implement; verify pass.
- [x] 8.5 Add a release invariant to `transform_public_body_actions.py`: every `public/documents/*/actions.json` `action_id` exists in the release with equal values (`text`, `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector`, `original_due`, `recurring`). An orphan aborts the run. Verify a test with an orphan row fails and writes nothing.
- [x] 8.6 Read the web consumer on `origin/main` (`src/lib/datasets/publicBodyActions.ts` and `scripts/seed/documents/`). Confirm unknown CSV/JSON-LD fields, an extra tar member and a missing `actions.json` are tolerated; quote the parser lines in the PR or file a follow-up for web change `2026-12-17-document-machine-access-and-status`.
- [x] 8.7 Update `document-bundle-contract.md`: §2 URL list (`actions.json`, loose section Markdown URL), §4 bundle interior (optional `actions.json`), a new `actions.json` section with its full shape, and §8 version history for the next minor version (3.5.0 applied). Bump `index.json` `version`. Verify the contract lists `actions.json` in both sections and the examples parse.

## 9. End-to-end verification

- [x] 9.1 Run the document pipeline for the two plans and annexes, actions pipeline, then transform. Verify: `public/v3.4.0/public-body-actions/actions.csv` has 653 + 85 + 109 + 107 = 954 CAP rows (82 for `climate-action-plan-2025-annex-of-actions`, 85 for `climate-action-plan-2025`, 126 for `climate-action-plan-2024-annex-of-actions`, 109 for `climate-action-plan-2024`, 107 for `climate-action-plan-2026-2027`), and the 186 transport rows are unchanged.
- [x] 9.2 Check `public/documents/climate-action-plan-2025/actions.json` and the same file inside its `bundle.tar.gz` (hash equal). Verify: `toc.json` has `chapter-15-agriculture` `action_count` 21; 167 rows (82 annex `action_id`s with `in_annex: true`, 85 Plan-slug rows with `in_annex: false`); `AG/25/1` has `lead_body` and `timeline` equal to the annex's `lead` and `original_deadline_label`; latest status fields populated for annexed actions.
- [x] 9.3 Check `public/documents/climate-action-plan-2026-2027/actions.json`: 107 rows; `BE/26/12` absent; `IN/26/1` present with no internal space; `LU/26/1`, `TR/26/4`, `TR/26/5`, `TR/26/6` have `in_annex: false` and all others true with `in_annex_source: bold-marker`; `policy_role: primary` in `documents.yml`.
- [x] 9.4 Check `public/documents/climate-action-plan-2024/actions.json`: 109 plan-only rows plus 118 joined rows (227 total) for annex actions; `TR/24/7`/`TR/24/8`/`TR/24/10`/`TR/24/23`/`TR/24/26` present with flags and variants correctly recorded; Industry rows not flattened.
- [x] 9.5 Verify the new columns and corrected values in the 3.4.0 release: `EL/24/3` stated due Q2 2024 with disagreement listed; `recurring: true` examples; `sector` populated across CAP rows; no automatic `carried_forward_to` edge remains between unrelated same-reference actions.
- [x] 9.6 Run the full test suites. Verify: `uv run pytest` for the document pipeline, the actions pipeline and root `tests/`, plus `pyright` with 0 errors.

## Workflow follow-up

- Tell web changes `2026-12-17-document-machine-access-and-status` and `2026-12-17-climate-action-plan-series` the final contract minor version, `toc.json` counts, sector codes and `actions.json` shape.
- When gov.ie publishes the CAP26/27 annex, curate it with `action_anchor: climate-action-plan-2026-2027` and review the logged `AnnexMembershipDisagreement` rows.
- Owner reviews the sector mapping, the corrected relationship edges and the draft `actions.json` audit before release.
