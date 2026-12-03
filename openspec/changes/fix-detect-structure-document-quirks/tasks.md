# Tasks

## 0. Gold first (the measure of "good", fixed before any detector change)

- [x] 0.1 Draft gold chapter lists per `eval/gold/GUIDELINE.md` for `ev-infrastructure-strategy` (TOC pp. 4–5), `moving-together-strategy` (pp. 3–4) and `climate-action-plan-2024` (pp. 3–4), transcribed from the printed contents pages and body pages only (never from detector output), with `reviewed: false`, `annotator` naming the drafter, and `notes` citing the rules applied; verify `gold.py` validation passes and that `score.py` excludes them as unreviewed
- [x] 0.2 Maintainer reviews each draft against the PDF and sets `reviewed: true` (or corrects it); verify `score.py --live` now scores 17 documents
- [x] 0.3 Record the pre-change scores of all 17 gold documents in `eval/RESULTS.md` as this change's "before" row. `national-roads-2040-final-report` gold already lists TOC pp. 3–4, so its before score already measures D1
- [x] 0.4 Define acceptance in `review.md` before any fix: (a) no metric drops on any of the 14 existing gold documents; (b) each new gold document and national-roads improve, with "fully correct" as the target and any shortfall explained; (c) no non-gold document moves unless the fix explains it. Wrapped section-level titles (2.1, 3.3, …) are below what gold scores, so the fixture tests in 1.3 cover them

## 1. Evidence and fixtures

- [x] 1.1 Copy the probe scripts (`probe_continuation.py`, `probe_join.py`, `probe_join_corpus.py`) into `probes/` in this change, with a README line on how to run them; verify each runs against main's `extract_pages` output and reproduces the numbers in proposal.md (4 header-guard-only pages; 7 candidate joins)
- [x] 1.2 Add real-page fixtures for ev-infrastructure-strategy pp. 4, 5 and 45 under `pipelines/document_pipeline/tests/fixtures/`, trimmed to what the tests need; verify with `uv run pytest pipelines/document_pipeline/tests/test_fixture.py -q`
- [x] 1.3 Write failing tests reproducing the symptoms: page 5 is not part of the TOC; `Infrastructure` and the other wrapped lines are separate entries; verify they fail for the stated reason with `uv run pytest pipelines/document_pipeline/tests/test_detect_structure.py -q -k ev_infra`

## 2. Continuation pages (D1)

- [x] 2.1 Implement page-number continuity in the continuation-page test (roman or missing numbers stay excluded); add the "numbers restart" negative test; verify 1.3's continuation test and the existing `test_detect_structure.py` tests pass
- [x] 2.2 Re-run detect_structure over all 40 documents into the scratch area; diff against the baseline; verify only the 4 measured documents move, and record each one's TOC entry count and node count before and after
- [x] 2.3 Re-run `probe_join_corpus.py` with D1 in place; verify any new candidate joins from the newly parsed pages are genuine wraps before starting 3

## 3. Wrapped titles (D2)

- [x] 3.1 Implement the hanging-indent join branch with a named overlap constant; add the "unnumbered paged entry stays separate" negative test; verify 1.3's join tests and the full document pipeline suite pass
- [x] 3.2 Re-run over all 40 documents and diff; verify the moved set is exactly the documents with candidate joins plus those from 2.2, and that ev-infrastructure-strategy has no `Infrastructure` chapter and has `Delivering Infrastructure` and `Implementation` chapters

## 4. Review and records

- [x] 4.1 For every moved document, compare the new tree with its printed TOC; check `override.json` entries for orphaned slugs; write the per-document results to `review.md` in this change
- [x] 4.2 Run `eval/score.py --live` and append a section to `eval/RESULTS.md` (before/after per gold document, no unexplained regressions)
- [x] 4.3 Update `steps/detect_structure/README.md` (continuation-page and join rules); verify the README matches the code
- [x] 4.4 Ask the maintainer to sign off on any moved document from the 22 route-identical set (recorded in `review.md`): no document outside ev-infra moved, so nothing to sign off; the amended target in 0.4/2 was decided 2026-12-03

## 5. Root-cause the other documents (investigate first; each fix needs a maintainer decision)

- [x] 5.0 Before proposing any fix in 5.1–5.3, draft gold for that document (same rules as 0.1/0.2: from the printed TOC, `reviewed: false` until the maintainer reviews it), so the proposed fix is judged against it
- [x] 5.1 `code-of-practice-recreational-craft` (outline, 161→149, BoundaryUnmatched 24): find which sections dropped and why; write the finding and a proposed fix (or "accept") into `review.md`, and ask before implementing
- [x] 5.2 `code-of-practice-fishing-vessels-under-15m` (toc, chapter reshuffle): same deliverable as 5.1
- [x] 5.3 `national-investment-framework-for-transport-in-ireland` (BoundaryUnmatched 57): same deliverable as 5.1

## 6. Hand-back

- [x] 6.1 Full suites green: document pipeline, root, `pyright`; verify `public/` is untouched (`git status --short public/` empty)
- [ ] 6.2 Re-run the cached downstream chain (no uncached `convert_pdfs`) to regenerate the candidate. Then re-run `route-parity.py` in the web repo's change folder and update its `validation.md` task 6.1. Verify that route-changes.md reflects the fixed candidate

## Workflow follow-up

- 2.0.0 publish (`adopt-marker-html-conversion` 9.2) is ASK-gated and happens after this change, not in it.
