# Detector-change results log

One entry per measured detector change, newest last. The protocol is in
`openspec/changes/improve-chapter-split-accuracy/design.md` (D0):

1. Implement the rule with unit tests.
2. Run `score.py --baseline eval/baseline.json` and paste the summaries and the per-document diff below.
   Give a reason for every per-document regression.
3. Run `compare.py` over all 40 documents and record detection-method changes, `InvalidStructure`
   count changes and orphaned overrides for the documents without gold.
4. Write the entry, **then** refresh the baseline (`--refresh-baseline`) and commit.

A step that improves no targeted document, or causes a regression it cannot explain, is reverted,
not tuned. The held-out summary is printed every time but is never a design input.

Run from `pipelines/document_pipeline`:

```bash
PYTHONPATH=".:../../src" python steps/detect_structure/eval/score.py
PYTHONPATH=".:../../src" python steps/detect_structure/eval/compare.py
```

## Entry template

### <step id> — <short name>

- **Change:** <what the rule does, one line>
- **Commit:** <sha measured at>
- **Kind:** detector change | measurement correction

| Summary | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before | | | | | |
| tuning, after | | | | | |
| held out, before | | | | | |
| held out, after | | | | | |
| all, before | | | | | |
| all, after | | | | | |

**Per-document changes** (from the baseline diff):

| Document | Metric | Before | After | Reason (required for every regression) |
|---|---|---:|---:|---|

**Documents without gold (`compare.py`, 30 documents):**

- Detection-method changes: <slug: old -> new, or none>
- `InvalidStructure` count: <before -> after>
- Slug changes / orphaned overrides: <list, or none>

**Notes:** <anything a reader needs to interpret the numbers>

---

## Entries

### 1.4 — Starting baseline (held-out gold added)

- **Change:** none to the detector. Four held-out gold documents added (`ev-infrastructure-strategy` and `sustainable-mobility-policy-action-plan-2022-2025` were tried and registered in `no_toc.json`: malformed contents listing, and no contents page).
- **Commit:** 83214cab
- **Kind:** measurement (baseline extended)

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning | 10 | 2 | 0.47 | 0.34 | 0.83 |
| held out | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all | 14 | 3 | 0.51 | 0.42 | 0.87 |

Held-out documents: `climate-action-plan-2023-annex-of-actions`, `climate-action-plan-2025`, `national-ports-policy`, `nta-statement-of-strategy-2026-2030`.
Tuning numbers are unchanged from the pre-held-out snapshot baseline. The held-out gold was committed before the detector was scored against it. Gold pages were verified against each chapter's opener page in the text layer (divider pages recorded, per `GUIDELINE.md`).

### D1 — One detection entry point (**measurement correction**, not a detector gain)

- **Change:** `detect_document_structure` in `process.py` wraps `filter_outline`, `resolve_outline_positions` and the cascade; `process()` and `score.detect_document` both call it. Before, the eval called `detect_structure()` directly and scored a tree production never writes. Production output is unchanged (the existing tests pass unchanged and a new test asserts `process()` and the eval produce identical trees).
- **Commit:** see git log (`feat(detect_structure): one detection entry point`)
- **Kind:** measurement correction. The movement below is the eval catching up with production; it is not an improvement in detection. This becomes the **post-D1 reference** for D10.

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before | 10 | 2 | 0.47 | 0.34 | 0.83 |
| tuning, after | 10 | 3 | 0.49 | 0.37 | 0.83 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 3 | 0.51 | 0.42 | 0.87 |
| all, after | 14 | 4 | 0.52 | 0.44 | 0.87 |

**Per-document changes** (baseline diff):

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `national-roads-2040-final-report` | page attribution | 0.72 | 1.00 | `_Hlk…` bookmarks no longer scored as chapters (filter_outline now applied); now fully correct |
| `national-roads-2040-final-report` | exact F1 / precision | 0.80 / 0.67 | 1.00 / 1.00 | same |
| `gda-transport-strategy-2022-2042` | tolerant F1 | 0.65 | 0.88 | outline entries moved to their heading page (resolve_outline_positions now applied); exact F1 unchanged, so the remaining GDA boundaries are still wrong by one page or more |

No regressions. Held-out documents did not move (none has a filtered bookmark or a late outline entry).

**Documents without gold** (`production_view.py`, 40 documents): no change. Production output is identical by construction, because `process()` already ran these steps. Method counts: 21 toc, 14 outline, 4 numbering, 1 font; `InvalidStructure` total 12. `compare.py` was not used for this step: it runs its own cascade and does not go through the production entry point. `production_view.py` (new) does, and is the tool for steps D2 to D8.

**Notes:** prediction in the design held: national-roads lost its `_Hlk` chapters, and GDA's boundaries moved.

### D2 — Outline entry normalisation

- **Change:** whitespace is collapsed before the heading number is split (`_split_outline_title`, used by `from_outline` and `resolve_outline_positions`); adjacent same-level, same-page outline fragments are merged only when the joined title is the exact text of a heading line on that page (`merge_wrapped_outline_entries`).
- **Commit:** see git log (`feat(detect_structure): normalise outline entries`)
- **Kind:** detector change

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before (post-D1) | 10 | 3 | 0.49 | 0.37 | 0.83 |
| tuning, after | 10 | 3 | 0.49 | 0.37 | 0.87 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 4 | 0.52 | 0.44 | 0.87 |
| all, after | 14 | 4 | 0.52 | 0.45 | 0.90 |

**Per-document changes:**

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `gda-transport-strategy-2022-2042` | title accuracy | 0.67 | 1.00 | `15. Freight, Delivery and` + `Servicing` is now one chapter |
| `gda-transport-strategy-2022-2042` | page attribution / tolerant F1 | 0.26 / 0.88 | 0.29 / 0.90 | the merge removes a spurious boundary |

No regressions.

**Prediction not met (recorded, not tuned):** the design expected `18. Enviromental` + `Assessment` to merge as well. They do not. The bookmarks name p. 227 but the heading is printed on p. 228, so the joined title is not on the stated page and the exact-match rule declines to merge. This is a bookmark-points-one-page-early fault, a different problem from wrapping; GDA's `override.json` already covers it. Not addressed by this change.

**Documents without gold** (`production_view.py`): no method change; `InvalidStructure` 12 -> 12. Slugs changed on two documents, no override orphaned:
- `gda-transport-strategy-2022-2042`: `15-freight-delivery-and` + `servicing` -> `15-freight-delivery-and-servicing` (override slugs `assessment` and `18-enviromental` are untouched).
- `moving-together-strategy` (no gold): three wrapped appendix headings merged (`appendix-1` + `case-studies`, `appendix-2` + `ensuring-a-just-transition-through-investment`, `appendix-3` + `implementation-plan`); nodes 103 -> 100. Each join was verified against the page text. Its override slugs are not affected.

**Notes:** exact F1 for GDA stays at 0.14: its remaining chapters are on pages that differ from gold by one, so the outline pages themselves are off. That is a separate cause and not part of D2.

### D3 — Outline plausibility

- **Change:** an outline is chapter evidence only if, after filtering, at least two entries sit at its shallowest level (`outline_is_plausible`). Otherwise the cascade continues as if there were no outline and logs an informational `OutlineNotUsed`.
- **Commit:** see git log (`feat(detect_structure): reject implausible outlines`)
- **Kind:** detector change

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before (post-D2) | 10 | 3 | 0.49 | 0.37 | 0.87 |
| tuning, after | 10 | 3 | 0.53 | 0.39 | 0.87 |
| held out, before (post-D2) | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before (post-D2) | 14 | 4 | 0.52 | 0.45 | 0.90 |
| all, after | 14 | 4 | 0.55 | 0.46 | 0.90 |

