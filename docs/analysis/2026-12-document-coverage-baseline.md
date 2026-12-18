# Document coverage baseline (round-2 cases)

Date: 2026-12-18. Baseline for `publish-document-coverage-manifest`. Every claim below was checked against the published `public/documents/` bundles/index and the extracted PDF text in `pipelines/document_pipeline/steps/extract_pages/pages/`. Where a round-2 claim does not reproduce, it is flagged explicitly rather than repeated.

## 1. Four 2025–2026 progress reports: Appendix 1 absent from the PDF

All four PDFs cite Appendix 1 in their Executive Summary, but none has an Appendix 1 heading, chapter or section in the published bundle, and none contains the Appendix 1 material in its PDF text layer. Each report's detail is its separately published `status_annex` XLSX.

| Document | PDF evidence (page 3 unless noted) | `status_annex` URL | Published Appendix 1 heading? |
|---|---|---|---|
| `climate-action-plan-2024-q3-q4-progress-report` | "Information on every reportable action from the CAP24 Annex of Actions is contained at Appendix 1." Also p9 "Information on every reportable action is at Appendix 1." and p31 cross-cutting sentence. | https://assets.gov.ie/static/documents/Climate_Action_Plan_2024_-_Q3_and_Q4_Annex_of_Actions.xlsx | No |
| `climate-action-plan-2025-q1-progress-report` | "Information on each reportable action from the CAP25 Annex of Actions is contained at Appendix 1." Also p23 cross-cutting sentence. | https://assets.gov.ie/static/documents/Q1_CAP25_Progress_Report_Annex_of_Actions_-_Final.xlsx | No |
| `climate-action-plan-2025-q2-q3-progress-report` | "Information on each reportable action from the CAP25 Annex of Actions is contained at Appendix 1." Also p26 cross-cutting sentence. | https://assets.gov.ie/static/documents/702c6fd6/Climate_Action_Plan_2025_Q2_and_Q3_Annex.xlsx | No |
| `climate-action-plan-2025-q4-progress-report` | "Information on each reportable action from the CAP25 Annex of Actions is contained at Appendix 1." Also p22 cross-cutting sentence. | https://assets.gov.ie/static/documents/595303db/Climate_Action_Plan_2025_Q4_Annex.xlsx | No |

- Published chapter titles for all four are sector chapters only (Front Matter, Executive Summary/Introduction, sector chapters, Cross-cutting actions, Conclusion where present); no chapter or section title contains "Appendix".
- `extract_pages` span text contains "Appendix 1" only in body prose, never as a heading; searching the section HTML for Appendix headings found zero hits in each report.
- Observation outside the four listed: `climate-action-plan-2026-q1-q2-legacy-progress-report` (p3) also says "Information on each reportable action is contained at Appendix 1." and has no Appendix 1 heading. It is not one of the four entries named by this change's tasks and is left for owner review.

## 2. Q4 2023 report: Appendix 2 absent from the PDF

Document: `climate-action-plan-2023-q4-progress-report` (32 pages; published 8 chapters, 13 sections, all 32 pages covered; no printed-contents Appendix entry).

- Page 3: "A legacy exercise on actions that were not completed during 2023 (approx.100) was also undertaken this quarter and is at Appendix 2."
- Page 11: "The legacy exercise accompanying this progress report (Appendix 2) identifies 49 high impact delayed actions that will carry forward for delivery and reporting in Q1 2024 (and beyond, as required) to maintain commitment to their completion." and "the other 53 lower impact delayed actions from CAP23 are closed off from continued centralised reporting in Appendix 2, with explanation as to how continued progress will be ensured".
- Pages 3, 8, 9 and 11 also cite Appendix 1 for the status detail; `status_annex` is https://assets.gov.ie/static/documents/climate-action-plan-2023-q4-actions.xlsx.
- The PDF text layer mentions Appendix 2 only in prose. No published chapter/section title contains "Appendix 2", no section HTML heading contains it, and the PDF has no Appendix 2 content pages (last content page is the sector/industry chapter; there is no appendix heading). Its single-sheet `status_annex` XLSX is the status workbook, not the legacy 49/53 exercise.
- Curated draft status: absent from PDF with the quoted page-3 evidence; owner review is task 4.2.

## 3. CAP 2024 Appendix 1: present in printed contents and as a published section

The earlier round-2 claim that CAP 2024 Appendix 1 "has no published section/count" **does not reproduce**.

