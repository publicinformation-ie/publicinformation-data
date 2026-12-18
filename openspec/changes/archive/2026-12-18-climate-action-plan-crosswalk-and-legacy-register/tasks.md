# Tasks

## 1. Preconditions

- [x] 1.1 Confirm change `publish-climate-action-plan-chapter-actions` is implemented: `build_action_files` exists, `public/documents/climate-action-plan-2025/actions.json` has 167 rows, CAP24 has 109 Plan-only + joined rows, CAP26/27 has 107, `cap-sectors` is published and `action_relationships.yml` uses `shares_reference_with`. Verify with `jq '.actions|length'` and the vocabulary file.
- [x] 1.2 Re-run the baseline counts from the latest release and record them in `docs/analysis/2026-12-cap-legacy-reconciliation.md`. Verify: legacy report 74 rows (CAP25 36, CAP24 24, CAP23 14; Delayed 64, Complete 10); earlier-edition annex universe 653; complete/ succeeded/ open/ unreported counts match the release (after change 4 corrections, list the exact baseline).
- [x] 1.3 Record in the same file that "Appendix 1" is the `status_annex` XLSX (`Sheet1`, 74 rows, all ingested), quoting the report's "Information on each reportable action is contained at Appendix 1"; note that each progress report's status annex follows the same pattern and that Appendix 2 of the Q4 2023 report is a coverage part.
- [x] 1.4 Record the progress-report citation baseline: for each of the 10 CAP progress reports, the count of cited action IDs found (expected 5–33 each), listing matches and unmatched IDs for owner review.

## 2. Curated crosswalk

- [x] 2.1 Write failing tests for the `plan_crosswalks.yml` loader: valid file; reversed pair; cross-policy pair; unknown slug; unmapped chapter; `carried` on many-to-one; `dropped` with a target; `dropped` without a reason; `reason` outside the five values; `new` with a source; missing/duplicate `chapter_key` on a shared target; two crosswalks to one `to_doc`. Verify tests fail.
- [x] 2.2 Implement loader/validator, process-fatal like `documents.yml`, including `chapter_key` stability checks. Verify the 2.1 tests pass.
- [x] 2.3 Curate the CAP25 → CAP26/27 entry from the design draft. Read CAP26/27 chapters 1–4 against CAP25 chapters 1, 3, 4, 6–10 and 18–22, plus foreword and executive summary. Give each mapping a `chapter_key`, relation, `note`, and every `dropped` mapping a `reason` with evidence. Record structural absences such as CAP26/27 ch9 "Agriculture and the Marine" lacking a marine subheading in `note`. Verify the loader passes and all 27 CAP25 and 13 CAP26/27 chapter slugs appear.
- [x] 2.4 Owner reviews the draft chapter map, keys, notes and dropped reasons before release; record the review date in `reviewed_on`.

## 3. index.json fields

- [x] 3.1 Write failing tests in `publish_bundles` for `role`, `reports_on` (list, single slug becomes one-item list) and `status_annex_url`, and nulls for documents without them. Verify tests fail.
- [x] 3.2 Implement next to `policy_role` in `publish_bundles/process.py` (~line 232). Verify the tests pass; the legacy report entry in `public/documents/index.json` shows the three annex slugs and the XLSX URL; a progress report without a status annex has null.

## 4. crosswalk.json, changelog.json and action-register.json

- [x] 4.1 Write failing tests for `crosswalk.json`: shape (`from_doc`, `to_doc`, `contract_version`, `reviewed_on`, mappings with `from_chapter_slug`, `from_title`, `to_chapter_slug`, `to_title`, `chapter_key`, `relation`, `reason`, `note`); titles from `meta.json`; curated order; no file for a Plan not a `to_doc`. Verify tests fail; implement.
- [x] 4.2 Write failing tests for `changelog.json`: shape and ordering (chapter, action, target, term; deterministic within groups); status `changed|added|removed`; chapter entries from crosswalk; action entries from `actions.json` matched by lineage/id and from register status timeline; target entries from `targets.json` matched by `metric_key`+`year`; term entries from `term-aliases.json`/glossaries; curated notes only; no entry for equal values; missing source file yields empty group; byte-identical rebuild; no file for an edition with no incoming crosswalk. Implement; verify tests pass.
- [x] 4.3 Write failing tests for the register: row universe (every CAP action across editions, Plan-only included, transport excluded, newest first then natural order); row fields (`action_id`, `id`, `plan_slug`, `edition_year`, `in_annex`, `text`, `lead`, `chapter_slug`, `plan_chapter_slug`, `original_due`, `stated_due`, `latest_status`, `latest_status_as_of`, `latest_status_report`, `status_timeline`, `predecessors`, `successors`, `report_mentions`, `reconciliation`, `reviewed_without_successor`); latest-status selection; same-date tie fails; timeline oldest first; successors/predecessors lineage-only; reconciliation order including `reviewed-no-successor`; `plan_chapter_slug` from earlier Plan's `actions.json`; counts; byte-identical rebuild. Implement; verify tests pass.
- [x] 4.4 Write failing tests for progress-report citations: canonical and spaced ID tokens matched to rows with `{report_slug, printed_form}` in `report_mentions`; an ID matching no action goes to `unmatched_ids` `{id, printed_form, report_slug}`; non-ID tokens ignored; citations never create actions/observations; only progress reports scanned. Implement; verify tests pass and counts equal the task 1.4 baseline.
- [x] 4.5 Write failing tests for curated `reviewed_without_successor` in `action_relationships.yml`: valid entry requires known `action_id`, ISO `reviewed_on` and non-empty evidence; an action with a successor cannot be reviewed-no-successor; the register reports the flag and classifies `reviewed-no-successor`. Implement; verify tests pass.
- [x] 4.6 Implement step `build_series_files` (after `build_action_files`, before `publish_bundles`), with a README. Take the version and record builders from the module shared with `transform_public_body_actions.py`. Verify 4.1–4.5 tests pass.
- [x] 4.7 Pack `crosswalk.json`, `changelog.json` and `action-register.json` into the applicable bundles and write them loose in `publish_bundles`. Verify tar and loose bytes are identical, and two builds give identical tars.
- [x] 4.8 Add a release invariant to `transform_public_body_actions.py`: the register rebuilt from the finished release equals the published `action-register.json`. Verify a test with a changed observation fails the run and writes nothing.

