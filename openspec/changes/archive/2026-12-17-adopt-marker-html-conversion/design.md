# Design

## Context

See proposal.md for the motivation. The facts that shape this design:

- **Current chain.** `fetch_pdfs → extract_pages → ocr_pages → detect_structure → extract_figures → clean_text → extract_actions → … → assemble_sections → publish_bundles` (`pipeline.json`). `extract_actions` and `extract_action_status` read `clean_text`, and their invariants (445, 82 and 91 actions, `expected_status_counts`) are pinned in `documents.yml`. `assemble_sections` reads `clean_text`, `detect_structure` and `extract_figures`.
- **Bundle contract.** The contract is 1.2.0 (`pipelines/document_pipeline/document-bundle-contract.md`): Markdown sections, no raw HTML, OCR and vision models out of scope. The web seed hard-fails on an unexpected MAJOR version.
- **Bake-off evidence.** From `/Volumes/ext/opencode-worktrees/eager-walrus`, `results/`, gitignored, 6.2 GB:
  - `marker1/<doc>/headings.json` exists for all 8 bake-off documents.
  - `json_pass/` exists for the cycle plan, CAP Q4 and the transport strategy.
  - Marker's JSON is a `Document → Page → block` tree. Blocks carry `block_type`, an `html` fragment and a polygon or bbox.
  - Peak RSS on one 96-page document was 5.9 GB.
  - Marker output was byte-identical across two runs.
- **Rule 1, provisional (agent reading of `headings.json` against the printed contents, 2026-12-01; not a maintainer verdict).**
  - *CAP 2025 annex:* Marker puts chapter headings ("RE | Research and Innovation") at level 1 next to "Theme:", "2025 KPI:" and "Measures:". It misses the IN, AG, CAP24 Legacy and CAP23 Legacy chapters.
  - *CAP 2023:* only levels 1 (181 headings) and 4 (346) are used.
  - *CAP 2023 annex:* 42 of 69 headings sit at level 2, with one level-1.
  - Marker's heading hierarchy is therefore not usable as the document structure.
- **Holds.** At the last run (2026-11-10):
  - `climate-action-plan-2025-annex-of-actions` used `outline` detection and was unpublishable only because pp. 94–95 were a coverage gap. Its hold text ("no level-1 chapter (InvalidStructure)") is stale.
  - The CAP 2023 plan (outline, collapses to two chapters) and the 2023 annex (numbering) are structure failures in `detect_structure`.
- **Resources.**
  - Corpus: 40 documents, 4,692 pages.
  - Boot volume: 30 GiB free today, 11 GiB at the bake-off. `/Volumes/ext` has 986 GiB free.
  - The Marker model cache (`~/Library/Caches/datalab`, about 3.2 GB) has since been emptied and must be downloaded again.
  - Hardware: Apple M4, 24 GB, MPS, no CUDA.

## Goals / Non-Goals

**Goals:**
- Converters are interchangeable behind one normalised block format, so rollback is a configuration flip, not a code path.
- Every run is resumable and cached per document, so a multi-hour first conversion is paid once.
- Every new trigger (classifier, recall guard, undeclared OCR) is exercised over the whole corpus before anything is published.

**Non-Goals:**
- Fixing `detect_structure` on CAP 2023 and the 2023 annex. That is a follow-up change; see D10.
- Changing the action-extraction chain or its invariants.
- Removing `clean_text`, `extract_figures` or `assemble_sections`. They stay as the action source and the rollout baseline, and removal is a follow-up change.
- pdf2htmlEX, MinerU and Marker 2.x.
- GPU or CUDA support, and parallel conversion.

## Decisions

### D1. Placement: run alongside, structure from `detect_structure` (gap 5)

`convert_pdfs` runs alongside the legacy chain and feeds a new `assemble_html`. `detect_structure` remains the only source of structure.

Alternatives considered:
- **Replace the chain.** This would force action extraction onto converter tables and put three pinned invariants at risk for no publishing gain. It would also leave the structure gap unsolved, because Marker fails rule 1 on the 2025 annex as Docling and MinerU did.
- **Feed `detect_structure` only.** This keeps our weakest component, the reflow text with 3 passes and 9 fails, as the published body text, which is exactly what the bake-off rejected.
- **Use Marker's structure where it looks good.** This is auto-detection of trust, and the provisional rule-1 reading shows its levels are unreliable.

