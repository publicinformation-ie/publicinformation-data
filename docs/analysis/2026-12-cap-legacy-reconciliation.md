# Climate Action Plan legacy reconciliation baseline

Date: 2026-12-18. Change: `climate-action-plan-crosswalk-and-legacy-register`. Inputs: the published `public/latest/public-body-actions` release (dataset 3.4.0), the actions pipeline `resolve_action_identity` output, and the published/assembled CAP documents.

## 1. Preconditions (task 1.1)

- `build_action_files` exists at `pipelines/document_pipeline/steps/build_action_files/`.
- `public/documents/climate-action-plan-2025/actions.json`: 167 rows (85 Plan-only + 82 joined annex rows).
- `public/documents/climate-action-plan-2024/actions.json`: 227 rows (109 Plan-only + 118 joined annex rows).
- `public/documents/climate-action-plan-2026-2027/actions.json`: 107 rows (103 bold/annex-marked, 4 Plan-only).
- `public/vocabularies/cap-sectors.csv` is published; `pipelines/actions_pipeline/cap_sectors.yml` is loaded by the actions pipeline.
- `extract_relationships` output publishes 14 `shares_reference_with` edges (alongside 99 `part_of`, 33 `complements`, 17 `references` and 1 curated `carried_forward_to`).

## 2. Release baseline (task 1.2)

Release table counts: 1,169 actions, 1,191 status observations, 164 relationships (dataset 3.4.0).

| Set | Count | Detail |
|---|---:|---|
| CAP actions in release | 954 | CAP23 annex 445; CAP24 annex 126; CAP24 Plan 109; CAP25 annex 82; CAP25 Plan 85; CAP26/27 Plan 107 |
| Earlier-edition annex universe (CAP23+24+25 annex) | 653 | 445 + 126 + 82 |
| Reconciliation across the 653 earlier-edition annex actions | 653 | `complete` 376; `succeeded` 1; `open` 120; `unreported` 156 |
| Reconciliation across all 954 CAP actions | 954 | `complete` 376; `succeeded` 1; `open` 120; `unreported` 457 |
| Legacy-report rows (`climate-action-plan-2026-q1-q2-legacy-progress-report`) | 74 | CAP25 36, CAP24 24, CAP23 14; Delayed 64, Complete 10 |
| CAP25 annex actions | 82 | latest status: Complete 51, Delayed 31 (all as of the legacy report 2026-07-29) |
| Curated lineage successors before this change | 1 | CAP23 annex `LU/25/1` -> CAP25 annex `LU/25/1` (`carried_forward_to`) |
| Legacy-report actions with a successor before this change | 0 | of the 64 open legacy-report rows |

After change `publish-climate-action-plan-chapter-actions`' corrections, the exact earlier-edition annex baseline is **complete 376, succeeded 1, open 120, unreported 156**. The design's 374 / 7 / 120 / 152 was the pre-change-4 automatic-edge figure: the 6 incorrect automatic edges were replaced by `shares_reference_with` and `LU/25/1` remains the single curated lineage edge.

### Source discrepancy in the legacy report

The legacy report's Table 3 headline split gives CAP24 23 and CAP25 37 open actions, while its annex (Appendix 1 XLSX, Sheet1) gives CAP24 24 and CAP25 36. This reconciliation uses the annex rows, which are the ingested observations (74 rows: 36 CAP25, 24 CAP24, 14 CAP23; 64 Delayed, 10 Complete).

## 3. Appendix 1 is the status annex XLSX (task 1.3)

The legacy report says: "Information on each reportable action is contained at Appendix 1."

Its declared `status_annex` is `https://assets.gov.ie/static/documents/fd00ce2a/Climate_Action_Plan_Q1__Q2_2026_Annex.xlsx` (sheet `Sheet1`, 74 rows, all ingested as observations dated 2026-07-29). Appendix 1 is therefore the companion workbook, not a missing PDF part. Every progress report's status detail follows the same `status_source: annex` + `status_annex` pattern. Appendix 2 of the Q4 2023 report is a document-coverage `expected_parts` entry (`absent-in-source`), not a register input.

## 4. Progress-report citation baseline (task 1.4)

Scanning each CAP progress report's published section text for action-ID tokens (known `cap-sectors` prefix plus two-digit year; whitespace around `/` normalised) gives the counts below. All matched tokens mapped to a register action in a reported edition; there were no unmatched IDs. Matching prefers a candidate the report itself observes, then the newest reported edition (this resolves `LU/25/1`, present in both the CAP23 and CAP25 annexes, to the CAP25 row for both 2025 reports that cite it).

