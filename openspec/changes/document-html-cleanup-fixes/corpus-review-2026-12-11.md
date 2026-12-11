# Corpus review — candidate 3.1.0 vs published 3.0.0 (task 8.1)

Full report: `corpus-comparison-2026-12-11.md` (candidate scratch bundles built
from this branch's code + inputs vs the committed 3.0.0 `public/documents`).
Reviewed 2026-12-11.

## Headline verification

- 49/49 documents: candidate publishable or held exactly as published
  (2 held: climate-action-plan-2023, climate-action-plan-2023-annex-of-actions).
- Slug sets: **unchanged for all 49** (see structure note below).
- `ImageLoss`: 0 unaccepted, 0 stale acceptances; 37 accepted pages
  (16 pre-existing + 21 new from per-image matching, classified in
  `graphic-evaluation.md`).
- Escaped allowlist markup in published `full.html` files: 27 -> 0.
  Spot-check: national-cycle-network-plan p117 now reads
  `<sup>9</sup> As capture via market research…`; CAP2024/EMRA figure alts
  unwrap to plain `…Projections112` / `…routes51`.
- HTML cleanup totals (candidate vs 3.0.0):
  empty_paragraphs 753 (was 758), empty_tables 18 (18),
  empty_list_items 92 (new), empty_lists 25 (new), empty_figures 0,
  escaped_markup_repairs 177 (was 154; +23 = exactly the split-shape count
  from the converter-cache search), captions_bound 349 (349).

## Caption amendment finding

The separator-only caption rule (design D4 as first written) unbound 49
genuine captions in CAP progress reports (296 -> 247), all of the shape
"Table 1 Delivery by Department on Q1 2025 actions". Audit of all 296
published captions: 244 separator-led, 52 space-titled, none prose-led.
D4 was amended accordingly (short title <= 25 words, first word not a
prose opener) — strictly tighter than 3.0.0, and the candidate restores
296 captions exactly. See design.md D4 amendment.

## Structure / slug incident (resolved, no opt-in needed)

The first candidate build reused the main checkout's `detect_structure`
output (regenerated 2026-12-11 17:25 by parallel work on another branch,
whose detect code stamps `start_y`), producing +9 sections for
cycle-design-manual-2026. Discarded: this branch's detect code (regenerated
in the worktree) reproduces the published 183-section structure exactly
(identical total word count in the discarded candidate, additions only —
recorded here because the slug guard exists for this case; a future landing
of the start_y detect change will need the same evidence + `--allow-slug-changes`).

## Graphic pages

Three declarations applied and verified in candidate bundles
(`assets/p{067,011,013}-g01.webp` present, figures render with long
descriptions): code-of-practice-recreational-craft p67,
permeability-best-practice-guide-2015 p11,
tii-sustainability-implementation-plan-2026 p13.
Figure counts change by -1 on those docs (rasterised page replaces one
extracted figure); section counts unchanged.

## Spot-checks against PDFs/source

- NCN p117 footnote, EV p31 footnotes, SMP footnote: split-sup fixtures
  repaired to real elements (unit tests use the verbatim cache shapes).
- CAP2024 p68 / NIFTI p22/p56 / TII p9: verdicts in `graphic-evaluation.md`
  (keep accepted; mixed pages, complete text).
- cycle-design-manual slice-tile pages: placements are vertical tiles of
  wide photos; converter pictures publish the same imagery cropped.

## html-validate

With `pipelines/document_pipeline/.htmlvalidate.json`, the pre-republication
corpus shows only the 14 graphic-figure `element-permitted-order` errors
(fixed by the `_graphic_figure` child reorder; lands with republication).
Full-corpus run takes ~3.4 s (see `html-validate-timing.md`).
