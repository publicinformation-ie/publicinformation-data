# Proposal

## Why

Two TOC-parsing rules in `detect_structure` throw away genuine contents
entries, and some documents' chapter trees are wrong as a result. The worst
case is `ev-infrastructure-strategy`: half the document (pp. 45–92) is published
as one bogus "Infrastructure" chapter, both on the live 1.x site and in the
2.0.0 candidate. The 2.0.0 publish is waiting on these fixes (investigation:
`openspec/changes/adopt-marker-html-conversion/handoff-structure-fixes-2026-12-03.md`).

The evidence was measured across all 40 documents on 2026-12-03:

- **Continuation pages.** A page directly after the TOC is excluded when it
  shares a running header with the TOC page and that header does not name the
  contents. This guard excludes a page in 4 documents (`ev-infrastructure-strategy`
  p5, `moving-together-strategy` p4, `national-roads-2040-final-report` p4,
  `climate-action-plan-2024` p4). On inspection, all 4 are genuine contents
  continuations: they have no title of their own, and their printed page numbers
  continue in ascending order from the TOC page. None of the 40 documents has a
  page that the guard correctly excludes.
- **Wrapped titles.** Some TOCs print the page number level with the *first*
  line of a wrapped title and set the second line with a hanging indent. The
  join rule requires that the previous line has no page number yet, and that
  the line boxes do not overlap. Both conditions fail for these TOCs, so the
  second line becomes a phantom entry. A candidate rule joins exactly 7 lines in
  the corpus, all genuine wraps (6 in ev-infra, 1 in
  `code-of-practice-recreational-craft`). One of the ev-infra phantoms,
  "Infrastructure", is the entry that matched the chapter-5 divider and created
  the bogus chapter.

## What Changes

- A page directly after the TOC block that passes every other continuation test
  is also accepted when it shares a non-contents running header with the TOC
  page, provided its printed page numbers continue from the TOC page's last
  printed page. The test stays fail-closed: a page after a gap, a `List of …`
  page, a titled page, or a page whose numbers do not continue is still excluded.
- An unnumbered, unpaged TOC line joins onto the numbered entry above it, even
  when that entry already has its page number, if the line sits directly below
  it in the same type size, has a hanging indent past the entry's left edge, and
  is not a label. A small overlap of the line boxes counts as "directly below".
- Root-cause investigations, each with its own maintainer decision before any
  fix: `code-of-practice-recreational-craft` (outline, 161→149 sections),
  `code-of-practice-fishing-vessels-under-15m` (toc, chapter reshuffle), and
  `national-investment-framework-for-transport-in-ireland` (57 positional cuts).
- Out of scope: the held CAP 2023 documents; relaxing the supplement guard
  under unnumbered chapters; grouping frontmatter into chapters (a curation
  decision); the 2.0.0 publish itself.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `document-structure-detection`: the requirements "TOC continuation pages",
  "Pages that stay out of the TOC" and "TOC entry continuation" change.

## Impact

- Code: `pipelines/document_pipeline/steps/detect_structure/process.py`
  (`_continuation_pages` / `_shares_contents_header`, `_join_wrapped_rows`), its
  README, and tests with real-page fixtures.
- Data: the trees of at least `ev-infrastructure-strategy`,
  `moving-together-strategy`, `national-roads-2040-final-report`,
  `climate-action-plan-2024` and `code-of-practice-recreational-craft` change.
  Their section slugs, and so their published routes, change. Each changed
  document needs a reviewed tree diff before the 2.0.0 publish.
- No change to `public/`. Nothing is published by this change.
