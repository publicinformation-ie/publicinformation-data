## ADDED Requirements

### Requirement: Fused footnote markers are restored as superscripts
Where the PDF text layer prints a footnote marker as a small, raised digit span directly after a word, and the converter published the digits fused to that word, assembly SHALL wrap the digits in `<sup>`. It SHALL add or remove no characters. When the fused string is not unique on its page, or the text layer gives no such span, the text SHALL stay unchanged. Each repair SHALL be logged and counted.

#### Scenario: Footnote fused to a year
- **WHEN** page 120 of `climate-action-plan-2025` has the text-layer span `…emissions in 2023` followed by a raised span `33` at about 60% of the body size, and the converter published `202333`
- **THEN** the published paragraph reads `2023<sup>33</sup>` and the repair is counted under `footnote_markers_restored`

#### Scenario: Ordinary number left alone
- **WHEN** the published text contains `20307` but the page's text layer has no raised small digit span at that point
- **THEN** the text is published unchanged

#### Scenario: Ambiguous match left alone
- **WHEN** the fused string occurs twice on the same page and only one text-layer marker exists
- **THEN** neither occurrence is changed and the skip is logged

### Requirement: full.md keeps superscripts and subscripts
`full.md` SHALL express every `<sup>` and `<sub>` element of `full.html` as the same inline HTML element, so a marker is never fused to the text before it. No other inline HTML SHALL be added to `full.md`.

#### Scenario: Correct superscript in the HTML
- **WHEN** `full.html` contains `9.89 MtCO2eq.<sup>25</sup>`
- **THEN** `full.md` contains `9.89 MtCO2eq.<sup>25</sup>`, not `MtCO2eq.25`

### Requirement: Real hyphens lost at line breaks are restored
When a published word equals two text-layer pieces split at a line-end hyphen on the same page, and the same document's text layer prints that compound hyphenated mid-line at least once and never prints it joined, assembly SHALL publish it with the hyphen. Otherwise the word SHALL stay as published. Each restoration SHALL be counted.

#### Scenario: Compound broken at a line end
- **WHEN** page 31 of `climate-action-plan-2026-2027` ends a line with `climate-` and starts the next with `related`, the converter published `climaterelated`, and page 34 prints `climate-related` mid-line
- **THEN** the published text reads `climate-related`

#### Scenario: Typesetting hyphen is not restored
- **WHEN** a line ends `accessi-` and the next begins `bility`, and the document never prints `accessi-bility` mid-line
- **THEN** the published word stays `accessibility`

### Requirement: Split and empty inline markup is merged
Adjacent sibling inline elements of the same type (`em`, `strong`, `sub`, `sup`) separated only by whitespace SHALL be merged into one element, keeping the whitespace. Inline elements with no text SHALL be dropped. A `strong` that wraps the whole text of a heading SHALL be unwrapped. Text SHALL be unchanged. The repair SHALL be idempotent.

#### Scenario: Per-word bold heading
- **WHEN** a heading is `<strong>4.4</strong> <strong>The</strong> <strong>Public</strong> <strong>Sector</strong>`
- **THEN** the published heading text is `4.4 The Public Sector` with no `strong`, and `full.md` shows no `**`

#### Scenario: Emphasis split mid-word
- **WHEN** a list item is `<em> Carbon Budget 2 (2026</em><em>-2030): 96 MtCO2eq.</em>`
- **THEN** it is published as one `em` element, and `full.md` shows `*Carbon Budget 2 (2026-2030): 96 MtCO2eq.*` with no stray `**`

#### Scenario: Repair is idempotent
- **WHEN** already published section HTML is sanitised again
- **THEN** it is unchanged

### Requirement: Wrapped table cells are rejoined
In a keyed table, where most non-empty first-column cells match one action-identifier shape, a row with an empty key cell SHALL be merged into the row above when it is on the same page and its text-layer lines start in a non-key column. Its cell text SHALL be appended with a space, and inline markup SHALL be kept. A row whose text starts in the key column is a group heading row and SHALL be kept.

#### Scenario: Action text wrapped over three rows
- **WHEN** table 7.4 of `climate-action-plan-2026-2027` has rows `BE/26/2 | Introduce grants for solar PV and battery systems for`, then ` | households in receipt of certain Department of Social`, then ` | Protection (DSP) payments.`, and both continuations start at the Action column's left edge
- **THEN** the published table has one `BE/26/2` row whose Action cell holds the whole sentence

