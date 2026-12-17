# Curator declarations — pilot on two documents (2026-12-02)

Task 8.3, pilot batch. Two documents were declared by hand and re-run from cache
(no conversion): `assemble_html` only, `--force`, then `publish_bundles --force`
into a scratch `--public-root`.

## Approved

| Document | `ocr_pages` | `accepted_text_loss` |
|---|---|---|
| `climate-action-plan-2024-q3-q4-progress-report` | 1, 2, 14, 17, 20, 23, 26, 29, 32, 37 | p12 — only the photo caption is lost (photo kept as an image) |
| `code-of-practice-fishing-vessels-under-15m` | 3, 4, 5, 6, 7, 23, 60, 70, 72 | p62 — only the `Fig. 1` label is lost (diagram kept as an image) |

## Result

- Both documents are now `publishable: true`; `assemble_html` errors fell 1482 → 1463
  (the 19 undeclared OCR pages plus the two accepted pages).
- No `StaleAcceptedTextLoss`, no `DeclaredOcrPageNotOcred`.
- Both bundles build: 2 of 40 written, `index.json` lists 2 published / 38 failed.
- Remaining corpus blockers: `TextLoss` 621 pages, `UndeclaredOcrPage` 423 pages,
  `BoundaryUnmatched` 362, `EmptySection` 44, `CoverageGap` 13.

## Finding: Marker's OCR flag does not mean "this page is a scan"

Reading the flagged pages showed the flag is unreliable on this converter:

| Page | What the page is | Text layer | Marker `ocr` flag |
|---|---|---:|---|
| fishing p5 | typeset contents page, no images, no vector drawing | 217 words | **all 3 blocks OCR'd** |
| fishing p62 | scanned nomogram diagram | 48 words | **not flagged** |

Corpus-wide, of the 423 undeclared OCR pages, the PDF text layer holds:

| Text layer on the flagged page | Pages |
|---|---:|
| 0–5 words (real scan) | 72 |
| 6–50 words (sparse) | 21 |
| 51–150 words (mixed) | 55 |
| **>150 words (typed page)** | **275** |

So roughly two-thirds of the "undeclared OCR" pages are typeset pages on which Marker ran its
recogniser anyway. Marker appears to use its own recognition for line detection/recognition on
most pages, so `from_ocr` records "the converter used OCR here", not "this page needed OCR".

Declaring all 423 pages would therefore publish a converter artefact as a curation fact, and
would make `ocr_pages` mean something different in this corpus than it means for Docling. The
alternative is to narrow the rule: require a declaration only where the page has little or no
text layer (the 72 + 21 = 93 pages), and treat OCR on a page with a full text layer as expected
converter behaviour. That is a change to `assemble_html`'s rule, so it needs a maintainer
decision and a spec delta before it is implemented.

No decision is recorded here yet; the two pilot documents stay declared either way.

## Batch 2 — near-miss acceptances (2026-12-02)

The seven documents blocked on one or two pages were reviewed. Ten pages were accepted as
text loss and one blank page was declared as furniture:

| Document | Page | Decision |
|---|---|---|
| `climate-action-plan-2023-q3-progress-report` | 20 | accept — chart axis/source labels |
| `climate-action-plan-2023-q4-progress-report` | 23 | accept — chart axis/source labels |
| `sustainable-mobility-policy-action-plan-2022-2025` | 1 | accept — cover artwork |
| `sustainable-mobility-policy-action-plan-2026-2030` | 1, 41 | accept cover; 41 declared furniture (blank page) |
| `sustainable-mobility-policy-year-one-progress-report` | 1, 6 | accept — cover, infographic labels |
| `sustainable-mobility-policy-year-two-progress-report` | 1, 6 | accept — cover, Figure 1 labels |
| `sustainable-mobility-policy-year-three-progress-report` | 1, 8 | accept — cover, Figure 1 labels |

Result: **9 of 40 publishable** (was 2). No stale overrides.

