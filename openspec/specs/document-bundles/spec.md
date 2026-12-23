# document-bundles Specification

## Purpose
Defines the published document bundle (contract 3.x) and how its per-section HTML is assembled. The in-house structure tree and the converter's page-addressed blocks are combined so every page is covered, no body text is silently lost, and the web repo can rely on a fixed, safe HTML subset.

## Requirements

### Requirement: Heading-only sections are written
A section with no rendered content but a matched heading block SHALL be written with that heading block as its only content, and SHALL log an informational `HeadingOnlySection`. A section with no rendered content and no matched heading SHALL NOT be written and SHALL log `EmptySection`. The recall guard SHALL count the heading's words once.

#### Scenario: Heading with nothing under it
- **WHEN** a section's matched heading is followed directly by the next section's heading
- **THEN** the section file holds the heading, `word_count` counts its words, `source_pages` is its page, and `HeadingOnlySection` is logged

#### Scenario: Empty section with no matched heading
- **WHEN** a section has no content and no converter heading matched it
- **THEN** no file is written and `EmptySection` is logged

### Requirement: Bundle layout 3.1.0
A published bundle SHALL contain `meta.json`, `toc.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`. It SHALL also contain `actions.json` when the document prints actions, as `bundle-action-files` defines, and the optional files defined by other changes when applicable: `coverage.json`, `crosswalk.json`, `changelog.json` and `action-register.json` for the newer/newest edition of a series pair, `targets.json`, `glossary.json` and `term-aliases.json`, and nothing else. Per-section Markdown SHALL NOT be inside the bundle; it is published loose only. `index.json` SHALL declare the current 3.x contract `version`, no lower than `3.5.0`, the minor version that adds `actions.json` (`toc.json` and loose per-section Markdown arrived in 3.3.0; companions in 3.2.0). A minor version SHALL only add files or fields. Paths SHALL be relative, with no leading `./` and no parent traversal. `<asset-id>` SHALL match `^p\d{3,4}-[ftg]\d{2}$`: `f` for a figure, `t` for a table image, `g` for a rasterised graphic page.

#### Scenario: No Markdown sections