#### Scenario: Group heading row kept
- **WHEN** a row with an empty key cell reads `Embed systemic approach to reducing travel demand across key sectors` and its text starts at the key column's left edge
- **THEN** it stays a separate row

#### Scenario: Unkeyed table untouched
- **WHEN** a table's first column holds glossary terms, not action identifiers
- **THEN** no rows are merged

### Requirement: Tables split by a page break are joined
Two tables on consecutive pages SHALL be joined into one when they have the same column count and only furniture or converter footnote blocks stand between them, and the second either repeats the first's header row, starts with a continuation row, or is keyed by the same identifier prefix. The repeated header SHALL be dropped. Each row from the later page SHALL carry its own `data-page`. Intervening footnotes SHALL follow the joined table.

#### Scenario: Repeated header after a page break
- **WHEN** an annex table ends on page 20 and continues on page 21 under the same header row, with nothing between the two parts but a running footer
- **THEN** one table is published, with the header once, and the rows from page 21 carry `data-page="21"`

#### Scenario: Footnote between the two parts
- **WHEN** a page-foot footnote block sits between the two parts of a split table
- **THEN** the tables are joined, and the footnote is published as a paragraph right after the joined table, keeping its own `data-page`

#### Scenario: Body text between two tables
- **WHEN** a body paragraph or heading stands between two tables on consecutive pages
- **THEN** the tables are not joined

### Requirement: Empty table rows and overhanging cells are removed
A table row whose cells all have no text SHALL be dropped and counted as `EmptyArtefactRemoved` with artefact `table_row`. A cell whose `colspan` would reach past the table's widest row SHALL have its `colspan` reduced to fit.

#### Scenario: Orphan empty row
- **WHEN** a table contains a `<tr>` whose cells are all empty
- **THEN** the row is not published and `full.md` has no `|  |  |` line for it

#### Scenario: Cell overhangs a two-column table
- **WHEN** a two-column table has a body cell with `colspan="2"` in the second column
- **THEN** the cell is published without `colspan`, and the `full.md` row has two cells, not three

### Requirement: Action identifiers in key cells and prose have no internal spaces
In a keyed table, a key cell whose whole text is an action identifier printed with spaces inside it SHALL be published without those spaces. An action-identifier token in prose (for example "see IN/26/ 1") SHALL also be published without internal spaces, leaving surrounding text unchanged. Spaces elsewhere SHALL be unchanged. Each normalisation SHALL be counted (`key_ids_normalised`, `prose_ids_normalised`).

#### Scenario: Space after the year slash
- **WHEN** a key cell on page 83 of `climate-action-plan-2026-2027` reads `IN/26/ 1`, as the PDF prints it
- **THEN** the published key cell reads `IN/26/1`

#### Scenario: Prose reference
- **WHEN** a paragraph reads "see IN/26/ 1 for details"
- **THEN** the published paragraph reads "see IN/26/1 for details" and nothing else in the sentence changes

### Requirement: Image-only diagrams can have a curated text alternative
A `documents.yml` entry MAY declare `text_alternatives`, each with a `page`, a `caption`, `columns`, `rows` and `source_pages`. Assembly SHALL publish each one as a captioned table on that page, after the page's last image in reading order. The first image SHALL take the caption as `alt`. Headings on that page from OCR SHALL be published as paragraphs. A text alternative on a page with no image SHALL log a blocking `TextAlternativeUnmatched`.

#### Scenario: Governance chart gets a table
- **WHEN** `climate-action-plan-2026-2027` declares a text alternative for page 35 with columns Body, Role, Chair, Composition and Reports to
- **THEN** the chapter 4 section has a `<table data-page="35">` with that caption and a header cell with `scope="col"` per column, `assets/p035-f01.webp` has the caption as `alt`, and the OCR'd chart labels are paragraphs, not headings

#### Scenario: Curated text cites its sources
- **WHEN** a text alternative is loaded
- **THEN** its `source_pages` are within the document's page range, every row has as many cells as there are columns, and a malformed entry fails `documents.yml` validation

#### Scenario: Declared page has no image
- **WHEN** a text alternative names a page that has no converter image block
- **THEN** `TextAlternativeUnmatched` is logged and the document is not published

#### Scenario: Named figures in scope
- **WHEN** the review's named figures are curated (CAP26/27 governance chart; Figs 5.1, 5.2, 15.1; "Gap to Target")
- **THEN** each declared figure publishes its captioned table after the page's images, and no other image-only figure is required by this change