**Per-document changes:**

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `climate-action-plan-2023` | exact F1 | 0.00 | 0.53 | its outline was one `Untitled` entry; the cascade now reaches the TOC (method `outline` -> `toc`, 1 -> 193 nodes) |
| `climate-action-plan-2023` | page attribution / exact precision / exact recall | 0.02 / 0.00 / 0.00 | 0.23 / 1.00 / 0.36 | same |
| `climate-action-plan-2025-annex-of-actions` | exact F1 | 0.12 | **0.00 (regression)** | its outline (1 level-1 root, 15 level-2) is rejected, as intended, but the fall-through does not yet find the chapters: the TOC match rate is 14%, below the gate (`LowTocMatchRate`), so the cascade lands on `numbering` with 7 nodes, none at a gold boundary. The old tree was 1 node (the root) that happened to sit on one gold boundary (precision 1.00, recall 0.06). The TOC path is blocked by the `RE \|Title` code mismatch and the side-panel prose in the gate denominator, which are D7 and D6 |
| `climate-action-plan-2025-annex-of-actions` | page attribution / tolerant F1 | 0.09 / 0.12 | 0.07 / 0.21 | same |

One regression, explained and expected to reverse with D6 and D7; checked again in those entries.

**Documents without gold** (`production_view.py`): the only method changes are the two documents above (`climate-action-plan-2023` outline -> toc; `climate-action-plan-2025-annex-of-actions` outline -> numbering). No other document has an outline that fails the check. `InvalidStructure` 12 -> 12. No override is orphaned.

**Notes:** this check does not reach the held-out set; none of the four held-out documents has an implausible outline.

### D5a — TOC printed pages and wrapped-entry continuation

- **Change:** each TOC entry records its `printed_page` (int for arabic, the printed string for roman, none otherwise; matched to its row by position because right-column numbers are read after the left column). A wrapped title is joined onto the entry before it when that entry has no page yet, the line sits directly under it, is not indented less, is in the same type size, has no heading number and does not open with its own label (`Goal 7:`); joining is done only in a TOC that prints page numbers. A bare roman numeral at the right edge is a page number, not an entry. The contents heading itself, with a page after its leaders, is never an entry.
- **Commit:** see git log (`feat(detect_structure): TOC printed pages and wrapped entries`)
- **Kind:** detector change (first of three D5 sub-steps; judged against D10(c) together with 5b and 5c)

Summaries are unchanged from D3 (tuning 10 / 3 fully correct / exact F1 0.53 / page attribution 0.39; held out 4 / 1 / 0.62 / 0.63; all 14 / 4 / 0.55 / 0.46). **No per-document change on any gold document**, and no regression.

**Why no scored gain yet.** The documents this targets, emra and connecting-ireland, are still below the TOC gate (emra: 104 -> 94 entries, matched 42 -> 47, match rate 0.429 -> 0.534, gate 0.60), so they stay on `numbering`. The captured pages are what D6 (gate denominator) and D8 (placement) consume. The scored effect of D5 is therefore judged after 5c.

**Documents without gold** (`production_view.py` and the frozen `compare.py` comparison, which was refreshed for this step: `eval/expected.json`):
- `emra`: 9 genuine wrapped titles joined (`Members of the Eastern and` + `Midland Regional Assembly`, ...).
- `code-of-practice-fishing-vessels-under-15m`: 1 wrapped title joined; slug `8-manning-...-and` -> `8-manning-...-and-organisation-of-working-time`; match rate 0.865 -> 0.871. No override orphaned.
- `climate-action-plan-2023-q2-progress-report`: a junk `ii` entry no longer produced; match rate 0.923 -> 1.0.
- `sustainable-mobility-policy-year-two-progress-report`: 24 -> 23 entries, match rate 0.708 -> 0.739 (see limitation).
- Detection methods unchanged for all 40 documents; `InvalidStructure` 12 -> 12.

**Defects found and fixed while measuring** (each has a test): a roman page-number suffix exposed the contents heading line as an entry (CAP 2023 q1/q3); `Goal 7:` was joined onto the entry before it (`sustainable-mobility-policy-action-plan-2026-2030`); `Foreword` (11 pt) was joined onto the 9.5 pt entry after it (`code-of-practice-recreational-craft`). The label and same-size guards came from those two.

**Known limitation (recorded, not tuned):** a TOC that prints the page number on the *first* line of a wrapped entry is the opposite layout to the one this rule targets. `sustainable-mobility-policy-year-two-progress-report` has one such case (`System in Ireland` + `Case Study: ...`); the joined title will not match the body and is logged `TocEntryUnmatched` for review. It was wrong before (a stray `System in Ireland` entry) and is wrong in a different way now.

**Spec change made while implementing:** the "TOC entry continuation" requirement said a line with its own page number always starts a new entry, which contradicted its own scenario. It now says a line follows an entry only when that entry has no page yet; the guards are in a new requirement, "Continuation guards".

### D5b — TOC chapter labels

- **Change:** `Chapter N` (any case, optional `:`, `–`, `-`, `|`) is read as heading number `N` of a level-1 entry, on the title line or alone on the line above it. A body heading printed with the label (`Chapter 1 | Purpose`) now meets the TOC entry `Purpose` (`build_occurrence_index`). New level signal `label` (after `numbering`, before `indent`, needs at least two labels): unnumbered non-furniture entries between labels are level 2; a repeated chapter number is a section of that chapter; entries before the first label, furniture and division labels (`Appendix A`, `Annex 2`, `Part B`) stay level 1.
- **Commit:** see git log (`feat(detect_structure): TOC chapter labels`)
- **Kind:** detector change

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before | 10 | 3 | 0.53 | 0.39 | 0.87 |
| tuning, after | 10 | 3 | 0.58 | 0.42 | 0.87 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 4 | 0.55 | 0.46 | 0.90 |
| all, after | 14 | 4 | 0.59 | 0.48 | 0.90 |

**Per-document changes** (baseline diff, before = after 5a):

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `sustainable-mobility-policy` | exact F1 | 0.22 | 0.71 | its `Chapter N – …` entries were all level 1 and unmatched; chapters are now level 1 with their sections beneath, and 5 of 9 chapters land exactly |
| `sustainable-mobility-policy` | exact precision / recall | 0.17 / 0.33 | 1.00 / 0.56 | same; the 4 missing chapters are the ones set as artwork (D8) |
| `sustainable-mobility-policy` | page attribution / tolerant F1 | 0.12 / 0.44 | 0.40 / 0.71 | same |

No regressions in the final state. **A regression appeared first and was fixed before this entry** (kept here because it is a real failure mode of the rule): the first version took `all-island-strategic-rail-review-final-report` from fully correct to exact F1 0.10. Its contents list repeats `Chapter 4 |` on six sub-entries (`Decarbonisation`, `Freight`, ...). Previously those entries kept the label in their title, matched nothing, and were dropped by accident; once the label was stripped, the bare titles matched body headings and became six false chapters. Two further defects followed: the body heading for `Chapter 1 | Purpose` no longer met the stripped title (fixed by indexing the body heading without its label), and `Appendix A | …` fell to level 2 after the last chapter. The rules "a repeated chapter number is a section" and "a division label stays level 1" came from this document. After the fix it is fully correct again, with six additional correct level-2 sections (nodes 11 -> 17).

**Documents without gold** (`production_view.py` and `compare.py`, refreshed in `eval/expected.json`): production detection methods unchanged for all 40 documents; `InvalidStructure` 12 -> 12; no override orphaned. In `compare.py`'s TOC view: `emra` match rate 0.534 -> 0.595 (entries 94 -> 85; still just under the 0.60 gate), `code-of-practice-recreational-craft` 0.385 -> 0.462, `climate-action-plan-2025` TOC strategy 4/26 -> 26/26 matched (its production method stays `outline`, which is plausible).

**Notes:** the held-out documents did not move.

