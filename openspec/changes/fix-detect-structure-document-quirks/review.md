# Review record — fix-detect-structure-document-quirks

## Measure of "good" (fixed before any detector change)

- Gold: 17 documents, all reviewed. Three were added by this change (task 0.1/0.2)
  and the before scores are in `steps/detect_structure/eval/RESULTS.md`
  ("fix-detect-structure-document-quirks — before").
- Gold scores chapters only. Section-level effects of the wrapped-title fix are
  measured by real-page fixture tests.
- Route parity and snapshot diffs show change, not correctness; 1.x is not a
  correct baseline (`ev-infrastructure-strategy` is wrong there too).

## Acceptance (task 0.4)

1. **No regression on gold.** No metric may drop on any of the 17 gold
   documents. "Metric" means boundary F1 (exact), page attribution and title
   accuracy, on the raw tree and post-override. Small movements of a
   fully-correct document below 1.00 are a regression, not noise.
2. **The target improves.** `ev-infrastructure-strategy` exact F1 0.56 must
   rise. The bogus `Infrastructure` chapter must not exist, and `Delivering
   Infrastructure` (p45) and `Implementation` (p58) must. **Amended 2026-12-03,
   maintainer decision:** 8/8 is not the bar, because the two residuals below
   are outside this change's scope. The bar is: bogus chapter gone, the six
   numbered chapters on their gold pages, F1 up, and every residual recorded.
   The appendix dividers and the front-matter grouping are named follow-ups.
   Gold stays at the 8 shaded rows (R2.4) rather than counting the front
   matter, so the raw score shows that gap honestly.
3. **Unexplained movement is a regression.** Any document whose tree changes
   and is not the target, or a document whose `detection_method` changes, must
   be explained in this file or reverted.
4. **Full suites stay green** (document pipeline, root, pyright), and `public/`
   stays untouched.

## Affected set (corrected 2026-12-03 by the before scores)

| Document | Method | Gold before | Expected effect |
|---|---|---|---|
| `ev-infrastructure-strategy` | toc | 0.56 | target: continuation page + wrapped joins |
| `code-of-practice-recreational-craft` | outline | no gold | one wrapped join (2.1.9) via the same code path |
| `moving-together-strategy` | outline | 1.00 | none expected (TOC page not used) |
| `national-roads-2040-final-report` | outline | 1.00 | none expected (TOC page not used) |
| `climate-action-plan-2024` | outline | 0.94 | none expected (TOC page not used) |

The last three were flagged by the continuation-page probe but are already
fully correct and do not use the TOC strategy. Any change to them, or to any
other document, needs an explanation here before it is kept.

## Per-document tree review (2026-12-03)

Detection over all 40 documents, diffed against the pre-change baseline. **One
document changed**: `ev-infrastructure-strategy` (35 → 62 nodes, `toc`).
`moving-together-strategy`, `national-roads-2040-final-report`,
`climate-action-plan-2024` and every other document are byte-identical to the
baseline (the first two keep their outline trees; CAP 2024 keeps its outline
tree). No `detection_method` changed. No override refers to a changed slug
(ev-infra has none).

Diagnostic counts moved for the three documents whose TOC now reads its second
page (`expected.json` refreshed): ev-infra 35 → 62 TOC nodes, moving-together
33 → 98 (match rate 0.971 → 0.980), CAP 2024 31 → 49 (0.966 → 0.978).

### `ev-infrastructure-strategy` (target)

Against gold (8 chapters): exact F1 0.56 → **0.63**, precision 0.50 → 0.55,
recall 0.62 → **0.75**, page attribution 51% → 63%, titles 80% → 100%.
Six chapters now sit on their gold pages; the bogus `Infrastructure` chapter is
gone; `TocEntryUnmatched` dropped from 12 to 3.

Residuals, none caused by this change and none fixed by it:
1. The two appendices are missing: their divider sets `APPENDIX`, the letter
   and the title as separate huge lines, so the TOC entry matches no single
   body line. This is the artwork-divider family already recorded for CAP 2023
   (`RE`, `EL`) and the 2025 annex (Marine).
2. The five front-matter rows printed at chapter indent are detected as
   chapters. The detector sees no shading (spans carry no fill), so it cannot
   apply R2.4. Gold excludes them by the maintainer's decision, so they remain
   precision errors until an override groups them.

The audit for `ev-infrastructure-strategy` produced these errors: `Climate
Action Plan` (matched only below the score floor), `Principle 2` and
`Principle 5` (titles not printed on their pages), and the two appendices.

## Findings and decisions (2026-12-03)

### In this change

**A heading printed with a column pipe** (`assemble_html/cut.py`). NIF prints
`1.1 | Introduction`; the cut matcher now reads the pipe as a space on both
sides. 51 of its 57 `BoundaryUnmatched` sections were this shape. No other
document's tree changes; a unit test covers it.

**A chapter number glued to an all-caps title** (`NUMBER_PREFIX_RE`). cop-fishing
prints `2CONSTRUCTION…`, `10NAVIGATION…`; without the split the chapter has no
number alias and vanishes. Corpus effect: only cop-fishing (135 → 140 nodes:
chapters 2, 4, 5 and 6 appear; chapter 3 stops binding to `3.2.1 Stability`).
No gold metric changes. The `(?=[A-Z]{4})` guard keeps `3D` and `2A` out.

### Measured but left out (each needs its own change)

| Finding | Where | Effect | Why out |
|---|---|---|---|
| Contents title loop swallows the row below (rule A) | `_parse_toc_page` separate-number loop | cop-fishing would gain chapters 10, 11 and 5 annexes (140 → 158); CAP 2023 TOC entries 129 → 246 | CAP 2023 gold drops 0.96 → 0.94 (recall −0.04): the fuller TOC exposes duplicate titles (`Adaptation` is a section in ch 15 and chapter 22), and the number-aware match (D1) does not restore it |
| Number-aware occurrence match (D1) | `from_toc` | measured on 6 documents; does not fix CAP 2023 | not worth the surface without A |
| `Section N:` chapter label (NIF) | `_CHAPTER_LABEL_RE` | NIF's 6 missing chapters return; every NIF section route changes | changes all NIF routes; needs its own diff and parity run |
| Repeated titles bind by title only | `from_toc` | 15 silent drops in cop-fishing (`General`, `Part A` 4.1/5.1) | needs D1, which is out |
| Side-by-side headings silently skipped | `from_toc` `if key in used: continue` | 3 NIF sections dropped with no error | at minimum should log; changes error counts only |
| Two-column ordering by page+y, not column | `assemble_html/cut.py:92,101` | 6 cop-rec bodies in the wrong section; divider pictures leak | moves text in any multi-column document; needs corpus measurement |
| Empty heading-only sections not written | `assemble_html/process.py:244` | 12 cop-rec + 9 cop-fishing section routes | **publish blocker for 9.2**; its own change, decided separately |
| Wrong-page outline bookmarks | `resolve_outline_positions` (previous page only) | 3 cop-rec entries (2.4 is 2 pages early, ~2,000 words) | document-specific `override.json` entries are the low-risk route |
| Missing bookmarks (14 numbered entries) | outline | cop-rec pages 1–38 front-matter lump, appendices inside 11.11 | larger outline work; separate |