The hybrid also makes the two converters equivalent for structure. Docling's h2-flattening stops mattering, which is what makes it a credible fallback.

New `pipeline.json` order, with new steps marked ★:

```
fetch_pdfs, extract_pages, ocr_pages, detect_structure, extract_figures, clean_text,
extract_actions, extract_action_status, fetch_status_annexes, extract_annex_status,
★convert_pdfs (input fetch_pdfs), ★detect_graphic_pages (input extract_pages),
★rasterise_graphic_pages (input detect_graphic_pages), assemble_sections,
★assemble_html (input convert_pdfs; reads detect_structure, rasterise_graphic_pages by path),
publish_bundles (input assemble_html)
```

`convert_pdfs` sits late so `--to extract_annex_status` and earlier windows never trigger it. `assemble_sections` stays in the chain during rollout, and `publish_bundles` stops reading it.

### D2. One JSON pass, no HTML pass

Marker's JSON renderer already carries an `html` fragment per block, and block ids encode the page (`/page/N/<Type>/<i>`). So the step runs `marker_single --output_format json` once per document and never runs the HTML renderer. This halves the bake-off's cost, which was an HTML run plus a 10–15 min JSON pass.

Spike S1 must confirm, on the cached `json_pass` outputs, that:
- (a) block HTML matches the HTML renderer's for tables and lists;
- (b) image blocks resolve to image bytes;
- (c) bbox units are PDF points at page size, top-left origin.

If (a) fails, the fallback is to render HTML from the JSON tree with Marker's own renderer classes inside the worker. That is still one model pass.

**Spike S1 findings (2026-12-01).** Checked on the cached `results/marker1/{gda-cycle-network-plan-2022, climate-action-plan-2025-q4-progress-report, gda-transport-strategy-2022-2042}/json_pass/<doc>/<doc>.json` against the HTML renderer output in `raw/<doc>/<doc>.html` and `extract_pages` `pages/<doc>/NNN.json`. Scripts were throwaway; nothing was re-run through Marker.

*Tree shape and ids.* The root is `{block_type: "Document", children: [Page...]}` with no `id`. Every other block has `id`, `block_type`, `html`, `polygon`, `bbox`, `children`, `section_hierarchy`, `images`. Ids are `/page/<N>/<Type>/<i>`, with N zero-based (`/page/2/SectionHeader/3` is PDF page 3) and `<i>` a per-page running index across all types (not per type). Page ids look like `/page/0/Page/14`, so the trailing index is not stable for Page blocks. `block_type` values seen across the three documents: `Document, Page, SectionHeader, Text, Caption, Reference, ListGroup, ListItem, Table, TableGroup, TableCell, TableOfContents, Picture, PictureGroup, Figure, FigureGroup, PageHeader, PageFooter`. Counts for the 244-page transport strategy: Text 1023, PageHeader 572, SectionHeader 487, ListItem 539, ListGroup 121, Picture 113, Figure 60, Table 11. The cycle network plan is almost all `Figure` (28 of 30 pages) plus 2 `SectionHeader`s, so most of its pages arrive as graphic pages.

*(a) Block HTML vs the HTML renderer: PASS modulo whitespace and serialisation, but only after resolving `content-ref` placeholders.*
- JSON fragments are compact, with one-quote attributes on `<p block-type='ListGroup'>`. The HTML renderer output is pretty-printed (one tag or text node per line, indented). Comparison therefore parsed both with BeautifulSoup, dropped whitespace and compared. It is not byte-exact.
- Tables: 11 of 11 `Table` blocks in the transport strategy equal a `<table>` in the renderer output. Example, `/page/241/Table/4`: JSON `'<table><tbody><tr><th>Term</th><th>Definition</th></tr><tr><th>AA</th><th>Appropriate Assessment</th>...'`; renderer `'<table>\n<tbody>\n<tr>\n<th>\n      Term\n     </th>...'`. Table html is self-contained (TableCell children are not referenced). One table (`/page/235/Table/4`) starts with a `<content-ref src='/page/235/Reference/132'>` that must be resolved or dropped.
- Lists: `ListGroup.html` is not self-contained. It is `<p block-type='ListGroup'><ul><content-ref src='/page/6/ListItem/8'></content-ref>...</ul></p>`; the `<li block-type="ListItem">y Luas Cross City;</li>` text lives in each child `ListItem.html`. After recursively substituting `content-ref` with the child's html and stripping the outer `<p block-type='ListGroup'>`, 120 of 121 groups equal a `<ul>/<ol>` in the renderer output. The one miss (`/page/48/ListGroup/121`) differs only in inline splitting: JSON has `<i>•</i><i>demographic,...</i>` where the renderer merged to `<i>•demographic,...</i>`. Same text, different `<i>` runs.
- The same placeholder scheme is used by `Page` (298 blocks), `FigureGroup`, `TableGroup`, `PictureGroup` and `ListGroup`. The D7 sanitiser input must be built by a recursive resolve step, not by joining top-level `html`. Leaf and `Table` html is directly usable.
- Both outputs carry `block-type="..."` attributes and, on page-spanning lists, `class='has-continuation'`; neither is in the spec allowlist, so `nh3` strips them.
- Result: (a) passes, so the D2 fallback is not needed. The resolve step is required (see above).