| Progress report | Unique cited IDs matched | Unmatched |
|---|---:|---:|
| `climate-action-plan-2023-q1-progress-report` | 8 | 0 |
| `climate-action-plan-2023-q2-progress-report` | 15 | 0 |
| `climate-action-plan-2023-q3-progress-report` | 8 | 0 |
| `climate-action-plan-2023-q4-progress-report` | 19 | 0 |
| `climate-action-plan-2024-q1-q2-progress-report` | 13 | 0 |
| `climate-action-plan-2024-q3-q4-progress-report` | 16 | 0 |
| `climate-action-plan-2025-q1-progress-report` | 5 | 0 |
| `climate-action-plan-2025-q2-q3-progress-report` | 10 | 0 |
| `climate-action-plan-2025-q4-progress-report` | 8 | 0 |
| `climate-action-plan-2026-q1-q2-legacy-progress-report` | 8 | 0 |

Counts are within the expected 5–33 per report range. Per-report matches for owner review:

### `climate-action-plan-2023-q1-progress-report` (8)

| Cited ID | Matched action plan |
|---|---|
| `AG/23/11` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/9` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/10` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/19` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/20` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/21` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/4` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/7` | `climate-action-plan-2023-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2023-q2-progress-report` (15)

| Cited ID | Matched action plan |
|---|---|
| `AG/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `AG/23/10/A` | `climate-action-plan-2023-annex-of-actions` |
| `AG/23/3` | `climate-action-plan-2023-annex-of-actions` |
| `AG/23/9` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/31/B` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/5/A` | `climate-action-plan-2023-annex-of-actions` |
| `EL/23/10B` | `climate-action-plan-2023-annex-of-actions` |
| `EL/23/13/A` | `climate-action-plan-2023-annex-of-actions` |
| `EL/23/16` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/5` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/7A` | `climate-action-plan-2023-annex-of-actions` |
| `RE/23/17` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/30` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/62` | `climate-action-plan-2023-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2023-q3-progress-report` (8)

| Cited ID | Matched action plan |
|---|---|
| `AG/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `AG/23/13` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/12` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/28` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `MA/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/51` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/63` | `climate-action-plan-2023-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2023-q4-progress-report` (19)

| Cited ID | Matched action plan |
|---|---|
| `AG/23/10` | `climate-action-plan-2023-annex-of-actions` |
| `AG/23/13` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/26` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/31` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/5` | `climate-action-plan-2023-annex-of-actions` |
| `EL/23/13/B` | `climate-action-plan-2023-annex-of-actions` |
| `EL/23/15` | `climate-action-plan-2023-annex-of-actions` |
| `EL/23/2` | `climate-action-plan-2023-annex-of-actions` |
| `EL/23/24` | `climate-action-plan-2023-annex-of-actions` |
| `EN/23/3` | `climate-action-plan-2023-annex-of-actions` |
| `EN/23/6` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/15` | `climate-action-plan-2023-annex-of-actions` |
| `LU/23/19` | `climate-action-plan-2023-annex-of-actions` |
| `PS/23/11` | `climate-action-plan-2023-annex-of-actions` |
| `PS/23/8/A` | `climate-action-plan-2023-annex-of-actions` |
| `RE/23/1/A` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/19` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/41` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/7` | `climate-action-plan-2023-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2024-q1-q2-progress-report` (13)

| Cited ID | Matched action plan |
|---|---|
| `AG/23/10` | `climate-action-plan-2023-annex-of-actions` |
| `BE/23/12` | `climate-action-plan-2023-annex-of-actions` |
| `CE/24/3` | `climate-action-plan-2024-annex-of-actions` |
| `EL/23/24` | `climate-action-plan-2023-annex-of-actions` |
| `EL/24/17` | `climate-action-plan-2024-annex-of-actions` |
| `EN/23/3` | `climate-action-plan-2023-annex-of-actions` |
| `IN/24/8` | `climate-action-plan-2024-annex-of-actions` |
| `JT/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `LG/24/1` | `climate-action-plan-2024-annex-of-actions` |
| `LU/24/1` | `climate-action-plan-2024-annex-of-actions` |
| `RE/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/19` | `climate-action-plan-2023-annex-of-actions` |
| `TR/23/58` | `climate-action-plan-2023-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2024-q3-q4-progress-report` (16)

