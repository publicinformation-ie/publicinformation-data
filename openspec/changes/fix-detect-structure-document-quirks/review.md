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
   rise; "fully correct" (8/8 chapters on their gold pages) is the target. The
   bogus `Infrastructure` chapter must not exist, and `Delivering
   Infrastructure` (p45) and `Implementation` (p58) must.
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

## Per-document tree review

(pending)
