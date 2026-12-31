# FOI Pipeline — Experiments

Experiments live in dated subdirectories (`YYYY-MM-DD-<slug>/`). Each has its own `README.md` with hypothesis, results, and conclusion.

## Index

| Date | Experiment | Outcome |
|------|-----------|---------|
| 2025-01-03 | [mistral-ocr-comparison](2025-01-03-mistral-ocr-comparison/) | TBD |
| 2026-06-04 | [pdfplumber-param-sweep](2026-06-04-pdfplumber-param-sweep/) | `snap_tolerance=6` adds +6.7pp clean rate; adopted as config 4 |
| 2026-11-14 | [pdf-extractor-bakeoff](2026-11-14-pdf-extractor-bakeoff/) | Cached Mistral replay: 74 clean vs 78 current of 208 cached error PDFs; no gain |
| 2026-11-15 | [gating-round-01-1594-non-personal](2026-11-15-gating-round-01-1594-non-personal/) | Gate fault (DD-Mon-YY dates misread as references): `gate-dd-mon-yy` passes 4/4 files, +568 records, 0 controls worse; NOT shipped (user: no, current is wrong on 3 controls) |
| 2026-11-17 | [gating-triage-source-files](2026-11-17-gating-triage-source-files/) | Triage of 74 source files (kind S): 19 non-FOI files (forms, guides) excluded upstream in verify_disclosure_files, 40 hard_table, 15 small_log; assess errors 126 -> 107, no change to any other file's records; no URL pattern added |
| 2026-11-23 | [tesseract-zero-text](2026-11-23-tesseract-zero-text/) | 17 zero-text PDFs, only 3 reach transform. Tesseract reads 97–99% of Mistral's tokens; columns need raster rule detection (whitespace/line heuristics give 1 column, 0 records). At parity with Mistral on a rotated scan (58 vs 59 records), fails on a skewed photo. Cost check: 1,262 of 1,266 paid Mistral calls were text-layer PDFs; only 2 paid files (8 pages, ~2–3c) are truly image-only, and the one failing file was never paid for. Adopt only as a free, structure-gated zero-text candidate — not a Mistral replacement. |

## Gating rounds

Fixes for gated and high-error files are tried in rounds with the harness in [`gating/`](gating/). Read [`gating/PLAYBOOK.md`](gating/PLAYBOOK.md) before running one; each round gets its own `YYYY-MM-DD-gating-round-NN-<slug>/` folder and an index row above.

## Before running an experiment

**`transform_disclosure_files` is slow.** It takes ~4.5 minutes to process 500 files. Never re-run the full step to test extraction changes — instead, operate directly on cached bytes as the pdfplumber sweep does. The cache lives at `steps/verify_disclosure_files/cache/` (`<sha256 of URL>.bytes`).

**Use the eval fixture, not live output.** `steps/transform_disclosure_files/eval/input.json` is a frozen snapshot of step output used for reproducible scoring. Refresh it with:
```bash
uv run python steps/transform_disclosure_files/eval/evaluate.py \
  --refresh-fixture steps/transform_disclosure_files/output.json
```

**Score against the eval functions, not raw output.** `steps/transform_disclosure_files/eval/evaluate.py` exports `has_null_first_row`, `has_null_column`, `has_newline_split_row`. These are the canonical flag definitions — use them in experiment scoring scripts to stay aligned with the eval framework.

**Track regressions explicitly.** Record the set of baseline-clean URLs and intersect with each config's flagged set. A config that improves the aggregate metric while regressing 1–2 specific PDFs is usually not worth adopting.

## What the eval flags mean

| Flag | Definition | Root cause |
|------|-----------|------------|
| `null_first_row` | Any `None` in `rows[0]` | Title/caption row pulled into table; merged header cell; detection starting on wrong row |
| `null_column` | Any column where every row is `None` | Phantom vertical line detected as a column edge |
| `newline_split_row` | Non-header row with exactly 1 non-`None` cell across ≥3 columns | pdfplumber splits wrapped text into a separate physical row |

A PDF can trigger multiple flags. In production (post config-4 adoption), the flag distribution across ~469 flagged PDFs is:

| Flags | Count |
|-------|-------|
| `newline_split_row + null_first_row` | 161 |
| `newline_split_row + null_column` | 98 |
| `newline_split_row + null_column + null_first_row` | 69 |
| `null_column` only | 63 |
| `null_first_row` only | 59 |
| `null_column + null_first_row` | 10 |
| `newline_split_row` only | 9 |

## Learnings

### pdfplumber parameters (2026-06-04)

- `snap_tolerance` is the dominant lever for column detection quality. The default (3) is too conservative; 6 is better.
- `edge_min_length=20` is dangerous — it prunes real table edges and causes consistent regressions. Stay at 10 or below.
- `snap_y_tolerance` has diminishing returns above 6, and ≥10 can merge document title rows into tables (see the 2016 gov.ie disclosure log regression).
- The `newline_split_row` flag barely responds to extraction parameter tuning — it is a structural PDF rendering issue (text reflow), not an edge detection issue. Tuning does not fix it, and a different extractor can: in the 2026-11 bake-off ([results](2026-11-14-pdf-extractor-bakeoff/results/bakeoff.md)) docling (mean gold accuracy 0.91) and camelot lattice (0.76) beat pdfplumber (0.71) on the width-shift and fragment strata, where pdfplumber scores width uniformity 0.08-0.36. Measure with the label-free structure scorer (Spearman 0.74 against hand gold, small N) rather than assuming a downstream fix.

### Downstream fixes are often better than extraction tuning

pdfplumber parameter sweeps hit a ceiling because many PDF quality issues are structural, not edge-detection failures. Post-extraction normalization in `normalize_disclosure_cells` is the right layer for:
- Merging continuation rows (`_merge_continuation_rows`, implemented 2026-06-04)
- Pruning all-None columns (`_prune_null_columns`, implemented 2026-06-04)

Header detection issues (`null_first_row`) are better addressed in `extract_disclosures_detect_header_row`.

### Tesseract on image-only PDFs (2026-11-23)

Since 2026-12-31, all image OCR uses Tesseract ([rule](../../../AGENTS.md#ocr-always-tesseract)). The findings below are about how to do that well.

- Character recognition is not the bottleneck. On image-only disclosure logs Tesseract read 97–99% of the tokens Mistral read, at 74–95 mean confidence. Every remaining failure was layout.
- Tesseract gives word boxes, not a table. Column recovery needs a structure model: projection-profile gutters found no document-wide gaps on any of the sampled tables and collapsed to one column. Detecting the table's raster rules (horizontal/vertical ink runs) is what works, and only when the scan is not skewed.
- Two OCR-adjacent fixes pay off regardless of OCR: `lib.column_map` does not recognise `FOI Request Number` or `Date request response issued` (while it does recognise `FOI Reference Number` and `Date of Decision`), and `extract_disclosures_detect_header_row` takes a title row with two cells as the header, so logs with a caption row map nothing. Both affect text-layer PDFs too.
- Zero-text is rare: 17 of 1,788 PDFs have no text layer under both pymupdf and pdfplumber, and only 3 of those reach transform. "pymupdf returns no text" over-counts by 2 files (19 vs 17), because pdfplumber still reads some of those files.
- **Free does not mean cheaper.** 1,262 of 1,266 paid Mistral calls were on PDFs that already had a text layer — Mistral is used as a better *table* model, not as an OCR engine, so a local OCR candidate cannot displace it there; only 2 paid files (8 pages) were genuinely image-only. Measure the paid footprint before proposing a free substitute: `mistral_cost.py` joins `ocr_cache/` (one entry = one successful paid call) with the PDF cache, costs it at list price, and separates "no pymupdf text" from "image-only under both extractors".

## Adding a new experiment

1. Create `experiments/YYYY-MM-DD-<slug>/`
2. Add `README.md` with hypothesis, parameter grid, actionability criteria, and reproduce instructions
3. Write a `run.py` that reads from the eval fixture and cached bytes, not live pipeline output
4. After running, fill in Results and Conclusion sections
5. Add a row to the index table above
