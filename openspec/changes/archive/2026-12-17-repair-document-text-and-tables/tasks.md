# Tasks

## 1. Baseline audit

- [x] 1.1 Write a failing test, then add a read-only defect audit (`pipelines/document_pipeline/audit_text_defects.py`). For each published bundle it counts: fused superscript markers (against `extract_pages` spans), `<sup>` lost in `full.md`, joined compounds, adjacent or empty `**`, heading-level jumps, empty-key rows in keyed tables, page-split table pairs and repeated headers, all-empty rows, overhanging rows, spaced action IDs in key cells and prose, images with empty `alt` on OCR pages, flattened/unanchored action rows (CAP24 annex Industry), broken KPI cells (CAP24 Table 15.5; Tables 14.5/14.6 "280,0006"), broken progress-report contents tables, glyph-only status cells, and infographic subset labels. Verify: the test passes on fixture bundles, and running the audit over `public/documents/` writes nothing.
- [x] 1.2 MOVED to `curate-document-repairs` (2026-12-17, maintainer decision). Run the audit on the CAP corpus and save the output as `openspec/changes/repair-document-text-and-tables/baseline.md`. Verify the totals match design.md's evidence table: 182 fused markers, 342 flattened `<sup>`, 63 joined compounds, 305/20/6 bold lines, 53 heading jumps, 76 continuation rows, 33 repeated headers, 69 empty rows, 45 overhanging rows, 1 spaced ID. Also record the round-2 counts (CAP24 flattened Industry rows, unanchored IDs vs the review's 97/125, broken KPI cells, broken contents pages, glyph status cells, subset infographics) and the named-figure pages (governance chart; Figs 5.1, 5.2, 15.1; "Gap to Target"). Explain any difference in the file and flag claims that do not reproduce.

## 2. Recall foundation

- [x] 2.1 Add failing tests in `test_assemble_html_recall.py`. First, `climate-related` published against a text layer broken `climate-` / `related` counts as found. Second, a `<tr data-page="84">` inside `<table data-page="83">` adds its words to page 84. Then change `normalise_words` (remove in-word hyphens on both sides) and `_Pages` (nearest `data-page` wins). Verify the tests pass.
- [x] 2.2 Re-assemble the corpus with only 2.1 applied and run `compare_bundles.py`. Record every page whose recall changed in `baseline.md`. Verify that no page crosses below the threshold. If one does, narrow the rule to line-end breaks and re-run.
- [x] 2.3 Update the recall section of `steps/assemble_html/README.md` (hyphen-agnostic comparison, row pages). Verify the README states both rules.

## 3. HTML-only repairs (sanitise.py)

- [x] 3.1 Add failing tests for these cases:
  - `<strong>4.4</strong> <strong>The</strong> <strong>Public</strong> <strong>Sector</strong>` in a heading becomes plain text.
  - `<em> Carbon Budget 2 (2026</em><em>-2030): 96 MtCO2eq.</em>` becomes one `em`.
  - An empty `<strong></strong>` is dropped.
  - Re-sanitising the output is a no-op.

  Implement inline merge and heading-strong unwrap, counted in `html_cleanup.inline_merges`. Verify the tests pass.
- [x] 3.2 Add failing tests: an all-empty `<tr>` is dropped (`EmptyArtefactRemoved`, artefact `table_row`), and `<td colspan="2">` in a 2-column table loses its `colspan` (`CellSpanTrimmed`). Implement both. Verify the tests pass, and that the CAP26/27 BE table fixture renders `BE/26/1` with two cells.
- [x] 3.3 Allow `data-page` on `tr` in the nh3 allowlist only when it differs from the table's. Add a test that a `tr data-page` equal to the table's is stripped. Verify the HTML-validate test still passes.
- [x] 3.4 Document the new cleanup kinds in `steps/assemble_html/README.md` step 5. Verify each counter name appears.

## 4. Text-layer repairs (repair.py)

- [x] 4.1 Add failing tests with page-span fixtures:
  - CAP25 p.120 `2023` + raised 6.41pt `33` gives `2023<sup>33</sup>`.
  - CAP26/27 p.57 `2024-2030` + `7` gives `2024-2030<sup>7</sup>`.
  - A non-raised `20307` is left alone.
  - A duplicated fused string on one page is left alone, and the skip is logged.

  Implement footnote-marker restoration (`footnote_markers_restored`). Verify the tests pass.
