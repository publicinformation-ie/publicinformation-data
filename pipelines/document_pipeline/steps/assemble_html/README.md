# assemble_html

Cuts each document's converter blocks into per-section sanitised HTML along the `detect_structure` tree, and gates publication on page coverage, text recall and OCR labelling. It is the HTML counterpart of `assemble_sections`, which it runs alongside. `publish_bundles` packs the files this step writes. Their shape is fixed by the document-bundles spec and `document-bundle-contract.md`.

This step is local, fast and costs nothing: it reads cached conversions and never starts a converter.

## Inputs

- `convert_pdfs/output.json` (`--input`): one provenance record per document. The step reads the blocks from `<store>/<cache_dir>/blocks.json.gz` and converter images from the `images/` directory beside it.
- `detect_structure/output.json`: the section tree (`start_page`, `start_y`, titles). A document with no record, or with `publishable: false`, is not assembled.
- `extract_pages/output.json` and its page files: the PDF text layer, used as the reference for the recall guard, and `page_count`.
- `detect_graphic_pages/output.json` and `rasterise_graphic_pages/output.json` (plus its `assets/` directory): declared graphic pages. Each one replaces all of that page's blocks with a single image.
- `documents.yml` (via `load_documents()`): `ocr_pages` and `graphic_pages` per document.
- `config.json` and `override.json` (below).

## What it does

For each document, in order:

1. Checks upstream: a missing conversion, a missing or unpublishable structure, or graphic pages that are unpublishable or not rasterised each produce a blocking error and an unpublishable record. Nothing is cut.
2. Checks that the converter's `page_count` equals `extract_pages`'s (`PageCountMismatch`, meaning a stale conversion).
3. Labels OCR pages: a page the converter OCR'd whose text layer holds fewer than `ocr_declaration_min_words` words, and which is not listed under `ocr_pages`, is `UndeclaredOcrPage`. Declared pages are cross-checked the other way. OCR on a page that already has a real text layer is expected converter behaviour (Marker runs its recogniser on many typeset pages), is not an error, and is still recorded in the document's `ocr_pages`. A document whose `documents.yml` entry sets `converter_options: {force_ocr: true}` is OCR'd on every page by declaration: every page is treated as an OCR page, the per-page declarations and their cross-checks are skipped, and the document is exempt from the text-recall guard (its text layer is not the text that is published).
4. Cuts blocks into sections. Blocks are ordered by (page, top y). Each goes to the last structure node whose start is at or before it, within `tolerance_pt`. Near each node start the first heading block whose normalised text matches the node title becomes the cut and is dropped. With no match the cut is positional and `BoundaryUnmatched` is logged. A section left with nothing under its matched heading keeps that heading as its body (`HeadingOnlySection`). Page headers and footers are furniture and are excluded. Content before the first boundary becomes a synthetic `front-matter` section.
5. Renders each section through the `nh3` allowlist, adding `data-page` and `data-ocr`. Image ids are `p{page:03d}-f{n:02d}` in reading order; graphic pages use `-g01`. While rendering, conservative semantic cleanup runs (each event logged, counts in the record's `html_cleanup`): empty artefacts are dropped at any depth — paragraphs/list items with no text or image, lists with no surviving item, content-less figures, and tables judged on **cell** text only (zero-width-space/BOM-only text counts as empty; a caption alone does not save a cell-less table, and tables drop before caption binding so a caption only ever binds to a live table) (`EmptyArtefactRemoved`, artefacts `paragraph`/`table`/`list_item`/`list`/`figure`); double-escaped paired inline markup (`&lt;sup&gt;…&lt;/sup&gt;` as literal text, for `sup`/`sub`/`em`/`strong` only, tag-free content) becomes real elements, including when the converter split the escaped marker across an element boundary (`<sup>&amp;</sup>lt;sup&gt;9…`), and escaped inline tags inside figure `alt` text unwrap to plain content (`EscapedMarkupRepaired`); a same-page paragraph beginning `Table <number>` followed by a separator (`-`, `.`, `:`, dash) or end-of-text, immediately before a table, binds as that table's `<caption>` (`CaptionBound`). Further HTML-only repairs (change `repair-document-text-and-tables`, all idempotent, all switchable under `repairs` in `config.json`): adjacent same-type inline siblings (`em`, `strong`, `sub`, `sup`) separated only by whitespace merge into one element, empty inline elements are dropped, and a `strong` wrapping a whole heading is unwrapped (`InlineMarkupMerged`, counter `html_cleanup.inline_merges`); an all-empty `<tr>` is dropped from a table that has other content (`EmptyArtefactRemoved`, artefact `table_row`, counter `empty_table_rows`); a cell whose `colspan` pushes its row past the table's first-row width loses the excess span (`CellSpanTrimmed`, counter `cell_spans_trimmed`; tables using `rowspan` are skipped). A `<tr data-page>` is published only where the row's page differs from its table's (tables joined across a page break).
Ambiguous cases are left untouched; floating fragments are never re-attached.
6. Checks coverage: every page must contribute a non-furniture block, a matched heading or a graphic page to some section.
7. Checks text recall per page: the share of text-layer words (minus furniture bands and repeated running heads/footers, minus text inside a figure the converter kept as an image, and excluding graphic and OCR pages) found in the published HTML, compared as a multiset after casefold, ligature repair and end-of-line de-hyphenation. Matching is also hyphen-agnostic: a reference word joined at a line break (`climaterelated`) counts as found when the published text has `climate-related` (its two halves), and the reverse, pairing only otherwise-unmatched words so the reference word count never changes. A table row carrying its own `data-page` (a table joined across a page break) counts for that page: the nearest `data-page` wins. A running head or footer counts as furniture when its line sits wholly in the top or bottom 15% of the page and its text (digits removed) repeats on at least three pages at the same height, so a converter that drops one without flagging it does not create false text loss on every page. Words inside an image-bearing block are in the published figure even though they are not selectable; excluding them stops every labelled chart from reading as text loss.
8. Checks image coverage per page (`image_coverage.py`): embedded raster placements from `extract_pages`, deduplicated by xref, must be accounted for per image — a converter image block whose bbox intersects the placement by >=50% of the smaller bbox area (`image_match_fraction`; an unrelated converter image elsewhere on the page accounts for nothing) — a non-furniture text/table block covering >=80% of the image bbox, a declared graphic page, or an `accepted_image_loss` override. Decorative repeats (same xref on many pages, small) and full-page scans are excluded; graphic, OCR and furniture pages are exempt. A page with many drawings and a `Figure <number>` caption starting a text span, but no converter table block and no image, logs `ImageLoss` as a vector figure. See the audits that chose these thresholds (`openspec/changes/document-html-cleanup/image-audit.md` and, for per-image matching, `openspec/changes/document-html-cleanup-fixes/image-audit.md`).
9. Replaces `bundles/<doc_slug>/` entirely (never leaves stale files), writing section HTML and WebP assets.

Every blocking error sets `publishable: false` and `publish_bundles` skips that document. No error aborts the run. An unexpected exception in one document becomes `AssembleHtmlFailed` and does not stop the others.

Supports incremental resumption via `IncrementalWriter` (`key_field="doc_slug"`), `--doc` scoping and `--force`. Records produced by an upstream failure or by `AssembleHtmlFailed` (`upstream_failed: true`) are retried on every run without `--force`.

## Output

Bundle files go under `steps/assemble_html/bundles/<doc_slug>/`, which is **gitignored** (`pipelines/document_pipeline/steps/*/bundles/`):

```
bundles/<doc_slug>/
    sections/<chapter>/<section>.html
    assets/<asset-id>.webp
```

`output.json` is keyed by `doc_slug`:

```json
{
  "doc_slug": "gda-transport-strategy-2022-2042",
  "converter": "marker",
  "converter_version": "1.10.2",
  "converter_config_sha256": "<64 hex>",
  "source_sha256": "<64 hex>",
  "page_count": 244,
  "bundle_dir": "bundles/gda-transport-strategy-2022-2042",
  "sections": [
    {"key": "ch1/overview", "chapter": "ch1", "chapter_title": "Introduction",
     "slug": "overview", "title": "Overview", "order": 1,
     "file": "sections/ch1/overview.html",
     "source_pages": [5, 6], "word_count": 812,
     "assets": ["p005-f01.webp"], "ocr_pages": [6]}
  ],
  "furniture_pages": [3],
  "coverage": {"covered": [1, 2, 4], "gaps": [], "overlaps": [],
               "accepted_text_loss": [{"page": 88, "reason": "...", "recall": 0.91}],
               "accepted_image_loss": [{"page": 93, "reason": "...", "xrefs": [], "vector": true}]},
  "html_cleanup": {"empty_paragraphs": 12, "empty_tables": 0,
                   "empty_list_items": 0, "empty_lists": 0, "empty_figures": 0,
                   "escaped_markup_repairs": 3, "captions_bound": 5},
  "graphic_pages": [40],
  "ocr_pages": [6],
  "recall": {"5": 0.99, "6": 1.0},
  "recall_threshold": 0.95,
  "upstream_failed": false,
  "publishable": true,
  "blocking_errors": []
}
```

`ocr_pages` on a section entry appears only when the section has OCR'd pages. `blocking_errors` lists `{error_type, page?}` for each blocking error (a `TextLoss` accepted in `override.json` is not blocking). A document that fails upstream gets a minimal record (`sections: []`, `publishable: false`, `upstream_failed: true`).

## Config

`config.json`:

| Key | Default | Meaning |
|---|---|---|
| `tolerance_pt` | 8.0 | How far above a node's `start_y` a block may sit and still belong to that node |
| `window_pt` | 40.0 | Vertical window (same page) searched for the matching heading block |
| `window_blocks` | 3 | Number of following blocks also searched for the heading |
| `recall_threshold` | 0.95 | Per-page word recall below this is `TextLoss` |
| `recall_min_words` | 5 | Pages whose reference has fewer words are not scored |
| `recall_missing_words` | 30 | Cap on missing words listed in a `TextLoss` context |
| `ocr_declaration_min_words` | 50 | An OCR'd page whose text layer holds fewer words than this needs an `ocr_pages` declaration; at or above it, OCR on the page is expected converter behaviour |
| `furniture_margin_pt` | 3.0 | Margin around furniture boxes when removing their text from the reference |
| `image_min_fraction` | 0.01 | An embedded image counts as significant (for `ImageLoss`) when its largest placement covers at least this share of the page |
| `image_repeat_pages` | 10 | An xref placed on at least this many pages is a decorative repeat candidate |
| `image_repeat_max_fraction` | 0.02 | ...provided its largest placement stays below this share of the page |
| `image_full_page_fraction` | 0.75 | An image covering at least this share of the page is a scan, not a lost figure |
| `image_min_side_fraction` | 0.02 | A placement thinner than this share of the page width or height is a design spine/rule, not a figure |
| `vector_min_drawings` | 50 | Minimum vector drawings on a page for the vector-figure `ImageLoss` signal (also requires a `Figure <number>` caption) |

## override.json

Hand-authored, never written by automation. It holds reviewed exceptions only; every entry is flagged if it goes stale. Shipped empty (`{}`).

```json
{
  "gda-transport-strategy-2022-2042": {
    "furniture_pages": [
      {"page": 3, "reason": "Blank page: only the running header and page number."},
      {"page": 117, "reason": "Back cover: a full-bleed solid colour, no text."}
    ],
    "accepted_text_loss": [
      {"page": 88, "reason": "Decorative map labels in the text layer; reviewed against the PDF, nothing readable is missing"}
    ],
    "accepted_image_loss": [
      {"page": 131, "reason": "Vector map: labels survive as text, figure itself not extractable; reviewed against the PDF"}
    ]
  }
}
```

- `restore_heading_pages`: `{"page": N, "reason": "..."}`. On these pages, a heading the converter located but returned with no text is filled from the PDF's text layer inside its box, and logged as `HeadingTextRestored`. A listed page with nothing to fill logs `StaleHeadingRestore`. Compare the page with the PDF before listing it.
- `ocr_corrections`: `{"page": N, "from": "284", "to": "2B4"}` replaces an OCR misreading (whole word) on that page, only when the words of `to` are in the page's text layer. `from` may include cell markup, to fill a cell OCR left empty. `literal_newlines: true` turns backslash-n written by OCR into a space. Unused entries log `StaleOcrCorrection`.
- `furniture_pages`: pages a human has confirmed carry only furniture (a blank page, a chapter-divider design page, a back cover). Entries are `{"page": N, "reason": "..."}`; a bare page number is also accepted. A coverage gap on a listed page is moved to `furniture_pages` and stops blocking. If the page is in fact covered, `StaleFurnitureOverride` is logged.
- `accepted_text_loss`: pages whose recall is below threshold after review. Each needs a `reason`. The `TextLoss` entry stays in `errors.json` with `accepted: true` and no longer blocks; the page, reason and recall are published in the record's `coverage.accepted_text_loss`. If the page has no loss now, `StaleAcceptedTextLoss` is logged.
- `accepted_ocr_pages`: pages the converter OCR'd although their text layer is legitimately sparse (a short contents page, for example), reviewed and accepted without an `ocr_pages` declaration. Each needs a `reason`; the page stops blocking and is published in `coverage.accepted_ocr_pages`. If the page is now declared, not OCR'd, or has a usable text layer, `StaleAcceptedOcrPage` is logged.
- `accepted_image_loss`: pages whose embedded/vector figure content is unaccounted for after review (a decorative divider photo with its text complete, a vector map whose labels survive as text). Each needs a `reason`; the `ImageLoss` entry stays in `errors.json` with `accepted: true` and no longer blocks; the page, reason, xrefs and vector flag are published in the record's (and `meta.json`'s) `coverage.accepted_image_loss`. If the page has no loss now, `StaleAcceptedImageLoss` is logged.