## 5. Contract

- [x] 5.1 Update `document-bundle-contract.md`: §2 URLs (`crosswalk.json`, `changelog.json`, `action-register.json`), §3 `index.json` field notes (`role`, `reports_on`, `status_annex_url`), §4 bundle interior (union of optional files), new sections for the three files with their shapes (including `chapter_key`, `reason`, changelog fields, register row and `unmatched_ids`), and §8 version history for the next minor. Bump `index.json` `version`. Verify the contract lists the files in §2 and §4 and examples parse.

## 6. Successor and review curation

- [x] 6.1 Write tests for `scripts/legacy_successor_candidates.py`: deterministic output; candidates limited to crosswalk-mapped chapters; explicit "In addition to <ref>" citations flagged as `complements`; nothing written under `public/`. Implement; verify pass.
- [x] 6.2 Run the script and save the report to `docs/analysis/2026-12-cap-legacy-successor-candidates.md`. Verify it lists all open rows (including the 64 legacy-report open actions), each with up to 3 candidates.
- [x] 6.3 Curate the first batch: the 31 open CAP25 annex actions. Add lineage edges with verbatim evidence to `action_relationships.yml` where a successor is supported, and `reviewed_without_successor` entries where reviewed with no successor. Verify `relationships.py` loads the file and the register counts move as expected.
- [x] 6.4 Curate the 33 open CAP23/CAP24 legacy-report actions the same way. Verify the analysis file accounts for all 64 open legacy-report actions, each as `succeeded` or as `reviewed-no-successor` with a reason/evidence.

## 7. End-to-end verification

- [x] 7.1 Run the full pipeline order (document pipeline, actions pipeline, `build_action_files`, `build_series_files`, `publish_bundles`, transform). Verify `public/documents/climate-action-plan-2026-2027/crosswalk.json`, `changelog.json` and `action-register.json` exist loose and in the tar with equal sha256. Verify the register covers every CAP action in the release, counts match the analysis file, and `unmatched_ids` matches the task 1.4 review.
- [x] 7.2 Spot-check three register rows: one CAP25 Complete (latest from a 2025 report), one CAP25 Delayed (`latest_status_as_of` 2026-07-29), and one curated `succeeded` whose successor's `actions.json` row lists it in `replaces`. Verify the values are quoted in the PR.
- [x] 7.3 Verify `crosswalk.json` has `chapter_key` on every mapping and every `dropped` mapping has a reason from the closed set; `changelog.json` includes the `EL/24/3` due-date change and a drifted-term entry, with no free-form prose.
- [x] 7.4 Run the test suites. Verify `uv run pytest` for the document pipeline, the actions pipeline and root `tests/`, plus `pyright` with 0 errors.

## Workflow follow-up

- Tell web change `2026-12-17-climate-action-plan-series` the final contract minor version, `index.json` fields, the three file shapes, `chapter_key`/`reason`, `reviewed-no-successor` wording and the `unmatched_ids` shape.
- Record the owner's review of the crosswalk/dropped reasons and the baseline citation audit before release.


## Owner review and rulings

- Owner reviewed the crosswalk and legacy curation on 2026-12-18 and accepted the recommended default rulings (Q1 no develop→implement lineage; Q2 use `unknown` for dropped ch 7/10/20/21; Q3 ch 8 merged into ch 3; Q4 remove four edges; Q5 add JM/24/5→LU/25/5; Q6 add TR/24/4 split; Q7 add GV/23/8 split into PW/24/1–4; Q8 BE/24/13 stays reviewed-no-successor; B1–B3 approved).
- `reviewed_on` is `2026-12-18`; analysis files: `docs/analysis/2026-12-cap-legacy-reconciliation.md`, `docs/analysis/2026-12-cap-legacy-successor-candidates.md`, `docs/analysis/2026-12-cap-legacy-curation.md`.
- Final register counts: complete 376, succeeded 15, reviewed-no-successor 50, open 56, unreported 457; 110 report citations across 90 rows; `unmatched_ids: []`; changelog 567 entries (27 chapter, 289 action, 40 target, 211 term).