### D5c — TOC continuation pages

- **Change:** an untitled page directly after the last TOC page is part of the main TOC when it has at least three right-column page numbers, does not open with a `List of …` title, and (if it shares a running header with the TOC page) that header names the contents. A page after a gap is still a part-TOC and is not parsed. The pages are also excluded from the body occurrence index, as every TOC page is.
- **Commit:** see git log (`feat(detect_structure): TOC continuation pages`)
- **Kind:** detector change

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before (post-5b) | 10 | 3 | 0.58 | 0.42 | 0.87 |
| tuning, after | 10 | 4 | 0.61 | 0.48 | 0.87 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 4 | 0.59 | 0.48 | 0.90 |
| all, after | 14 | 5 | 0.61 | 0.52 | 0.90 |

**Per-document changes:**

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `sustainable-mobility-policy` | exact F1 | 0.71 | 1.00 | its contents list continues on p. 5 (untitled, running header `… | Table of Contents`), so chapters 4 to 9 were never read; the 4 chapters set as artwork are now placed by their TOC entries and the document is fully correct |
| `sustainable-mobility-policy` | page attribution / tolerant F1 / exact recall | 0.40 / 0.71 / 0.56 | 1.00 / 1.00 / 1.00 | same |

No regressions.

**Documents without gold** (`production_view.py`, `compare.py` refreshed in `eval/expected.json`): production detection methods unchanged for all 40 documents; `InvalidStructure` 12 -> 12. Two documents read a fuller TOC: `national-investment-framework-for-transport-in-ireland` (entries 27 -> 73, matched 18 -> 47, nodes 62 -> 65; 18 slugs change) and `code-of-practice-recreational-craft` (entries 13 -> 49, matched 6 -> 27, match rate 0.462 -> 0.551). No override is orphaned, but the first document's published slugs change, so its bundle diff needs the usual review before regeneration.

**D5 as a whole** (5a + 5b + 5c, against the post-D3 reference: tuning exact F1 0.53 -> 0.61, page attribution 0.39 -> 0.48; held out unchanged): the rule improves its target `sustainable-mobility-policy` (exact F1 0.22 -> 1.00, page attribution 0.12 -> 1.00), so D10(c) holds for D5. `emra-regional-spatial-and-economic-strategy` and `connecting-ireland-rural-mobility-plan` did not move: emra's TOC match rate is now 0.595, just under the 0.60 gate (D6 removes its unpaged entries from the denominator), and connecting-ireland's text layer is garbled (a stated non-goal).

**Notes:** `sustainable-mobility-policy` being fully correct also removes its D8 target; D8 is now judged on emra alone.

### D6 — Unpaged TOC entries leave the gate

- **Change:** an entry with no printed page is `unpaged` once a left-edge column of the contents list prints page numbers (at least three entries, half or more paged). Unpaged entries are excluded from the match-rate numerator and denominator, but are still matched, still create a boundary when they match, and are still logged `TocEntryUnmatched` when they do not. Wrapped-title joining is also confined to such a column.
- **Commit:** see git log (`feat(detect_structure): exclude unpaged TOC entries from the gate`)
- **Kind:** detector change

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before | 10 | 4 | 0.61 | 0.48 | 0.87 |
| tuning, after | 10 | 4 | 0.63 | 0.50 | 0.96 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 5 | 0.61 | 0.52 | 0.90 |
| all, after | 14 | 5 | 0.63 | 0.53 | 0.97 |

**Per-document changes:**

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `emra-regional-spatial-and-economic-strategy` | exact F1 | 0.17 | 0.44 | its 26 unpaged entries (front-matter roman folios, appendices) left the denominator: match rate 0.595 -> 0.807, above the gate, so the method changes `numbering` -> `toc` and `InvalidStructure` 1 -> 0 |
| `emra-regional-spatial-and-economic-strategy` | title accuracy / page attribution / exact recall | 0.00 / 0.04 / 0.13 | 0.83 / 0.18 / 0.40 | same |

No regressions. (`climate-action-plan-2025-annex-of-actions` does not change here and is the D7 target: 20 of its 36 entries are now excluded as unpaged, but only 4 of the 16 paged entries match until pipe-separated codes are read, match rate 0.139 -> 0.25.)

**Design correction made while implementing (spec updated):** the rule was first written as "at least half of the TOC's entries carry a page number". The corpus case it was written for, the CAP 2025 annex (16 paged chapter entries and 20 prose lines), is only 44% paged, so that rule would not have fired on it. The test is now applied per left-edge column: the contents list is paged, the side panel is a column with no page numbers. A single stray page number in an otherwise pageless list still does not count. This was found by writing the scenario test for the annex shape, not by fitting a threshold to the score.

**Orphaned override (to be handled in 9.3):** `emra-regional-spatial-and-economic-strategy` has an override for slug `1-1-vision` (and a drop of `1-2-eastern-and-midland-regional-assembly`) that was written for the old `numbering` tree, where two headings sit side by side on one baseline. The new `toc` tree has `1-2-...` but not `1-1-vision`, so `merge_overrides` reports that the override targets a slug detection did not produce, and still applies the drop. The published emra tree therefore needs the override re-pointed or removed before regeneration.

**Documents without gold** (`production_view.py`, `compare.py` refreshed): methods unchanged for 39 of 40 documents (emra above); `InvalidStructure` 12 -> 11. Match rates in `compare.py` move slightly because matched unpaged entries no longer count: `sustainable-mobility-policy-action-plan-2026-2030` 0.667 -> 0.80, `ev-infrastructure-strategy` 0.667 -> 0.767, `national-roads-2040-final-report` 0.906 -> 0.966, `code-of-practice-fishing-vessels-under-15m` 0.871 -> 0.870, `national-ports-policy` 0.833 -> 0.829.

### D7 — Pipe-separated heading codes

- **Change:** a leading code of two to five uppercase letters or digits followed by `|` is the heading's number, whatever whitespace surrounds the pipe (`CODE_PREFIX_RE`, used by `_split_number` and the TOC entry parse). One change covers the outline, the TOC and the body index; the slug keeps the code.
- **Commit:** see git log (`feat(detect_structure): read pipe-separated heading codes`)
- **Kind:** detector change

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before | 10 | 4 | 0.63 | 0.50 | 0.96 |
| tuning, after | 10 | 4 | 0.72 | 0.58 | 0.96 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 5 | 0.63 | 0.53 | 0.97 |
| all, after | 14 | 5 | 0.69 | 0.59 | 0.97 |

**Per-document changes:**

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `climate-action-plan-2025-annex-of-actions` | exact F1 | 0.00 | 0.91 | the TOC's `RE |Research and Innovation` now meets the body's `RE | Research and Innovation`: match rate 0.25 -> 1.00 (16 of 16 paged entries), so the method goes `numbering` -> `toc` |
| `climate-action-plan-2025-annex-of-actions` | page attribution / exact precision / exact recall | 0.07 / 0.00 / 0.00 | 0.90 / 0.88 / 0.94 | same; 17 predicted chapters against 16 gold, 15 exact |

No regressions. This is the document that D3 had worsened (0.12 -> 0.00) when it correctly stopped trusting its single-root outline; it now scores 0.91, above where it started.

**Documents without gold** (`production_view.py`, `compare.py` refreshed): no other document changes method, node count or slugs, including the other CAP annexes (`climate-action-plan-2023-annex-of-actions`, `-2024-annex-of-actions`), whose slugs are unchanged; `InvalidStructure` stays 11. No override orphaned.

**Notes:** the one extra predicted chapter and one missed gold chapter are not examined here; the document is a tuning document and the remaining error is a separate cause.

### D5c-fix — Continuation page that repeats the contents title, in spaced dot-leader style

