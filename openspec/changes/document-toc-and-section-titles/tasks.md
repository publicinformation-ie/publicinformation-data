# Tasks

## 1. Artefact titles (`detect_structure`)

- [x] 1.1 Write failing tests for `is_artefact_title`: true for "260707 Front Cover v2", "DRAFT 1", "Untitled", "260707 Q2 Climate Action Plan Infographics v2", "251211 CAP25 Q2 Q3 Progress Report DRAFT_cór v2", "251211 Q2Q3 Climate Action Plan Infographics v3", "CAP Q1Q2 Progress Report_for website", "Report.pdf"; false for "Executive Summary" with number "1", "Land Use, Land Use Change and Forestry (LULUCF)", "Draft Guidelines for Planning Authorities", "Transport Strategy 2022–2042". Verify they fail.
- [x] 1.2 Implement `is_artefact_title` with the D1 patterns. Verify 1.1 passes.
- [x] 1.3 Write failing tests that every node carries `artefact_title` and `title_source` (`override` when `override.json` set its title, else `source`). Then implement. Verify they pass and existing `detect_structure` tests still pass.

## 2. Outline-level skip and printed-contents reconciliation (`detect_structure`)

- [x] 2.1 Build page-fixture outlines for the legacy report (two artefact levels over eight numbered entries) and CAP25 Q2–Q3 (artefact levels over sector headings). Write failing tests that the detected trees have the numbered/real chapters and no artefact node. Verify they fail.
- [x] 2.2 Write failing tests: a mixed level is not dropped; a skip that leaves fewer than two entries falls through to the next strategy with `OutlineNotUsed`. Verify they fail.
- [x] 2.3 Implement the skip in outline preparation inside `detect_document_structure`, so `process()` and the accuracy eval share it. Verify 2.1 and 2.2 pass.
- [x] 2.4 Write failing tests for D3 reconciliation: printed titles, numbers and levels replace outline ones; a printed top-level entry nested in the outline is promoted; a printed numbered chapter placed as a subheading is added when a matching body heading exists; an unmatched printed entry is reported and not invented; `printed_contents` is recorded.
- [x] 2.5 Implement reconciliation and `printed_contents` in `detect_document_structure`. Verify 2.4 passes and the structure accuracy eval in `steps/detect_structure/eval` shows no unexplained score drop for any document.
- [x] 2.6 Run `detect_structure` for the whole corpus and write a read-only audit to the change folder listing: every flagged title with document and slug; every document whose reconciled tree or slugs changed (expected: the legacy report, CAP25 Q2–Q3, CAP25 Q4 and CAP24, as described in the proposal's five cases); every added or unmatched printed entry. Review each flagged title with the owner before publishing.
- [x] 2.7 Update `steps/detect_structure/README.md` (artefact flag, node fields, the skip rule, reconciliation and `printed_contents`). Verify the README examples match the test fixtures.

## 3. Curated titles (`documents.py`)

- [x] 3.1 Write failing tests: `section_titles` must be a map of slug-pattern keys to non-empty strings; an artefact-shaped value such as "DRAFT 2" is fatal; an unknown top-level key is still fatal. Verify they fail.
- [x] 3.2 Add `section_titles` to `_OPTIONAL` and implement the checks, reusing `is_artefact_title`. Verify 3.1 passes and the full `tests/` suite passes.
- [x] 3.3 Document `section_titles` and its relation to `override.json` in `pipelines/document_pipeline/README.md`. Verify the README example loads.

## 4. Reading order, word counts, titles, `toc.json` and section Markdown (`publish_bundles`)

- [x] 4.1 Write failing tests that sections within a chapter are published in source page order (CAP24 Key Messages/`overview` before action tables) and that chapter `number` is the printed number while positional `order` and slugs are unchanged. Implement; verify tests pass.
- [x] 4.2 Write failing tests for the D10 tokenisation: `<th>Action<br>Number</th><th>Actions</th>` contributes four words; `table_word_count` is the subset inside `<table>`; section `word_count` equals chapter sum. Implement in `html_text`/`contract_meta`; verify tests pass.
- [x] 4.3 Write failing tests for title resolution order with HTML fixtures: override beats source; non-artefact printed/source title kept; artefact replaced from printed contents when available, else first non-artefact `h2`–`h4`; a chapter derives from its first section by page; no heading gives "Pages 8–9"; `overview` inherits its chapter; front-matter is `derived` with `high`; an unknown `section_titles` slug logs `UnknownSectionTitleSlug`; a conflict logs `ConflictingTitleOverride`. Verify they fail and implement.
- [x] 4.4 Write failing tests for confidence: `derived` gives `low`; a 99%-of-words chapter with one section gives `low` on both; a 92% chapter with five `source` sections stays `high`; a dominant node logs `DominantUnstructuredNode` with numbered-heading candidates and no boundary change. Verify they fail and implement in `contract_meta()` so `meta.json`, `full.html`, `full.md` and `llms.txt` all use resolved titles and confidence.
- [x] 4.5 Write failing tests for `toc.json`: the D8 shape (`printed_contents`; `number`, `word_count`, `table_word_count`, `md_file`, `title_source`, `title_confidence`; chapter/section `action_count` and `action_count_by_theme` null with no `actions.json`), chapter `word_count` equals sum of sections, agrees with `meta.json` field by field, is in the bundle and loose, and two builds give the same bytes. Implement; verify tests pass.
- [x] 4.6 Write failing tests for loose per-section Markdown: every section has `md_file` `sections/<chapter>/<section>.md`, the file exists loose, contains only that section's content (and its resolved title), no `sections/**/*.md` is inside the tar, and a later publish removes old `.md` files when slugs change. Implement; verify tests pass.
- [x] 4.7 Bump `CONTRACT_VERSION` to the next 3.x minor. Update `document-bundle-contract.md` §2 (URLs: `toc.json`, loose section `.md` pattern), §4 (interior list, `toc.json` schema, new `meta.json` fields, word-count definition), §8 (changelog and consumer migration note, including the four documents' slug changes). Verify the contract's JSON examples parse and `publish_bundles` tests pass.

## 5. Acceptance on the five published cases

- [x] 5.1 Publish the full corpus without the slug opt-in. Verify every document except the four expected documents publishes, those four are in `failed[]` with `reason: "slug_changed"`, and record the counts.
- [x] 5.2 Republish `climate-action-plan-2026-q1-q2-legacy-progress-report` with its opt-in and write its old-to-new path list. Verify in its `meta.json` and `toc.json`: 9 chapters, `front-matter` (pages 1–2) then "1 Executive Summary" to "8 Cross-cutting actions"; no title matches the artefact patterns (grep for `260707`, `DRAFT`, `_for website`, ` v2`); every numbered chapter has `title_source: "source"` and `title_confidence: "high"`; no `DominantUnstructuredNode` entry; chapter word counts sum to the total.
- [x] 5.3 Republish the other three with their opt-ins, each with its old-to-new path list. Verify: `climate-action-plan-2025-q2-q3-progress-report` chapters use the sector headings, not the seven shared DRAFT_cór titles; `climate-action-plan-2025-q4-progress-report` has 8 chapters including Electricity and LULUCF with their own Markdown directories; `climate-action-plan-2024` has the printed 22 chapter numbers, Key Messages first, and the three printed top-level entries promoted.
- [x] 5.4 Verify across the corpus that every `meta.json` chapter and section has `title_source`, `title_confidence` and `number` (chapters); every document has a loose `toc.json`, smaller than `meta.json`; every section's `md_file` exists; `action_count` is null everywhere; and `toc.json` word counts match the stated definition. Record the number of `derived` and `low` titles per document and the changed word-count totals in the change folder.
- [x] 5.5 Run the web seed's validate stage against the new `index.json` and a bundle. Verify it accepts the new minor version and ignores `toc.json`, `md_file` and the new fields.

## Workflow follow-up

- Give the web change `2026-12-17-document-machine-access-and-status` the final contract version, the `toc.json` URL, and all four documents' old-to-new section path lists for its redirect map. The owner reviews the 26 legacy-report entries.
- Archive after review. If another change archived first, rebase the "Bundle layout 3.1.0" delta and merge the contract file lists.
