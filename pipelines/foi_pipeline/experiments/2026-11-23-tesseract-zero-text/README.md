# Tesseract on zero-text FOI disclosure PDFs

**Date:** 2026-11-23
**Question:** for PDFs that have no text layer, does Tesseract produce rows the FOI pipeline can use — and is that better than what production does today?

## Hypothesis

The FOI pipeline reads tables from a PDF's text layer (pdfplumber / camelot) and falls back to paid Mistral OCR. PDFs with no text layer therefore either fail (`ValueError: no tables found`, or a table of empty cells) or cost money. Tesseract is free, local and deterministic.

The hypothesis under test has two parts:

1. **Coverage.** Tesseract can read the words in a zero-text disclosure log, so a scanned file stops being empty.
2. **Structure.** Tesseract's output can be reconstructed into table rows good enough for the downstream steps — i.e. it survives `assess_table_structure`'s gate and produces records.

Part 2 is the real question. The pipeline's existing failures are dominated by cell assignment, not glyph recognition, and a character recogniser has no table model.

**Prior expectation (recorded before running):** part 1 passes, part 2 fails without an extra structure-recovery step, and even then output is noisier than Mistral. The experiment is worth running because the answer decides whether a local fallback is viable at all.

## Population

"Zero text" means **both** extractors the pipeline uses return zero characters: `pymupdf` and `pdfplumber`. pymupdf alone over-counts, because several PDFs pymupdf reports as empty are read fine by pdfplumber.

Scanning all 1,788 PDF records in `verify_disclosure_files`:

| | Files |
|---|---:|
| normal text layer | 1,761 |
| zero under both extractors | 17 |
| zero under pymupdf only (pdfplumber reads them) | 2 |
| unopenable | 8 |
| **total** | **1,788** |

The 17 zero-text files split into two strata by whether `transform_disclosure_files` processes them:

| Stratum | Files | What it means |
|---|---:|---|
| `in_transform` | 3 | Verified and not excluded. These are the files Tesseract would actually replace. |
| `excluded_at_verify` | 14 | Unverified or rejected, so transform never sees them. Mostly financial statements and non-log scans. |

The three `in_transform` files are the ones that matter, and they are not alike:

| Body | Pages | Current extraction | Regime |
|---|---:|---|---|
| 1470 Laois County Council, 2023 log | 1 | Mistral cache, 17 rows / 96 cells | photographed ruled table, skewed |
| 1335 Fáilte Ireland, 2024 log | 5 | pdfplumber, 46 rows / **0 non-empty cells** | clean computer-ruled table |
| 1200 Department of Defence, 2017 log | 7 | Mistral cache, 60 rows / 360 cells | page rotated 90° |

Only **one** of the three is a genuine failure needing a fix: 1335. The other two are already rescued by the paid Mistral cache. That is the real size of the prize.

## Method

Scripts are separate and run in order, so each step can be inspected independently. Everything is offline: it reads the cached PDF bytes under `verify_disclosure_files/cache/` and the Mistral cache under `transform_disclosure_files/ocr_cache/`, and never calls a paid API.

### 1. `population.py` — build the population

Classifies every PDF by text layer (pymupdf, then pdfplumber only for pymupdf-zero files), records whether it reached transform, and what the current extraction produced. Writes `population.json`.

### 2. `run_tesseract.py` — OCR and reconstruct rows

Per page: render at 300 dpi, correct orientation with Tesseract OSD, detect raster rules, OCR with `lib.ocr.ocr_words` (the shared helper, 300 dpi, `--psm 3`). Three reconstructions:

| Variant | How rows are built |
|---|---|
| `tesseract_lines` | one cell per visual line. Isolates character accuracy from layout. |
| `tesseract_gutter` | words assigned to columns found from document-wide whitespace gutters (projection profile) |
| `tesseract_ruled` | words assigned to the grid formed by detected horizontal/vertical rules, with one column set for the document; falls back to `gutter` on pages with no rules |