### The glossary page: rasterised

`sustainable-mobility-policy-action-plan-2022-2025` p22 (printed p. 20) is the abbreviations
glossary. Marker's `Table` block contains only the definitions — the acronym column (`AGS`,
`AVL`, `BCNR`, …) is absent from the converter output, so the published HTML showed
"An Garda Síochána" with no "AGS". This is converter loss, not a cutting or recall artefact.

**Maintainer decision 2026-12-02: keep the content, rasterise the page.** It is declared under
`graphic_pages: [22]`, so `rasterise_graphic_pages` renders `p022-g01.webp` and `assemble_html`
replaces the page's blocks with that image. The glossary is complete but not selectable text;
recovering the acronym column needs a converter/table fix, which is not in this change.


## Batch 3 — recall refinement, threshold and blank pages (2026-12-02)

Context and full evidence: `textloss-triage-2026-12-02.md` (+ `.json`, re-derived
by `textloss_triage.py`). The maintainer was shown the 481-page triage and ruled on
each item below in this session.

### Decisions

1. **Recall refinement — approved.** The recall reference excludes text-layer spans
   whose centre lies inside a converter block that was kept as an image. Those words
   are visible in the published figure, not lost. Tables, lists and text blocks keep
   the old behaviour, so a dropped table or paragraph still fails. Implemented in
   `steps/assemble_html/process.py`; spec delta in `specs/document-bundles/spec.md`
   ("Text recall guard" + "Converter keeps labelled chart text as a figure"); README
   note; tests in `tests/test_assemble_html_process.py`
   (`test_text_inside_a_kept_figure_is_not_loss`, positive and negative).
2. **`recall_threshold` — stays 0.95.** The pages at 0.90–0.95 are near-misses for
   individual review; 0.90 would silently publish pages missing up to a tenth of
   their words. Classifier thresholds unchanged.
3. **`furniture_pages` — 11 blank/divider pages approved:**
   `climate-action-plan-2024` p363, p401; `climate-action-plan-2024-annex-of-actions`
   p15, p38; `gda-transport-strategy-2022-2042` p5; `national-ports-policy` p8, p14,
   p56, p57, p58; `ndp-sectoral-investment-plan-for-transport` p39. Each entry now
   carries its reason in `override.json`; the step accepts `{"page", "reason"}`
   objects as well as bare page numbers.
4. **Remaining pages — batch review the near-misses, hold the rest.** The pages at
   0.90–0.95 are rendered with their missing text boxed in
   `.cache/document_pipeline/review/2026-12-02-near-miss/index.html` (local, built by `render_textloss_review.py`) (42 pages, 8 documents). Documents whose
   losses are severe (`emra…`, `connecting-ireland…`, the shattered tables in the
   2023 annex) stay held.

### Result

- `TextLoss` 469 → 110 pages; `CoverageGap` 12 → 1 (`climate-action-plan-2023-annex-of-actions`
  p77, real content misclassified by Marker); publishable documents 9 → 26,
  no regression.
- All 12 earlier `accepted_text_loss` entries became `StaleAcceptedTextLoss` and were
  removed: the refinement now covers them. The docs affected were the two 2023
  quarterly reports, CAP 2024 Q3–Q4, fishing, SMP 2022–2025, SMP 2026–2030 and the
  three SMP year reports. No text-loss acceptance remains.
- Still blocked (14): `climate-action-plan-2023-annex-of-actions`, `climate-action-plan-2024`,
  `climate-action-plan-2024-annex-of-actions`, `climate-action-plan-2025-annex-of-actions`,
  `code-of-practice-recreational-craft`, `connecting-ireland-rural-mobility-plan`,
  `cycleconnects-summary-report`, `emra-regional-spatial-and-economic-strategy`,
  `ev-infrastructure-strategy`, `gda-transport-strategy-2022-2042`,
  `moving-together-strategy`, `national-cycle-network-plan`,
  `national-roads-2040-final-report`, `sustainable-mobility-policy`.