- **Change:** a continuation page may repeat the contents title (D5c required it to have none), and its evidence of page numbers may be lines that end in spaced dot leaders and a number (`Introduction. . . . . 68`) as well as right-column numbers.
- **Why now:** found while measuring D4 (supplement confinement). `climate-action-plan-2023`'s contents list runs over many pages, but only its first was read, so chapters 7 to 25 were missing from the TOC tree and the old supplement had been hanging their numbered sections under chapter 6. D5c missed it because its second page carries a small `Contents` title and sets leaders as `. . . .`, which `DOT_LEADER_RE` does not match. Fixing it as its own commit keeps D4 attributable to one rule.
- **Commit:** see git log (`fix(detect_structure): read a repeated-title contents page`)
- **Kind:** detector change (correction to D5c)

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before | 10 | 4 | 0.72 | 0.58 | 0.96 |
| tuning, after | 10 | 4 | 0.75 | 0.61 | 0.96 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 5 | 0.69 | 0.59 | 0.97 |
| all, after | 14 | 5 | 0.71 | 0.61 | 0.97 |

**Per-document changes:**

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `climate-action-plan-2023` | exact F1 | 0.53 | 0.79 | its later contents pages are now read: 59 -> 106 entries, match rate 0.864 -> 0.83, nodes 193 -> 213 |
| `climate-action-plan-2023` | page attribution / tolerant F1 / exact recall | 0.23 / 0.53 / 0.36 | 0.56 / 0.84 / 0.68 | same |
| `climate-action-plan-2023` | exact precision | 1.00 | **0.94 (regression)** | one added chapter, `Ensuring a Just Transition to a Climate Neutral Ireland`, is placed on p. 68 (where the body text is set) while gold records the artwork opener on p. 67. It was absent before. A boundary one page late is a smaller error than an absent chapter (tolerant F1 up 0.31), but it is still a wrong exact page. |

One explained regression, in a metric whose recall rose by 0.32 in the same document.

**Documents without gold** (`production_view.py`, `compare.py` refreshed): production methods unchanged for all 40 documents; `InvalidStructure` 11 -> 11. `code-of-practice-recreational-craft` (production method `outline`) now reads a 130-entry TOC in `compare.py`'s view (49 -> 130 entries, match rate 0.556 -> 0.703). No override is orphaned.

### D4 — The TOC defines the chapters; the supplement only adds sections

- **Change:** `_supplement_numbered_nodes` keeps a numbered body heading the TOC does not list only as a level-2-or-deeper section, in the page span of a TOC chapter, when its leading number equals that chapter's number (own printed number, or the leading component shared by its numbered child entries). The span after a matched chapter also belongs to the unmatched TOC chapters listed after it, up to the next matched one. Anything else is dropped and logged `SupplementHeadingRejected` (heading, page, reason).
- **Commit:** see git log (`feat(detect_structure): confine the TOC supplement to sections`)
- **Kind:** detector change

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, before | 10 | 4 | 0.75 | 0.61 | 0.96 |
| tuning, after | 10 | 5 | 0.81 | 0.71 | 0.96 |
| held out, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, before | 14 | 5 | 0.71 | 0.61 | 0.97 |
| all, after | 14 | 6 | 0.75 | 0.68 | 0.97 |

**Per-document changes:**

| Document | Metric | Before | After | Reason |
|---|---|---:|---:|---|
| `national-cycle-network-plan` | exact F1 | 0.50 | 1.00 | the 16 level-1 junk headings (`30 [approximately 50kph]`, route names, the address, `4 Public Consultation.`) are no longer chapters: predicted chapters are exactly the 8 TOC chapters; fully correct |
| `national-cycle-network-plan` | page attribution / exact precision | 0.09 / 0.33 | 1.00 / 1.00 | same |
| `climate-action-plan-2025-annex-of-actions` | exact F1 | 0.91 | 0.94 | a level-1 heading and six `0.3 Mt CO2eq.`-style numbers (lead `0`, no such chapter) rejected; exact precision 0.88 -> 0.94 |
| `emra-regional-spatial-and-economic-strategy` | exact F1 | 0.44 | 0.48 | two level-1 headings rejected (`65 + years 12%`, a sentence fragment); exact precision 0.50 -> 0.60 |

No regressions in any scored metric.

**What it costs, and why it is accepted (please review).** The rule removes numbered sections from the published tree in six documents, each one logged as `SupplementHeadingRejected` for a reviewer:

| Document (production method `toc`) | Nodes before -> after | Rejected | Of which level 1 |
|---|---:|---:|---:|
| `national-cycle-network-plan` | 69 -> 35 | 34 | 16 |
| `climate-action-plan-2023` | 213 -> 158 | 55 | 0 |
| `emra-regional-spatial-and-economic-strategy` | 83 -> 53 | 30 | 2 |
| `ev-infrastructure-strategy` | 57 -> 35 | 22 | 0 |
| `climate-action-plan-2025-annex-of-actions` | 24 -> 17 | 7 | 1 |
| `code-of-practice-fishing-vessels-under-15m` | 137 -> 135 | 2 | 1 |

Most rejected headings in the first four are real sections (`11.1 State of Play`, `4.2 Settlement Strategy`), not junk. They are rejected because the chapter that owns them was not matched in the right place, so nothing can say which chapter they belong to. In `climate-action-plan-2023` the old tree hung them under whichever chapter happened to precede them (the `11.x` sections under chapter 10), which is a confidently wrong parent; in `emra` the chapter titles are set as artwork and match far from their real position (`People and Place` at p. 243 against p. 42), which cuts off the unmatched-chapter span. `ev-infrastructure-strategy`'s chapter `Infrastructure` has no number and no numbered children in its malformed TOC. Under the repo's data-handling rule (an explicit, reviewable error beats a confidently wrong value) these are dropped and logged, not guessed. D8 (guarded placement by printed page) is the step expected to recover emra's. If the section loss is not acceptable for publication, the alternative is to keep a heading whose number matches *any* TOC chapter, and accept that some would then sit under the wrong parent.