Reconstruction is deliberately a plain heuristic, not a learned table model. Tesseract returns word boxes only; the question is whether that is enough. Two artefacts are cleaned because they are layout, not content: rule ink OCR'd as `|`/`_` (dropped, and stripped from cell edges), and per-page rule sets collapsed to one document-wide column set.

Every reconstruction is then passed through `_merge_page_splits`, the same page-boundary repair the production PDF path uses.

### 3. `report.py` — score and run downstream

For each variant:

- **Structure**: `lib.table_structure.score_table` + `passes`, the same label-free scorer and thresholds `assess_table_structure` gates on. A variant that fails here would be emptied by the gate in production.
- **Downstream**: the real `detect_header → normalize_disclosure_cells → canonicalize → canonicalize_rows → deduplicate` chain, counting records produced and errors raised (pattern from `2026-07-15-local-ocr-comparison/pipeline_eval.py`).
- **Header-trimmed diagnostic**: the same chain after dropping leading title rows. Applied to every variant, including production rows, so the comparison stays fair. It separates "the OCR rows are unusable" from "a shared downstream step gives up on title rows".

For files where Mistral is cached, a token-overlap check asks whether Tesseract reads the same words as Mistral, without needing gold labels.

## Results

All figures below are from a single offline run on 2026-11-23. `findings.json` is the machine-readable record; `population.json` is the population.

### 1. Character reading is not the problem

Token overlap between Tesseract's page text and Mistral's cached rows, for the two files where both exist:

| Body | Mean conf | Tokens Mistral has that Tesseract also read | Tokens Tesseract read that Mistral has |
|---|---:|---:|---:|
| 1200 (rotated) | 94.5 | **99.2%** | 96.7% |
| 1470 (skewed photo) | 74.0 | **97.5%** | 82.3% |

Tesseract reads essentially every word Mistral reads. The hypothesis' first part holds.

### 2. Structure is the whole problem, and `ruled` is the only variant that survives

Structure scores use the same scorer and thresholds `assess_table_structure` gates on. A variant that fails here would be emptied in production.

| Variant | Files passing the gate | Median composite | Typical width |
|---|---:|---:|---|
| `tesseract_lines` (one cell per line) | 0 / 3 | 0.000 | 1 column |
| `tesseract_gutter` (whitespace columns) | 0 / 3 | 0.000 | 1 column |
| `tesseract_ruled` (raster rules) | 2 / 3 | 0.912 | 5–6 columns |

Whitespace gutter detection collapsed to a single column on every file: word boxes from dense tables leave no document-wide gap, because wrapped values and rule ink fill the gutters. It produced 420 single-column rows and zero usable records. Only detecting the table's own rules — the vertical and horizontal lines are visible in the raster — recovers the grid.

### 3. Downstream: records and field completeness

Record counts alone are misleading (a record can exist with every field null), so field completeness is measured too: mean populated fields out of six (`foi_reference_id`, `date_received`, `requester_type`, `request_description`, `decision_status`, `decision_date`).

| Body | Variant | Records | Fields/record | Structure |
|---|---|---:|---:|---|
| 1200 | current (Mistral) | 59 | 6.00 | passes |
| 1200 | `tesseract_ruled` | **58** | **5.81** | passes (0.912) |
| 1335 | current (pdfplumber) | 0 | — | fails (0.000) |
| 1335 | `tesseract_ruled` + header trim | **43** | **2.70** | passes (0.955) |
| 1470 | current (Mistral) | 15 | 5.93 | passes |
| 1470 | `tesseract_ruled` | 0 | — | fails (0.615, `split_word_rate`) |

Across the three files, with title-row trimming applied to every variant:

| | Records | Populated fields | Downstream errors |
|---|---:|---:|---:|
| current | 74 | 443 | 2 |
| `tesseract_ruled` | 101 | 453 | 2 |
| `mistral_cache` (2 files only) | 74 | 443 | 1 |

Tesseract produces 27 more records and 10 more populated fields, but at lower density: 4.5 fields per record against 6.0.

