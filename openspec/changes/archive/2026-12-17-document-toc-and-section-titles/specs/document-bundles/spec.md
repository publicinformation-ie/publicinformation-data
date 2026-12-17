# Spec Delta

## MODIFIED Requirements

### Requirement: Bundle layout 3.1.0
A published bundle SHALL contain `meta.json`, `toc.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`, and nothing else. Per-section Markdown SHALL NOT be inside the bundle; it is published loose only. `index.json` SHALL declare the current 3.x contract `version`, no lower than `3.3.0`, the minor version that adds `toc.json` and loose per-section Markdown. A minor version SHALL only add files or fields. Paths SHALL be relative, with no leading `./` and no parent traversal. `<asset-id>` SHALL match `^p\d{3,4}-[ftg]\d{2}$`: `f` for a figure, `t` for a table image, `g` for a rasterised graphic page.

#### Scenario: No Markdown sections

- **WHEN** a 3.x bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md`, `full.html` and `toc.json` are published inside the bundle and as loose files beside it, and each section's Markdown file is published loose at the path named by its `md_file`

#### Scenario: toc.json is an additive minor version

- **WHEN** `index.json` is written after `toc.json` is added
- **THEN** its `version` has major 3 and is at least `3.3.0`, and every file and field present under 3.1.0 is still present with the same meaning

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

## ADDED Requirements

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