## Batch 4 — near-miss acceptances (2026-12-02)

The maintainer reviewed the 42 pages at recall 0.90–0.95 on the rendered worksheet
(`render_textloss_review.py`; missing spans boxed) and **approved all 42**. Each is
recorded in `assemble_html/override.json` under `accepted_text_loss` with its recall
and the missing words in the reason.

| Document | Pages accepted |
|---|---:|
| `climate-action-plan-2023-annex-of-actions` | 1 (p4) |
| `climate-action-plan-2024` | 3 (p64, p365, p413) |
| `climate-action-plan-2025-annex-of-actions` | 1 (p4) |
| `code-of-practice-recreational-craft` | 3 (p28, p31, p242) |
| `cycleconnects-summary-report` | 1 (p2) |
| `emra-regional-spatial-and-economic-strategy` | 30 |
| `national-cycle-network-plan` | 2 (p535, p1099) |
| `sustainable-mobility-policy` | 1 (p64) |

Result after the cached re-run: **30 of 40 publishable** (was 26), 68 unaccepted
`TextLoss` pages in 10 documents, `CoverageGap` 1, no stale overrides. The four
documents this unblocked are `climate-action-plan-2024`,
`climate-action-plan-2025-annex-of-actions`, `cycleconnects-summary-report` and
`sustainable-mobility-policy`.

Still held: `emra-regional-spatial-and-economic-strategy` (29),
`connecting-ireland-rural-mobility-plan` (24, obfuscated text layer),
`climate-action-plan-2023-annex-of-actions` (4 + p77 coverage gap),
`national-cycle-network-plan` (3), `climate-action-plan-2024-annex-of-actions` (2),
`moving-together-strategy` (2), `code-of-practice-recreational-craft` (1),
`ev-infrastructure-strategy` (1), `gda-transport-strategy-2022-2042` (1),
`national-roads-2040-final-report` (1).

## Batch 5 — small-document blockers (2026-12-02)

The seven held documents with one to three flagged pages were rendered for review
(`render_textloss_review.py`, red boxes now mark spans whose whole text is absent
from the published page). Verdicts, with the actual gap for each page:

### Rasterised (declared `graphic_pages`, page kept as an image + text-layer long description)

| Document | Page | Why |
|---|---:|---|
| `climate-action-plan-2024-annex-of-actions` | 6 | glossary: the 17 right-column acronyms (GEAG…KPI) were dropped while their definitions were kept; an image keeps the mapping |
| `code-of-practice-recreational-craft` | 168 | the published text is mojibake (`ǀĞƌLJ…`); the page image is correct. The long description still carries the garbled text layer — OCR is the follow-up |
| `ev-infrastructure-strategy` | 79 | journey infographic: the "Considerations" panel (three questions) was not carried into any block |
| `gda-transport-strategy-2022-2042` | 146 | Figure 12.6 map: 326 vector drawings were not published, only 55 label words; the page was already a classifier candidate |
| `national-roads-2040-final-report` | 3 | table of contents: all 34 entry titles were lost; the published table was a column of numbers |

### Accepted (`accepted_text_loss`)

| Document | Page | What is absent |
|---|---:|---|
| `climate-action-plan-2024-annex-of-actions` | 1 | cover subtitle "Annex of Actions" (title published) |
| `moving-together-strategy` | 27 | the printed page number "27" only |
| `national-cycle-network-plan` | 290 | the "Prepared for: Transport Infrastructure Ireland" credit only |

### Held (table defects, not accepted)

`moving-together-strategy` p172 (action row 27b and its cells) and
`national-cycle-network-plan` p744 (designated-site table rows) and p1055 (the
"Consideration of potential impacts" column paragraph).

### Result

- Publishable **35 / 40** (was 30). `TextLoss` 105 logged, 60 unaccepted in five
  documents: `emra…` 29, `connecting-ireland…` 24, CAP 2023 annex 4, and the two
  held documents above (1 + 2).
