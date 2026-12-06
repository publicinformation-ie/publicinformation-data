# Handoff: write the missing heading-only sections (2026-12-03)

Written for a fresh session with no prior context. Start a **new worktree** of
the data repo and a new OpenSpec change. This file is the record of the finished
`fix-detect-structure-document-quirks` work and the entry point for the next one.

## Why this work exists

The 2.0.0 HTML bundle publish (`adopt-marker-html-conversion` 9.2) is waiting.
The maintainer decision is: fix the remaining route losses first, then publish
once. The remaining blocker is that `assemble_html` does not write a section
whose heading matched but whose body is empty (**heading-only sections**). That
costs 12 section routes in `code-of-practice-recreational-craft` and 8 in
`code-of-practice-fishing-vessels-under-15m` (measured 2026-12-03; see below).
The maintainer chose **fix before publish** over publishing with the loss.

## State at handoff

Data repo (worktree): `/Users/gingertechie/.local/share/opencode/worktree/06273e/fix-detect-structure-document-quirks`,
branch `fix-detect-structure-document-quirks`, 12 commits ahead of `main`
(`71d40192`), **not merged and not pushed**. `public/` untouched. Suites at the
last commit: document pipeline **845 passed, 4 skipped**; root **882 passed,
9 skipped, 1 xfailed**; `pyright` **0**. The 1 xfail is the hold-message parity
test, which goes strict by itself when the publish regenerates
`public/documents/index.json`.

Web repo: `/Volumes/ext/dev/publicinformation/publicinformation-web`, `main`,
**2 local commits ahead, not pushed** (`c10f06e`, `e90c3d9`): route parity
re-run and the seed/build numbers, both in
`openspec/changes/2026-12-02-accept-document-bundle-2-0/`.

No publish has happened. The live site still serves 1.x.

## What the finished change did (do not redo)

Four fixes, each measured over all 40 documents:

| Commit | Fix | Corpus effect |
|---|---|---|
| `c6fcde2c` | TOC continuation page accepted when right-column numbers carry on from the TOC page (not only when the header names contents); wrapped title joins when the page number sits on its **first** line and the second line is hanging-indented | `ev-infrastructure-strategy` only: bogus `Infrastructure` chapter gone, F1 0.56 → 0.63, 6 of 8 chapters on gold pages |
| `f35a5fd1` | `assemble_html/cut.py` reads a printed column pipe (`1.1 \| Introduction`) as a space on both sides | no tree changes; 51 of NIF's 57 `BoundaryUnmatched` |
| `ffb9980b` | `NUMBER_PREFIX_RE` splits a number glued to an all-caps title (`2CONSTRUCTION…`), requiring four capitals so `3D`/`2A` stay | `code-of-practice-fishing-vessels-under-15m` only: 135 → 140 nodes |
| `94f2baae` | Gold extended to 20 documents, all reviewed | before/after scores in `eval/RESULTS.md` |

**Measure of "good"** (keep using it): 20 reviewed gold documents, score with
`score.py --live`; no metric may drop on any; a moved document must be explained.
Gold scores after the change: ev-infra 0.63, cop-fishing 0.60, cop-rec 0.59,
NIF 0.50.

**Candidate and parity (already regenerated, 2026-12-03):** 38 documents,
1,295 sections; web seed and build pass; Pagefind indexes 1,277 pages. Route
parity against live 1.x: **22 of 37 identical, 15 changed** — 57 new, 140
removed (95 renumbered, 12 moved, 33 dropped).

## The next change: write heading-only sections

**Cause.** `assemble_html/cut.py:128-148` drops the matched heading block from
the section body. `assemble_html/process.py:244` (`if not html.strip():`) then
writes no file for a section left with no blocks. 1.x kept the heading text, so
the route survived there. Full evidence in
`openspec/changes/fix-detect-structure-document-quirks/review.md`.