### Requirement: Flattened table rows and unanchored identifiers are repaired from text-layer geometry
In an action-keyed table where the PDF text layer shows row boundaries but the converter flattened rows (for example CAP24 annex Industry rows) or lost line-anchored identifier alignment, assembly SHALL split and align rows from the text-layer column geometry. Where the geometry is ambiguous, the table SHALL be left as converted and an error SHALL name the page and table.

#### Scenario: Flattened Industry rows split
- **WHEN** a CAP24 annex Industry table row contains several action identifiers that the PDF text layer prints on separate lines at the key column
- **THEN** the published table has one row per action, each with its own identifier cell and `data-page`

#### Scenario: Unanchored identifier found
- **WHEN** an action identifier is printed in the key column with leading content that defeats a line-start pattern
- **THEN** the audit finds the identifier and the repaired table anchors it in its own row, not merged into a neighbor

### Requirement: Broken KPI cells are repaired only when unambiguous
When the PDF text layer prints a single value for a KPI cell that the converter split across cells/rows or garbled (for example CAP24 Table 15.5 split cells or Tables 14.5/14.6 numbers such as "280,0006"), assembly SHALL repair the cell to that single printed value. When the text-layer geometry allows two readings, assembly SHALL leave the converted text unchanged and log `KpiCellAmbiguous` naming the page, table and cell.

#### Scenario: Split KPI cell joined
- **WHEN** CAP24 Table 15.5 has a KPI cell whose text layer prints one number spanning two converted cells
- **THEN** the published cell contains that one number and one row is published for the KPI

#### Scenario: Ambiguous garble left alone
- **WHEN** a garbled KPI cell such as "280,0006" has no single unambiguous text-layer reading
- **THEN** the cell text is unchanged and `KpiCellAmbiguous` names the page and table

### Requirement: Broken progress-report contents tables are rebuilt
A progress-report contents page whose converter output interleaves title and page columns across lines SHALL be rebuilt as a table with one row per contents entry from the text-layer line geometry (title left, page right). Entries SHALL NOT be invented; lines that cannot be matched to title+page SHALL be logged and published as plain text where they were.

#### Scenario: Broken contents page
- **WHEN** a progress-report contents page extracts with titles and page numbers as separate columns that do not line up in rows
- **THEN** the published table has one row per printed contents entry with its title and page

#### Scenario: Unmatched line
- **WHEN** a contents line has no paired page number in the text layer
- **THEN** it is logged and not given an invented page number

### Requirement: Status glyphs are published as text
A `documents.yml` entry MAY declare `status_glyphs`, mapping a glyph identifier or alias to a status word. Assembly SHALL replace a glyph-only status cell or inline glyph with bracketed text, for example `[Delivered]`. `documents.py` SHALL validate keys and words; words SHALL use the action status vocabulary where equivalent exists. An unmapped glyph SHALL log `UnmappedStatusGlyph` and be left unchanged. Status SHALL NOT be inferred from colour or position alone.

#### Scenario: Tick glyph becomes Delivered
- **WHEN** a progress-report status table cell contains only the tick glyph and `status_glyphs` maps it to `Delivered`
- **THEN** the published cell text reads `[Delivered]` in HTML and `full.md`, and the glyph image is not the only content

#### Scenario: Unmapped glyph
- **WHEN** a status cell holds a glyph absent from `status_glyphs`
- **THEN** `UnmappedStatusGlyph` names the document and page, and the cell is left as converted

### Requirement: High-impact infographic subsets are labelled
A `documents.yml` entry MAY declare `infographic_subset` with `page`, `statement` and `count` quoted from the document. Assembly SHALL publish the statement as a caption after the page's image and include it in the first image's `alt`, and render the count as text. The declaration SHALL NOT be made when the source does not state the subset; an undocumented candidate SHALL be logged for the curator.

#### Scenario: Subset infographic labelled
- **WHEN** an infographic page shows only the high-impact subset and the document states that with a count
- **THEN** the published page shows the statement and count as text, and the first image `alt` includes the statement

### Requirement: Text repairs never lower recall
For each page, assembly SHALL compute text recall twice, on the unrepaired and on the repaired render. A page whose recall is lower after repair SHALL log a blocking `RepairLowersRecall` with both values and the repair types used on that page.

#### Scenario: A repair drops words
- **WHEN** a table join loses a row's text, so page recall falls from 0.99 to 0.95
- **THEN** `RepairLowersRecall` is logged for that page and the document is not published

