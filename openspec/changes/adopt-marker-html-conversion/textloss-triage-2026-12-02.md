# Text-loss triage — 2026-12-02

Task 8.2 and 8.3 evidence. Read-only analysis of the corpus run in
`corpus-run-2026-12-02.md`; nothing below comes from a conversion. The
`comparison-2026-12-02.md` report predates the OCR-declaration rule and is
stale for error counts; this file supersedes its error table.

## State verified at the start of this session

| Item | Value |
|---|---|
| Documents converted | 40 / 40 (Marker 1.10.2, cache `.cache/document_pipeline/conversions`) |
| `assemble_html` publishable | 9 / 40 |
| `TextLoss` pages | 481 |
| `BoundaryUnmatched` / `EmptySection` | 362 / 44 (non-blocking) |
| `CoverageGap` pages | 12 in 6 documents |
| `UndeclaredOcrPage` | 0 (the `ocr_declaration_min_words: 50` rule is in force) |
| Accepted in `override.json` | 12 `accepted_text_loss`, 1 `furniture_pages`, 2 `accepted_ocr_pages` |

These match the handoff. The error file is
`pipelines/document_pipeline/steps/assemble_html/errors.json` (11:08, 2026-12-02).

## Method

`textloss_triage.py` (this directory) re-derives each flagged page's recall from
the PDF text layer and the built section HTML, then attributes every missing
word occurrence to the span it came from:

- **figure** — the span's centre is inside a converter block that carries an
  image (`Figure`, `Picture`, `FigureGroup`, …). That text is in the published
  image; it is not selectable.
- **table** — inside a `Table`/`TableGroup` block;
- **prose** — anywhere else, i.e. text the converter did not carry over.

Garble is detected independently: a page is *source-garbled* when its text
layer is a Caesar +3 shift of ordinary English (checked against a vocabulary
built from clean pages of this corpus) or carries Latin Extended characters
that Irish/English text does not use. Attribution by multiset is approximate
to ±a few words per page; the counts below are stable at that resolution.

## The 481 pages by cause

| Cause | Pages |
|---|---:|
| Missing words are only inside kept figures | 168 |
| Missing words are ≥50% inside figures (rest prose) | 128 |
| Converter loss (prose, tables, TOC, emptied lists) | 161 |
| Source text layer obfuscated (Caesar/mojibake) | 11 |
| Classifier candidate (whole page is a vector graphic) | 1 |
| Already accepted in `override.json` | 12 |

The first two rows are not cutting failures. The page's graphic was kept as an
image and its labels are inside that image; `TextLoss` is counting text that is
visible but not selectable. Examples: `climate-action-plan-2024` p65 (a
top-third `FigureGroup` holding an infographic; 335 of 501 words inside it),
`gda-cycle-network-plan-2022` p13 (a map; 132 place-name labels),
`all-island-strategic-rail-review-final-report` p13 (full-page artwork).

## Proposed recall refinement

> The recall reference excludes text-layer spans whose centre lies inside a
> converter block that was kept as an image. Those words are present in the
> published figure; they are not loss. Tables, lists and text blocks are
> unchanged, so a dropped table or paragraph still fails.

This is the same kind of deterministic exclusion as the running-head rule
already adopted, and it needs the same treatment: a spec delta in
`specs/document-bundles/spec.md`, a README note, and tests (a figure covering a
text-layer span passes; a dropped table does not).

Measured after implementation and a cached re-run:

| Metric | Before | After refinement | Final (batch 6) |
|---|---:|---:|---:|
| Pages logged as `TextLoss` (unaccepted) | 469 | 60 | **0** |
| Publishable documents | 9 | 35 | **40 / 40** |

On 2026-12-02 the maintainer then accepted the 42 pages that remained at recall
0.90–0.95 (30 publishable, 68 unaccepted), and in the small-document batch had
five pages rasterised and three cover/credit pages accepted (35 publishable,
60 unaccepted in 5 documents).

The final batch (below) closed the last 60 pages: two documents were reconverted
with forced OCR and eight pages were rasterised. The cached re-run leaves
**0 unaccepted `TextLoss`** and **40 / 40 documents publishable**; the 15
remaining `TextLoss` entries are all accepted in `override.json` with reasons.

The re-run cleared more than the read-only simulation predicted: the
simulation kept figure words in the denominator, while the implementation
removes the whole figure span from both sides of the ratio, which is the
correct comparison. The 12 earlier `accepted_text_loss` entries all became
`StaleAcceptedTextLoss` (the pages now pass) and were removed; the near-miss and
small-document batches are now the only text-loss acceptances.