Image-only pages are not fixed here: list them under `ocr_pages` (or `graphic_pages`) in `documents.yml`.

## Errors

Logged to `errors.json`. Entries for documents this run skips (already processed or outside `--doc`) are kept; entries for processed documents are replaced, entries for documents no longer in the input are dropped, and run-level entries are recomputed.

| Type | Blocking? | Meaning | Action |
|---|---|---|---|
| `CoverageGap` | Yes | A page contributes no content to any section (furniture only, no blocks at all, or a declared OCR page that returned no text). Context carries `ocr_declared` for the last case. | Check the page against the PDF. If it really is furniture, list it under `furniture_pages`. If content was lost, fix `detect_structure` or the conversion. An empty OCR page may need a different `ocr_pages` declaration. |
| `TextLoss` | Yes, unless `context.accepted` | Word recall on a page is below `recall_threshold`. Context has `recall`, `threshold` and `missing_words`. | Compare the page with the PDF. If text is genuinely missing, fix the conversion. If the loss is harmless, add the page to `accepted_text_loss` with a reason. |
| `ImageLoss` | Yes, unless `context.accepted` | Embedded image(s) or a captioned vector figure on a page are accounted for by no converter image, text/table block or graphic page. Context has `xrefs`, `vector`, `drawings`. | Compare the page with the PDF. If a real figure was missed, consider a `graphic_pages` declaration or a converter fix; if the imagery is decorative or its content survives as text, add the page to `accepted_image_loss` with a reason. |
| `UndeclaredOcrPage` | Yes | The converter OCR'd a page whose text layer holds fewer than `ocr_declaration_min_words` words and that is neither listed under `ocr_pages` nor accepted under `accepted_ocr_pages`. | Review the page, then list it under `ocr_pages` in `documents.yml`, or accept it under `accepted_ocr_pages` if the sparse text layer is legitimate. |
| `TextAlternativeUnmatched` | Yes | A `text_alternatives` entry in `documents.yml` names a page with no image block, or a page beyond the page count. | Check the page number against the PDF and fix the entry. |
| `RepairLowersRecall` | Yes | A page's text recall is lower with the repairs on than with every repair off. The context lists the two values and the repairs that are on. | Switch repairs off one at a time under `repairs` in `config.json` to find the one that removes text, then fix it. |
| `PageCountMismatch` | Yes | The converter's page count differs from `extract_pages`'s; the conversion is stale or from another PDF. | Re-run `convert_pdfs` for the document (the cache key is the source sha256, so check the PDF is current). |
| `ConversionMissing` | Yes (upstream) | `convert_pdfs` has no record for the document. | Check `convert_pdfs/errors.json`, fix, and re-run. Retried automatically. |
| `StructureMissing` | Yes (upstream) | No `detect_structure` record, so sections cannot be cut. | Run `detect_structure`. Retried automatically. |
| `StructureUnpublishable` | Yes (upstream) | `detect_structure` marked the document unpublishable. | Fix the structure (see its errors and `override.json`). Retried automatically. |
| `GraphicPagesUnpublishable` | Yes (upstream) | `detect_graphic_pages` marked the document unpublishable, for example a declared page beyond `page_count`. | Fix `graphic_pages` in `documents.yml`. Retried automatically. |
| `GraphicPagesMissing` | Yes (upstream) | Declared graphic pages have no `rasterise_graphic_pages` record. Context lists `pages`. | Run `rasterise_graphic_pages`. Retried automatically. |
| `ImageMissing` | Yes | A converter image referenced by a section is not in the cache's `images/` directory. Context has `section` and `image`. | The cache entry is incomplete. Delete it and re-convert (needs permission, see CLAUDE.md compute rule). |
| `AssembleHtmlFailed` | Yes | An unexpected exception while assembling one document; the message gives the exception. The bundle is removed. | Read the message, fix the cause, re-run. Retried automatically. |
| `BoundaryUnmatched` | No | No converter heading matched a structure node near its start, so the cut is positional. `context.graphic_page: true` when the start page is a rasterised graphic page, which has no heading blocks (expected). | If a section starts in the wrong place, adjust `tolerance_pt`/`window_*` or the node. Count these across the corpus when calibrating. |
| `EmptySection` | No | A section rendered no content, matched no heading, and was not written. | Usually a boundary with nothing under it. Check the structure if content is expected. |
| `HeadingOnlySection` | No | A section has a matched heading and nothing under it; it was written with the heading only. | Check the PDF if text is expected: two-column ordering can publish a section's body under its neighbour, and this entry cannot tell that apart. |
| `StaleFurnitureOverride` | No | `override.json` lists a furniture page that is covered or out of range. | Remove the entry. |
| `StaleAcceptedTextLoss` | No | `override.json` accepts a text loss on a page that has none now. | Remove the entry. |
| `StaleAcceptedImageLoss` | No | `override.json` accepts an image loss on a page that has none now. | Remove the entry. |
| `EmptyArtefactRemoved` | No | An empty paragraph/list item/list/figure or cell-less table was dropped while rendering (any depth). Context has `section`, `page`, `artefact` (`paragraph`/`table`/`list_item`/`list`/`figure`), `count`. | Informational. Count from the record's `html_cleanup`. |
| `EscapedMarkupRepaired` | No | Double-escaped paired inline markup was turned into real elements while rendering. Context has `section`, `page`, `count`. | Informational. |
| `CaptionBound` | No | A `Table <number>` paragraph was bound into its table as `<caption>`. Context has `section`, `page`, `count`. | Informational; spot-check bindings in the corpus report. |
| `InlineMarkupMerged` | No | Split or empty `strong`, `em`, `sup` or `sub` elements were merged (counter `inline_merges`). | Informational. |
| `CellSpanTrimmed` | No | A cell span that overhung the table edge was trimmed (`cell_spans_trimmed`). | Informational. |
| `FootnoteMarkerRestored` | No | A footnote marker that the text layer sets raised and small was wrapped in `sup` (`footnote_markers_restored`). `FootnoteMarkerSkipped` counts ambiguous markers left unchanged (`footnote_markers_skipped`). | Informational; spot-check in the corpus report. |
| `HyphenRestored` | No | A hyphen that the text layer shows in a compound word broken at a line end was restored (`hyphens_restored`). | Informational; spot-check in the corpus report. |
| `TableJoined` | No | A table split by a page break was joined (`tables_joined`). `FootnoteMoved` counts footnotes moved after the joined table (`footnotes_moved`). | Informational; spot-check in the corpus report. |
| `StatusGlyphReplaced` | No | A glyph cell (or inline glyph) that `status_glyphs` in `documents.yml` maps was written as bracketed text such as `[Delivered]` (`status_glyphs_replaced`). | Informational. |
| `UnmappedStatusGlyph` | No | A glyph-only table cell has no mapping in `status_glyphs`. It is left unchanged (`unmapped_status_glyphs`). Logged only for documents that declare `status_glyphs`. | Add the glyph to `status_glyphs` after checking the legend in the PDF. |
| `KpiCellAmbiguous` | No | A table cell holds a thousands-grouped number with one extra trailing digit (for example `280,0006`) that the text layer did not resolve as a footnote marker. It is left unchanged (`kpi_cells_ambiguous`). | A curator reads the value off the PDF. Consumers treat the value as low confidence. |
| `HeadingRenumbered` | No | A heading level was set from its printed number (`headings_renumbered`). | Informational. |
| `ContinuationRowMerged` | No | A wrapped table row was merged into its action row (`continuation_rows_merged`). | Informational. |
| `ActionIdNormalised` | No | A spaced action ID was written without spaces. Context `where` is `key` (`key_ids_normalised`) or `prose` (`prose_ids_normalised`). | Informational. |
| `DeclaredOcrPageNotOcred` | No | `ocr_pages` lists a page the converter did not OCR. | Review the declaration; the page may have a text layer. |
| `StaleAcceptedOcrPage` | No | `accepted_ocr_pages` names a page that is declared, not OCR'd, or now has a usable text layer. | Remove the entry. |
| `OcrPageNotScanned` | No | `ocr_pages` lists a page that does not exist, or one the converter did not OCR that has a real text layer. | Fix or remove the declaration in `documents.yml`. |

