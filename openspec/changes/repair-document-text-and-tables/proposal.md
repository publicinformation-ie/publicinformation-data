# Proposal

## Why

Analysts comparing Climate Action Plan editions on the site hit text, table and conversion defects that break search, citation and copying (round-2 review `SITE_IMPROVEMENTS.md`: #6 conversion, #9 table half, #11 data tables beside charts, #13 status as text; analysts 01–06 and 11–18). We measured them across the 15 published `climate-action-plan-*` bundles; they are systematic, not one-offs. Examples: 182 footnote markers are fused into the word before them (`202333`, `2024-20307`); all 342 `<sup>` elements lose markup in `full.md`; 63 real hyphens are lost at line breaks (`climaterelated`); 305 lines have stray bold; 53 heading levels skip; 76 wrapped-cell continuation rows; 33 repeated headers; 69 empty rows; the CAP26/27 governance chart is 11 unnamed images with empty `alt`.

Round 2 adds cases from CAP24 and the progress reports:
- progress-report contents extract as broken columns; contents entries are also non-functional;
- CAP24 annex Industry rows are flattened and IDs are not line-anchored (line-start regex 97/125);
- CAP24 KPI cells are split in Table 15.5 and garbled in Tables 14.5/14.6 ("280,0006");
- status in some progress-report tables and infographics is carried only by icons, lost in `full.md`;
- infographics show only a high-impact subset, so images without labels are misleading.

This change covers:
- **#6**, the text half: split fused footnotes (`20301`, `101`), fix spaces and units, consistent heading levels and contents parsing (analysts 01, 05, 06, 11–18; coordinator R2).
- **#9**, the table half: one row per action, strip ID spaces (also in prose, owner decision), drop repeated headers, quarter/deadline presentation, evidence-led repairs for CAP24 annex rows and broken KPI cells (analysts 01–05, 11–18).
- **#11**: a data table beside every chart the review names (governance chart; Figs 5.1, 5.2, 15.1; "Gap to Target") (analyst 01, 11, 13, 14).
- **#13**, the text half: status as text (`[Delivered]`, `[Delayed]`, …) from icons/glyphs, and labelling infographics' high-impact subset; structured status rows belong to the action register in change `climate-action-plan-crosswalk-and-legacy-register` (coordinator R2; 13, 17, 18).

Structured actions (`actions.json`, `in_annex`) belong to `publish-climate-action-plan-chapter-actions`. Targets and glossary extraction belong to `publish-plan-targets-and-glossary`.

The site now publishes HTML-first bundles and `full.md` is derived from `full.html`. Each repair is made once in `assemble_html`, guarded by the existing text-recall guard and corpus comparison.

## What Changes

- **Fused footnote markers** are wrapped back in `<sup>`. The PDF text layer guides this: a small, raised digit span right after a word. No characters are added or removed.
- **`full.md` keeps `<sup>` and `<sub>`** as inline HTML.
- **Real hyphens lost at line breaks are restored** (`climaterelated` → `climate-related`) only when the same document's text layer prints the compound hyphenated mid-line and never joined.
- **Split and empty inline markup is merged or dropped.** Adjacent inline siblings become one element, empty ones go, and a `<strong>` wrapping a whole heading is removed.
- **Heading levels follow the printed section numbering** (`4.2.1` sits deeper than `4.2`). A source gap such as CAP26/27 §4.3 is never invented.
- **Table repairs:**
  - Rows wrapped onto the same page are rejoined to their keyed row.
  - Tables split by a page break are joined; the repeated header is dropped; a page-foot footnote between the parts moves after the joined table.
  - All-empty rows are dropped; cells past the table edge are trimmed.
  - Action identifiers printed with a space (`IN/26/ 1`) are normalised in key cells **and in prose** (owner decision); the printed form stays in source evidence.
  - CAP24 annex Industry rows are not flattened, and ID references not anchored at line start are found (evidence-led; corpus audit records before/after).
  - Broken KPI cells (CAP24 Table 15.5 split cells; Tables 14.5/14.6 "280,0006") are repaired from the PDF text layer where the intended number is unambiguous; any ambiguous cell is logged and left unchanged.
  - Progress-report contents tables that extract as broken columns are rebuilt from the PDF text layer as one row per entry (title, page).
- **Status as text (#13):** converter icon/glyph-only status cells are emitted as bracketed text (`[Delivered]`, `[Delayed]`, `[On schedule]`, `[Not started]`, `[Complete]`, etc.) using a curated per-document `status_glyphs` mapping in `documents.yml`. Infographics that show only a high-impact subset are labelled with that statement and a count of the subset, taken from the document or text layer. No icon status is guessed: an unmapped glyph is logged and left as an image alt placeholder.
- **Curated text alternatives for image-only figures.** Existing `text_alternatives` key, now covering the review's named figures: CAP26/27 governance chart; CAP25/CAP26 Figs 5.1, 5.2, 15.1; and the "Gap to Target" chart. Assembly renders the table after the page's images, gives the first image a real `alt`, and turns OCR'd chart headings into paragraphs. No wider sweep beyond these named figures (owner decision).
- **Guards:** repairs are recall-neutral by construction; assembly compares per-page recall before and after and any drop blocks; recall treats `climate-related` and `climaterelated` as equal; repair counts join the corpus comparison report. Audit before/after counts are recorded in `baseline.md`.
- Additive bundle contract bump to the next minor version (3.2.0 if it lands first): `data-page` on `<tr>`, inline `<sup>`/`<sub>` in `full.md`, text-alternative tables and status text.

Non-goals: rewriting source wording drift (DECC→DCEE, LACAP/CARO, year-relative dates, "Approach to 2024 Annex"); bold annex markers and per-action structured data (change `publish-climate-action-plan-chapter-actions`); targets/glossary extraction (change `publish-plan-targets-and-glossary`); section titles, duplicated chapter headings and reading order (change `document-toc-and-section-titles`); re-running the converter.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `document-bundles`:
  - New requirements: fused footnote markers, `full.md` super/subscripts, line-break hyphens, inline markup merging, table continuation rows, page-split tables, empty rows and overhanging cells, action identifiers (key cells and prose), table cell/row repairs for flattened rows and KPI cells, broken contents columns, status glyphs as text, infographic high-impact labels, curated text alternatives, recall-neutral repairs.
  - Modified requirements: "Headings within a section", "Text recall guard", "Section HTML is a fixed, sanitised subset", "Every block carries its source page", "Floating fragments are logged, not re-attached", "Corpus comparison before publishing".
  - Extends "Double-escaped inline markup is repaired" with the same idempotence rule.

## Impact

- Code: `pipelines/document_pipeline/steps/assemble_html/` (`sanitise.py`, `process.py`, `recall.py`, a new repair module, `config.json`); `steps/publish_bundles/process.py` (`html_to_markdown`); `compare_bundles.py`; `documents.py` (allowed keys `text_alternatives`, `status_glyphs`); `documents.yml` (entries for the named figures and glyph mappings); `document-bundle-contract.md`.
- Data: every bundle in the corpus is re-assembled from cached conversions. No converter re-run. Slugs do not change. Word counts change slightly where tables are joined.
- Consumers: the web repo ignores unknown `data-page` on `<tr>` and renders inline `<sup>` in `full.md`. Both are additive.
- Does not affect `extract_actions` (it reads the PDF, not the bundle HTML).
