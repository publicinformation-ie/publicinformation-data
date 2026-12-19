# detect_graphic_pages

Proposes which pages are infographics or vector maps and reconciles the proposal with the curator's `graphic_pages` declarations. Reads `extract_pages` data only (drawings, images, spans), so it is cheap, needs no PDF and is independent of the converter.

It never decides what is rasterised. Declarations in `documents.yml` do; the classifier only reports candidates for review (opt-in per page, as with `ocr_pages`).

## Input

- `extract_pages/output.json` (`--input`) and the page files it points at.
- `graphic_pages` per document from `documents.yml` via `load_documents()` (sorted list of 1-based pages, or absent).
- `thresholds.json`, committed next to `process.py`.

## Output

`output.json`, in the usual `{metadata, results}` envelope, one record per document (keyed on `doc_slug`):

| Field | Meaning |
|---|---|
| `doc_id`, `doc_slug` | The document slug (same value in both) |
| `page_count` | Pages in the document |
| `candidates` | Sorted 1-based pages the classifier flags |
| `declared` | Sorted `graphic_pages` from `documents.yml`; `[]` if none |
| `rasterise_pages` | Sorted `declared` pages within `1..page_count`; out-of-range pages are excluded |
| `scores` | For each candidate page (string key): `route` (always `vector`) plus the features below |
| `publishable` | `false` when a `GraphicPageOutOfRange` error blocks the document |
| `blocking_errors` | `[{error_type, page}]` for the blocking errors |

Whatever is listed in `rasterise_pages` is rasterised, whether or not it is a candidate.

## Features and thresholds

Per page, from the `extract_pages` page file:

- `drawing_items`: number of drawings. `extract_pages` records only `{bbox, fill, width}` per drawing, so path segments are not available and are not used.
- `drawn_area_share`: share of the page covered by drawing bounding boxes, measured on a 60 x 60 occupancy grid (overlaps are not double counted).
- `text_blocks`: blocks of at least 8 words. `body_word_share`: share of the page's words in such blocks.
- `labels`: blocks of 1 to 3 words (short isolated labels). `words`: total words.
- `image_share`: share of the page covered by the largest image.

A page is a candidate when it passes the text gate (`text_blocks <= 4` and `body_word_share <= 0.3`) and is dominated by vector drawings: `drawing_items >= 300`, `drawn_area_share >= 0.3` and `labels >= 10`. The classifier is vector only. `image_share` is reported but never makes a page a candidate.

Scanned or raster-only infographics (for example CAP Q4 p. 12, a full-page scan with no text layer) are not detected. The curator declares them in `graphic_pages`, and they surface as `GraphicPageNotCandidate` while still being rasterised.

The thresholds are in `thresholds.json` and were calibrated so that cycle plan pp. 3-4 are flagged and transport strategy pp. 188 and 218 are not. Corpus-wide candidate counts are reviewed in `output.json`; changing a threshold changes only the review list, never a rasterised page.

## errors.json

On a non-forced rerun, entries for skipped documents (already processed or outside `--doc`) are kept; processed documents' entries are replaced, entries for documents no longer in the input are dropped, and run-level entries are recomputed. `--force` without `--doc` starts clean.

| `error_type` | Meaning | Action |
|---|---|---|
| `UndeclaredGraphicPage` | Candidate not listed in `graphic_pages`. Informational; not rasterised, does not block | Add the page to `graphic_pages` if it is an infographic or map |
| `GraphicPageNotCandidate` | A declared page the classifier did not flag. The page is still rasterised | Check the declaration; it may be a normal text page |
| `GraphicPageOutOfRange` | A declared page beyond `page_count`. Blocks: `publishable: false` and the page is not in `rasterise_pages` | Fix `graphic_pages` in `documents.yml` |
| `GraphicDetectionFailed` | A page file could not be read; the document gets no record | Fix the upstream data and re-run |

## Corpus candidates (task 4.3, 2026-12-01)

Run: `process.py --from detect_graphic_pages --to detect_graphic_pages` over all 40 documents, thresholds version 2 (vector only). 88 candidates in 5 documents; every candidate is logged as an informational `UndeclaredGraphicPage` until a curator declares or dismisses it in `graphic_pages`. No document declares any page yet. As the spec requires, cycle plan pp. 3–4 are candidates and transport strategy pp. 188 and 218 are not.

| Document | Pages | Candidates |
|---|---:|---|
| `climate-action-plan-2026-q1-q2-legacy-progress-report` | 1 | 4 |
| `connecting-ireland-rural-mobility-plan` | 52 | 25, 27, 29, 31, 33, 35, 37, 39, 41, 43, 45, 47, 49, 51, 53, 55, 57, 59, 61, 63, 65, 67, 69, 71, 73, 75, 77, 79, 81, 83, 85, 87, 89, 91, 93, 95, 97, 99, 101, 103, 105, 107, 109, 111, 113, 115, 117, 119, 121, 123, 125, 127 |
| `emra-regional-spatial-and-economic-strategy` | 1 | 111 |
| `gda-cycle-network-plan-2022` | 28 | 3–30 |
| `gda-transport-strategy-2022-2042` | 6 | 131, 140, 146, 151, 158–159 |

No candidates (35 documents): `all-island-strategic-rail-review-final-report`, `climate-action-plan-2023`, `climate-action-plan-2023-annex-of-actions`, `climate-action-plan-2023-q1-progress-report`, `climate-action-plan-2023-q2-progress-report`, `climate-action-plan-2023-q3-progress-report`, `climate-action-plan-2023-q4-progress-report`, `climate-action-plan-2024`, `climate-action-plan-2024-annex-of-actions`, `climate-action-plan-2024-q1-q2-progress-report`, `climate-action-plan-2024-q3-q4-progress-report`, `climate-action-plan-2025`, `climate-action-plan-2025-annex-of-actions`, `climate-action-plan-2025-q1-progress-report`, `climate-action-plan-2025-q2-q3-progress-report`, `climate-action-plan-2025-q4-progress-report`, `code-of-practice-fishing-vessels-under-15m`, `code-of-practice-recreational-craft`, `cycleconnects-summary-report`, `ev-infrastructure-strategy`, `moving-together-strategy`, `national-cycle-network-plan`, `national-investment-framework-for-transport-in-ireland`, `national-ports-policy`, `national-roads-2040-final-report`, `ndp-sectoral-investment-plan-for-transport`, `nta-statement-of-strategy-2026-2030`, `sustainable-mobility-policy`, `sustainable-mobility-policy-action-plan-2022-2025`, `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report`, `sustainable-mobility-policy-action-plan-2026-2030`, `sustainable-mobility-policy-year-one-progress-report`, `sustainable-mobility-policy-year-three-progress-report`, `sustainable-mobility-policy-year-two-progress-report`, `tii-sustainability-implementation-plan-2026`.


## Flags

`--input` (required), `--doc SLUG`, `--force`, `--verbose`, `--output`.