## Flags

`--input` (required, `convert_pdfs/output.json`), `--output`, `--doc SLUG`, `--force`, `--verbose`.


## Text-layer repairs (`repair.py`)

Repairs that need the PDF text layer run while a block renders, in this fixed order: inline merge, footnote markers, hyphens, then the table repairs (empty rows, colspan trim, continuation rows, key IDs). Each is idempotent, counted in `html_cleanup`, logged as an informational error, and has a switch under `repairs` in `config.json` (`footnote_markers`, `hyphens`, `inline_merge`, `heading_numbering`, `continuation_rows`, `page_joins`, `empty_rows`, `colspan_trim`, `key_ids`; all on). The text layer is the evidence; where it is missing or ambiguous the text is left unchanged.

- **Footnote markers** (`footnote_markers_restored`, `footnote_markers_skipped`). A 1-3 digit span counts as a marker when its size is at most 0.8 x the preceding span's (`MARKER_MAX_SIZE_RATIO`), its bottom is raised at least 1 pt (`MARKER_MIN_RAISE_PT`) above the preceding span's, and it directly follows a non-space character in the same line. The trailing digits of the published `token+digits` become `<sup>`, only when that string occurs exactly once in the page's published text; otherwise it is skipped and logged (`FootnoteMarkerSkipped`).
- **Hyphens** (`hyphens_restored`). A per-document index records compounds the text layer prints hyphenated mid-line, and words joined at a line-end hyphen. A joined word gets its hyphen back only when the same document prints the hyphenated compound mid-line and never prints the joined word elsewhere (`accessi-`/`bility` stays). Surrounding punctuation is kept; URLs follow the same rule.
- **Keyed tables** (D3). A table is keyed when at least 3 (`KEYED_MIN_CELLS`) non-empty first-column cells and at least 80% (`KEYED_MIN_SHARE`) match `^[A-Z]{2,4}\s?/\s?\d{2}\s?/\s?\d+[A-Za-z]?$`. Header rows are not counted. Glossary tables are not keyed.
- **Continuation rows** (`continuation_rows_merged`). In a keyed table a row with an empty key cell is merged into the row above (same page, same cell count, text appended with a space, inline markup kept) when its first text line is found in the page's spans and starts more than 5 pt (`CONTINUATION_KEY_TOLERANCE_PT`) right of the key column's left edge. A row starting at the key column (a group heading), a row not found in the spans, or an ambiguous match stays.
- **Action IDs** (`key_ids_normalised`, `prose_ids_normalised`). `IN/26/ 1` becomes `IN/26/1` in key cells of keyed tables and in prose outside tables; only tokens that contain a space change.