**Losses (2026-12-03).** cop-rec 12: 1.3, 1.4, 1.5, 1.8, 5.4, 11.7 are printed
heading-only; 1.2.3.2, 1.6.2, 3.1, 7.8, 10.9, 11.6 have real text that is
published under a neighbour (a two-column ordering defect, **not** this
change's problem). cop-fishing 9: the overviews of 1.4, 2.1, 2.2, 2.3, 3.2 and
9.1, 9.2, 13.1, 14.1. Heading-only parents with child sections exist in other
documents too (EMRA 8, CAP 2023 6), so the rule must be measured corpus-wide.

**Design questions the new change must settle (with the maintainer):**
1. Write the section when the **heading block itself** is its only content
   (keep the heading rather than dropping it)? That restores the printed title
   and the route with no invented text.
2. Only when the section has children, or also when it is a leaf?
3. Does the page and word count come from the heading block, and does that
   change coverage/recall gates or `validate_split`?

**Acceptance:** the 21 routes return; `score.py --live` shows no gold metric
drop; the document pipeline and `pyright` stay green; `public/` untouched; the
candidate is regenerated and route parity re-run afterwards (expected: cop-rec
149 → 161, cop-fishing 131 → 140, identical/changed split may move).

## Also open (measured, deliberately deferred — do not assume they are in scope)

| Item | Effect | Where |
|---|---|---|
| Contents title loop swallows the row below | cop-fishing would gain chapters 10, 11 and 5 annexes (140 → 158); CAP 2023 TOC 129 → 246 entries | `_parse_toc_page` separate-number loop |
| `Section N:` chapter label | NIF's 6 missing chapters return; every NIF route changes | `_CHAPTER_LABEL_RE` |
| Duplicate titles bind by title only | 15 silent drops in cop-fishing; blocks the rule above | `from_toc` |
| Side-by-side headings silently skipped | 3 NIF sections dropped with no error | `from_toc` `if key in used: continue` |
| Two-column ordering by page+y | 6 cop-rec bodies in the wrong section; divider pictures leak | `assemble_html/cut.py:92,101` |
| Wrong-page outline bookmarks | 3 cop-rec entries (2.4 is two pages early, ~2,000 words) | `resolve_outline_positions`; per-document `override.json` is the low-risk route |
| Missing bookmarks | cop-rec pages 1–38 form one lump; appendices inside 11.11 | outline |

## Rebuilding the candidate without spending compute (copy this, it is fiddly)

`convert_pdfs` must NOT be run, and no models may be downloaded. The conversions
are cached in the **main checkout** at `.cache/document_pipeline`. In a fresh
worktree:

1. `export DOCUMENT_PIPELINE_STORE=/Volumes/ext/dev/publicinformation/publicinformation-data/.cache/document_pipeline`
2. Symlink read-only upstream outputs into the worktree's step dirs:
   `extract_pages/output.json` and `extract_pages/pages`,
   `detect_graphic_pages/output.json`, `rasterise_graphic_pages/output.json` and
   `rasterise_graphic_pages/assets`, `extract_figures/output.json` and
   `extract_figures/assets`, `fetch_pdfs/output.json`.
3. **Copy** (do not symlink) `convert_pdfs/output.json` and
   `clean_text/output.json` into the worktree step dirs: the steps derive their
   `steps_dir` from `Path(input).resolve().parents[1]`, so a symlinked input
   makes them read the **main** checkout's unmodified outputs.
4. Run, in order, from the worktree's `pipelines/document_pipeline`, with
   `PYTHONPATH=".:../../src"`: `detect_structure/process.py --input <main
   extract_pages/output.json> --force`; `assemble_sections/process.py --input
   steps/clean_text/output.json --force`; `assemble_html/process.py --input
   steps/convert_pdfs/output.json --force`; `publish_bundles/process.py --input
   steps/assemble_html/output.json --public-root <worktree>/.cache/document_pipeline/candidate-public/documents --force`.
5. Remove every symlink and copied file afterwards, so nothing can write into
   the main checkout through a link.

Seeding the web repo: serve `candidate-public/documents` on a local port
(`python3 -m http.server`), then `DOCUMENTS_BASE_URL=http://127.0.0.1:<port> npm
run seed:documents` in the web repo, then
`python3 openspec/changes/2026-12-02-accept-document-bundle-2-0/route-parity.py`.

Pitfalls found the hard way: a missing `extract_figures/output.json` makes
figure pages look like coverage gaps (19 documents not publishable); a missing
`rasterise_graphic_pages/assets` fails assembly for 9 documents; a symlinked
`convert_pdfs/output.json` silently reads the main checkout's detector.

## Rules that still apply

- **Publish (9.2) is ASK-only.** Never run `publish_bundles` without
  `--public-root`, and never touch `public/` or push without being asked.
- **Never run `convert_pdfs` over uncached documents, and never download
  models,** without explicit permission. A go-ahead covers one run.
- Run conversions with 1 worker.
- Fail closed: write an error rather than guessing, and record every exclusion.
- Do not reorganise or overwrite unrelated uncommitted work.

## Where things are

- Finished change: `openspec/changes/fix-detect-structure-document-quirks/`
  (`proposal.md`, `design.md`, `specs/`, `tasks.md`, `review.md` with the full
  findings table, `probes/` with the evidence scripts).
- Earlier change and the 9.1/9.2 state:
  `openspec/changes/adopt-marker-html-conversion/` (tasks 9.1 satisfied by web
  `b7df4ac`; 9.2 open).
- Step: `pipelines/document_pipeline/steps/{detect_structure,assemble_html,publish_bundles}/`;
  `assemble_html/process.py:244` and `cut.py:128-148` are the next change's sites.
- Gold: `steps/detect_structure/eval/gold/` (20 documents), guideline in
  `gold/GUIDELINE.md`; review page: `eval/review_server.py` (LAN, no auth, writes
  only the gold dir).
- Candidate: `<worktree>/.cache/document_pipeline/candidate-public/documents`.
