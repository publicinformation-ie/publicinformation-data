## Why

`repair-document-text-and-tables` shipped the automatic text and table repairs at bundle contract 3.4.0 on 2026-12-17. The maintainer chose to ship it without the tasks that need owner curation or an owner decision, and moved them here. These tasks do not change the bundle contract. Each one republishes the corpus at 3.4.0.

## What Changes

- Curate a transcription of the CAP26/27 p.35 governance chart (moved task 7.3).
- Curate `text_alternatives` for CAP figures 5.1, 5.2 and 15.1 and "Gap to Target" (moved task 7.4).
- Finish `status_glyphs`: support the alias keys and image placeholders that the design describes (the shipped code matches only literal glyph text), then curate the maps (moved task 10.3).
- Curate `infographic_subset` statements, and log undeclared infographic candidates in assembly (moved task 10.4).
- Owner decision: build the round-2 table repairs or drop them (moved task 10.2). `KpiCellAmbiguous` already shipped. The review's claim of 97 of 125 unanchored IDs did not reproduce: the CAP24 annex has 124 of 124 anchored.
- Locate the named-figure pages and record the round-2 counts in the baseline (moved task 1.2).
- Known limitation: the table-join continuation signal can join a new next-page table whose all-`th` header has a blank top-left cell. No such case exists in the corpus. Guards based on header matching broke real continuations, because the converter splits header cells differently on each page and promotes data rows to `th` (see `join-guard-evidence.md`). A strict-xfail test in `test_assemble_html_joins.py` records the case.

## Impact

- Code: `pipelines/document_pipeline/steps/assemble_html/` (`sanitise.py` for glyph aliases, `joins.py` only if a robust guard is found).
- Data: `pipelines/document_pipeline/documents.yml` curation entries, and republished `public/documents/`.
- No paid steps. `convert_pdfs` runs only on cached documents.