### 4. Where each file stands

- **1200 (rotated page):** Tesseract matched Mistral almost exactly — 58 vs 59 records, 5.81 vs 6.00 fields. Orientation correction (OSD, rotate 270°) plus rule detection handled a page Mistral needed a paid call for. This is the strongest result in the experiment: a free local method at parity with the paid model.
- **1335 (clean ruled table, the only genuine failure):** Tesseract recovered the grid (0.955, six columns) and all 43 descriptions, 42 dates and 31 requester types, where production gets zero non-empty cells. But it recovered **no** reference ids, decision statuses or decision dates. Two different causes:
  - Tesseract dropped the single header word "Decision", so that column had no header.
  - `FOI Request Number` and `Date request response issued` are **not in `lib.column_map`** (`FOI Reference Number` and `Date of Decision` are). Those two field gaps are vocabulary, not OCR — they would stay empty even with a perfect scan.
- **1470 (photographed ruled table):** Tesseract lost. The photo is skewed, so rules are not single-raster-row lines; column detection merged two columns and picked up the date column as garbage. Structure failed on `split_word_rate` and the gate would discard the rows. Mistral's 15 records stand.

### 5. The excluded stratum does not change the picture

Of the 14 excluded files (financial statements and non-log scans), `tesseract_ruled` passed structure on 1 and produced **zero** records anywhere. Reading them is not the problem; they are not disclosure logs.

Two are worth flagging separately. Body 1208's `non-personal-foi-requests-{february,march}-2015.pdf` are genuine FOI logs that sit outside the pipeline (verification did not accept them). Tesseract reads them cleanly, but they are **borderless** tables: no rules to detect, so the reconstruction falls back to a single column. That is a borderless-table extraction problem plus a verification-triage question — neither is solved by OCR.

### 6. What Mistral actually costs, and what Tesseract could displace

Measured by `mistral_cost.py` from `transform_disclosure_files/ocr_cache/` (one entry = one successful paid OCR call, cached forever) and the PDF cache:

| | Files | Pages |
|---|---:|---:|
| Paid Mistral OCR calls ever made | 1,266 | 10,553 |
| … still present in the current `verify_disclosure_files` output | 910 | 7,276 |
| … on PDFs with a text layer | 1,262 | — |
| … on PDFs with no pymupdf text | 4 | 19 |
| … **image-only under both extractors** | **2** | **8** |
| Files where Mistral currently wins selection | 91 | 570 |

The 356 calls outside the current verify output are superseded URLs (a re-fetched file gets a new URL and therefore a new cache key); their pages were paid for once and are counted as history.

Two of the four no-pymupdf-text files need no OCR at all: `pdfplumber` reads 8.8k and 33k characters from bodies 1010 and 1129, which is why they are not in the zero-text population. The genuinely image-only paid files are 1200 (7 pages) and 1470 (1 page).

At current list prices (`mistral-ocr-latest`; $4 per 1,000 pages on OCR 4.1, $2 on OCR 3) lifetime spend is roughly **$21–42** for 10,553 pages, and the image-only subset — everything Tesseract could displace — is **8 pages, 1.6–3.2 cents**.

The important row is the third. **1,262 of the 1,266 paid calls were on PDFs that already have a text layer.** Mistral is used primarily as a better *table-structure* model, not as an OCR engine, so Tesseract is the wrong substitute there: rasterising an exact text layer to OCR can only lose fidelity. "Tesseract is free" does not make it a cheaper replacement for most of the Mistral bill.

Tesseract's own cost: free, local, ~2 s/page at 300 dpi including orientation detection (17 files, ~390 pages, one pass). No key, no network, deterministic per Tesseract version.

## Conclusion

Revised after costing Mistral properly. The first draft argued from coverage alone — "one broken file is not worth a new extractor" — and under-weighted that the alternative to a free candidate is a paid one. The cost check cuts both ways: it makes a free candidate easier to justify, and it shows the saving would be negligible.