*(b) Image blocks resolve to image bytes: PASS.* Image-bearing blocks (`Picture`, `Figure`) carry `images: {"<block id>": "<base64 JPEG>"}`, one entry keyed by the block's own id. The block's `html` is empty. Across the three documents all 30 + 44 + 173 = 247 entries decode, all start with the JPEG magic `ff d8 ff`, and every one is byte-identical to the corresponding `raw/<doc>/_page_<N>_<Type>_<i>.jpeg` file the HTML run wrote. Example: `/page/0/Picture/0` in the transport strategy decodes to 10158 bytes, equal to `_page_0_Picture_0.jpeg`. Every `Picture`/`Figure` block had an `images` entry (none missing). Group blocks and non-image blocks have `images: {}` or `null`.

*(c) bbox units and origin: PASS, PDF points at page size, top-left origin, within detection noise.*
- Marker's `Page.bbox` is `[0, 0, W, H]` with W and H the PDF page size in points rounded up to integers. Transport strategy p1: Marker `[0,0,842,596]`; `extract_pages` `width 841.89, height 595.28` (PyMuPDF mediabox in points). CAP Q4 2025 report: Marker 596x842 vs 595.28/595.32 x 841.89/841.92. Cycle plan: 596x843 vs 595.32x842.04, and 1191x843 vs 1190.24x842.26 for its wide pages. So Marker's page box is the mediabox ceilinged to whole points, within 1 pt. No separate scale factor is needed.
- Heading example: cycle plan p2 `SectionHeader` "Table of Contents" (`/page/1/SectionHeader/0`): Marker bbox `[69.06, 93.08, 161.39, 108.10]` (polygon is the same rectangle as four corners, clockwise from top-left). The `extract_pages` span on page 2 is `"Table of Contents "` bbox `[72.02, 96.98, 160.77, 108.98]`, Marker page 596x843 vs `extract_pages` 595.32x842.04. A second example, transport strategy p3 `/page/2/SectionHeader/3` "Contents": Marker `[59.53, 98.17, 403.63, 139.40]` vs span `[59.53, 96.82, 215.3, 138.86]` (Marker's box is wider because the block text is "Contents Contents").
- Origin: y0 is small for headings near the page top in both (93 vs 97, 98 vs 97), not `H - y1`, so the origin is top-left, y grows downward, the same as PyMuPDF/`extract_pages`.
- Systematic check on the 468 transport-strategy headings that contain at least one span: median offsets (span minus Marker box) x0 +0.9, y0 -3.2, x1 0.0, y1 +0.3 pt. That is, Marker boxes are model-detected and loose by about 3 pt, so D7's 4 pt tolerance is already at the edge of the noise. Anything that depends on a tight y compare (for example "start_y at or before") should keep a margin of at least 4 pt, and the +/-40 pt heading search window is comfortably wider.

*Surprises affecting later tasks.*
- `PageHeader` and `PageFooter` blocks have an empty `html` and no children in the JSON pass (575 of 575 headers and 20 of 20 footers in the two documents with any). Their text is not recoverable from the JSON. D7 can exclude them as furniture by type and bbox, but any text-recall guard (D8) that expects furniture text in Marker output must read it from `extract_pages` instead.
- Most cycle plan pages are a single `Figure` (image only), so the graphic-page classifier (D6) is what produces its text, not Marker.

### D3. Isolated converter workers

Each converter has a hash-locked requirements file, `pipelines/document_pipeline/converters/<name>/requirements.lock`, produced by `uv pip compile --generate-hashes` from the pins. Its venv lives under the store root. `convert_pdfs/process.py` runs in the main environment and launches `converters/<name>/worker.py` with that venv's interpreter, `python -I`, one document at a time, with a per-document timeout (default 3 h).

The worker normalises the converter output to the common block schema inside the converter's own environment: page, bbox in points, type, html, image refs, `ocr`. The main environment never imports `marker` or `docling`, which also keeps the GPL-3.0 Marker code out of our process.

The worker checks the installed version against the pin before converting (spec: version drift). Configuration such as Marker options and Docling's `generate_picture_images=True`, `images_scale=2.0` and `ImageRefMode.REFERENCED` is a committed `config.json` per converter. Its sha256 is part of the cache key.

Rejected: installing Marker into the main `uv` project. Its torch, transformers and pydantic pins would constrain the whole repo, and pyright and CI would pull about 1 GB.

### D4. Storage root off the boot volume

`DOCUMENT_PIPELINE_STORE` sets the store root. The default is `<repo>/.cache/document_pipeline/`, which is gitignored; the repo lives on `/Volumes/ext`. Layout:

```
envs/<converter>/                        pinned venvs (~1.1 GB each)
models/                                  HF_HOME, TORCH_HOME, datalab/surya MODEL_CACHE_DIR, DOCLING_ARTIFACTS_PATH
conversions/<sha256>/<converter>-<version>-<cfg8>/blocks.json.gz + images/*.png + meta.json
```

- The worker exports the model-cache variables, so nothing lands in `~/.cache` or `~/Library/Caches`. Spike S2 confirms Marker 1.10.2 honours them by running a scoped conversion and checking that `~/Library/Caches/datalab` stays empty.
- Cache entries are written to a temp dir and renamed into place, so writes are atomic.
- Images are kept as the converter's native files and converted to WebP only in `assemble_html`. Docling is never run with embedded images, which avoids the 131 MB-per-document case.
- Expected size: Marker's bake-off total was 148 MB for 967 pages, including the duplicate HTML pass, so about 0.5–0.8 GB for the corpus plus about 2.2 GB of envs and about 4–5 GB of models.
- Minimum free space before converting: 20 GiB (configurable).

### D5. Converter selection lives in `documents.yml`

`documents.yml` gains a top-level `converter_default: marker` and an optional per-document `converter`, both validated by `documents.py` and process-fatal when malformed. Keeping them in the one hand-authored input keeps every curation decision reviewable in one diff.

There is no automatic failover: a Marker error is a `ConversionFailed` error for review, never a silent Docling document.

Rejected: a default in `pipeline.json`. That file is runner topology, not curation.

### D6. Graphic-page classifier on `extract_pages` data

The classifier runs on the drawings and spans that `extract_pages` already holds, so it is cheap, converter-independent and covers both converters. Per-page features:
- number of drawing items and path segments, and the share of the page area under drawings;
- number of text blocks of at least 8 words, and the share of words in such blocks;
- count of short isolated labels.

Thresholds sit in a committed `thresholds.json`. They are calibrated so that the positives (cycle plan pp. 3–4) are flagged and the negatives (transport strategy pp. 188 and 218, plus every currently published page that carries body text) are not.

*Amended 2026-12-01, maintainer decision: the classifier is vector only.* CAP Q4 p. 12 turned out to be a full-page scanned raster with no spans or drawings, and it is already in `ocr_pages`. A raster route (one image covering at least 90 % of the page, at most 20 words) would catch it. On the corpus, though, it made about 215 of 309 candidates full-page images: covers, photo dividers and scanned text pages, which `extract_pages` data cannot tell apart. So scanned infographics are curator-declared in `graphic_pages`. They surface as `GraphicPageNotCandidate` and are still rasterised.

The step reconciles candidates with `graphic_pages` declarations (spec: opt-in) and reports the corpus-wide candidate list in `output.json` for curator review.

`rasterise_graphic_pages` renders declared pages with PyMuPDF at a fixed 150 dpi to lossless-input WebP, using Pillow with fixed quality, `method=6` and metadata stripped, so output is deterministic. It also captures the text layer, in reading order, as the long description, which is rendered as `<details>`.

Rejected: rasterising every candidate automatically. That breaks the opt-in convention and the blast-radius rule; a false positive would turn a text page into an image.

### D7. Cutting blocks into sections

Blocks are ordered by (page, top y, converter order). Each block goes to the last structure node whose (start_page, start_y) is at or before it, with a tolerance that is configurable in `assemble_html` and defaults to 8 pt. (Amended 2026-12-01, maintainer decision: the original 4 pt sat at the noise edge, since Spike S1 measured Marker heading tops a median 3.2 pt from the text-layer span. Calibrate in task 8.2 from the corpus `BoundaryUnmatched` counts.)

Near each node start (same page, within ±40 pt or the next 3 blocks), the first heading block whose normalised text matches the node title is the cut. Matching reuses `detect_structure`'s heading-title normalisation and does not reimplement it. That heading block is dropped. With no match, the cut is positional and `BoundaryUnmatched` is logged.

The following blocks are furniture and are excluded from coverage and body:
- Marker `PageHeader`, `PageFooter`;
- Docling `page_header`, `page_footer`.

Sanitising uses an `nh3` allowlist with the exact element and attribute set from the spec, then adds `data-page` and `data-ocr`. Image ids are `p{page:03d}-f{n:02d}` in reading order. Graphic pages use `-g01` and replace all of that page's blocks.

### D8. Text recall guard

The reference is the PDF text layer as `extract_pages` already holds it, minus spans on furniture bands and minus declared graphic and OCR pages. This is the document's own text, not our reflow output, so it does not repeat the bake-off's "agreement with ours" bias.

Words are compared after casefold, ligature repair (`extract_pages/ligatures.py`) and de-hyphenation, as a multiset. The initial threshold is 0.95 per page, set from the corpus run's distribution before publishing. Reviewed exceptions go to `assemble_html/override.json` under `accepted_text_loss` and are published in `meta.json`.

*Amended 2026-12-02 (maintainer decision, task 8.2).* The reference also excludes
text-layer spans whose centre lies inside a converter block that was kept as an
image. Triage of the corpus run's 481 `TextLoss` pages found 174 whose missing
words are only inside a published figure and 132 more where figures account for
most of the loss — chart labels, infographic text and map names that are visible
in the image but not selectable. That is not loss; tables, lists and text blocks
are unchanged, so a dropped table or paragraph still fails. Measured after
implementation and a cached re-run: `TextLoss` 469 → 110 pages, publishable
documents 9 → 26, with no regression; the 12 earlier acceptances became stale
and were removed. The threshold stays 0.95: the pages that sit at 0.90–0.95 are
near-misses for individual review, and 0.90 would silently publish pages missing
up to a tenth of their words. Evidence:
`openspec/changes/adopt-marker-html-conversion/textloss-triage-2026-12-02.md`.

### D9. Contract 2.0.0 and the coordinated release

Bundle layout and HTML subset are as in the spec. Further choices:
- `full.html` is the concatenated sections under `<h1>`/chapter `<h2>` wrappers, with heading levels shifted so the chapter structure stays valid.
- `full.md` stays at its URL, derived from `full.html` by a pinned HTML→Markdown converter and labelled as derived in `llms.txt`.
- `llms.txt` links section `.html` files and credits the converter (name and version), which meets the OpenRAIL-M attribution requirement.

Release order:
1. `publicinformation-web` ships a seed that accepts 1.x and 2.x.
2. The data side publishes 2.0.0.
3. The web side drops 1.x later.

The contract document is updated in this change. The web change is tracked as an external dependency task. 2.0.0 is not written to `public/documents` until step 1 is confirmed.

### D10. Rule 1, held documents and un-holding (gaps 1, 3, 6)

Because structure stays in-house, rule 1 becomes a question about our tree, which the hybrid then fills with Marker content. Un-hold criteria per document, all required:
- (a) the maintainer judges the published chapter list to match the printed contents, with no level-1 chapter missing, using `detect_structure/eval/score.py` where gold exists;
- (b) no `CoverageGap`, unaccepted `TextLoss`, `UndeclaredOcrPage` or `BoundaryUnmatched` remains;
- (c) the action invariants are unchanged (separate chain; checked, not expected to move).

Expected outcomes:
- **CAP 2025 annex:** investigate pp. 94–95 against the PDF. If they are blank or back-cover pages, add a furniture override; if they have content, coverage under Marker blocks may already close the gap. Un-hold if (a)–(c) hold.
- **CAP 2023 plan and 2023 annex:** these fail on `detect_structure`, which this change does not touch. They stay held unless (a) unexpectedly passes, and their hold text is corrected to name the actual failure. A named follow-up change may add converter heading text as an extra candidate signal for the TOC-name strategy. That is not done here.

**Pages 94–95 / 2 / 283 (task 1.4, 2026-12-01).** Rendered with PyMuPDF at 100 dpi from the cached `fetch_pdfs` PDFs and checked by eye, plus `get_text()` and image/drawing counts.

| Document | PDF page | Class | Evidence |
|---|---|---|---|
| `climate-action-plan-2025-annex-of-actions` (96 pp, 841.89 x 595.28 pt) | 94 | blank page carrying furniture only | Running header "Climate Action Plan 2025 / Annex of Actions" top left and the page number "94" with a short cyan rule bottom left, nothing else. 44 chars of text, 0 images. ![p94](evidence/cap2025-annex-p094.png) |
| same | 95 | back cover | Full-bleed solid sage-green rectangle, no text, no images, 1 filled drawing. ![p95](evidence/cap2025-annex-p095.png) |
| `climate-action-plan-2023` (284 pp, 595.28 x 841.89 pt) | 2 | blank | White page, 0 chars, 0 images, 0 drawings. ![p2](evidence/cap2023-p002.png) |
| same | 283 | blank | White page, 0 chars, 0 images, 0 drawings. ![p283](evidence/cap2023-p283.png) |

Conclusion: none of the four pages has body content, so the expected outcome for the CAP 2025 annex is the furniture override, not "coverage may already close the gap". p94 has no body text (its only text is the header and page number, which are furniture) and p95 is the back cover, which should be an explicit override with a reason. CAP 2023 p2 and p283 are truly blank. If the `CoverageGap` for them stays after the hybrid, they also need an override. The CAP 2023 pages are noted here only because task 1.4 asked for them; whether they are in the CoverageGap list was not checked.

**Amended 2026-12-02 (task 8.4 verdicts).** The rule-1 question is judged on the
published tree, after refreshing `extract_pages` (its output predated the
rotated-page fix for the CAP 2023 annex). Verdicts:

- `climate-action-plan-2025-annex-of-actions`: **pass (a)** — 16/16 chapters, page
  accuracy 1.0. Criterion (b) is satisfied **with a recorded exception**: its 17
  `BoundaryUnmatched` entries are one per chapter, each on that chapter's printed
  start page, because the titles are printed into the divider artwork rather than
  as text. Un-held.
- `climate-action-plan-2023`: **fail (a)** — all 25 chapters are found but
  `detect_structure` assigns inconsistent `order` values, so the published chapter
  order does not match the printed contents (Foreword, Critical Nature, Glossary,
  Executive Summary…), and 61 boundaries are positional. Stays held; the named
  follow-up change owns the structure fix.
- `climate-action-plan-2023-annex-of-actions`: **fail (a)** — 19 of 21 chapters;
  Research (RE) and Electricity (EL) are missing, and 19 boundaries are positional.
  Stays held.

Criterion (c) held: action counts and status counts did not move on the refreshed
chain. Two status totals were already short of `expected_status_counts` (2023 q2
and q3) before this work and are a separate data issue.

### D11. Making slow steps visible

`pipeline.json` gains `"slow_steps": {"convert_pdfs": "local-compute"}`. `scripts/pipeline_status.py` labels any suggested command that reaches a slow step with `SLOW: convert_pdfs (first run hours; cached thereafter)` and lists the bounded `--to` command first, mirroring `paid_steps`.

`CLAUDE.md` gains a rule, worded like the paid-step rules, that any run reaching `convert_pdfs` with uncached documents needs explicit permission for that run.

### D12. Licences

The step README records each item as a fact with its source and date:
- the Marker code licence (GPL-3.0-or-later per the 1.10.2 metadata, Apache-2.0 per the current repo: unresolved);
- the weights licence (modified OpenRAIL-M: $2M per the installed metadata, $5M per the current vendor text);
- the open question of whether published HTML is "Output";
- the maintainer's acceptance (non-commercial, revenue under €2M).

A Docling weights-licence check (layout, table and OCR models for 2.151.1) gates publishing any document with `converter: docling`. It does not gate the conversion runs.

### D13. Per-document converter options (`force_ocr`)

The last two large holds are converter-text defects, not missing pages:

- `emra-regional-spatial-and-economic-strategy`: the PDF draws each column as separate text runs. Marker's text path interleaves the columns and drops whole lines on 29 pages (e.g. p59 begins mid-paragraph). A five-page test with `force_ocr: true` recovered every line, in order.
- `connecting-ireland-rural-mobility-plan`: the text layer is Caesar+3 shifted (`/DFN RI ZHHNHQG` for `lack of weekend`), so the published HTML is unreadable on 24 pages. One page with `force_ocr: true` read correctly.

OCR is a converter-wide option, and the config hash is the third component of the cache key, so flipping `force_ocr` in `converters/marker/config.json` would invalidate all 40 cached conversions. `documents.yml` therefore gains `converter_options`, a per-document mapping merged over that converter's committed config. The merged file is written deterministically under the run's temp root and hashed instead of the committed file, so only the documents that set options get new cache entries. `output_format` and `page_range` are pipeline-managed and cannot be set per document.

`assemble_html` treats a `force_ocr` document as OCR'd on every page: `actual_ocr` is the whole page range, the per-page `ocr_pages` declarations and their cross-checks are skipped, and the recall guard does not apply (its text layer is not the text that is published). This is the existing rule for OCR pages, applied at document scale.

Rasterisation remains the fallback where OCR does not recover the loss: the CAP 2023 annex acronym tables and landscape p77, and three table pages whose last row or column sits in the page's bottom margin (`national-cycle` p744/p1055, `moving-together` p172 — OCR also truncates p172's row 27b).

