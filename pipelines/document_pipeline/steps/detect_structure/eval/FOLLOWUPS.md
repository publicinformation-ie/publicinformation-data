# Follow-ups after `improve-chapter-split-accuracy`

Written for a new session. Everything here is something the change found but did not fix. Evidence for each is in [`RESULTS.md`](RESULTS.md); the design and decisions are in `openspec/changes/improve-chapter-split-accuracy/` (or its archive).

Run the report from `pipelines/document_pipeline`:

```bash
PYTHONPATH=".:../../src" python steps/detect_structure/eval/score.py            # gold scores + diff vs baseline
PYTHONPATH=".:../../src" python steps/detect_structure/eval/production_view.py  # all 40 documents, production path
```

State at hand-over: tuning 10 documents, 5 fully correct, exact F1 0.81; held out 4 documents, 1 fully correct, exact F1 0.62 (unchanged by the change).

## 1. Fix before relying on the regenerated bundles

### 1.1 `assemble_sections`: slug collision duplicates a section — FIXED (2026-11-22)
Fixed on branch `fix/assemble-sections-slug-collision`. `build()` now de-duplicates the `chapter/slug` composite key per boundary: the chapter keeps the reserved `overview` slug for its preamble, a colliding node is suffixed `-2`, `-3`… (the `dedupe_slugs` convention), and a `SectionSlugCollision` error is logged. Regression test: `tests/test_assemble_sections.py::test_a_node_slugged_overview_gets_a_suffixed_slug_rather_than_sharing_the_preamble_file`. The national-cycle bundle regenerated accordingly: preamble `overview` pp. 63–64, the real node `overview-2` pp. 198–500 (129,534 words once), `full.md` −143 KB, and a re-scan of all 40 bundles finds no duplicate section file anywhere.

### 1.2 `national-cycle-network-plan`: one chapter spans pages 63 to 1107 — RESOLVED (2026-11-22, human decision)
The back matter is not appendices of the Plan but **two separately-authored statutory reports bound into the same PDF**: the SEA Environmental Report (Updated) behind the Plan's `Appendix G` divider (pp. 193–493, containing the `Appendix B: Corridor option assessment tables` at pp. 302–448) and the Appropriate Assessment Screening and Natura Impact Statement (pp. 494–1107, Appendices A–D at pp. 567–1100). The human chose to **split them into their own chapters**. The gold grows 8 → 10 chapters with new rulebook rule **R1a** (a bound-in report is a chapter of the bundle); the detector stays TOC-faithful by R1, and `detect_structure/override.json` promotes the two supplemented nodes (`overview` → "SEA Environmental Report (Updated)" at p. 193; `2-methodology` → "Appropriate Assessment Screening and Natura Impact Statement" at p. 494, `number` nulled). Measurement in RESULTS.md 1.2: the published tree is unchanged everywhere (tuning 0.81 / held-out 0.62 / all 0.75; this document 10/10 fully correct post-override); only its raw tree drops (exact F1 1.00 → 0.89, page attribution 1.00 → 0.17), by design and explained. Bundle regenerated: MELF is pp. 63–192 with its four real sections; the two reports are their own chapters. Teaching the detector to find bound-in reports generally (option C) was considered and **deferred**: this PDF has no outline to lean on, so a general rule would guess at report title pages, and 6 documents carry `Appendix` headings that would each need gold review first (RESULTS.md 1.2 notes).