**A design correction made while implementing (spec updated):** the first version required a supplemented heading to lie in a *matched* chapter's page range, which rejected 134 of CAP 2023's sections because chapters 7 to 25 were not in the TOC tree at all. That led to the D5c-fix above (CAP 2023's later contents pages were never read); the span rule for unmatched chapters followed from the emra case.

**Documents without gold** (`production_view.py`, `compare.py` refreshed): production detection methods unchanged for all 40 documents; `InvalidStructure` 11 -> 11. The other documents' trees are unchanged in production. `compare.py`'s TOC view (which does not use the production outline) also shrinks for outline documents (`climate-action-plan-2024` 267 -> 49 nodes, `national-roads-2040-final-report` 59 -> 31, `code-of-practice-recreational-craft` 179 -> 105), but those documents publish their outline tree, so this is not a published change today. No override is orphaned by this step.

### D8 — Guarded placement by printed page (**evaluated, not shipped**)

- **Change tried:** a top-level TOC entry with no body occurrence and an arabic printed page is placed at the top of PDF page `printed + offset`, only when the nearest text-matched level-1 entries before and after it share that offset and the result lies between them; logged `TocEntryPlacedByPageNumber`, confidence 0.5, never counted towards the gate. Implemented with its own measurement on the side branch `experiment/d8-guarded-placement` (commit `61ed78b7`).
- **Result:** no gold document changes. Summaries are identical to the post-D4 state (tuning 10 / 5 fully correct / exact F1 0.81 / page attribution 0.71; held out 4 / 1 / 0.62 / 0.63; all 14 / 6 / 0.75 / 0.68). Held-out documents did not move.
- **Why it does not help its targets:** `sustainable-mobility-policy` was already fully correct after D5 (its artwork chapters are placed by the TOC entries once the continuation page is read). `emra-regional-spatial-and-economic-strategy`'s artwork chapters are not *unmatched* but *matched at the wrong page* (`People and Place` and `Economy and Employment` both match p. 243, against p. 42 and p. 120), so there is nothing for this rule to place; it would need an anchor-consistency check, a different and larger rule.
- **Decision under D0:** a rule that improves no targeted document is reverted, not tuned. It is not merged into this change, and its requirement is removed from the spec.
- **Effect it would have had on documents without gold** (not scored, so not claimed as an improvement): 21 placed boundaries in five documents, all at confidence 0.5: `gda-cycle-network-plan-2022` (7, the district chapters), `national-investment-framework-for-transport-in-ireland` (6, e.g. `Section 1: Overview` placed on p. 12, where the text layer prints `1 overview`), `sustainable-mobility-policy-year-two-progress-report` (4), `climate-action-plan-2025-q4-progress-report` (2, image pages with no text layer) and `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report` (2). Spot checks look plausible, one of them lands a junk joined entry (`System in Ireland Case Study: …`), and none can be scored.
- **To revisit:** annotate one or two of those documents (NIFTI is a good candidate: a 3-level contents list with numbered `Section N:` chapters) and re-run the branch. If it scores, the work is ready to merge.

### 9.3 — Orphaned overrides

Every `override.json` entry was applied to its document's final tree with `merge_overrides`.

- `emra-regional-spatial-and-economic-strategy`: its entry for `1-1-vision` no longer matched. It existed to merge two headings that share one baseline (`1.1 Vision` and `1.2 Eastern and Midland Regional Assembly`): rename 1.1 and drop 1.2. In the new `toc` tree only the `1-2-…` node exists, so the old drop would have deleted the p. 6 boundary altogether. Re-pointed to rename that node (`number` 1.1, title `Vision and Eastern and Midland Regional Assembly`) with no drop. Its published slug for this section is now `1-2-eastern-and-midland-regional-assembly` instead of `1-1-vision`.
- `road-safety-strategy-phase-2-action-plan-2025-2027`: the document is not in `documents.yml` or in the 40-document snapshot, so its override cannot be checked. It predates this change and is left as it is; it should be removed or its document added.
- All other overrides (gda, moving-together, national-ports, recreational-craft, ndp, sustainable-mobility year-one) apply with no unmatched slug.

After this, `merge_overrides` reports no unmatched slug for any document in the snapshot.

### 9.1 — Final result against the post-D1 reference, and acceptance (D10)

Reference = the state after D1 (the eval corrected to score the production path), so the comparison excludes the measurement correction. Final = this branch's head with D2 to D7 shipped and D8 not shipped.

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, post-D1 | 10 | 3 | 0.49 | 0.37 | 0.83 |
| **tuning, final** | 10 | 5 | 0.81 | 0.71 | 0.96 |
| held out, post-D1 | 4 | 1 | 0.62 | 0.63 | 1.00 |
| **held out, final** | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, post-D1 | 14 | 4 | 0.52 | 0.44 | 0.87 |
| **all, final** | 14 | 6 | 0.75 | 0.68 | 0.97 |

Per document (raw tree; exact F1 and page attribution, post-D1 > final; `HELD` = held out):

```
document                                        set   method              exact F1     page attr    full
all-island-strategic-rail-review-final-report   tune  toc                 1.00>1.00   1.00>1.00   Y>Y
climate-action-plan-2023                        tune  outline>toc         0.00>0.79   0.02>0.56   n>n
climate-action-plan-2023-annex-of-actions       HELD  numbering           0.00>0.00   0.02>0.02   n>n
climate-action-plan-2024-q1-q2-progress-report  tune  toc                 1.00>1.00   1.00>1.00   Y>Y
climate-action-plan-2025                        HELD  outline             0.96>0.96   0.95>0.95   n>n
climate-action-plan-2025-annex-of-actions       tune  outline>toc         0.12>0.94   0.09>0.93   n>n
connecting-ireland-rural-mobility-plan          tune  numbering           0.71>0.71   0.09>0.09   n>n
emra-regional-spatial-and-economic-strategy     tune  numbering>toc       0.17>0.48   0.04>0.23   n>n
gda-transport-strategy-2022-2042                tune  outline             0.14>0.14   0.26>0.29   n>n
national-cycle-network-plan                     tune  toc                 0.50>1.00   0.09>1.00   n>Y
national-ports-policy                           HELD  outline             0.50>0.50   0.53>0.53   n>n
national-roads-2040-final-report                tune  outline             1.00>1.00   1.00>1.00   Y>Y
nta-statement-of-strategy-2026-2030             HELD  toc                 1.00>1.00   1.00>1.00   Y>Y
sustainable-mobility-policy                     tune  toc                 0.22>1.00   0.12>1.00   n>Y

```

**What the held-out set says.** None of the four held-out documents changed. That is not evidence the rules are wrong (none regressed), but it is also not evidence they generalise: the tuning gain is entirely on documents the rules were designed from. Two held-out documents were already right (`nta-statement-of-strategy-2026-2030` 1.00, `climate-action-plan-2025` 0.96), and the other two fail for causes no rule here targets and that were deliberately not examined or tuned on:
- `climate-action-plan-2023-annex-of-actions` (method `numbering`, exact F1 0.00): the annotation helper also found no entries on its contents page, which uses dot leaders that `DOT_LEADER_RE` does not see, so the TOC path is probably never reached.
- `national-ports-policy` (method `outline`, 0.50): an outline that disagrees with the printed contents list, the same family as GDA's `PART A/B` (a stated non-goal).

**D10 acceptance:**

| | Criterion | Result |
|---|---|---|
| (a) | Every step's entry is in this log | Holds: D1, D2, D3, D5a, D5b, D5c, D6, D7, D5c-fix, D4, D8 (not shipped), 9.3 |
| (b) | No tuning or held-out document has an unexplained regression in raw exact F1 or page attribution against post-D1 | Holds: none (table above). Intermediate regressions seen along the way (CAP 2025 annex at D3, CAP 2023 exact precision at D5c-fix, all-island during D5b) were each explained and are in their entries |
| (c) | Every rule D2 to D7 improves at least one target | Holds: D2 GDA (title accuracy 0.67 -> 1.00); D3 CAP 2023 (0.00 -> 0.53); D4 national-cycle (0.50 -> 1.00); D5 sustainable-mobility-policy (0.22 -> 1.00); D6 emra (0.17 -> 0.44); D7 CAP 2025 annex (0.00 -> 0.91). **D8 improved none and is not shipped.** |
| (d) | Held-out macro page attribution does not fall below its post-D1 value | Holds: 0.63 -> 0.63 |
| (e) | `InvalidStructure` count across all 40 documents does not rise | Holds: 12 -> 11 |
| (f) | The three test suites and pyright pass | **Partly.** Document pipeline 595 passed; FOI pipeline 2015 passed; pyright 0 errors (its config covers only `src/`, which this change does not touch). The root suite has 1 failure, `tests/test_dataset_discovery.py::test_every_latest_dataset_csv_is_linked_from_get_the_data` (`dataset foi-disclosures has no CSV files`), which fails identically on the branch's base commit because the gitignored combined FOI files are not built in a fresh worktree; it is unrelated to this change |

**Predictions in the design against the outcome** (they were not targets):

| Prediction | Outcome |
|---|---|
| national-roads and CAP 2024 Q1-Q2 fully correct or title-only misses | Both fully correct |
| CAP 2023 and national-cycle exact F1 >= 0.9 | national-cycle 1.00 (met); **CAP 2023 0.79 (not met)**: 17 of its 25 gold chapters match exactly; 8 are missing (e.g. `Carbon Pricing`, `Electricity`) and one more is placed a page late |
| sustainable-mobility page attribution >= 0.8 | 1.00 |
| emra improved but probably still below the gate | Better than predicted: it now passes the gate (match rate 0.807, method `toc`), exact F1 0.17 -> 0.48; still far from correct (artwork chapter titles match at wrong pages) |

**Remaining failures on tuning documents** (not addressed here): `connecting-ireland-rural-mobility-plan` (garbled text layer, a stated non-goal), `gda-transport-strategy-2022-2042` (outline pages off by one against gold; PART A/B), `emra` (artwork titles matched at wrong pages), `climate-action-plan-2023` (see above), `climate-action-plan-2025-annex-of-actions` (0.94).

### 1.2 — Bound-in reports of `national-cycle-network-plan` become chapters (FOLLOWUPS 1.2, publication decision)

- **Change:** No detector code changed. The gold grows 8 → 10 chapters: the PDF is a composite, and after the Plan's chapter 8 (its own last content page is p. 192) two separately-authored statutory reports are bound into the same file — the SEA Environmental Report (Updated) behind the Plan's `Appendix G` divider from p. 193, and the Appropriate Assessment Screening and Natura Impact Statement from p. 494 — which the Plan's printed contents never lists. Rulebook **R1a** added: a separately-titled report bound into the same PDF is a chapter of the bundle. The detector stays TOC-faithful by R1; `override.json` supplies the two chapters by promoting the two supplemented nodes (`overview` → level 1, retitled, p. 193 at the `Appendix G` divider; `2-methodology` → level 1, retitled, moved to its title page p. 494, `number` nulled).
- **Commit:** measured at `fix/assemble-sections-slug-collision` `524417f7` plus this change's gold/override edits (this entry's own commit).
- **Kind:** gold + hand override (publication decision; not a detector change)

