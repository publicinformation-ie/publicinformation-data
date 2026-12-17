# CAP annexes are complete: the gaps were Plan-only chapter actions

Date: 2026-12-17. Review #7 is closed. Both the CAP 2025 annex and the CAP 2024 annex are complete. The "missing" actions are Further Actions rows that the Plan prints in its chapter tables and the annex never prints. The claim that the CAP 2024 annex lost TR/24/8, 10, 23 and 26 is the same misreading.

## Method

I read each PDF in `pipelines/document_pipeline/steps/fetch_pdfs/pdfs/` with PyMuPDF word geometry and span fonts. I counted distinct references of the form `XX/YY/N` and recorded the font of each reference cell. The Plan tables are read by `table_format: cap-further-actions` (`steps/extract_actions/cap_further_actions.py`).

## Evidence

| Document | Pages | Distinct references | Fonts |
|---|---|---|---|
| CAP 2025 annex | 96 | 82 (`/25/`) | all `Lato-Heavy` |
| CAP 2025 Plan | 188 | 167 | 82 `Lato-Heavy`, 85 `Lato-Semibold` |
| CAP 2026/2027 Plan | 117 | 107 | 103 `Arial-BoldMT`, 4 `ArialMT` |
| CAP 2024 annex | 92 | 126 | not probed for the marker |
| CAP 2024 Plan | 416 | 227 | all `Lato-Regular` |

- CAP 2025 annex: 82 distinct references equal the 82 published actions. The 82 `Lato-Heavy` references in the Plan are exactly these. The 85 `Lato-Semibold` references are printed only in the Plan.
- CAP 2026/2027: the four `ArialMT` references are `LU/26/1`, `TR/26/4`, `TR/26/5` and `TR/26/6`. The printed BE sequence skips `BE/26/12`. The parser leaves it absent.
- CAP 2024 annex: the PDF prints 126 references and all 126 are published.
- CAP 2024 Plan: 227 references. 118 are also in the annex. 109 are printed only in the Plan. `TR/24/8 (TF)`, `TR/24/10`, `TR/24/23 (NR)` and `TR/24/26` are among them (pages 271 and 272).
- `EL/24/5` and `IN/24/3` are annex-only. The Plan tables do not print them. The review had this the wrong way round. `BE/24/18` to `BE/24/23` are also annex-only.
- The closing "image placeholders" of the CAP 2025 annex are a blank page and the back cover.

Note on the 14 joined rows: the design says the CAP 2024 annex has 14 actions that the Plan also prints. The parsed Plan tables show 118 references that the annex also prints. The pin of 109 Plan-only actions holds either way.

## Counts that the dataset pins

| Document | Plan-only actions published under the Plan slug |
|---|---|
| `climate-action-plan-2025` | 85 |
| `climate-action-plan-2024` | 109 |
| `climate-action-plan-2026-2027` | 107 |

## Per-sector Plan rows (rows, highest number)

CAP 2025 Plan (167 rows): AD 16/16, AG 21/21, BE 9/9, CE 4/4, CP 5/5, CZ 3/3, EL 15/15, GV 2/2, IC 2/2, IN 6/6, JM 7/7, JT 5/5, LG 6/6, LU 14/14, MA 7/7, PS 6/6, RE 15/15, TR 24/24.

CAP 2024 Plan (227 rows): AD 23/21, AG 26/26, BE 17/17, CE 11/11, CP 3/3, CZ 6/6, EL 28/30, GV 2/2, IC 2/2, IN 7/8, JM 9/9, JT 3/3, LG 6/6, LU 13/13, MA 21/21, PS 9/9, PW 4/4, RE 11/11, TR 26/26. Where the row count is below the highest number (EL, IN), the missing numbers are annex-only references that the Plan does not print.

CAP 2026/2027 Plan (107 rows): AG 15/15, BE 27/28, EL 26/26, IN 15/15, LU 11/11, TR 13/13. `BE/26/12` is not printed.
