# Spec Delta

## MODIFIED Requirements

### Requirement: Bundle layout 3.0.0
A published bundle SHALL contain `meta.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`, and nothing else. `index.json` SHALL declare `version` `3.1.0`. Paths SHALL be relative, with no leading `./` and no parent traversal. `<asset-id>` SHALL match `^p\d{3,4}-[ftg]\d{2}$`: `f` for a figure, `t` for a table image, `g` for a rasterised graphic page.

#### Scenario: No Markdown sections

- **WHEN** a 3.1.0 bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md` and `full.html` are published inside the bundle and as loose files beside it

### Requirement: Section HTML is a fixed, sanitised subset

Each section file SHALL be an HTML fragment containing only these elements: `h2`–`h4`, `p`, `ul`, `ol`, `li`, `table`, `caption`, `thead`, `tbody`, `tr`, `th`, `td`, `figure`, `img`, `figcaption`, `details`, `summary`, `em`, `strong`, `sub`, `sup`, `br`. The only attributes allowed are `colspan`, `rowspan` and `scope` on table cells, `src` and `alt` on `img`, and `data-page` and `data-ocr` on block elements. `data-ocr` SHALL appear only as `data-ocr="true"`. Anything else SHALL be removed by an allowlist sanitiser before writing. A `<caption>` element SHALL appear only as the first child of its `table`.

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

### Requirement: Corpus comparison before publishing

Before a converter, contract or assembly change is published, a read-only report SHALL compare the candidate bundles against the currently published ones for every curated document. The report SHALL cover:
- publishability
- coverage gaps
- recall per page
- image coverage per page
- empty-artefact removals (empty paragraphs and tables) per document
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

## ADDED Requirements

### Requirement: Slug sets are stable across publication
Publishing a document whose candidate section slug set differs from its currently published slug set SHALL fail that document and leave its existing published bundle untouched, unless the publisher explicitly opts in to slug changes for that run. Slug stability SHALL NOT depend on a human reading a report.

#### Scenario: Stale structure would rename sections
- **WHEN** a candidate bundle's slug set differs from the published bundle's and no opt-in was given
- **THEN** publication of that document fails with a named error listing added and removed slugs, and the existing published files remain in place

#### Scenario: First publication has no baseline
- **WHEN** a document has no currently published bundle
- **THEN** the slug guard does not block its first publication
