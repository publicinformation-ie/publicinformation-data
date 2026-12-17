## 1. Baseline

- [ ] 1.1 Locate the pages of the named figures (governance chart, Figs 5.1, 5.2, 15.1, "Gap to Target") in the source PDFs and record them, with the round-2 audit counts, in `openspec/changes/archive/2026-12-17-repair-document-text-and-tables/baseline.md` (was task 1.2).

## 2. Curation (owner reviews every entry)

- [ ] 2.1 Transcribe the CAP26/27 p.35 governance chart into `documents.yml` (was task 7.3; see the archived design D8 draft). Check each cell against pp.34–37.
- [ ] 2.2 Curate `text_alternatives` for Figs 5.1, 5.2, 15.1 and "Gap to Target", with `source_pages` (was task 7.4).
- [ ] 2.3 Extend `status_glyphs` to alias keys (for example `tick: Delivered`) and image placeholders, test first, then curate the maps for the glyph-only progress reports (was task 10.3).
- [ ] 2.4 Curate `infographic_subset` statements and counts where the document states them. Add the assembly log for undeclared candidates (was task 10.4).

## 3. Owner decision

- [ ] 3.1 Decide whether to build the round-2 table repairs in the archived design D10: Industry-row splitting, unanchored IDs and the contents-page rebuild (was task 10.2). If no, record the decision here and drop them.

## 4. Known limitation

- [ ] 4.1 Find a join guard that rejects a new table with a blank top-left all-`th` header but keeps the seven real continuations in `join-guard-evidence.md`. Then remove the strict xfail. If none is robust, keep the xfail and close this task.

## 5. Release

- [ ] 5.1 Republish the corpus at contract 3.4.0. Compare with main, regenerate `public/status.json` last, and run the tests.