| Summary | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, raw, before | 10 | 5 | 0.81 | 0.71 | 0.96 |
| tuning, raw, after | 10 | 4 | 0.80 | 0.63 | 0.96 |
| tuning, published, before | 10 | 5 | 0.81 | 0.71 | 0.96 |
| tuning, published, after | 10 | 5 | 0.81 | 0.71 | 0.96 |
| held out, raw, before = after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, published, before = after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, raw, before | 14 | 6 | 0.75 | 0.68 | 0.97 |
| all, raw, after | 14 | 5 | 0.74 | 0.63 | 0.97 |
| all, published, before | 14 | 6 | 0.75 | 0.69 | 0.97 |
| all, published, after | 14 | 6 | 0.75 | 0.69 | 0.97 |

**Per-document changes** (from the baseline diff):

| Document | Tree | Metric | Before | After | Reason (required for every regression) |
|---|---|---|---:|---:|---|
| `national-cycle-network-plan` | raw | page attribution | 1.00 | 0.17 | gold grew 8 → 10: the raw detector is TOC-faithful (R1) and cannot list the two bound-in reports; expected, not a detector regression |
| `national-cycle-network-plan` | raw | exact F1 / recall | 1.00 / 1.00 | 0.89 / 0.80 | same: 2 of 10 gold chapters are missing from the raw tree by design |
| `national-cycle-network-plan` | published | all | 1.00 (8/8) | 1.00 (10/10) | the override supplies both chapters exactly: titles match, boundaries 193 and 494, fully correct |

**Documents without gold (`compare.py`, 30 documents):**

- Detection-method changes: none (no code change; the compare table still matches `expected.json`, asserted by `tests/test_comparison.py`).
- `InvalidStructure` count: unchanged (national-cycle 0 → 0).
- Slug changes / orphaned overrides: node slugs unchanged (`overview`, `2-methodology` keep theirs; the override never rewrites slugs). Both targets are produced by every detection run, so no orphans.

**Notes:** Evidence trail: the two reports were identified from the extracted text (the Plan's `Appendix G` divider p. 193 and the SEA ER's cover p. 194, quality page p. 195 and own contents pp. 196–197, `1. Introduction` p. 198; NIS title page p. 494, its own contents p. 496, `2. Methodology` p. 501; NIS Appendices A–D at pp. 567/897/899/1100; the SEA ER's 91 corridor option assessment tables pp. 302–448), the rendered start pages were served for review on the LAN, and the human chose the split on 2026-11-22 (FOLLOWUPS 1.2). The first cut of the override used p. 198 (the report's first body page); it was corrected to the p. 193 divider after re-reading the pages — five pages of report front matter had stranded in the MELF chapter, which is why the raw page-attribution diff reads 0.17 rather than 0.18. Teaching the detector to find bound-in reports generally (option C) was considered and deferred: this PDF has no outline to lean on, so a general rule would guess at report title pages, and 6 documents carry `Appendix` headings (`all-island-strategic-rail-review-final-report`, `national-roads-2040-final-report`, this one, `tii-sustainability-implementation-plan-2026`, two CAP progress reports) that would each need gold review first. The gold `notes` and `GUIDELINE.md` R1a record the rule this entry measures against, so the raw/published gap for this document is legitimate and expected to persist.

### 1.3 — Contents pages whose title sits in the right column; occurrence ties take document order

- **Change:** two rules, both found while root-causing the held `climate-action-plan-2023` (FOLLOWUPS §2). (1) `_parse_toc_page` starts collection *below* the contents title by y, not after it in reading order: a repeated contents header can be set in the right-hand column (CAP 2023's continuation pages 5 and 7; emra's second contents page), and column-major reading order puts such a title after every left-column row, so the old position slice discarded the whole page — chapters 11–15 and 21–22 never became TOC entries. (2) `from_toc` breaks occurrence-score ties by document order (earliest page, then earliest y): identical artwork can print a chapter's divider twice (CAP 2023 sets chapter 11's divider on its own p. 116 and repeats it on p. 128, as the gold notes record), and the first occurrence is the chapter start. Unit tests: `test_a_contents_title_in_the_right_column_does_not_discard_the_rows_below_it`, `test_an_occurrence_score_tie_takes_the_earlier_page_in_document_order`.
- **Kind:** detector change

| Summary | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, raw, before | 10 | 4 | 0.80 | 0.63 | 0.96 |
| tuning, raw, after | 10 | 4 | 0.83 | 0.69 | 0.97 |
| tuning, published, before | 10 | 5 | 0.81 | 0.71 | 0.96 |
| tuning, published, after | 10 | 5 | 0.84 | 0.78 | 0.97 |
| held out, raw/published, before = after | 4 | 1 | 0.62 | 0.63 | 1.00 |
| all, raw, before | 14 | 5 | 0.74 | 0.63 | 0.97 |
| all, raw, after | 14 | 5 | 0.77 | 0.67 | 0.98 |
| all, published, before | 14 | 6 | 0.75 | 0.69 | 0.97 |
| all, published, after | 14 | 6 | 0.78 | 0.73 | 0.98 |

Fully-correct counts are unchanged: CAP 2023 keeps its one documented ±1 (`Ensuring a Just Transition` at p. 68, its p. 67 divider being four stacked 40 pt lines, over the ≤3-line join limit), and emra keeps its artwork-title family of errors.

**Per-document changes** (from the baseline diff):

| Document | Tree | Metric | Before | After | Reason |
|---|---|---|---:|---:|---|
| `climate-action-plan-2023` | raw = published | exact F1 / page attribution / recall | 0.79 / 0.56 / 0.68 | **0.96 / 0.96 / 0.96** | contents pages 5 and 7 now parse (chapters 11–15, 21–22 and ~45 sub-entries recovered; 25 of 25 gold chapters predicted, 24 boundaries exact); the Carbon Pricing tie takes p. 116 over the p. 128 divider repeat; tolerant F1 1.00 — the one ±1 is the known Just Transition divider |
| `emra-regional-spatial-and-economic-strategy` | raw = published | exact F1 / page attribution / titles | 0.48 / 0.23 / 0.83 | **0.64 / 0.50 / 0.89** | its second contents page also carries the title in the right column: the left column's rows now parse (110 entries, 12 of 15 gold chapters matched); the artwork titles themselves remain wrong (`People and Place` still at p. 243 against gold 42) — the anchor-consistency check in FOLLOWUPS §3 is still open |