- `CoverageGap` 1 (CAP 2023 annex p77). No stale overrides.
- `detect_graphic_pages` logs 5 `GraphicPageNotCandidate` (expected: the
  declarations are reviewed pages the vector-only classifier did not flag) and
  87 `UndeclaredGraphicPage` (candidates left undeclared by design).
- `documents.yml` carries the five `graphic_pages` declarations; the documents
  validation suite passes (106 tests).

## Batch 6 — the last 60 pages: forced OCR and table rasterisation (2026-12-02)

Two converter defects remained, and neither could be fixed by acceptance.

### Forced OCR (per-document `converter_options`)

The maintainer approved converting two documents with every page OCR'd, after
single-page diagnostics on each (`force_ocr: true`, scratch output, existing
models, no download):

| Document | Pages | Defect and evidence |
|---|---:|---|
| `emra-regional-spatial-and-economic-strategy` | 244 | Marker's PDF-text path interleaves the two columns and drops lines. Measured against the text layer with figure text and running heads excluded: **101 of 244 pages lose 10+ words** (44 lose 30+), so the 29 flagged pages were only those over the 30-missing-word floor. A five-page OCR test recovered every line intact. |
| `connecting-ireland-rural-mobility-plan` | 128 | The text layer is Caesar +3 shifted on pp. 3–24 (`/DFN RI ZHHNHQG`); the published HTML reproduced the garble. An OCR test on p16 read "Lack of weekend…" correctly. |

The option is per document and its merged config is hashed (design D13); the
other 38 cached conversions were reused. Both documents publish text from the
recogniser, and every page is recorded in `ocr_pages`. `assemble_html` does not
apply the text-recall guard to OCR pages (existing rule, applied at document
scale): the garbled text layer is not the text that is published, so a recall
comparison would be meaningless.

### Rasterised (`graphic_pages`)

Pages where OCR does not recover the content:

| Document | Pages | Why |
|---|---|---|
| `climate-action-plan-2023-annex-of-actions` | 3, 5, 6, 7 | acronym tables arrive as per-glyph runs; p3 is the guide/TOC |
| `climate-action-plan-2023-annex-of-actions` | 77 | landscape action page returned entirely as `PageHeader` (the document's only real `CoverageGap`) |
| `national-cycle-network-plan` | 744, 1055 | table rows and a column paragraph sitting in the page margin |
| `moving-together-strategy` | 172 | action row 27b in the bottom margin; the OCR test also truncated it |

### Overrides removed

The 30 near-miss `accepted_text_loss` entries recorded for `emra…` in batch 4
(pp. 39, 51, 65, 73, 77, 79, 81, 83, 85, 87, 89, 92, 106, 107, 115, 136, 137,
141, 143, 148, 154, 155, 179, 181, 193, 194, 196, 203, 212, 227) became
`StaleAcceptedTextLoss` because OCR pages are not recall-checked. They were
removed: the OCR conversion supersedes the acceptances and restores the text
that was being accepted as lost.

### Result

- **40 / 40 publishable.** `TextLoss` 15, all accepted in `override.json` with
  reasons; **0 unaccepted**; no `CoverageGap`, no stale override.
- `BoundaryUnmatched` 362 and `EmptySection` 44 remain non-blocking.
- `detect_graphic_pages` still logs `GraphicPageNotCandidate` for the
  curator-declared pages the vector classifier did not flag and
  `UndeclaredGraphicPage` for candidates left undeclared by design.

### Known limitations recorded

- `code-of-practice-recreational-craft` p168 is rasterised but its long
  description still carries the mojibake text layer (it was declared before the
  forced-OCR option existed). A future OCR pass on that document would fix it.
- OCR text is not machine-verified against the text layer (the recall guard is
  skipped by design). It was spot-checked on emra p59, p97 and
  connecting-ireland p16.