## Risks / Trade-offs

- **[Coordinate mismatch between converter bbox and `detect_structure` y]** → Spike S1 checks it on cached outputs before any code. Unit tests use fixture pages with known heading positions, and `BoundaryUnmatched` makes residual misalignment visible, never silent.
- **[Marker drops or reorders text on unseen layouts; only 7 pages were hand-reviewed]** → The recall guard runs on every page of the corpus. Unpublishable-until-reviewed is the default, and the comparison report surfaces outliers.
- **[First conversion takes 3–25 h and may be interrupted]** → Per-document atomic cache, `--doc` scoping, one document at a time, a timeout per document, and resumption by simply re-running.
- **[Memory: 5.9 GB peak RSS on a 96-page doc; CAP 2023 is 284 pages]** → One worker at a time. Record peak RSS per document in `output.json`. If a document exceeds the timeout or the memory limit, use `page_range` chunking in the worker, merging chunks by page.
- **[Classifier thresholds overfit three test pages]** → Corpus-wide candidate report plus curator declaration. A wrong threshold costs review time, never a wrong page image.
- **[Breaking contract]** → Web-first release order. Holding `public/documents` at 1.x until the web seed accepts 2.0.0. Full rollback is a revert of the publish commit while the web accepts both majors.
- **[Undeclared OCR blocks many documents]** → The corpus run lists every `UndeclaredOcrPage`. If there are many, the curator declares them in one reviewed `documents.yml` commit. Marker's `disable_ocr` is not used, because the scanned CAP Q4 pages need it.
- **[Licence position changes]** → Revert to the previous 1.x Markdown solution (see Rollback). The per-document `converter: docling` switch remains in code, but this change does not prove it on the corpus: the full Docling run was ruled out of scope by the maintainer on 2026-12-01. Using it later needs a Docling conversion run first.
- **[Untuned converter settings on this machine]** → A pilot run (tasks 7.2) fixes Marker's device and batch sizes for the M4 / 24 GB machine before the corpus run, because the config hash is part of the cache key.
- **[Model download is about 4–5 GB of network traffic]** → One-off, into the store root, behind an explicit go-ahead.