No regression on any tuning or held-out document.

**Documents without gold (`production_view.py`, `compare.py` with `expected.json` regenerated):**

- Production method changes: none (all 40 documents). `InvalidStructure` 11 → 11. No override orphaned.
- Production node-count changes: `climate-action-plan-2023` 158 → 225 (the recovered entries and their supplemented sections); `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report` 13 → 11 (the status-legend rows `Modified`/`Delayed`, printed in its contents as a colour key, no longer find an unused occurrence under document-order ties — junk chapters removed, not content lost).
- `compare.py` view only (production unaffected, method `outline`): `climate-action-plan-2024` 49 → 47 — its TOC repeats generic titles (`Introduction` ×3, `Actions` ×2) and the old later-page tie-break mapped the *first* entry to the *last* body occurrence, placing chapters at p. 372/p. 398 in the annex, out of document order; document-order ties now place them at p. 25/51/63 and p. 60/72. `code-of-practice-recreational-craft` 105 → 104 (the duplicate `recovery of man overboard` placement at p. 186, same class).

**Notes:** The held documents stay held. The CAP 2023 bundle rebuilds `publishable: true` — 26 chapters (front matter + all 25 gold chapters), coverage gaps none, pp. 2 and 283 named as `furniture_pages` in `steps/assemble_sections/override.json` (both verified to carry zero raw blocks and zero figures). Pre-existing and unchanged, for the hold-lift review: the chapter `order` fields early in CAP 2023 are non-monotonic (`1-the-critical-nature-of-the-challenge` carries order 101, between `foreword` 100 and `glossary-of-acronyms` 200), so the bundle's chapter list should be checked for reading order before the hold is lifted. FOLLOWUPS §2's `climate-action-plan-2023` bullet is resolved by this entry; its hold message in `documents.yml` is now stale ("collapses it to two chapters").

### 1.4 — `climate-action-plan-2025-annex-of-actions`: the Marine Environment chapter moves to its divider (hand override)