- [x] 4.2 Add failing tests: `climaterelated` with a mid-line `climate-related` elsewhere in the document restores the hyphen; `accessibility` from `accessi-`/`bility` is unchanged; a URL `epa.ie/ourservices/` with `our-services` printed mid-line is restored. Implement the per-document hyphen index (`hyphens_restored`). Verify the tests pass.
- [x] 4.3 Add failing tests for keyed-table detection:
  - CAP26/27 tables 5.4–10.4 are keyed.
  - A glossary table is not.

  Then for continuation rows:
  - BE/26/1–3 collapse to three rows.
  - The `Embed systemic approach…` group row stays.
  - A row that cannot be located in the spans stays.

  Implement both (`continuation_rows_merged`). Verify the tests pass.
- [x] 4.4 Add failing tests: key cell `IN/26/ 1` becomes `IN/26/1` (`key_ids_normalised`), and a prose token "see IN/26/ 1" becomes "see IN/26/1" (`prose_ids_normalised`) with surrounding text unchanged. Implement both (owner decision); verify tests pass.
- [x] 4.5 Add a `repair.py` section to `steps/assemble_html/README.md` with the evidence rules (D2) and thresholds. Verify the README names every threshold used in code.

## 5. Page-split tables

- [x] 5.1 Add failing `process.py` tests on block lists for these cases:
  - Tables on pp.20/21 with a repeated header join, with the header kept once and page-21 rows carrying `data-page="21"`.
  - A converter `Footnote` block between the parts moves after the joined table.
  - A paragraph or heading between the parts prevents the join.
  - The same column count without any join signal prevents the join.

  Implement the join (`tables_joined`, `footnotes_moved`). Verify the tests pass.
- [x] 5.2 Run the corpus and confirm that the CAP25 SDG table (`full.md:2841`–`2857`) is now one table, followed by footnote 47. Also confirm the CAP25 annex per-Measure tables stay separate. Record both in `baseline.md`.

## 6. Heading levels

- [x] 6.1 Add failing tests for `heading_tags`:
  - In the CAP26/27 chapter 4 section, `4.1`, `4.2`, `4.4`, `4.5` and `4.6` render `h2`, and `4.2.1`–`4.2.5` and `4.5.1` render `h3`, whatever the converter level.
  - No `4.3` is created.
  - A section with no numbered headings keeps rank-order mapping.

  Implement numbering-based levels (`headings_renumbered`). Verify the tests pass and the existing "Two converter levels" test still passes.

## 7. Curated text alternatives

- [x] 7.1 Add failing `test_documents.py` cases: `text_alternatives` is an allowed key; rows must match `columns` in length; `page` and `source_pages` must be within the page count. Implement the validation in `documents.py`. Verify the tests pass.
- [x] 7.2 Add failing render tests:
  - The text alternative is rendered as `<table data-page="35">` with `<caption>` and `th scope="col"`, right after the page's last image.
  - The first image gets the caption as `alt`.
  - OCR'd headings on the page become `p`.
  - A page with no image logs blocking `TextAlternativeUnmatched`.

  Implement it. Verify the tests pass.
- [x] 7.3 MOVED to `curate-document-repairs` (2026-12-17, maintainer decision). Transcribe the CAP26/27 p.35 governance chart from the PDF into `documents.yml`, using the design D8 draft as a start. Check each cell against pp.34–37. Fill "Reports to" only where the chart or text shows it. Verify the owner reviews the entry, and that the bundle's chapter-4 section contains the table and `p035-f01` has a non-empty `alt`.
- [x] 7.4 MOVED to `curate-document-repairs` (2026-12-17, maintainer decision). Curate `text_alternatives` for the review's other named figures (Figs 5.1, 5.2, 15.1; "Gap to Target"): locate each figure page from `documents.yml`/the audit, transcribe its data from the PDF text layer or point to the adjacent published table, cite `source_pages`, and verify the owner reviews each entry. Do not add a wider sweep.
- [x] 7.5 Document `text_alternatives`, `status_glyphs` and `infographic_subset` in `pipelines/document_pipeline/README.md` (registry keys). Verify the examples there validate.

## 8. Recall-neutral guard and switches

- [x] 8.1 Add a failing test: a repair stub that deletes a word causes blocking `RepairLowersRecall` with before and after values and the repair types. Neutral repairs log nothing. Implement the double render and the `config.json` `repairs` flags (all on). Verify the tests pass, and that turning every flag off reproduces the current section HTML byte for byte on a fixture.
- [x] 8.2 Add a `test_end_to_end.py` check that the same inputs give the same `bundle_sha256` twice with repairs on. Verify it passes.

## 9. full.md super/subscripts