The seventeen documents that the rule alone made publishable are: `all-island-strategic-rail-review-final-report`,
`climate-action-plan-2023`, `climate-action-plan-2023-q1-progress-report`,
`climate-action-plan-2023-q2-progress-report`, `climate-action-plan-2024-q1-q2-progress-report`,
`climate-action-plan-2025`, `climate-action-plan-2025-q1-progress-report`,
`climate-action-plan-2025-q2-q3-progress-report`, `climate-action-plan-2025-q4-progress-report`,
`climate-action-plan-2026-q1-q2-legacy-progress-report`, `gda-cycle-network-plan-2022`,
`national-investment-framework-for-transport-in-ireland`, `national-ports-policy`,
`ndp-sectoral-investment-plan-for-transport`, `nta-statement-of-strategy-2026-2030`,
`sustainable-mobility-policy-action-plan-2022-2025-final-progress-report`,
`tii-sustainability-implementation-plan-2026`. `national-ports-policy` and
`ndp-sectoral-investment-plan-for-transport` needed the blank-page declarations
as well as the recall rule. The 42 near-miss acceptances then added four more:
`climate-action-plan-2024`, `climate-action-plan-2025-annex-of-actions`,
`cycleconnects-summary-report` and `sustainable-mobility-policy`.

No currently publishable document regresses: the rule only removes words from
the reference. The one remaining `CoverageGap` that is real content
(`climate-action-plan-2023-annex-of-actions` p77) is unaffected.

## Threshold evidence

Remaining pages by post-refinement recall:

| Post-refinement recall | Pages |
|---|---:|
| 0.90–0.95 | 92 |
| 0.80–0.90 | 62 |
| 0.50–0.80 | 14 |
| below 0.50 | 14 |

What a different threshold would have published in the pre-implementation
simulation (kept as the evidence for the 0.95 decision; not re-derived after the
rule changed the recall values):

| `recall_threshold` | Publishable documents | Pages still logged |
|---|---:|---:|
| 0.95 | 15 | 182 |
| 0.90 | 23 | 90 |
| 0.85 | 25 | 49 |
| 0.80 | 29 | 28 |

Recommendation: keep 0.95. A 0.90 threshold would silently publish pages
missing up to a tenth of their words — in this corpus that is usually a whole
sentence or a table row — and the 92 pages that sit at 0.90–0.95 are exactly
the ones a reviewer can clear in a batch. If a lower threshold is preferred,
the lost words should still be logged at the lower value rather than dropped
from the error stream.

## Final batch — the last 60 pages (2026-12-02)

Two different defects were left. Neither was an acceptance decision, so both
were fixed at the converter or page level.

### Forced OCR for converter-text defects

| Document | Pages | Defect | Decision |
|---|---:|---|---|
| `emra-regional-spatial-and-economic-strategy` | 244 | Marker's PDF-text path interleaves the two columns; 101 of 244 pages lose 10+ words of body text (44 lose 30+), so the 29 flagged pages were only those over the 30-missing-word floor | `converter_options: {force_ocr: true}`; every page is OCR'd and recorded as an OCR page |
| `connecting-ireland-rural-mobility-plan` | 128 | Caesar +3 shifted text layer on pp. 3–24; published text was unreadable and recall could not judge it | same, after confirming OCR reads the page image correctly |

The option is per document (design D13) and its merged config is hashed, so the
other 38 cached conversions did not move. Both documents now publish text from
the recogniser; recall does not apply to OCR pages by design.

### Rasterised pages

`graphic_pages` declarations for the pages OCR cannot repair: CAP 2023 annex
pp. 3, 5, 6, 7 (shattered acronym tables) and p77 (landscape action page that
Marker classified entirely as `PageHeader`); `national-cycle-network-plan`
pp. 744 and 1055 (table rows and a column at the page margin); and
`moving-together-strategy` p172 (action row 27b, which OCR also truncates).
Each becomes a page image plus its full text layer as the long description.

### Result

- **40 / 40 publishable.** `TextLoss` 15, all accepted with reasons; no
  unaccepted `TextLoss`, `CoverageGap` or stale override.