**Tesseract is worth adding, but only as a free, structure-gated candidate for zero-text PDFs.** It is not a general Mistral replacement, and the money saved is small; the case rests on coverage and bounded risk.

- **The paid footprint it can address is tiny.** Only **2 of 1,266** paid OCR calls were on genuinely image-only PDFs — 8 pages, about 2–3 cents of lifetime spend. Two more were pymupdf-empty but readable by `pdfplumber`. The other 1,262 calls were text-layer PDFs where Tesseract would be a downgrade. This is not a cost-cutting change; anyone expecting the Mistral bill to fall should look at the 91 text-layer files where Mistral wins, not at OCR.
- **The one file that actually fails was never paid for.** 1335 is zero under both extractors and has no `ocr_cache` entry: production logs `TableStructureUnreliable` and spends nothing. Tesseract would add coverage there, not remove spend — the change is worth doing for the records, not the bill.
- **But it is free and the downside is bounded.** `transform_disclosure_files` already ranks candidates by `lib.table_structure` score, so a Tesseract candidate can only win when it scores better, and a bad result (1470) is discarded by the same gate that empties unreliable rows today. About 100 lines reusing `src/lib/ocr.py` plus the rule detector in `run_tesseract.py`.
- **It converts the image-only case from "pay or fail" to "free".** On 1200 it matched Mistral (58 vs 59 records, 5.81 vs 6.00 fields). On 1335 — the only zero-text file that reaches transform and fails — it produces 43 records where production produces zero.
- **New scans keep arriving.** The 8-page stock understates the flow: each new image-only PDF currently either costs a paid call or becomes another logged `TableStructureUnreliable` error.

Caveats that stay true:

- It fails on skewed photographs (1470, structure 0.615). Mistral must remain the fallback; skipping it because Tesseract passed would quietly reduce quality.
- 1335's remaining gaps are not OCR: `FOI Request Number` and `Date request response issued` are missing from `lib.column_map`, and `extract_disclosures_detect_header_row` takes a caption row as the header. Fix those separately — they affect text-layer PDFs too.
- A Tesseract candidate will not reduce spend unless the pipeline is willing to skip Mistral when the free candidate passes. At these amounts that trade is not worth the quality risk, so budget for Tesseract as added coverage, not as a saving.

If the candidate is built, `run_tesseract.py`'s `tesseract_ruled` variant is the design to port: 300 dpi, `lib.ocr.ocr_words`, OSD rotation, raster rule detection, one document-wide column set, `_merge_page_splits`, then `lib.table_structure.passes` before the rows are offered to selection.

## Reproduce

From `pipelines/foi_pipeline/`:

```bash
STEPS=/path/to/main/checkout/pipelines/foi_pipeline/steps

uv run --with pymupdf --with pdfplumber python \
  experiments/2026-11-23-tesseract-zero-text/population.py --steps-dir "$STEPS"

uv run --with pymupdf --with pytesseract --with pillow --with numpy python \
  experiments/2026-11-23-tesseract-zero-text/run_tesseract.py --steps-dir "$STEPS"

uv run --with pymupdf --with pytesseract --with pillow --with numpy python \
  experiments/2026-11-23-tesseract-zero-text/report.py --steps-dir "$STEPS"

# what Mistral has cost, and how much of it is image-only (updates findings.json)
uv run --with pymupdf --with pdfplumber python \
  experiments/2026-11-23-tesseract-zero-text/mistral_cost.py --steps-dir "$STEPS"
```

`--steps-dir` is required in a fresh worktree: the PDF cache and the step outputs are generated artifacts (gitignored or produced by the pipeline), so a worktree checks out without them. Point it at the checkout that has run the pipeline.

`run_tesseract.py` caches per-file output under `results/tesseract/` and skips files already done; add `--force` to redo, or `--only <public_body_id>` to scope.

Requirements: `tesseract` on PATH (tested with 5.5.2) and `pytesseract`. No network access, no API keys, no cost.