#### Scenario: Repairs are neutral
- **WHEN** a page's only repairs are superscript wrapping and inline merging
- **THEN** its recall is the same before and after, and nothing is logged

## MODIFIED Requirements

### Requirement: Headings within a section

Converter headings inside a section SHALL be rendered as `h2`–`h4`. A heading whose text starts with a dotted section number (for example `4.2.1`) SHALL take its rank from that number's depth relative to the shallowest numbered heading in the section. Other headings SHALL map the distinct converter levels used within that section to `h2`, `h3`, `h4` in rank order, below the numbered heading before them. Levels deeper than the third SHALL be rendered as `h4`. A gap in the printed numbering SHALL be kept, and no heading SHALL be invented.

#### Scenario: Two converter levels in one section

- **WHEN** a section contains converter headings at levels 1 and 4 only, none numbered
- **THEN** level 1 renders as `h2` and level 4 as `h3`

#### Scenario: Numbering overrides noisy converter levels

- **WHEN** a section's converter marks `4.1 Context` at a deeper level than `4.2.5 Supporting Accelerated Local Authority and Community Climate Action`
- **THEN** `4.1` renders as `h2` and `4.2.5` as `h3`

#### Scenario: Source skips a number

- **WHEN** the source prints `4.2.5` and then `4.4` with no `4.3`, as `climate-action-plan-2026-2027` does on pages 37–39
- **THEN** `4.4` renders as `h2`, and no `4.3` heading is added

### Requirement: Text recall guard

For each page with a text layer that is not a declared graphic page, the share of the page's text-layer words present in the page's published blocks SHALL be computed. A page below the configured recall threshold SHALL log `TextLoss` with the recall and the missing words, and SHALL make the document unpublishable until reviewed. Running heads and footers SHALL be excluded from the reference both when the converter marks them as furniture and when a line sits wholly in the top or bottom margin band and repeats across pages of the document, so a converter that drops a running head without flagging it does not create text loss on every page. Text that the converter kept as an image SHALL also be excluded: a text-layer span whose centre lies inside an image-bearing converter block is present in the published figure and SHALL NOT count as loss. Words SHALL be compared with in-word hyphens removed on both sides, so `climate-related` and `climaterelated` count as the same word. Text inside an element with its own `data-page`, such as a table row joined from a later page, SHALL count for that page.

#### Scenario: Converter drops a paragraph

- **WHEN** the converter output for a page omits a body paragraph present in the PDF text layer and the page's recall falls below the threshold
- **THEN** `TextLoss` is logged for that page and the document is not published

#### Scenario: Converter keeps labelled chart text as a figure

- **WHEN** a chart's labels are text-layer spans inside a figure block the converter published as an image, and the page's remaining text is published
- **THEN** those spans are excluded from the reference and the page is not scored as text loss

#### Scenario: Converter drops a running head without flagging it

- **WHEN** a line in the page's margin band repeats on at least three pages of the same document at the same height and the converter omits it
- **THEN** it is excluded from the reference, so the page is not scored as text loss for it

#### Scenario: Accepted loss

- **WHEN** a curator records a reviewed `TextLoss` page as accepted in the assembly override
- **THEN** the page no longer blocks publication, and the acceptance is listed in `meta.json` under `coverage.accepted_text_loss`

#### Scenario: Restored hyphen is not loss

- **WHEN** the text layer breaks `climate-` / `related` across a line and the published text reads `climate-related`
- **THEN** the word counts as found

#### Scenario: Joined row counts for its own page

- **WHEN** a table starting on page 83 ends with a row carrying `data-page="84"`
- **THEN** that row's words count towards page 84's recall, not page 83's

### Requirement: Section HTML is a fixed, sanitised subset

Each section file SHALL be an HTML fragment containing only these elements: `h2`–`h4`, `p`, `ul`, `ol`, `li`, `table`, `caption`, `thead`, `tbody`, `tr`, `th`, `td`, `figure`, `img`, `figcaption`, `details`, `summary`, `em`, `strong`, `sub`, `sup`, `br`. The only attributes allowed are `colspan`, `rowspan` and `scope` on table cells, `src` and `alt` on `img`, `data-page` and `data-ocr` on block elements, and `data-page` on a `tr` whose page differs from its table's. `data-ocr` SHALL appear only as `data-ocr="true"`. Anything else SHALL be removed by an allowlist sanitiser before writing. A `<caption>` element SHALL appear only as the first child of its `table`.

