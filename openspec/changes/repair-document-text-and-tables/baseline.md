# Baseline audit

Source: `public/documents/climate-action-plan-*` (15 bundles) in the main checkout, audited with `pipelines/document_pipeline/audit_text_defects.py` against the `extract_pages` text layer. Date 2026-12-17.

## Totals vs design.md evidence table

| Defect | Design | Audit | Note |
|---|---|---|---|
| Fused footnote markers | 182 of 272 | 234 of 259 text-layer markers | Different published bundles and marker count (the audit counts every raised small digit span, including page-number-like ones). The count of markers is not the same set as the design's scan. |
| `<sup>` flattened in `full.md` | 342 | 342 | reproduces |
| Joined compounds | 63 | 88 | audit applies the D2 rule (hyphenated mid-line elsewhere, never joined); the extra 25 are same-rule hits the throwaway scan missed or counted as one word. Spot-check in task 12.3. |
| Adjacent / empty / unbalanced bold lines | 305 / 20 / 6 | 278 / 20 / 6 | 27 fewer adjacent-bold lines; the throwaway scan counted `** **` inside table rows twice. |
| Heading jumps | 53 | 56 | same order |
| Continuation rows (empty key in keyed tables) | 76 | 62 | keyed detection is narrower (D3) than the scan. |
| Repeated headers | 33 | 83 | the audit counts every consecutive-page pair with an identical header row. It does not apply "only footnotes between"; the design's 29 per-Measure annex repeats are included. Not comparable. |
| Page-split table pairs | 87 | 156 | same reason: no footnote/furniture-only check in the audit. |
| All-empty rows | 69 | 82 | |
| Overhanging rows | 45 | 45 | reproduces |
| Spaced action IDs | 1 | 1 | reproduces (`IN/26/ 1`) |

## Round 2 counts (what the audit can measure)

| Case | Count | Note |
|---|---|---|
| Broken KPI cells (`\d{1,3},\d{3}\d`) | 1 | the review's "280,0006" (Tables 14.5/14.6) appears once; CAP24 Table 15.5 split cells are not detected by this heuristic. |
| Glyph-only status cells (td with only symbols) | 23 | candidates for `status_glyphs` |
| Images with empty `alt` on OCR figures | 317 | includes all OCR-page figures, not only p.35 |
| "high impact" mentions | 212 | text mentions only; not a count of subset infographics |
| Flattened CAP24 Industry rows; unanchored IDs (97/125); broken progress-report contents pages | not measured | the audit has no counter for these yet; they need row-level geometry. Open. |

Named-figure pages (governance chart; Figs 5.1, 5.2, 15.1; "Gap to Target") are not yet located.

## Recall changes from the recall foundation (2.2)

## Per-document totals (raw audit table)

| document | adjacent_bold_lines | all_empty_rows | broken_kpi_cells | empty_alt_ocr_images | empty_bold_lines | empty_key_rows | fused_markers | glyph_only_status_cells | heading_jumps | high_impact_mentions | joined_compounds | marker_total | md_empty_rows | md_spaced_ids | overhanging_rows | page_split_table_pairs | repeated_headers | spaced_action_ids | sup_flattened | unbalanced_bold_lines |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| climate-action-plan-2023-q1-progress-report | 16 | 1 | 0 | 39 | 0 | 0 | 1 | 0 | 1 | 10 | 1 | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 3 | 0 |
| climate-action-plan-2023-q2-progress-report | 14 | 0 | 0 | 55 | 0 | 0 | 1 | 0 | 4 | 22 | 1 | 1 | 0 | 0 | 5 | 1 | 0 | 0 | 6 | 1 |
| climate-action-plan-2023-q3-progress-report | 15 | 0 | 0 | 44 | 0 | 0 | 1 | 0 | 4 | 24 | 2 | 1 | 0 | 0 | 2 | 2 | 0 | 0 | 6 | 1 |
| climate-action-plan-2023-q4-progress-report | 19 | 1 | 0 | 15 | 0 | 0 | 1 | 0 | 1 | 27 | 2 | 1 | 1 | 0 | 0 | 3 | 0 | 0 | 4 | 1 |
| climate-action-plan-2024 | 5 | 55 | 1 | 12 | 0 | 0 | 145 | 4 | 18 | 22 | 41 | 167 | 14 | 0 | 18 | 38 | 26 | 0 | 198 | 0 |
| climate-action-plan-2024-annex-of-actions | 4 | 9 | 0 | 1 | 0 | 0 | 2 | 0 | 3 | 3 | 2 | 2 | 8 | 0 | 7 | 38 | 5 | 0 | 3 | 0 |
| climate-action-plan-2024-q1-q2-progress-report | 32 | 0 | 0 | 30 | 5 | 0 | 2 | 0 | 1 | 22 | 2 | 3 | 0 | 0 | 0 | 1 | 0 | 0 | 6 | 1 |
| climate-action-plan-2024-q3-q4-progress-report | 35 | 0 | 0 | 32 | 3 | 0 | 1 | 13 | 4 | 24 | 4 | 1 | 0 | 0 | 3 | 2 | 0 | 0 | 5 | 0 |
| climate-action-plan-2025 | 1 | 4 | 0 | 3 | 1 | 1 | 63 | 6 | 3 | 3 | 10 | 65 | 3 | 0 | 2 | 11 | 6 | 0 | 83 | 1 |
| climate-action-plan-2025-annex-of-actions | 0 | 3 | 0 | 2 | 0 | 0 | 1 | 0 | 5 | 2 | 3 | 1 | 3 | 0 | 0 | 52 | 46 | 0 | 2 | 0 |
| climate-action-plan-2025-q1-progress-report | 3 | 0 | 0 | 42 | 0 | 0 | 0 | 0 | 0 | 16 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| climate-action-plan-2025-q2-q3-progress-report | 1 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 | 14 | 3 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| climate-action-plan-2025-q4-progress-report | 0 | 0 | 0 | 29 | 0 | 0 | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| climate-action-plan-2026-2027 | 131 | 9 | 0 | 11 | 6 | 61 | 15 | 0 | 10 | 5 | 14 | 15 | 8 | 1 | 6 | 8 | 0 | 1 | 25 | 1 |
| climate-action-plan-2026-q1-q2-legacy-progress-report | 2 | 0 | 0 | 1 | 4 | 0 | 0 | 0 | 2 | 5 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **total** | 278 | 82 | 1 | 317 | 20 | 62 | 234 | 23 | 56 | 212 | 88 | 259 | 38 | 1 | 45 | 156 | 83 | 1 | 342 | 6 |