## Migration Plan

1. **No-cost groundwork.** Spikes S1 and S2 on cached bake-off outputs. Maintainer review of Marker on cycle plan p. 4 and CAP Q4 p. 20 (gap 4) from existing outputs. Implement the steps with fixture-based tests.
2. **Approved 2026-12-01:** create the converter environments and download the Marker models onto `/Volumes/ext`.
3. **Approved 2026-12-01:** pilot run to choose Marker's device and batch sizes for the M4 / 24 GB machine. Commit the result to `config.json`.
4. **Approved once step 3 is committed:** Marker smoke run, then the full-corpus Marker conversion with the run bounded at `--to assemble_html` (never `publish_bundles`), plus the determinism re-run on one document. (The full-corpus Docling conversion is out of scope, maintainer decision 2026-12-01.)
5. Comparison report, graphic-page and OCR declarations, recall review, rule-1 verdicts and un-hold decisions. All of these are `documents.yml` or override commits, reviewed.
6. Contract doc 2.0.0. Wait for the web repo's 2.0.0 support.
7. **⚠ Ask first:** full-pipeline publish run, not scoped (scoped publishes are destructive). Review the `public/documents` diff. The maintainer merges.

**Rollback:**
- *Primary:* return to the previous solution. Revert the publish commit while the web still accepts 1.x. `assemble_sections` and the Markdown publish path are kept until a follow-up change removes them.
- *Per converter (not exercised in this change):* `converter: docling` per document or `converter_default: docling`. This needs a Docling conversion run first, since no Docling cache is built.