- **Change:** no detector code changed. The TOC entry `MA |The Marine Environment` anchors on the p. 3 code-legend table row (`['MA', 'The Marine Environment']`) — an occurrence out of TOC order — instead of its p. 55 artwork divider, whose heading the caption glue renders as `MA | Marine Image: Cliffs of Moher on bright sunny day`. `detect_structure/override.json` moves the existing node to its divider: `start_page` 55, `start_y` 490.71 (the `MA | Marine` line), `order` 1150 (between LU's 1100 and LG's 1200, keeping the bundle's reading order). The front-matter chapter absorbs pp. 1–8. Pages 94 and 95 (zero raw blocks, zero figures, between the CAP23-legacy table ending on p. 93 and its trailing figure on p. 96) are declared furniture in `steps/assemble_sections/override.json`. The out-of-order anchor remains an open detector family (FOLLOWUPS §3, emra); the artwork-tolerant matching it would also need is not attempted here.
- **Kind:** hand override (publication correction; not a detector change)

| Summary | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| tuning, raw, before = after | 10 | 4 | 0.83 | 0.69 | 0.97 |
| tuning, published, before | 10 | 5 | 0.84 | 0.78 | 0.97 |
| tuning, published, after | 10 | **6** | **0.85** | 0.78 | 0.97 |
| held out, raw/published, before = after | 4 | 1 | 0.62 | 0.63 | 1.00 |

**Per-document changes:**

| Document | Tree | Metric | Before | After | Reason |
|---|---|---|---:|---:|---|
| `climate-action-plan-2025-annex-of-actions` | published | all | 0.94 (15/16 exact) | **1.00 (16/16, fully correct)** | the override supplies the true boundary (p. 55 divider); every other chapter already matched exactly |
| same | raw | all | 0.94 | 0.94 | unchanged by design: the raw detector's out-of-order p. 3 anchor is the recorded, expected gap |

**Documents without gold:** none affected (no code change; production methods, `InvalidStructure` 11, and `expected.json` unchanged; no override orphaned — the target node is produced by every detection run).

**Notes:** The `FigureOutOfBounds` on p. 1 (cover artwork at y = −75.33, excluded from section ordering) is informational and does not block publication. The bundle rebuilds `publishable: true`: 17 chapters in monotonic reading order, LU ending at the p. 55 divider's cut, coverage gaps none with pp. 94–95 furniture. The chapter's bundle span is pp. 56–57 (the divider sits mid-page, its upper half belonging to LU's tail) while the node boundary — what the eval scores — is exactly p. 55. The document stays held pending the human hold-lift review; its hold message in `documents.yml` ("finds no level-1 chapter (InvalidStructure)") is now stale.

### 1.5 — Rotated pages extract in displayed coordinates (`climate-action-plan-2023-annex-of-actions`)

- **Change:** `extract_pages` transforms every recorded bbox — spans, drawings, images, table boxes and table cells — into the page's displayed (rotation-applied) space when `/Rotate` is set. PyMuPDF returns extraction geometry in the page's *stored* space while `extract_page` records `page.rect` (the displayed dims) as the page's width and height, so a rotated page's record mixed two coordinate spaces and every downstream reader grouped its spans against the wrong dimensions: the annex's contents page — stored landscape, text typeset sideways, displayed portrait by `/Rotate 270` — read as a vertical band no strategy could parse, and the cascade landed on `numbering` with table values (`0.2 MtCO2eq`) as its only "chapters". The header-reconstruction logic inside `extract_tables` still runs in the stored space (its span-to-grid comparisons are internally consistent there); only the emitted bboxes are transformed. Unit tests: `test_spans_on_a_rotated_page_are_extracted_in_displayed_coordinates`, `test_drawings_on_a_rotated_page_are_extracted_in_displayed_coordinates`.
- **Blast radius:** exactly one document — a scan of all 40 PDFs finds `/Rotate` set on 7 pages of this annex and nowhere else; every other document's extraction is byte-identical, and the baseline diff confirms no other document moved.
- **Kind:** extraction change (eval snapshot rebuilt with `make_input.py`; held-out acceptance measured once, not tuned)

| Summary | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| held out, raw, before | 4 | 1 | 0.62 | 0.63 | 1.00 |
| held out, raw, after | 4 | 1 | **0.85** | **0.84** | 1.00 |
| tuning, raw/published, before = after | 10 | 4 / 6 | 0.83 / 0.85 | 0.69 / 0.78 | 0.97 |
| all, raw, before = after | 14 | 5 | 0.77 | 0.67 | 0.98 |

**Per-document changes:**

| Document | Tree | Metric | Before | After | Reason |
|---|---|---|---:|---:|---|
| `climate-action-plan-2023-annex-of-actions` (held out) | raw = published | exact F1 / precision / recall | 0.00 / 0.00 / 0.00 | **0.95 / 1.00 / 0.90** | the contents page now parses: 20 entries with printed pages (gold's printed→PDF offset is a constant +7), 19 chapters placed, every one on its exact gold page; method `numbering` → `toc`, `InvalidStructure` cleared |

The two absent gold chapters, both left as recorded residuals rather than fixed (this is a held-out document; the change was implemented from the extraction defect and measured once):

- `RE | Research` — its divider heading is artwork: `TocEntryNoHeading` ("matched only below the score floor").
- `EL | Electricity` — its contents line ends `33.` (a trailing period after the page number), which the suffix split does not read, so the entry never forms. A `\d\.?$` tolerance in `_split_toc_suffix` would fix it, but that rule change is held until a tuning document exhibits the shape.

**Documents without gold:** production `InvalidStructure` 11 → 10 (this document). `compare.py` (expected.json regenerated): the annex goes `numbering 4 nodes, 1 issue` → `toc 19 nodes, 0 issues, match rate 95%`. No other document changes method, node count or slugs; no override orphaned.

**Notes:** FOLLOWUPS §2 said "its contents page uses spaced dot leaders that `DOT_LEADER_RE` does not see … start there" — that was a misdiagnosis: the spaced leaders are readable once the page's coordinates are in the displayed space (`_split_toc_suffix` splits on spaces and dots alike; the rotation, not the leaders, was the blocker). The bundle rebuilds `publishable: true`: 20 chapters in reading order (front matter, Annex of Actions Guide, Glossary, then the sectors), coverage gaps none with p. 102 declared furniture (zero raw blocks, zero figures). The two missing chapters' content sits inside their neighbours (EL's pp. 40–44 inside Carbon Pricing, RE's pp. 12–19 inside Policy to Date) — the same artwork/divider family as CAP 2023's `Ensuring a Just Transition` and the 2025 annex's Marine divider, all recorded in FOLLOWUPS §3. The document stays held pending the human hold-lift review.

### fix-detect-structure-document-quirks — before (2026-12-03)

Gold was extended from 14 to 17 documents before this change started. The new
gold files (`ev-infrastructure-strategy` 8 chapters, `moving-together-strategy`
18, `climate-action-plan-2024` 27) were drafted from the printed contents and
body pages with no reference to detector output, and approved by the
maintainer on the page review server. `ev-infrastructure-strategy` was removed
from `no_toc.json` at the same time: the earlier ruling (2026-11-22) said its
contents could not be transcribed, but every top-level entry could be tied to a
start page.

Scores against the committed detection snapshot (this is the "before" row for
the change; source: `score.py` without `--live`, which reads the same trees as
`eval/input.json`):

| Summary (raw tree) | Documents | Fully correct | Exact F1 (macro) | Page attribution (macro) | Title accuracy (macro) |
|---|---:|---:|---:|---:|---:|
| all | 17 | 6 | 0.83 | 0.75 | 0.97 |
| tuning | 13 | 5 | 0.83 | 0.72 | 0.96 |
| held out | 4 | 1 | — | — | — |

Documents this change targets:

| Document | Gold | Pred | Exact F1 | Method | Note |
|---|---:|---:|---:|---|---|
| `ev-infrastructure-strategy` | 8 | 10 | 0.56 (P 0.50, R 0.62) | toc | the bogus `Infrastructure` chapter plus two other wrong boundaries |

The three other documents the continuation-page probe flagged are already fully
correct and do **not** use the TOC strategy, so this change cannot reach them:
`moving-together-strategy` (outline, exact F1 1.00),
`national-roads-2040-final-report` (outline, 1.00) and
`climate-action-plan-2024` (outline, 0.94; its 3 missing chapters are an
outline/artwork question, not a TOC one). They stay in scope as evidence for
the rule, not as targets. A change in `detection_method` for any document is
therefore a regression signal to investigate.

`code-of-practice-recreational-craft` has no gold; its one candidate join
(2.1.9 `… personal / watercraft`) is measured by the fixture test only.

### fix-detect-structure-document-quirks — after (2026-12-03)

Both fixes landed: the continuation page is accepted when its numbers carry on
from the TOC page, and a wrapped title whose page number sits on its first line
joins the hanging-indented second line. Corpus effect: **one document changed**
(`ev-infrastructure-strategy`, 35 → 62 nodes); no other document changed tree,
method or slug, and no override is orphaned. `expected.json` was refreshed for
the three documents whose fuller TOC lifts their diagnostic counts:
`ev-infrastructure-strategy` 35 → 62 TOC nodes, `moving-together-strategy`
33 → 98 (match rate 0.971 → 0.980), `climate-action-plan-2024` 31 → 49
(0.966 → 0.978). Only ev-infra's published tree changes; the other two keep
their outline tree.

| Document | Gold | Pred | Exact F1 | P | R | Pages | Titles | Note |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| ev-infrastructure-strategy | 8 | 11 | 0.63 | 0.55 | 0.75 | 63% | 100% | before: 0.56 / 0.50 / 0.62, 51% |

Corpus summary unchanged outside ev-infra: raw tree 6/17 fully correct, exact F1
macro 0.83; published tree 8/17, 0.85.

**What changed in the ev-infra tree.** The bogus `Infrastructure` chapter that
swallowed pp. 45–92 is gone. Six chapters are placed on their gold pages:
Policy and Context (16), Fundamental Principles (21), Electricity Network Demand
(27), Existing & Future Technologies (34), Delivering Infrastructure (45) and
Implementation (58). Recall 0.62 → 0.75, page attribution 51% → 63%, and the
`TocEntryUnmatched` count fell from 12 phantoms to 3 real residuals.

**Residuals (not caused by these fixes, recorded, not fixed):**

- The two appendices are not placed: the divider prints `APPENDIX` (32pt), the
  letter (`A`, 119pt) and the title (`Personas & Journeys`, 37pt) as separate
  lines, so the TOC entry `Appendix A Personas & Journeys` has no single body
  line to match (`TocEntryUnmatched`). Same divider family as CAP 2023's
  `RE`/`EL` and the 2025 annex's Marine divider (FOLLOWUPS §3).
- The five front-matter rows the contents prints at chapter indent (Acronyms,
  Foreword, Introduction, User Needs, Strategy Structure) are detected as
  chapters, as the detector has no shading information (the page's one fill
  rectangle covers the shaded rows, but spans carry no fill). Gold follows
  R2.4 and excludes them, so they are precision errors until an override groups
  them. Grouping front matter is a curation decision, not a parser rule.
- Three unmatched entries remain (`Climate Action Plan` below the score floor;
  `Principle 2` and `Principle 5` title text not printed on their pages).

### Number glued to an all-caps chapter title — after (2026-12-03)

`NUMBER_PREFIX_RE` now reads a number printed straight against an all-caps
title as the heading number (`2CONSTRUCTION…`, `10NAVIGATION…`); a short capital
run (`3D`, `2A`) is left alone. Corpus effect: **one document changed**,
`code-of-practice-fishing-vessels-under-15m` 135 → 140 nodes — chapters 2, 4, 5
and 6 appear as chapters and chapter 3 stops binding to `3.2.1 Stability`
(`3 STABILITY` on p23, `STABILITY` on p24). No gold metric changed; the
document's own gold is still unreviewed, so it is not scored yet.

`expected.json` is unchanged by this rule (the comparison snapshot counts TOC
material, which this does not touch).

### Gold extended to 20 — scores after this change (2026-12-03)

The three investigation drafts were reviewed and approved, so all 20 gold
documents now score. Raw tree, current code:

| Document | Gold | Pred | Exact F1 | P | R | Pages | Titles |
|---|---:|---:|---:|---:|---:|---:|---:|
| ev-infrastructure-strategy | 8 | 11 | 0.63 | 0.55 | 0.75 | 63% | 100% |
| code-of-practice-fishing-vessels-under-15m | 16 | 14 | 0.60 | 0.64 | 0.56 | 60% | 89% |
| code-of-practice-recreational-craft | 16 | 18 | 0.59 | 0.56 | 0.62 | 51% | 100% |
| national-investment-framework-for-transport-in-ireland | 10 | 6 | 0.50 | 0.67 | 0.40 | 18% | 100% |

No metric dropped on any of the 17 documents that had gold before this change
(`score.py` reports only the four new documents under "change from baseline").
Corpus: 6 of 20 fully correct.

These four scores are the honest baseline for the follow-up work recorded in
`openspec/changes/fix-detect-structure-document-quirks/review.md`: NIF's six
missing chapters are the `Section N:` label, cop-fishing's gap is the
contents-loop swallow (rule A) and repeated-title binding, and cop-rec's is the
empty heading-only sections plus two-column ordering. None is fixed by this
change, by the maintainer's scope decision.
