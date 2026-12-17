# Proposal

## Why

Agents plan their reading from `meta.json`, but it is long because of asset lists. They need a compact table of contents with titles, words, pages and action counts per theme (site-improvements review #4; coordinator note 6; analysts 01, 06, 16). They also need one Markdown file per section, so they do not have to split `full.md` themselves (#12).

Published structure misleads readers and agents in five ways. Each was checked against the published bundles (`public/documents`, contract 3.1.0):

1. **Authoring-tool titles (#5).** `climate-action-plan-2026-q1-q2-legacy-progress-report` has the chapters "260707 Front Cover v2" and "DRAFT 1" (99% of the words). `climate-action-plan-2025-q2-q3-progress-report` has 15 chapters: 8 titled "251211 CAP25 Q2 Q3 Progress Report DRAFT_cór v2", 6 titled "251211 Q2Q3 Climate Action Plan Infographics v3", and 1 titled "251103 Cross Cutting Infographic Q2Q3 v1". The sector headings exist, but only one level down. The cause: the publisher merged separately authored files, and the PDF outline's top levels are the file names.
2. **Lost chapters (#6, #12).** In `climate-action-plan-2025-q4-progress-report`, the printed contents list 8 chapters, but only 6 were matched (`toc_match_rate` 0.75). "4 Electricity" sits inside the Transport chapter and "7 Land Use, Land Use Change and Forestry (LULUCF)" inside Industry. Their text is in `full.md`, but only as `####` and `#####` headings. So a splitter on `##` loses them. The round-2 note marked this "corrected" because the text is present, but the structure tree did lose them.
3. **Reading order and numbering (#6).** In `climate-action-plan-2024` every chapter's "Key Messages" page (its `overview` section) is published after that chapter's action tables. Chapter `order` counts position, including the Foreword: Transport has `order` 1600, but its printed number is 15, while its sections are numbered 15.1–15.5. So positional numbering is one higher than printed numbering for every chapter (files 16–19 = printed chapters 15–18).
4. **Wrong nesting (#6).** The CAP24 printed contents list "Glossary of Acronyms", "Executive Summary" and "Appendix 1 Sectoral Emissions Graphics" at top level. The outline nests the first two under "Foreword" and the third under "Adaptation".
5. **Word counts nobody can reproduce ("Word counts disagree").** `meta.json` gives CAP25 45,492 words, and a `full.md` split gives 49,806. The CAP25 annex gives 7,859 against 15,192. Tables are not excluded. The counter joins text across tag boundaries, so `<th>Action<br>Number</th><th>Actions</th>` counts as one word. Counted with tags as spaces, the totals are 46,930 and 11,471. The rest of the gap is `full.md`'s own titles, page labels and Markdown syntax.

## What Changes

- New per-bundle `toc.json`, also loose at `/documents/{slug}/toc.json`. Per document, chapter and section it gives title, title provenance and confidence, printed `number`, pages, `word_count`, `table_word_count`, `action_count` and `action_count_by_theme` (sector codes from `cap-sectors`, owned by change `publish-climate-action-plan-chapter-actions`; null until `actions.json` exists). It also gives `md_file` per section, and `printed_contents`, the parsed printed contents list. No assets.
- Per-section Markdown, loose only, at `/documents/{slug}/sections/{chapter_slug}/{section_slug}.md`. It is named by `md_file` in `meta.json` and `toc.json`, and derived from the section HTML in the same way as `full.md`.
- `word_count` keeps its meaning: the visible words of the section body, tables included. Its tokenisation is fixed so tag boundaries separate words, and the contract states exactly what is counted. New `table_word_count` is the part inside tables. **Values change** (CAP25 annex about 7,859 → 11,471).
- `detect_structure`:
  - flags authoring-tool artefact titles ("260707 …", "DRAFT 1", "DRAFT_cór v2", "… v3", "…_for website");
  - skips outline levels made only of them;
  - reconciles every tree with the printed contents. Printed titles, numbers and levels win. A printed numbered chapter that the tree missed is added when its heading is in the body. A printed top-level entry that the tree nested is promoted.
- Published order follows source page order, so each chapter's opening pages (Key Messages) come first. The printed heading number is published as `number`. Slugs do not change for this.
- Titles get `title_source` (`source|derived|override`) and `title_confidence` (`high|low`). The order is: curated `section_titles` in `documents.yml`, then the printed or tree title if it is not an artefact, then the first real heading, then a page label. Low confidence also flags a node holding 90% or more of the words with no structure, and reports it for re-split review.
- **BREAKING (four documents' section URLs, once)**: `climate-action-plan-2026-q1-q2-legacy-progress-report`, `climate-action-plan-2025-q2-q3-progress-report`, `climate-action-plan-2025-q4-progress-report` and `climate-action-plan-2024`. Each is republished through the existing explicit slug-change opt-in, with an old-to-new path list for the web.
- Additive minor bump of the bundle contract: the next minor version (3.2.0 if it lands first).

Out of scope:
- Fused footnotes (`20301`, `101`), spaces, units and the garbled contents table's text (change `repair-document-text-and-tables`).
- Filling `action_count` and the sector vocabulary (change `publish-climate-action-plan-chapter-actions`).
- Expected appendices and coverage (change `publish-document-coverage-manifest`).
- Web display.
- Moving content the source prints out of place. The Q3 2023 report's "Commercial Buildings" box is printed on page 28 of the Industry chapter, and it stays there.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `document-bundles`:
  - `toc.json` and loose per-section Markdown;
  - new `meta.json` fields (`number`, `title_source`, `title_confidence`, `table_word_count`, `md_file`);
  - a stated word-count definition;
  - page-order publishing;
  - title resolution and confidence;
  - dominant-node reporting.
- `document-structure-detection`: artefact titles, the artefact-level outline skip, and reconciliation with the printed contents.

## Impact

- `steps/detect_structure/process.py` (artefact patterns, outline skip, contents reconciliation, recording parsed contents entries), its README, eval and tests.
- `steps/assemble_html/cut.py` (`html_text` tokenisation) and `word_count`/`table_word_count`.
- `documents.py` (`section_titles`).
- `steps/publish_bundles/process.py` (order, titles, confidence, `toc.json`, loose section Markdown, `CONTRACT_VERSION`).
- `document-bundle-contract.md` §2, §4, §8.
- The 2023 CAP plan and annex are held because of chapter order. After this change the owner can re-check those holds. Lifting them is not part of this change.