## Open Questions

- ~~Marker's device and batch sizes for the M4 / 24 GB machine.~~ **Resolved 2026-12-01 by the pilot (task 7.2): Marker defaults (torch auto → MPS; surya batch sizes unset), `workers = 1`.** `converters/marker/config.json` is unchanged, so the cache key is unchanged. Samples: `gda-cycle-network-plan-2022` (30 pp.), `climate-action-plan-2025-q4-progress-report` (24 pp., 17 image-only, OCR path), `climate-action-plan-2023` pp. 136–175 (40 pp.). "Same" = blocks (config keys dropped) and images hash-identical to `default`.

  | Config | cycle s/p | CAP Q4 s/p | CAP 2023 s/p | Max peak RSS | Swap growth | Same as default |
  |---|---|---|---|---|---|---|
  | default (MPS) | 3.32 | 20.56 | 2.57 | 5.09 GB | none | — |
  | default repeat | 3.55 | 20.70 | 2.77 | 4.91 GB | none | yes (3/3) |
  | MPS low (layout 2, det 4, rec 32, table 4) | 3.61 | 40.58 | 2.82 | 4.31 GB | none | no (0/3) |
  | MPS high (8 / 16 / 128 / 16) | 3.75 | 66.54 | 2.78 | 8.32 GB | 169k swapouts (CAP Q4) | no (1/3) |
  | CPU default | 9.36 | stopped after 37 min | — | 13.77 GB | none | no |

  The CPU low/high runs were not completed: CPU default was 2.8× slower than MPS on the easiest sample and not identical, so no CPU variant could be chosen. Batch sizes change the numerics (not identical) and were slower in every case. The default repeat is identical, so default output is deterministic.

  Concurrency (task 3.5 `--workers`, default config, the same 94 pages): 1 worker 696 s (486 pages/h, sum of the sequential runs); 2 workers 661 s (512 pages/h, sum of top-2 peaks 8.6 GB, min available memory 3.8 GB, no swap growth, all identical); 3 workers 685 s (494 pages/h, min available 2.0 GB, 391k swapouts, all identical). The GPU is the bottleneck: CPU use per worker stays low and concurrent workers slow each other down (the CAP Q4 run went from 493 s alone to 661 s with 2 workers). Two workers is +5%, within the 7% run-to-run variation of the default repeat, and left 3.8 GB available on samples whose peaks are below those expected for the 284-page document; `workers = 1` is chosen because swap growth during the corpus run would cost far more than the gain. `--workers 2` remains available.
- ~~The exact recall threshold and classifier thresholds.~~ **Resolved 2026-12-02 (task 8.2).** `recall_threshold` stays 0.95; the classifier thresholds are unchanged (the opt-in declaration path is the control). The recall **reference** gained one exclusion: text-layer spans inside a figure the converter kept as an image. With the 11 reviewed blank pages declared furniture, the corpus moved from 9 to 26 publishable documents and `TextLoss` from 469 to 110 pages. See D8 and `textloss-triage-2026-12-02.md`.
- Whether CAP 2023 p. 2 and p. 283 (current gaps) are furniture. This is settled during the held-document review.