- `public/documents/climate-action-plan-2024/toc.json` `printed_contents` has the level-1 entry `Appendix 1 Sectoral Emissions Graphics` at source page 402 (printed contents page 7 of the PDF).
- `public/documents/climate-action-plan-2024/meta.json` publishes chapter `appendix-1-sectoral-emissions-graphics` with title `Appendix 1 Sectoral Emissions Graphics`, `title_source: source`, `title_confidence: high`, `source_pages: [402, 416]`, one section (`overview.html`, `source_pages: [402, 416]`, word_count 342, 20 figure assets).
- The section file exists (`public/documents/climate-action-plan-2024/sections/appendix-1-sectoral-emissions-graphics/overview.html`) and the PDF page 402 carries the heading "Appendix 1".
- CAP 2024 as a whole covers 415 of 416 pages by section ranges; page 401 is the only unassigned page. This is recorded for the coverage metric, not attributed to Appendix 1 (its range starts at 402). `meta.coverage.gaps` is empty.
- Therefore the CAP 2024 curated entry should be `present` (label matching the published heading), not `missing-from-extraction` or `absent-in-source`.

## 4. CAP 2025/CAP 2024 annex counts and Plan-only rows

Verified from `public/documents/<slug>/actions.json` and `pipelines/document_pipeline/steps/extract_actions/output.json`:

| Document | `actions.json` rows | `expected_action_count` in documents.yml | Plan-only / joined breakdown |
|---|---:|---:|---|
| `climate-action-plan-2025-annex-of-actions` | 82 | 82 | 82 annex rows, all `in_annex: true` |
| `climate-action-plan-2024-annex-of-actions` | 126 | 126 | 126 annex rows, all `in_annex: true` |
| `climate-action-plan-2025` | 167 | 85 | 85 Plan-only (`in_annex: false`) + 82 joined (`in_annex: true`) |
| `climate-action-plan-2024` | 227 | 109 | 109 Plan-only (`in_annex: false`) + 118 joined (`in_annex: true`) |
| `climate-action-plan-2026-2027` | 107 | 107 | 103 `in_annex: true` (no released annex; bold marker) + 4 `false`; expected/actual 107 |

- The published actions match the pinned counts: CAP25 annex 82/82, CAP24 annex 126/126, CAP25 Plan-only 85, CAP24 Plan-only 109, CAP26/27 107.
- Raw `extract_actions` rows for the CAP25 annex are 146, not 82: 82 are `/25/` rows; 44 are `/24/` and 18 are `/23/` legacy reprints (plus 2 rows with no reference). The actions pipeline excludes out-of-edition references into `reprints`, so the published annex release is 82 rows. A naive raw-row count would falsely report 64 missing IDs; `actions.missing_ids` must therefore compare resolved source IDs for the document's own edition (including joined Plan rows), not raw out-of-edition reprint rows.
- CAP24 annex raw `extract_actions` rows are 126 and all are published. CAP25/CAP24 Plans' raw rows are 167/227 and all are published (as Plan-only rows or joined to the annex actions). CAP26/27 raw rows are 107 and all are published.

## 5. CAP 2025 annex image placeholders

Measured from the published section HTML and extracted page records:

- Action/annex tables: **0** table cells contain only an image and no text. The empty `<th>`/`<td>` cells in the tables are blank text cells, not image placeholders; no `<img>` sits inside a table cell in any CAP 2025 annex section.
- The annex ends with two image-only `<figure data-ocr="true">` blocks, pages 95 and 96 (`p095-f01.webp`, `p096-f01.webp`): a blank page (95: zero spans, zero images in `extract_pages`; OCR'd as a figure by `assemble_html`) and the back cover (96). They are page blocks, not table cells, and are excluded from `image_placeholders` as specified.
- Result for CAP 2025 annex: `image_placeholders: 0`.

## Owner review (2026-12-18)

- Six curated `expected_parts` entries reviewed via the LAN review page; decisions recorded in `docs/analysis/document-coverage-review/decisions.json`.
- CAP 2024 label changed to `Appendix 1 Sectoral Emissions Graphics`; owner confirmed the heading is at page 402 with a line break after "Appendix 1". Status `present`.
- Q4 2023 `Appendix 2` confirmed absent from the PDF; owner noted the legacy exercise is published as a separate workbook at https://assets.gov.ie/static/documents/legacy-actions-from-climate-action-plan-2023.xlsx (not ingested here).
- The four 2025–2026 progress reports' `Appendix 1` confirmed absent; each is the separately published `status_annex` XLSX linked in section 1 above.