#### Scenario: Converter emits disallowed markup

- **WHEN** converter HTML contains `<script>`, `style` attributes, `class` attributes, links or inline images with `data:` URIs
- **THEN** the written section contains none of them, and the text content is preserved

#### Scenario: Merged-cell table survives

- **WHEN** a converted table has a cell spanning two columns
- **THEN** the section contains an HTML table with `colspan="2"` on that cell, not an image of the table

#### Scenario: Image sources are bundle-relative

- **WHEN** a section contains an image
- **THEN** its `src` is `assets/<asset-id>.webp`, the asset exists, and its file name `<asset-id>.webp` is listed in that section's `assets` in `meta.json` (the 1.x form)

#### Scenario: Table caption binds to its table

- **WHEN** a table is immediately preceded, on the same page, by a paragraph that unambiguously captions it — text beginning with that table's number followed by a separator such as `-`, `.`, `:` or a dash, or by a short title (at most 25 words) whose first word is not a prose opener such as "below" or "shows"
- **THEN** the section contains that text as the table's `<caption>` first child, and the paragraph no longer stands alone

#### Scenario: Prose mentioning a table does not bind

- **WHEN** a paragraph merely begins with words like "Table 3 below sets out…"
- **THEN** it stays a paragraph and is not moved into any table

#### Scenario: Row from a later page keeps its page

- **WHEN** a table joined across a page break has rows from pages 83 and 84 and the table carries `data-page="83"`
- **THEN** each row from page 84 carries `data-page="84"`, and rows from page 83 carry no `data-page`

### Requirement: Every block carries its source page

Every top-level block element in a section SHALL carry a `data-page` attribute with its 1-based source page. A table joined across a page break SHALL carry the page it starts on, and each of its rows from a later page SHALL carry that row's page.

#### Scenario: Citing a paragraph's page

- **WHEN** a paragraph originates on page 94
- **THEN** its element carries `data-page="94"`

#### Scenario: Citing a row of a joined table

- **WHEN** an action row of a joined table originates on page 78 and the table starts on page 76
- **THEN** the table carries `data-page="76"` and the row carries `data-page="78"`

### Requirement: Floating fragments are logged, not re-attached
Short text fragments that stand alone between blocks (for example chart labels) SHALL be published unchanged. Assembly SHALL NOT guess a fragment's parent figure, table or caption, and SHALL NOT merge tables across intervening body text. Converter footnote blocks and furniture are not body text: a table split by a page break MAY be joined across them, as the page-split table requirement defines. Where such a fragment coincides with unaccounted image content, the image-coverage guard handles it via `ImageLoss`, not by rewriting the fragment.

#### Scenario: Chart label fragment stays in reading order
- **WHEN** a section contains a standalone label paragraph between figures
- **THEN** the published section keeps the paragraph in place with its `data-page`, unchanged

#### Scenario: Footnote does not block a join
- **WHEN** the only block between two parts of a page-split table is a converter footnote block
- **THEN** the parts are joined, and the footnote is published unchanged after the joined table

### Requirement: Corpus comparison before publishing

Before a converter, contract or assembly change is published, a read-only report SHALL compare the candidate bundles against the currently published ones for every curated document. The report SHALL cover:
- publishability
- coverage gaps
- recall per page
- image coverage per page
- empty-artefact removals (empty paragraphs, tables and table rows) per document
- text and table repairs per document, by repair type
- pages whose recall changed, with the old and new values
- section count and word count per section
- figure and graphic-page counts
- slug changes
- errors by type

#### Scenario: Report covers the whole corpus

- **WHEN** the comparison report runs
- **THEN** it lists every document in `documents.yml`, including held and failed ones, and lists separately any document whose slug set changed

#### Scenario: Report does not write outputs

- **WHEN** the comparison report runs
- **THEN** no step output, bundle or `public/` file changes

#### Scenario: Published bundles pass structural validation
- **WHEN** CI validation of published `full.html` files runs
- **THEN** every in-scope bundle passes the pinned HTML validator, or the recorded sample does, with any uncovered remainder scanned by the corpus regression test

#### Scenario: Repairs are visible per document
- **WHEN** the report compares a candidate built with text and table repairs against the published bundles
- **THEN** each document shows its counts of restored footnote markers, restored hyphens, merged inline elements, renumbered headings, rejoined rows, joined tables, removed empty rows, trimmed cells, normalised identifiers and text alternatives, and lists every page whose recall went down
