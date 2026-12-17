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

Re-assembled all 51 documents from cached conversions with only the 2.1 changes applied (`--from assemble_html --to assemble_html --force`), compared with the main checkout's `assemble_html/output.json`.

**First attempt (hyphens removed inside words on both sides):** 573 pages changed and one crossed the threshold (`national-cycle-network-plan` p.684, 0.9505 to 0.9495; the page's real loss is five words, "prepared for transport infrastructure ireland", and the joined words only shrank the denominator).

**Narrowed rule (used):** `normalise_words` keeps its line-end de-hyphenation only. Hyphen-agnostic matching is done in `page_recall`: a reference word joined at a line break counts as found when the published text has its two halves (and the reverse), pairing only words still lost and published words still unmatched, so the reference word count never changes. Result: 559 pages changed, **0 pages lower, 0 pages crossing below the threshold**, no publishability change. Pages whose recall rose are in the summary below (all rises).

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


## Recall changes per document (2.2): pages changed (all rises)

- `all-island-strategic-rail-review-final-report`: 13 pages
- `climate-action-plan-2023`: 30 pages
- `climate-action-plan-2023-annex-of-actions`: 6 pages
- `climate-action-plan-2023-q1-progress-report`: 2 pages
- `climate-action-plan-2023-q2-progress-report`: 1 pages
- `climate-action-plan-2023-q4-progress-report`: 2 pages
- `climate-action-plan-2024`: 51 pages
- `climate-action-plan-2024-annex-of-actions`: 10 pages
- `climate-action-plan-2024-q1-q2-progress-report`: 1 pages
- `climate-action-plan-2024-q3-q4-progress-report`: 1 pages
- `climate-action-plan-2025`: 8 pages
- `climate-action-plan-2025-annex-of-actions`: 10 pages
- `climate-action-plan-2025-q1-progress-report`: 1 pages
- `climate-action-plan-2026-2027`: 14 pages
- `climate-action-plan-2026-q1-q2-legacy-progress-report`: 1 pages
- `code-of-practice-fishing-vessels-under-15m`: 3 pages
- `code-of-practice-recreational-craft`: 9 pages
- `cycle-design-manual-2026`: 22 pages
- `cycleconnects-summary-report`: 1 pages
- `ev-infrastructure-strategy`: 16 pages
- `gda-transport-strategy-2022-2042`: 17 pages
- `guidance-on-bus-stop-locations-in-rural-areas-2016`: 3 pages
- `irelands-road-haulage-strategy-20222031`: 10 pages
- `moving-together-strategy`: 14 pages
- `national-cycle-network-plan`: 199 pages
- `national-investment-framework-for-transport-in-ireland`: 4 pages
- `national-policy-framework-for-unmanned-aircraft-systems-implementation-action-plan-2026`: 1 pages
- `national-ports-policy`: 2 pages
- `national-roads-2040-final-report`: 7 pages
- `national-safety-camera-strategy-2026`: 1 pages
- `ndp-sectoral-investment-plan-for-transport`: 1 pages
- `permeability-best-practice-guide-2015`: 4 pages
- `rapid-build-active-travel-facilities-2023`: 2 pages
- `road-safety-strategy-phase-2-action-plan-2025-2027`: 8 pages
- `rural-cycleway-design-offline-greenway-2022`: 9 pages
- `sustainable-mobility-policy`: 4 pages
- `sustainable-mobility-policy-action-plan-2022-2025`: 2 pages
- `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report`: 15 pages
- `sustainable-mobility-policy-action-plan-2026-2030`: 10 pages
- `sustainable-mobility-policy-year-one-progress-report`: 8 pages
- `sustainable-mobility-policy-year-three-progress-report`: 20 pages
- `sustainable-mobility-policy-year-two-progress-report`: 14 pages
- `tii-sustainability-implementation-plan-2026`: 2 pages

## 5.2 page-split joins check

After the join step, CAP25 chapter 21 holds the SDG table as one table (15 rows, `data-page` 168 to 170 on its rows). The CAP25 annex bundle still has 84 separate per-Measure tables, because text sits between them. Corpus totals for this run: 210 tables joined, 3 footnotes moved.
Footnote 47 is not directly after the joined table in the rendered section: the converter did not emit it as a Footnote block there (it is page furniture or merged text), so footnotes_moved did not apply to it.


## 12. Whole-corpus verification (2026-12-17)

Candidate: `assemble_html --force` over all 51 documents, then `publish_bundles` into a scratch root (not `public/`), then `compare_bundles.py` against the main checkout's `public/documents/` (contract 3.3.0).

12.1 results
- RepairLowersRecall: 0 (it fired on 140 pages in 14 documents until the join credited the dropped repeated header text to the later page).
- TextLoss: 60 (main 66, none new). ImageLoss: 38 (main 38, none new).
- Slug set changes: none. Publishable: 51 of 51 in both. Held: `climate-action-plan-2023` and `climate-action-plan-2023-annex-of-actions` stay held. 49 bundles written.
- Index version 3.4.0 (published 3.3.0). 38 of 51 documents have a different word count (1,388,449 to 1,387,432 words overall: -0.07%, from removed repeated headers, empty rows and merged markers).
- Counters: inline_merges 14277, empty_table_rows 440, cell_spans_trimmed 331, footnote_markers_restored 430 (skipped 43), hyphens_restored 383, tables_joined 210, footnotes_moved 3, headings_renumbered 767, continuation_rows_merged 56, key_ids_normalised 1; kpi_cells_ambiguous, status_glyphs_replaced, prose_ids_normalised 0 (no curated maps yet).

12.2 audit totals over the 15 `climate-action-plan-*` bundles, published vs candidate
- adjacent bold lines 278 -> 0; all-empty rows 82 -> 0; empty bold lines 20 -> 0; empty-key rows 62 -> 5
- fused markers 173 -> 15 (the audit now ignores markers already in `<sup>`); `<sup>` flattened in full.md 342 -> 0
- joined compounds 59 -> 1 (the audit now keeps in-word hyphens); heading jumps 56 -> 28; md empty rows 38 -> 7
- overhanging rows 45 -> 11; page-split table pairs 156 -> 138 and repeated headers 83 -> 69 (the CAP annex tables stay separate on purpose, see section 5.2); spaced IDs 1 -> 0
- broken KPI cells 1 -> 1 (`280,0006` is logged as `KpiCellAmbiguous`, not guessed); glyph status cells 23 -> 23 and empty-alt OCR images 317 -> 317 (need curation, tasks 7.x and 10.3)
- CAP26/27: no `IN/26/ 1`, no `climaterelated`, no `**–****`; chapter 4 headings 4.1, 4.2 at one level and 4.2.1 to 4.2.5 one level lower; `BE/26/2` appears 10 times (one row per mention, checked in the table). One `|  |  |` line remains in CAP26/27 full.md (line 1147), left open.
- CAP25: `2023<sup>33</sup>` and `MtCO2eq.<sup>25</sup>` present.

12.3 spot checks (PDF text layer, `pdftotext -layout`)
- Joined tables: 29 tables span more than one page. Checked SMP action plan 2026-2030 pp.21-24 (header repeats on each page, actions 50 to 56 continue, one header row kept), CAP24 pp.174-175 (header repeats on p.175, rows continue), CAP25 SDG table pp.168-170 (see section 5.2). Also read first cells of national-roads-2040 pp.78-83, SMP year-three pp.46-51 and road-safety pp.15-17 in the HTML: header rows and sections are consistent. No false join found. Not every one of the 10 was opened in the PDF.
- Restored hyphens: 12 random words new in the candidate (for example climate-related, co-funded, top-down, project-level, self-sustaining). Nine split across a line end in the PDF as the repair assumes. Three (zero-emission, on-street, off-street in ev-infrastructure-strategy) are hyphenated in the PDF mid-line, so they are genuine hyphens. No false hyphen found.