- [x] 9.1 Add failing `publish_bundles` tests: `MtCO2eq.<sup>25</sup>` survives into `full.md` as inline HTML, `<sub>` likewise, and no other inline HTML appears. Add `convert_sup`/`convert_sub` to `_DocMarkdown`. Verify the tests pass and the `publish_bundles` README mentions the rule.

## 10. Corpus comparison report

- [x] 10.1 Add failing `test_compare_bundles.py` cases. The report shows each new repair counter per document, plus `table_row` removals, and lists pages whose recall went down with old and new values. Extend `_CLEANUP_KEYS` and the Markdown renderer. Verify the tests pass.

## 10b. Round-2 repairs (CAP24 annex, progress reports, status text)

- [x] 10.2 MOVED to `curate-document-repairs` (2026-12-17, maintainer decision). Write failing tests for the round-2 table repairs in D10:
  - CAP24 annex Industry rows flattening splits back into per-action rows by text-layer geometry;
  - an unanchored identifier in the key column is restored to its own row;
  - a CAP24 Table 15.5 split KPI cell joins to its single printed number;
  - an ambiguous garbled KPI cell ("280,0006") stays unchanged and logs `KpiCellAmbiguous`;
  - a broken progress-report contents page rebuilds to one row (title, page) per printed entry, and an unmatched line is logged without an invented page.
  Implement and verify tests pass.
- [x] 10.3 MOVED to `curate-document-repairs` (2026-12-17, maintainer decision). Write failing tests for `status_glyphs`: a tick glyph cell becomes `[Delivered]` in HTML and `full.md`; inline glyph becomes text; an unmapped glyph logs `UnmappedStatusGlyph` and is unchanged; `documents.py` rejects malformed maps. Implement, verify pass, then curate the mappings for the progress reports whose status is glyph-only (from task 1.2 audit), using status words matching the action status vocabulary where equivalent. Owner reviews each map.
- [x] 10.4 MOVED to `curate-document-repairs` (2026-12-17, maintainer decision). Write failing tests for `infographic_subset`: the declared statement and count render as caption/text after the image and the first image `alt` includes the statement; an undeclared candidate is logged. Implement; verify pass. Curate the statement/count only where the document states them.
- [x] 10.5 Update `steps/assemble_html/README.md` and `compare_bundles.py` counters for the new repairs, and add all new counter keys to the comparison report test. Verify every new counter appears in the report.
- [x] 10.6 Re-run the baseline audit after all repairs and record before/after for each round-2 case. If the review's claims (Industry flattening, 97/125 unanchored IDs, KPI garbles, broken contents) do not reproduce, record the evidence and do not invent repairs.

## 11. Contract

- [x] 11.1 Update `document-bundle-contract.md` for the minor version 3.4.0:
  - §4 `data-page` on `tr`.
  - `full.md` inline `<sup>`/`<sub>`.
  - Text-alternative tables, status-as-text cells/inline text, infographic subset captions.
  - §8 history entry with consumer notes.

  Verify the version matches what `publish_bundles` writes in `index.json`, and that `test_html_validate.py` passes.

## 12. Whole-corpus verification

- [x] 12.1 Run `assemble_html --force` over every curated document, then `compare_bundles.py` against `public/documents/`. Verify all of the following:
  - 0 `RepairLowersRecall`.
  - 0 new `TextLoss` or `ImageLoss`.
  - 0 slug-set changes.
  - Every held or failed document is still listed.
- [x] 12.2 Re-run the 1.1 audit on the candidate bundles and save the result in `baseline.md` beside the baseline. Verify these concrete results:
  - CAP26/27 `full.md` has no `IN/26/ 1`, no `climaterelated`, no `**–****`, and no `|  |  |` rows.
  - `BE/26/2` is one row.
  - CAP25 `full.md` reads `2023<sup>33</sup>` and `MtCO2eq.<sup>25</sup>`.
  - CAP26/27 chapter 4 has `4.1`–`4.6` at one level and a governance table on p.35.
  - Fused markers fall from 182 to at most the number logged as ambiguous.
  - Empty rows fall from 69 to 0.
  - Heading jumps fall from 53. Each one left is explained as a source gap.
- [x] 12.3 Spot-check 10 joined tables and 10 restored hyphens listed by the report against the PDFs. Record the slugs, pages and outcome in `baseline.md`. Verify there are no false joins or false hyphens. If there are any, tighten the rule and repeat 12.1.

## Workflow follow-up

- Publish the bundles through the normal deploy path once the owner approves the report.
- Tell the web repo that the contract has a new minor version (`data-page` on `tr`, inline `<sup>` in `full.md`).
- Archive the change after publication.