- `BoundaryUnmatched` 362 and `EmptySection` 44 remain non-blocking, as before.
- The 30 near-miss acceptances recorded for `emra…` became
  `StaleAcceptedTextLoss` after OCR (those pages are no longer recall-checked)
  and were removed; the OCR conversion supersedes them.

## Systemic converter defects found while triaging

These are not fixed by declarations; each is evidence for the decision on the
remaining 182 pages.

1. **`TableOfContents` blocks lose their entries.** Marker emits a table of
   page numbers with the chapter titles absent. 77 pages corpus-wide carry a
   TOC block; seven are still flagged. Examples: `national-roads-2040-final-report`
   p3 (recall 0.16), `emra-regional-spatial-and-economic-strategy` p2–p3,
   `connecting-ireland-rural-mobility-plan` p3, `cycleconnects-summary-report` p2.
2. **Two-column lists are emptied.** `emra-regional-spatial-and-economic-strategy`
   p23 and p212 have `<li></li>` items with the text gone from Marker's output
   (not from our cutting). 27 pages corpus-wide have emptied list items.
3. **Table cells are shattered.** `climate-action-plan-2023-annex-of-actions`
   pp. 5–7 are tables whose cells arrive as per-glyph runs (`M<br>aR<br>EI` for
   `MaREI`); recall is 0.03–0.07. p3 and p4 are the same defect, milder.
4. **A content page classified entirely as `PageHeader`.**
   `climate-action-plan-2023-annex-of-actions` p77 has 428 words and four
   drawings; Marker returned two `PageHeader` blocks and nothing else. That is
   the document's only `CoverageGap` that is not a blank page.
5. **Obfuscated source text layers.** `connecting-ireland-rural-mobility-plan`
   has a Caesar +3 shifted text layer on 17+ pages (`ZHHNHQG` for `weekend`);
   Marker's output is the same garble, so the published text is unreadable and
   recall cannot judge it. `code-of-practice-recreational-craft` p168 is
   mojibake (`ƌĞƋƵŝƌĞĚ`). OCR of the page image is the only fix; the current
   config has `force_ocr: false` for all documents.
6. **Covers lose their title text.** `ndp-sectoral-investment-plan-for-transport`
   p1 (recall 0.54) and `nta-statement-of-strategy-2026-2030` p1 (0.29) — the
   cover artwork is kept but the title on it is not in the text output.

## `CoverageGap` pages

| Document | Page | Text-layer words | Verdict needed |
|---|---:|---:|---|
| `climate-action-plan-2023-annex-of-actions` | 77 | 428 | real content — converter failure |
| `climate-action-plan-2024` | 363 | 5 | blank or divider — `furniture_pages` |
| `climate-action-plan-2024` | 401 | 5 | blank or divider — `furniture_pages` |
| `climate-action-plan-2024-annex-of-actions` | 15 | 19 | blank or divider — `furniture_pages` |
| `climate-action-plan-2024-annex-of-actions` | 38 | 11 | blank or divider — `furniture_pages` |
| `gda-transport-strategy-2022-2042` | 5 | 10 | blank or divider — `furniture_pages` |
| `national-ports-policy` | 8 | 1 | blank or divider — `furniture_pages` |
| `national-ports-policy` | 14 | 1 | blank or divider — `furniture_pages` |
| `national-ports-policy` | 56 | 1 | blank or divider — `furniture_pages` |
| `national-ports-policy` | 57 | 1 | blank or divider — `furniture_pages` |
| `national-ports-policy` | 58 | 1 | blank or divider — `furniture_pages` |
| `ndp-sectoral-investment-plan-for-transport` | 39 | 5 | blank or divider — `furniture_pages` |

Declaring the eleven blank/divider pages as `furniture_pages` unblocks
`national-ports-policy` on its own (it has no other blocker after the
refinement). The design's D10 already recorded p94–p95 of the 2025 annex as
furniture/back cover; those pages are no longer flagged by this run.

## Decisions (all resolved)

1. **Recall refinement** — approved: text inside a kept figure block is excluded
   from both sides of the ratio. Implemented with spec delta and tests.
2. **Threshold** — `0.95` kept; classifier thresholds unchanged.
3. **The remaining pages** — closed without a Docling run: forced OCR for the
   two converter-text documents, rasterisation for the eight pages OCR could
   not repair. Docling remains the rollback option, not this change's path.
4. **`furniture_pages`** — the eleven blank/divider pages approved, each with a
   reason.
5. **CAP 2023 annex p77** — resolved by rasterisation; the document publishes.