## 2. Documents still held (`hold:` in `documents.yml`)
Lifting a hold is a hand decision. None was lifted.
- `climate-action-plan-2023`: RESOLVED at the structure level (RESULTS.md 1.3, 2026-11-22). The seven missing chapters were one parse bug: contents pages 5 and 7 carry the repeated `Contents` header in the right column, so the start-after-title rule discarded every row on those pages; an occurrence tie-break in document order also takes chapter 11's divider at p. 116 over its p. 128 artwork repeat. Now 25 of 25 gold chapters (one documented ±1: `Ensuring a Just Transition` at p. 68 against the p. 67 divider, which is four stacked 40 pt lines), and the bundle rebuilds `publishable: true` with pp. 2 and 283 declared furniture. Still held pending the human hold-lift review — check the non-monotonic chapter `order` fields (order 101 sits between 100 and 200) and the stale hold message ("collapses it to two chapters") when lifting.
- `climate-action-plan-2025-annex-of-actions`: RESOLVED at the structure level (RESULTS.md 1.4, 2026-11-22). The Marine Environment chapter now sits at its p. 55 divider via a hand override (its TOC entry had anchored on the p. 3 code-legend row, out of order); pp. 94–95 are declared furniture. The bundle rebuilds `publishable: true` with 16/16 chapters fully correct post-override. Still held pending the human hold-lift review; the hold message ("InvalidStructure") is stale. The out-of-order anchor match is the same family as emra's and stays open as detector work (§3).
- `climate-action-plan-2023-annex-of-actions`: RESOLVED at the structure level (RESULTS.md 1.5, 2026-11-22). The blocker was never the spaced dot leaders (misdiagnosis — those parse fine): the contents page is stored landscape with its text sideways and displayed portrait by `/Rotate 270`, and `extract_pages` mixed stored-space span coordinates with displayed-space page dims, so the TOC read as a vertical band. Extraction now transforms rotated pages into displayed coordinates (blast radius: this one document — 7 pages, the only `/Rotate` pages in all 40 PDFs). The method goes `numbering` → `toc`: 19 chapters, every placed boundary exact (held-out exact F1 0.00 → 0.95, precision 1.00), `InvalidStructure` 11 → 10. Two residuals left un-fixed by design (tuning on a held-out document is forbidden): `RE | Research` (artwork divider, below the score floor) and `EL | Electricity` (its contents line ends `33.`, a suffix-split tolerance to add only when a tuning document exhibits it). The bundle rebuilds `publishable: true` with p. 102 declared furniture. Still held pending the human hold-lift review.

## 3. Detector work not done

- **Held-out set did not move.** Two held-out documents were already right. `national-ports-policy` (method `outline`, exact F1 0.50) has an outline that disagrees with its printed contents; this is the same family as GDA's `PART A/B`, a stated non-goal of the change. The change gives no evidence yet that its rules generalise. Treat the held-out set as the acceptance test for the next change, and do not tune on it.
- **Reconcile the outline with the printed TOC** (GDA `PART A/B`, ports). Larger design question; deliberately left out.
- **`emra-regional-spatial-and-economic-strategy`** (exact F1 0.48): artwork chapter titles match at the wrong page (`People and Place` and `Economy and Employment` both match p. 243, against p. 42 and p. 120). This needs an anchor-consistency check on matched chapters (matches out of TOC order), which is a different rule from D8. Left-edge roman folios (`ii`, `iii`) also still become junk TOC entries.
- **D8, guarded placement by printed page, is not merged.** It is preserved on branch `experiment/d8-guarded-placement` (commit `61ed78b7`). It improved no gold document, so it was reverted under the results-log protocol. It made 21 plausible placements in five documents that have no gold. To evaluate it, annotate one of them (`national-investment-framework-for-transport-in-ireland` is the best candidate: numbered `Section N:` chapters), then re-run the branch. If it scores, merge it.
- **GDA** (`gda-transport-strategy-2022-2042`, exact F1 0.14): outline pages are one page off from gold throughout; `Enviromental` + `Assessment` do not merge because their bookmark names the page before the heading (task 3.3 of the change is open for this reason).
- **TOC with the page number on the first line of a wrapped entry** is the opposite of the layout the wrapped-entry rule handles. `sustainable-mobility-policy-year-two-progress-report` has one wrong join. It is logged as `TocEntryUnmatched`.
- **`connecting-ireland-rural-mobility-plan`**: garbled subset-font text layer (`%HQH´WV…`). Stated non-goal; needs OCR or a font fix upstream.