- **WHEN** a 3.x bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md`, `full.html` and `toc.json`, plus `actions.json` when the document prints actions and each optional file it applies to (`coverage.json`, `crosswalk.json`, `changelog.json`, `action-register.json`, `targets.json`, `glossary.json`, `term-aliases.json`), are published inside the bundle and as loose files beside it, and each section's Markdown file is published loose at the path named by its `md_file`

#### Scenario: toc.json is an additive minor version

- **WHEN** `index.json` is written after `toc.json` is added
- **THEN** its `version` has major 3 and is at least `3.3.0`, and every file and field present under 3.1.0 is still present with the same meaning

#### Scenario: Companion fields are an additive minor version

- **WHEN** `index.json` is written after companion fields are added
- **THEN** its `version` has major 3 and is at least `3.2.0`, and every field present under 3.1.0 is still present with the same meaning

#### Scenario: actions.json is an additive minor version

- **WHEN** `index.json` is written after `actions.json` is added
- **THEN** its `version` has major 3 and is at least `3.5.0`, and every file and field present under 3.1.0 is still present with the same meaning

#### Scenario: Optional files are an additive minor version

- **WHEN** `index.json` is written after these files are added
- **THEN** its `version` has major 3 and a higher minor than before, and every file and field present under 3.1.0 is still present with the same meaning

### Requirement: index.json carries per-document coverage flags

Each `index.json` `documents[]` entry SHALL carry `coverage_flags`, a sorted list of short codes derived from `coverage.json`, or an empty list. The codes are defined by `document-coverage`. The index SHALL reflect the latest coverage result even when the document's bundle was not rebuilt.

#### Scenario: Flagged document

- **WHEN** `climate-action-plan-2024` has a missing action or part in its coverage manifest
- **THEN** its `index.json` entry has a non-empty `coverage_flags` list containing the matching code

#### Scenario: No coverage data

- **WHEN** an `index.json` entry has no coverage result
- **THEN** `coverage_flags` is empty and consumers treat it as no flags

### Requirement: index.json carries each document's role and the plans it reports on

Each `index.json` `documents[]` entry SHALL carry `role` (`plan`, `report` or null), `reports_on` (a list of doc slugs, or null) and `status_annex_url` (the declared status annex URL, or null), copied from the curated entry. A single `reports_on` slug SHALL be published as a one-item list. Every listed slug SHALL be a document in the curated corpus.

#### Scenario: Legacy progress report

- **WHEN** `index.json` is written
- **THEN** `climate-action-plan-2026-q1-q2-legacy-progress-report` has `role` `report`, `reports_on` listing the 2025, 2024 and 2023 annex slugs in curated order, and `status_annex_url` ending `Climate_Action_Plan_Q1__Q2_2026_Annex.xlsx`

#### Scenario: Single plan slug

- **WHEN** a report's curated `reports_on` is one slug
- **THEN** `index.json` publishes it as a one-item list

#### Scenario: Document outside a series

- **WHEN** a document has no curated `role`
- **THEN** its `role`, `reports_on` and `status_annex_url` are null, and its other fields are unchanged

#### Scenario: Reported-on plan is held

- **WHEN** a listed slug names a held document, such as `climate-action-plan-2023-annex-of-actions`
- **THEN** it is still listed, and consumers find it in `index.json` `failed[]`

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

### Requirement: Section metadata lives in meta.json

Section files SHALL carry no frontmatter or title element. For each section, `meta.json` SHALL give `slug`, `title`, `title_source`, `title_confidence`, `order`, `file`, `source_pages`, `word_count`, `table_word_count`, `md_file`, `assets`, and `ocr_pages` when any of its pages were machine-read. Each chapter SHALL give `title_source`, `title_confidence` and `number` (the printed chapter number, or null when the source prints none). At document level, `meta.json` SHALL give `converter`, `converter_version` and `converter_config_sha256`.

#### Scenario: Section title not repeated in the body

- **WHEN** a section titled "10.1 Introduction" is written from its source heading
- **THEN** its HTML has no heading with that text, and `meta.json` gives the title with `title_source: "source"`

#### Scenario: Converter provenance is published

- **WHEN** a document converted with Marker 1.10.2 is published
- **THEN** its `meta.json` states `converter: "marker"` and `converter_version: "1.10.2"`

#### Scenario: Derived title keeps its heading in the body

- **WHEN** a section's title is derived from the first heading in its own HTML
- **THEN** that heading stays in the section HTML, and `meta.json` gives the same text with `title_source: "derived"`

### Requirement: Structure comes only from the structure tree

Chapter and section boundaries, slugs and order SHALL come only from the `detect_structure` tree, including its overrides and its reconciliation with the printed contents. Titles SHALL come from the tree too, except where title resolution replaces an artefact title or applies a curated title; a replaced title SHALL NOT change any slug. Converter headings SHALL NOT create, remove or reorder chapters or sections.

#### Scenario: Converter flattens chapters

- **WHEN** the converter marks "Theme:" and "2025 KPI:" at the same heading level as the chapter "RE | Research and Innovation"
- **THEN** the published chapters and sections are exactly those of the structure tree, and the converter's levels have no effect on them

#### Scenario: Slugs are unchanged by the converter switch

- **WHEN** a document already published under contract 1.x is republished under 2.0.0 with an unchanged structure tree
- **THEN** its chapter and section slugs are identical

#### Scenario: Retitling keeps the slug

- **WHEN** the node `260707-front-cover-v2` gets a derived or curated title
- **THEN** its slug stays `260707-front-cover-v2` and its section file path is unchanged

### Requirement: Blocks are cut along the structure tree

Each converter block SHALL be assigned to the last section whose start (page, y) is at or before the block's top edge (page, y). Where a section's title matches a converter heading near its start, the cut SHALL be at that heading. A section whose title matches no converter heading within the configured tolerance SHALL log a `BoundaryUnmatched` error.

#### Scenario: Heading block at a section start

- **WHEN** a section starts on page 40 and the converter has a heading block with the same normalised title at the top of page 40
- **THEN** that heading block is dropped (the title lives in `meta.json`), and the blocks after it belong to the new section

#### Scenario: No matching heading

- **WHEN** no converter heading near a section's start matches its title
- **THEN** blocks are cut by position alone and `BoundaryUnmatched` is logged for review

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

### Requirement: Page coverage guarantee

Every page `1..page_count` SHALL be covered by exactly one section. A page is covered when it contributes at least one non-furniture block or is a rasterised graphic page. A document with any gap or overlap SHALL NOT be published, and each gap SHALL be logged as `CoverageGap`.

#### Scenario: Page with only running headers

- **WHEN** a page's only converter blocks are page headers and footers
- **THEN** it is recorded under `furniture_pages`, not as covered, and is logged as `CoverageGap` unless it is listed as furniture in the assembly override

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

### Requirement: OCR declarations are required only where OCR is the page's text

An OCR'd page SHALL require an `ocr_pages` declaration only when the page's own text layer holds fewer than the configured minimum words. OCR on a page whose text layer already holds at least that many words SHALL be recorded in the document's `ocr_pages` but SHALL NOT log `UndeclaredOcrPage` and SHALL NOT block publication. A declared page the converter did not OCR SHALL remain an informational cross-check.

#### Scenario: Recogniser run on a typeset page

- **WHEN** the converter OCRs a page whose text layer meets the configured minimum
- **THEN** no `UndeclaredOcrPage` is logged, the page still appears in the document's `ocr_pages`, and the document remains publishable

#### Scenario: Undeclared page with no usable text layer

- **WHEN** the converter OCRs a page whose text layer holds fewer words than the configured minimum and the page is not declared
- **THEN** `UndeclaredOcrPage` is logged for that page and the document is not published

#### Scenario: Declared page that was not OCR'd

- **WHEN** `ocr_pages` lists a page the converter did not OCR
- **THEN** `DeclaredOcrPageNotOcred` is logged as informational and the document is unaffected

#### Scenario: Reviewed page with a legitimately sparse text layer

- **WHEN** the converter OCRs a page whose short text layer is correct (a contents page) and a curator records it under `accepted_ocr_pages` in the assembly override
- **THEN** the page no longer blocks publication, it is not added to `ocr_pages`, and the acceptance is published in `coverage.accepted_ocr_pages`

### Requirement: Reproducible bundles

The same PDF, `documents.yml` entry, overrides, converter pin and configuration SHALL produce the same `bundle_sha256`.

#### Scenario: Rebuild without changes

- **WHEN** the pipeline is run twice with no input change
- **THEN** every bundle's `bundle_sha256` is unchanged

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

### Requirement: Standard stylesheet ships with the bundle
Each bundle SHALL ship `style.css` giving every element in the section subset a consistent default presentation (spacing, table borders/margins, figure sizing). It SHALL contain only rules whose selectors are element names from the section subset (plus `h1`, `h5`, `h6` for `full.html`), because fragments carry no classes, and the same rules SHALL be embedded in `full.html`. It SHALL NOT contain `body`, combinator, class or pseudo-class rules for page chrome; site-page framing is not part of the shipped stylesheet.

#### Scenario: Unstyled consumer renders readably
- **WHEN** a consumer applies the bundle `style.css` to a section fragment with no other CSS
- **THEN** consecutive tables are visually separated and blocks have vertical spacing

#### Scenario: Stylesheet is deterministic
- **WHEN** the same inputs are rebuilt
- **THEN** `style.css` is byte-identical and the bundle hash is unchanged

#### Scenario: Consumer needs no rewrite for page chrome
- **WHEN** a consumer scopes the shipped rules under its document container
- **THEN** no shipped rule targets the consumer's page `body` or navigation

### Requirement: full.html is a complete standalone document
The published `full.html` (in-bundle and loose) SHALL be a complete HTML document — doctype, head with charset and title, the standard stylesheet embedded, plus a separate page-frame rule for the standalone page — while preserving the existing heading hierarchy (`h1` title, `h2` chapters, `h3` sections, internal headings shifted) and `data-page` attributes.

#### Scenario: Loose full.html opened directly
- **WHEN** the loose `full.html` beside a bundle is opened in a browser with no other assets
- **THEN** it renders as a styled document with the standard stylesheet applied

### Requirement: Empty artefacts are not published
A section SHALL NOT contain, at any depth: a paragraph with no text, a list item with no text and no image, a list with no surviving items, a figure with no content, or a table with no cell text. Text consisting only of whitespace, zero-width spaces or a byte-order mark counts as no text. Each artefact removed during assembly SHALL be logged with its document, section and page so a human reviewer can find it; web-visible content is never silently dropped. Non-empty content SHALL NOT be removed by this rule.

#### Scenario: Empty paragraph from the converter
- **WHEN** a converter block serialises to an empty paragraph in a section
- **THEN** the published section omits it and an error record names its page and section

#### Scenario: Empty list item inside a list
- **WHEN** a converted list contains an item with no text
- **THEN** the published section omits the item (and the list, if no items survive) and logs the removal

#### Scenario: Empty table from the converter
- **WHEN** a converted table's cells contain no text
- **THEN** the published section omits the table, logs the removal, and no table image is substituted

### Requirement: Double-escaped inline markup is repaired
Text that is the escaped form of allowed inline markup (for example `&lt;sup&gt;` where a superscript was intended), including when the converter split the escaped sequence across an inline element boundary, SHALL be published as that markup, not as visible text. Escaped text that does not form allowed markup SHALL remain text. The repair SHALL be idempotent: sanitising published output again changes nothing.

#### Scenario: Escaped superscript in body text
- **WHEN** converter HTML contains `&lt;sup&gt;150&lt;/sup&gt;` in a paragraph
- **THEN** the published paragraph contains a real `<sup>150</sup>` element

#### Scenario: Split escaped superscript
- **WHEN** converter HTML splits the escaped marker across an element boundary, leaving a literal `&lt;sup&gt;42&lt;/sup&gt;` visible in the output
- **THEN** the published paragraph contains a real `<sup>42</sup>` element and no escaped-superscript text

#### Scenario: Legitimate escaped text preserved
- **WHEN** body text contains an escaped less-than sign that is not allowed markup
- **THEN** the published text still shows the literal character

### Requirement: Image coverage is guarded like text recall
For each page, image content in the source PDF SHALL be accounted for by: a published figure asset whose converter image block overlaps the embedded placement, a declared graphic page, an accepted override, or — where the embedded placement is the rendering of text/table content the converter did publish as HTML — a non-furniture converter text/table block covering at least 80% of the placement. A page whose image content is unaccounted for beyond the configured tolerance SHALL log `ImageLoss` with its page and the unaccounted images, and SHALL appear in the corpus comparison report. Decorative repetition alone (for example a running logo) SHALL NOT by itself log `ImageLoss`.

#### Scenario: Chart on a page with no figure
- **WHEN** a page contains chart image content but the converter emits no image block for it and the page is not a declared graphic page
- **THEN** assembly logs `ImageLoss` for that page and the corpus report lists it for review

#### Scenario: Second chart on a page with one figure
- **WHEN** a page contains two significant embedded images and the converter extracted only one of them
- **THEN** assembly logs `ImageLoss` for the unaccounted image

#### Scenario: Declared graphic page accounts for its images
- **WHEN** a page's images are replaced by its rasterised graphic page
- **THEN** no `ImageLoss` is logged for that page

#### Scenario: Reviewed loss accepted
- **WHEN** a curator records a reviewed `ImageLoss` page as accepted in the assembly override
- **THEN** the acceptance is published in `meta.json` coverage alongside accepted text loss

### Requirement: Floating fragments are logged, not re-attached
Short text fragments that stand alone between blocks (for example chart labels) SHALL be published unchanged. Assembly SHALL NOT guess a fragment's parent figure, table or caption, and SHALL NOT merge tables across intervening body text. Converter footnote blocks and furniture are not body text: a table split by a page break MAY be joined across them, as the page-split table requirement defines. Where such a fragment coincides with unaccounted image content, the image-coverage guard handles it via `ImageLoss`, not by rewriting the fragment.

#### Scenario: Chart label fragment stays in reading order
- **WHEN** a section contains a standalone label paragraph between figures
- **THEN** the published section keeps the paragraph in place with its `data-page`, unchanged

#### Scenario: Footnote does not block a join
- **WHEN** the only block between two parts of a page-split table is a converter footnote block
- **THEN** the parts are joined, and the footnote is published unchanged after the joined table

### Requirement: Slug sets are stable across publication
Publishing a document whose candidate section slug set differs from its currently published slug set SHALL fail that document and leave its existing published bundle untouched, unless the publisher explicitly opts in to slug changes for that run. Slug stability SHALL NOT depend on a human reading a report.

#### Scenario: Stale structure would rename sections
- **WHEN** a candidate bundle's slug set differs from the published bundle's and no opt-in was given
- **THEN** publication of that document fails with a named error listing added and removed slugs, and the existing published files remain in place

#### Scenario: First publication has no baseline
- **WHEN** a document has no currently published bundle
- **THEN** the slug guard does not block its first publication

### Requirement: Per-document table of contents

Each published document SHALL have a `toc.json` with `doc_slug`, `title`, `page_count`, `contract_version`, `printed_contents` and `chapters`. `printed_contents` lists each printed line with `title`, `number`, `level` and `source_page`. Chapters and sections give `slug`, `title`, `title_source`, `title_confidence`, `source_pages`, `word_count`, `table_word_count`, `action_count` and `action_count_by_theme`; chapters add `number` and `sections`, sections add `md_file`. No assets.

#### Scenario: Chapter word count is the sum of its sections

- **WHEN** `toc.json` is built for a chapter with sections of 812 and 400 words
- **THEN** the chapter's `word_count` is 1212, and its `source_pages` span the first page of its first section to the last page of its last section

#### Scenario: Action counts before actions.json exists

- **WHEN** a document is published and no `actions.json` exists for it
- **THEN** every `action_count` and `action_count_by_theme` value in its `toc.json` is null, not 0

#### Scenario: Action counts when actions.json exists

- **WHEN** a document has `actions.json` with 40 actions, 12 of sector code `EL`
- **THEN** the chapter and section that hold those actions report the counts, and `action_count_by_theme` uses sector codes from the `cap-sectors` vocabulary

#### Scenario: toc.json matches meta.json

- **WHEN** a document is published
- **THEN** every chapter and section slug, title, `title_source`, `title_confidence`, `number`, `source_pages`, `word_count`, `table_word_count` and `md_file` in `toc.json` equals the same field in `meta.json`, in the same order

### Requirement: Word counts are defined and reproducible

`word_count` SHALL be the count of visible words in the section body, tables included. Tokenisation SHALL treat every HTML tag boundary as a word separator, so that `<th>Action<br>Number</th><th>Actions</th>` counts as three words. `table_word_count` SHALL be the number of those words inside `<table>` elements. The bundle contract SHALL state this definition, that `full.md` adds its own titles, page labels and Markdown syntax, and that counts may change when the tokenisation is fixed.

#### Scenario: Tag boundaries separate words

- **WHEN** a heading cell contains `<th>Action<br>Number</th><th>Actions</th>`
- **THEN** it contributes three words to `word_count`

#### Scenario: Table words are a subset of section words

- **WHEN** a section of 100 words holds a table of 30 words
- **THEN** its `word_count` is 100 and its `table_word_count` is 30

### Requirement: Per-section Markdown files

Each section SHALL have a Markdown file derived from its section HTML in the same way as `full.md`, published loose at `/documents/{doc-slug}/sections/{chapter-slug}/{section-slug}.md`. `meta.json` and `toc.json` SHALL name the relative file path in the section's `md_file`. The file SHALL contain only that section's content, with no other section's text and no document title.

#### Scenario: Section Markdown exists for every section

- **WHEN** a document is published
- **THEN** every section in `meta.json` has an `md_file` that exists loose at the stated path, and its text excludes the content of every other section

#### Scenario: CAP 2025 Q4 electricity chapter

- **WHEN** `climate-action-plan-2025-q4-progress-report` is published with the reconciled structure
- **THEN** the Electricity chapter has its own directory and Markdown file that contains its text, not only nested headings inside another section

### Requirement: Published order follows source pages and printed numbers

Within each chapter, sections SHALL be published in source page order, so each chapter's opening pages (such as Key Messages) come first. Each chapter's `number` SHALL be the printed chapter number from the printed contents list, not its positional index. The structure tree's positional `order` SHALL remain unchanged, and slugs SHALL NOT change because of this requirement.

#### Scenario: CAP 2024 Key Messages come first

- **WHEN** the `climate-action-plan-2024` Transport chapter is published
- **THEN** its `overview` section holding Key Messages appears before its action-table sections in `meta.json`, `full.md` and the chapter page

#### Scenario: Printed chapter number

- **WHEN** the CAP 2024 Transport chapter is printed as chapter 15 and is the 16th tree node because the Foreword comes first
- **THEN** its published `number` is 15, its slug is unchanged, and its files are not renamed on account of the number

### Requirement: Titles are resolved in a fixed order

Each published chapter and section title SHALL be the first of: a curated title for that node slug (`title_source: override`); a printed contents title for the node (that is, the tree's title, when it is not flagged as an artefact; `source`); the first non-artefact heading in the node's own HTML, taken from its first section by page for a chapter (`derived`); a page label such as "Pages 2–27" (`derived`).

#### Scenario: Artefact title replaced by the printed title

- **WHEN** the section `draft-1-a` has an outline artefact title and the printed contents lists "1 Executive Summary" for its pages
- **THEN** its title is "1 Executive Summary" with `title_source: "source"`

#### Scenario: Artefact title replaced by the first heading

- **WHEN** the section `260707-q2-climate-action-plan-infographics-v2` has an artefact title and its HTML opens with the heading "Making Family Farms More Sustainable"
- **THEN** its title is "Making Family Farms More Sustainable" with `title_source: "derived"`

#### Scenario: No heading to derive from

- **WHEN** a node has an artefact title and its HTML has no non-artefact heading, and it covers pages 8 to 9
- **THEN** its title is "Pages 8–9" with `title_source: "derived"`

#### Scenario: Curated title wins

- **WHEN** `documents.yml` maps the node slug `draft-1` to "Progress report"
- **THEN** that chapter's title is "Progress report" with `title_source: "override"`, whatever the tree's title is

#### Scenario: Real titles are untouched

- **WHEN** a node's tree title is "1 Executive Summary" and it is not flagged as an artefact
- **THEN** its published title is "1 Executive Summary" with `title_source: "source"`

### Requirement: Curated section titles

A `documents.yml` entry MAY carry `section_titles`, a map from a node slug to a title. Each slug SHALL match the slug pattern and each title SHALL be a non-empty string that is not itself an artefact title; otherwise loading fails. A slug that names no node of the published tree SHALL be logged as `UnknownSectionTitleSlug` and the document SHALL still publish.

#### Scenario: Artefact-shaped curated title is rejected

- **WHEN** `section_titles` maps a slug to "DRAFT 2"
- **THEN** loading `documents.yml` fails, naming the entry and the slug

#### Scenario: Stale curated slug

- **WHEN** `section_titles` names a slug that the current tree does not produce
- **THEN** an `UnknownSectionTitleSlug` entry names the document and slug, and the document publishes without that title

### Requirement: Title confidence is published

`title_confidence` SHALL be `high` for `source` and `override` titles and for fixed pipeline labels such as the front-matter chapter. It SHALL be `low` for a title derived from a heading or a page range. It SHALL also be `low` for a dominant unstructured node: a section holding 90% or more of the document's words, or such a chapter with fewer than two `source` or `override` sections.

#### Scenario: Derived title is low confidence

- **WHEN** a title has `title_source: "derived"` from a heading or a page label
- **THEN** its `title_confidence` is `low`

#### Scenario: One chapter holds nearly the whole document

- **GIVEN** a document whose only body chapter holds 99% of its words and has a single section
- **WHEN** it is published
- **THEN** that chapter and its section have `title_confidence: "low"`, even if their titles are `source`

#### Scenario: Large chapter with real structure

- **WHEN** a chapter holds 92% of the words and has five sections with `source` titles
- **THEN** its `title_confidence` follows its own title source and is not lowered by size

### Requirement: Dominant unstructured nodes are reported for re-split review

When a document has a dominant unstructured node, publishing SHALL log an informational `DominantUnstructuredNode` entry naming the document, the node slug, its word share, and any numbered headings found in its HTML as re-split candidates. Publishing SHALL NOT re-split the node; only the structure tree and its overrides change boundaries.

#### Scenario: Candidate headings are listed

- **WHEN** a dominant chapter's HTML contains the headings "1 Executive Summary" and "2 Agriculture"
- **THEN** the `DominantUnstructuredNode` entry lists both as candidates and the published boundaries are unchanged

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

### Requirement: index.json carries each document's classification

Each `index.json` `documents[]` entry SHALL carry:

- `policy_area`: the notation of its policy's area.
- `doc_type`: `strategy`, `plan`, `progress-report` or `guide`.
- `period`: an object with `start_year` (null when the document gives only an end) and `end_year`, or null.
- `reported_parts`: an object with `unit` (`quarter` or `year`), `covered` (ascending list of part numbers) and `total`, or null.

#### Scenario: Quarterly progress report
- **WHEN** `index.json` is written
- **THEN** `climate-action-plan-2025-q2-q3-progress-report` has `policy_area` `climate-action`, `doc_type` `progress-report`, `period` 2025 to 2025, and `reported_parts` with unit `quarter`, covered 2 and 3, total 4

#### Scenario: Multi-year strategy
- **WHEN** `index.json` is written
- **THEN** `gda-transport-strategy-2022-2042` has `doc_type` `strategy`, `period` 2022 to 2042 and null `reported_parts`

### Requirement: Classification is consistent and stays out of bundles

`doc_type` SHALL be `progress-report` exactly when `policy_role` is `progress-report`. The classification fields SHALL NOT appear in `meta.json`, so publishing them changes no `bundle_sha256`.

#### Scenario: Bundles are not rebuilt
- **WHEN** only classification changes between two releases
- **THEN** every `bundle_sha256` is the same in both

#### Scenario: Type contradicts the policy role
- **WHEN** a document with `policy_role` `progress-report` is given `doc_type` `plan`
- **THEN** the run stops and names the document

### Requirement: Periods and parts come from the document

`period` and `reported_parts` SHALL be curated from what the document itself states, including its printed title. They SHALL be null when it states none. A period SHALL NOT be inferred from a publication or edition year, but MAY be the same year when the document states it. A progress report's period SHALL be the span it reports on, not the span of its plan.

#### Scenario: No stated period
- **WHEN** a guide gives only its publication date
- **THEN** its `period` is null

#### Scenario: Only an end year
- **WHEN** a document says it covers "from today to 2050"
- **THEN** its `period` has a null `start_year` and `end_year` 2050

#### Scenario: Final report on a plan
- **WHEN** the final Sustainable Mobility Policy report says it covers April to December 2025
- **THEN** its `period` is 2025 to 2025 and its `reported_parts` cover part 4 of 4

#### Scenario: Impossible values
- **WHEN** a period ends before it starts, a covered part is greater than `total`, or a document that is not a progress report has `reported_parts`
- **THEN** the run stops and names the document

### Requirement: index.json lists the policy areas in use

`index.json` SHALL carry a top-level `policy_areas` list with one entry for each area used by a published document, each with its notation, label, URI and COFOG codes with their official titles. The list SHALL be ordered by notation.

#### Scenario: Consumer reads labels from the index
- **WHEN** a label changes in the vocabulary and the index is rebuilt
- **THEN** the new label is in `policy_areas` and the documents' `policy_area` values are unchanged

#### Scenario: Unused area
- **WHEN** an area has no published document
- **THEN** it is not in the list
