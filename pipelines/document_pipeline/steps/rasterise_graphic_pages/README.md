# rasterise_graphic_pages

Renders each curator-declared graphic page (infographic, vector map) to **one** WebP image and captures the page's text layer as the image's long description. It never decides which pages are graphics: it renders exactly the `rasterise_pages` that `detect_graphic_pages` hands it, which are the pages listed under `graphic_pages` in `documents.yml`.

The step emits no body text. A map's place-name labels live only in `long_description`; `assemble_html` turns each record into a `<figure>` with a `<details>` long description and drops the converter's blocks for that page.

## Input

`detect_graphic_pages/output.json`, via `--input`. Used per record: `doc_id` and `rasterise_pages` (sorted 1-based ints, already range-checked). Source PDFs come from the sibling `fetch_pdfs` step (`steps/fetch_pdfs/output.json`, `doc_slug` -> `pdf_path`), the same fan-in `extract_figures` uses. Called as a function, `process()` takes an explicit `pdf_paths` mapping.

The text layer is read from the PDF with PyMuPDF (`get_text("blocks", sort=True)`), not from `extract_pages` sidecars: those hold spans grouped for structure detection rather than reading order, and reading the PDF being rendered cannot go stale against it.

## Output

`output.json` — `{ metadata, results: [...] }`, one record per document: `{ doc_id, pages: [...] }`. A document with no declared pages gets `pages: []`. Each page record:

| Field | Description |
|---|---|
| `doc_id` | Natural key |
| `page` | 1-based page number |
| `asset_id` | `p{page:03d}-g01` (four digits from page 1000), matching `^p\d{3,4}-[ftg]\d{2}$` |
| `asset` | `assets/<doc_id>/<asset_id>.webp`, relative to this step's directory |
| `sha256` | Of the WebP bytes |
| `width`, `height` | Pixel size |
| `caption` | The page's own title, else `Graphic from page N` |
| `long_description` | Text-layer blocks in reading order (top to bottom, then left to right), one block per line, whitespace collapsed; empty when the page has no text layer |

**Caption heuristic.** Take the lines set in the largest type on the page. If that size is at least 1.2 times the median line size, the first contiguous run of such lines (gap at most 1.5 line heights, overprinted duplicate lines dropped) is the title; titles over 120 characters are rejected. Otherwise `Graphic from page N`.

## Determinism

The same page yields the same bytes on every run.

| Setting | Value |
|---|---|
| Resolution | PyMuPDF `get_pixmap(dpi=150, alpha=False)`, whole page |
| Encoding | Pillow WebP, **lossless**, `method=6` |
| Metadata | `exif=b""`, `icc_profile=None`; no XMP |

Lossless, not a fixed quality: these pages are thin lines and small labels, which lossy WebP smears, and lossless removes the quality knob whose encoder behaviour could differ between libwebp builds. The cost is size (about 0.7 MB for a one-page A3 map). A different PyMuPDF or libwebp build can still change bytes, so `sha256` is recorded per page and compared across runs rather than hard-coded in tests.

Re-running a document clears its `assets/<doc_id>/` first, so a page removed from `graphic_pages` leaves no stale WebP for `publish_bundles` to ship. Supports `--doc`, `--force` and incremental resumption (`IncrementalWriter`, `key_field="doc_id"`).

## Errors

`errors.json` keeps entries for skipped documents (already processed or outside `--doc`), replaces those for processed documents, drops entries for documents no longer in the input, and recomputes run-level entries (no document in context); `--force` without `--doc` starts clean. Nothing is process-fatal. A document with any error is not recorded and is retried next run: publishing a document with a declared page missing would silently lose it.

| `error_type` | Scope | Meaning | Action |
|---|---|---|---|
| `SourcePdfMissing` | document | No `fetch_pdfs` record or no downloaded file for the document | Run `fetch_pdfs`, then re-run |
| `GraphicPageRenderFailed` | page | That page would not render or encode, for example a page number beyond the PDF (`detect_graphic_pages` and the PDF disagree) | Check the page against the PDF; re-run `detect_graphic_pages`; fix the `graphic_pages` entry |
| `DocumentRasterisationFailed` | document | The PDF would not open | Re-fetch the PDF; check it is a valid file |