## 4. The D4 section-loss trade-off (decide)
`SupplementHeadingRejected` removes numbered sections from six published trees (CAP 2023 213 to 158 nodes, emra 83 to 53, national-cycle, ev-infrastructure, CAP 2025 annex, fishing). Most of the rejected headings in the first four are real sections, rejected because the chapter that owns them was not matched in the right place. The repo rule (an explicit error beats a confidently wrong value) was applied. The alternative is to keep any heading whose number matches some TOC chapter and accept that some sit under the wrong chapter. Revisit once the chapter-matching problems above are fixed, since that recovers most of the sections.

## 5. Housekeeping
- **Open tasks in the change:** 3.3 (the `Enviromental` half of its verify clause — GDA outline merge work, listed with the detector backlog in §3). 9.2 closed 2026-11-22 on `chore/detect-structure-housekeeping` (all four suites green, pyright clean). Archive the change once 3.3 is accepted or explicitly deferred.
- **Root test failure:** `tests/test_dataset_discovery.py::test_every_latest_dataset_csv_is_linked_from_get_the_data` fails on any fresh checkout, including the commit before this work, because the gitignored combined FOI files are not built. Run `python scripts/build_foi_combined.py` first.
- **Stale override:** REMOVED 2026-11-22 (`chore/detect-structure-housekeeping`): `road-safety-strategy-phase-2-action-plan-2025-2027` deleted from `override.json` — it targeted a document that is not in `documents.yml` or the 40-document snapshot, so it matched nothing. Re-add an override if the document is ever added back.
- **`eval/input.json`** is an LFS snapshot of `extract_pages` output. Rebuild with `eval/make_input.py` after any change to extraction, and re-baseline with `score.py --refresh-baseline` only after writing a `RESULTS.md` entry (the protocol is at the top of that file).
- **Annotation setup** (not committed): `steps/fetch_pdfs/pdfs` and `output.json` in a worktree are symlinks to the main checkout's copies; the gold review page is `eval/review_server.py` (LAN, port 8765).

## 6. Salvaged from the `write-heading-only-sections` handoff (2026-12-04, recorded 2026-12-14)

The handoff snapshot (`openspec/changes/write-heading-only-sections/handoff-2026-12-04.md` on the deleted branch, tip preserved as local tag `archive/write-heading-only-sections-2026-12-04`) described the documents 2.0.0 publish. Its publish state is superseded (bundles are now on the 3.x contract); the still-open items are:

- **Two-column ordering** (`steps/assemble_html/cut.py` sorts by page then y): publishes some body text under a neighbouring section. Known defects were listed in `public/CHANGELOG.md` under `[documents 2.0.0]`. Changing the sort affects every document, so measure corpus-wide before changing it.
- **Deferred structure fixes** with measured effects in `openspec/changes/fix-detect-structure-document-quirks/review.md`: contents title loop swallowing the next row; `Section N:` chapters; duplicate-title binding; silently skipped side-by-side headings; wrong-page and missing bookmarks. Check each against `RESULTS.md` first — several families have been addressed since.
- **CAP 2023 and its annex** were held at handoff (chapter order; two missing chapters). Check the current `hold:` state in `documents.yml` and §2 above before acting.
- **Done since handoff, do not redo:** the `publish_bundles` guard — it now refuses to run on missing or inconsistent inputs (`003887a7` and successors) instead of risking an empty index and orphan deletions.

Durable notes from the handoff's "Things that cost time":

- Web CI seeds and builds on separate runners: a local web `npm run build` does not test the hand-off; `scripts/seed/documents/ci-package.test.ts` in the web repo covers the packaging.
- `route-parity.py` matches on section slug, so some `overview` rows point at unrelated chapters. No redirects were added (decision).
- There is no 1.x publish path any more; rollback of the 2.0.0 publish was `git revert 44db3450`, then rebuild the web site (see `steps/convert_pdfs/README.md`).
- A new worktree needs `scripts/build_foi_combined.py` run before the root tests pass.
- Archive the OpenSpec changes `adopt-marker-html-conversion`, `fix-detect-structure-document-quirks` and `write-heading-only-sections` once their tasks are accepted as done. Parked archive work for four changes sits in local tag `parked/stash-0-actions-rss-2026-12-11` (2026-12-11 stash) — review before discarding.