| Cited ID | Matched action plan |
|---|---|
| `AG/24/10` | `climate-action-plan-2024-annex-of-actions` |
| `AG/24/26` | `climate-action-plan-2024-annex-of-actions` |
| `BE/24/1` | `climate-action-plan-2024-annex-of-actions` |
| `BE/24/22` | `climate-action-plan-2024-annex-of-actions` |
| `EL/23/24` | `climate-action-plan-2023-annex-of-actions` |
| `EL/24/3` | `climate-action-plan-2024-annex-of-actions` |
| `EL/24/4` | `climate-action-plan-2024-annex-of-actions` |
| `IN/24/2` | `climate-action-plan-2024-annex-of-actions` |
| `IN/24/7` | `climate-action-plan-2024-annex-of-actions` |
| `IN/24/8` | `climate-action-plan-2024-annex-of-actions` |
| `JM/24/5` | `climate-action-plan-2024-annex-of-actions` |
| `MA/23/2` | `climate-action-plan-2023-annex-of-actions` |
| `PS/23/8/B` | `climate-action-plan-2023-annex-of-actions` |
| `PS/24/7` | `climate-action-plan-2024-annex-of-actions` |
| `TR/24/17` | `climate-action-plan-2024-annex-of-actions` |
| `TR/24/19` | `climate-action-plan-2024-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2025-q1-progress-report` (5)

| Cited ID | Matched action plan |
|---|---|
| `AG/25/1` | `climate-action-plan-2025-annex-of-actions` |
| `BE/24/19` | `climate-action-plan-2024-annex-of-actions` |
| `EL/25/2` | `climate-action-plan-2025-annex-of-actions` |
| `LG/25/3` | `climate-action-plan-2025-annex-of-actions` |
| `TR/24/21` | `climate-action-plan-2024-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2025-q2-q3-progress-report` (10)

| Cited ID | Matched action plan |
|---|---|
| `AG/24/26` | `climate-action-plan-2024-annex-of-actions` |
| `BE/24/1` | `climate-action-plan-2024-annex-of-actions` |
| `EL/23/2` | `climate-action-plan-2023-annex-of-actions` |
| `EL/24/9` | `climate-action-plan-2024-annex-of-actions` |
| `JM/24/9` | `climate-action-plan-2024-annex-of-actions` |
| `JT/25/3` | `climate-action-plan-2025-annex-of-actions` |
| `LU/24/4` | `climate-action-plan-2024-annex-of-actions` |
| `LU/25/1` | `climate-action-plan-2025-annex-of-actions` |
| `LU/25/4` | `climate-action-plan-2025-annex-of-actions` |
| `TR/24/18` | `climate-action-plan-2024-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2025-q4-progress-report` (8)

| Cited ID | Matched action plan |
|---|---|
| `AG/25/4` | `climate-action-plan-2025-annex-of-actions` |
| `AG/25/5` | `climate-action-plan-2025-annex-of-actions` |
| `BE/25/5` | `climate-action-plan-2025-annex-of-actions` |
| `EL/24/5` | `climate-action-plan-2024-annex-of-actions` |
| `EN/23/6` | `climate-action-plan-2023-annex-of-actions` |
| `LU/25/2` | `climate-action-plan-2025-annex-of-actions` |
| `TR/24/22` | `climate-action-plan-2024-annex-of-actions` |
| `TR/25/15` | `climate-action-plan-2025-annex-of-actions` |

Unmatched IDs: none.

### `climate-action-plan-2026-q1-q2-legacy-progress-report` (8)

| Cited ID | Matched action plan |
|---|---|
| `AG/24/26` | `climate-action-plan-2024-annex-of-actions` |
| `BE/24/12` | `climate-action-plan-2024-annex-of-actions` |
| `CE/23/1` | `climate-action-plan-2023-annex-of-actions` |
| `EL/24/4` | `climate-action-plan-2024-annex-of-actions` |
| `EL/24/5` | `climate-action-plan-2024-annex-of-actions` |
| `IN/25/3` | `climate-action-plan-2025-annex-of-actions` |
| `LU/25/1` | `climate-action-plan-2025-annex-of-actions` |
| `TR/23/19` | `climate-action-plan-2023-annex-of-actions` |

Unmatched IDs: none.
