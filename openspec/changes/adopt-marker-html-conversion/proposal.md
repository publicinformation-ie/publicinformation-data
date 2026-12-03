# Proposal

## Why

Our PyMuPDF reflow chain (`extract_pages` → `clean_text` → `assemble_sections`) is the weakest converter in the 2026-11-22 PDF→HTML bake-off: 3 passes and 9 fails on the hand-reviewed pages, against 16 passes and no fails for Marker (`experiment/pdf-to-html-bake-off`, commit 78cd7b3e, `pipelines/document_pipeline/experiments/2026-11-22-pdf-to-html-bakeoff/README.md`). On 2026-12-01 the maintainer adopted Marker as the primary converter, with Docling as the fallback. The adoption still has gaps to close before anything is published:
- Marker was never judged on the held-document structure gate (rule 1).
- No tool handles infographics or vector maps.
- Three Climate Action Plan documents are still withheld.

## What Changes

- **New step `convert_pdfs`**: converts each PDF locally to page-addressed blocks (page, bbox, block type, HTML) in a single JSON pass. It uses Marker (`marker-pdf==1.10.2`, `surya-ocr==0.17.1`, `six==1.17.0`, torch/MPS), or Docling `2.151.1` for documents that select it. Each converter runs in its own pinned, isolated environment. Results are cached by source sha256, converter, version and config hash. Models and caches live off the boot volume. No paid API is used.
- **Converter selection is explicit**: one pipeline-level default (`marker`) plus an optional per-document `converter: docling` in `documents.yml`. Rollback means flipping the default or one entry. Nothing is auto-detected and there is no silent failover.
- **Structure stays in-house (hybrid)**: `detect_structure` remains the sole source of the chapter/section tree. Converter headings are used only below section level. Marker's existing bake-off output flattens the chapter level on the CAP 2025 annex: chapters sit at level 1 next to "Theme:" and "2025 KPI:", and four printed chapters are missing. That is the same failure as Docling and MinerU, so this hybrid is required, not optional.
- **New steps `detect_graphic_pages` and `rasterise_graphic_pages`**:
  - A classifier (dense vector paths, few real text blocks) proposes infographic and map pages across the whole corpus.
  - Curators confirm pages in a new `graphic_pages` list in `documents.yml`.
  - Only declared pages are rendered as one WebP image and replace the converter's blocks for that page.
  - Test pages: cycle plan pp. 3–4, detected; CAP Q4 p. 12, a scanned infographic that is curator-declared rather than detected.
- **New step `assemble_html`**:
  - Cuts converter blocks into sections along the `detect_structure` tree.
  - Sanitises them to a fixed HTML subset and asserts page coverage.
  - Checks text recall against the PDF text layer, to catch silent text loss.
- **BREAKING — document bundle contract 2.0.0**:
  - Sections become sanitised HTML fragments (`sections/<chapter>/<section>.html`) with per-block `data-page`. Section metadata moves wholly into `meta.json`.
  - `full.html` is added. `full.md` and `llms.txt` stay at their URLs as derived files.
  - Tables with merged cells are kept as HTML instead of being demoted to images.
  - `meta.json` records the converter name and version.
  - Converter OCR and layout models become in scope. Publishing requires a coordinated release with `publicinformation-web`.
- **`publish_bundles`** emits contract 2.0.0 from `assemble_html`. The legacy `assemble_sections` still runs during rollout as a comparison baseline. `clean_text`, `extract_actions` and the action invariants are untouched.
- **OCR labelling follows the converter**: pages the converter OCRs are labelled machine-read. A page OCR'd without a curator's `ocr_pages` declaration is an error for review.
- **Rollout before publish**:
  - Convert all 40 documents (about 4,700 pages).
  - Produce a corpus comparison report against the current bundles (coverage, recall, figures, determinism).
  - Get a maintainer rule-1 verdict on the held documents.
  - Publish nothing until the web repo accepts contract 2.0.0.
- **Holds revisited in this change**: the `climate-action-plan-2025-annex-of-actions` hold reason is stale. The last run used `outline` detection, and the only blocker was a coverage gap on pp. 94–95, not `InvalidStructure`. Each held document is un-held only on stated criteria. The others keep a corrected reason.
- **Tooling**: a `slow_steps` marker in `pipeline.json` lets `scripts/pipeline_status.py` flag `convert_pdfs`. The first full conversion is an estimated 3–25 h of local compute (4,692 pages at the bake-off's 2.5–19.3 s/page).

## Capabilities

### New Capabilities
- `document-conversion`: local PDF→block conversion. Covers converter selection and rollback, pinned isolated environments, the conversion cache, model-cache placement, determinism and licence provenance.
- `graphic-page-rasterisation`: classifying infographic and vector-map pages, curator declaration, and rendering declared pages as a single image.
- `document-bundles`: the published bundle contract (2.0.0, HTML sections), how HTML sections are assembled from the structure tree and converter blocks, the sanitised HTML subset, coverage and recall guards, and the coordinated publish.

### Modified Capabilities
- `climate-action-plan-corpus`: "Image-only pages are machine-read and labelled". OCR now comes from the converter. Labelling comes from the converter's per-page extraction method. An undeclared OCR'd page is a reviewable error, and `ocr_pages` keeps its role as the explicit declaration.

## Impact

- **Code**:
  - New steps `pipelines/document_pipeline/steps/{convert_pdfs,detect_graphic_pages,rasterise_graphic_pages,assemble_html}/`.
  - Changes to `publish_bundles`, `documents.py` (new `converter` and `graphic_pages` fields), `pipeline.json`, `scripts/pipeline_status.py` (`slow_steps`) and `scripts/generate_pipeline_docs.py` output (AGENTS.md step table).
- **Contract**: `pipelines/document_pipeline/document-bundle-contract.md` goes to 2.0.0. `publicinformation-web` must ship 2.0.0 support before the data side publishes.
- **Dependencies**: Marker and Docling sit in separate pinned environments outside the main `uv` project, and the sanitiser (`nh3`) is added to the main environment. Marker code is GPL-3.0-or-later per 1.10.2 metadata, and its weights are under a modified OpenRAIL-M licence with revenue and funding thresholds. Whether published HTML counts as licence "Output" is unresolved. The maintainer accepts this for non-commercial use, to be revisited before any commercialisation. Docling weight licences must be checked before Docling output is published.
- **Resources**:
  - About 3.2 GB of Marker models (the earlier cache was deleted) plus Docling models must be downloaded.
  - The conversion cache is roughly 0.7–1 GB for the corpus.
  - All of this goes on `/Volumes/ext`, not the boot volume.
  - The first full conversion runs for hours. Every such run needs the maintainer's go-ahead.
- **Data**: every published document bundle changes on the first 2.0.0 publish. The held CAP documents may become publishable.
