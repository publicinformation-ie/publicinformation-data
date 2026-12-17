# Spec Delta

## ADDED Requirements

### Requirement: Authoring-tool artefact titles are flagged

Each node SHALL carry `artefact_title`, true when its unnumbered title matches a fixed pattern set: a six- or eight-digit date-code prefix, a bare draft or placeholder marker with an optional number, a trailing version marker (including a proofreading suffix such as `DRAFT_cór v2` or `… v3`), or a file-name shape (a word-joining underscore, a file extension, or "for website" / "for web" / "for print"). Numbered headings SHALL never be flagged.

#### Scenario: Date-code prefix and version suffix

- **WHEN** a node is titled "260707 Front Cover v2"
- **THEN** `artefact_title` is true

#### Scenario: Bare draft marker

- **WHEN** a node is titled "DRAFT 1"
- **THEN** `artefact_title` is true

#### Scenario: Proofreading suffix

- **WHEN** a node is titled "251211 CAP25 Q2 Q3 Progress Report DRAFT_cór v2" or "251211 Q2Q3 Climate Action Plan Infographics v3"
- **THEN** `artefact_title` is true for each

#### Scenario: File-name shape

- **WHEN** a node is titled "CAP Q1Q2 Progress Report_for website"
- **THEN** `artefact_title` is true

#### Scenario: Real headings are not flagged

- **WHEN** nodes are titled "Executive Summary" (number 1), "Land Use, Land Use Change and Forestry (LULUCF)" (number 7), "Draft Guidelines for Planning Authorities" and "Transport Strategy 2022–2042"
- **THEN** `artefact_title` is false for each

### Requirement: Node title provenance

Each node SHALL carry `title_source`: `override` when an `override.json` entry set its title, otherwise `source`.

#### Scenario: Override sets a title

- **WHEN** an `override.json` entry sets the title of `leadership-group`
- **THEN** that node has `title_source: "override"` and `artefact_title` is false

#### Scenario: Detected title

- **WHEN** a node's title comes from the outline, contents page or heading lines
- **THEN** its `title_source` is `source`

### Requirement: Outline levels made only of artefacts are skipped

When every outline entry at the shallowest remaining level is an artefact title, outline preparation SHALL drop that level and treat the next level as the shallowest. It SHALL repeat this while the condition holds. The existing plausibility rule then applies to the new shallowest level; if it fails, the cascade continues as if there were no outline.

#### Scenario: Merged-file outline is unwrapped

- **GIVEN** the legacy progress report outline: level 1 "260707 Front Cover v2" and "DRAFT 1"; level 2 "CAP Q1Q2 Progress Report_for website" and "260707 Q2 Climate Action Plan Infographics v2" entries; level 3 "1 Executive Summary" to "8 Cross-cutting actions"
- **WHEN** its structure is detected
- **THEN** levels 1 and 2 are dropped, the eight numbered headings are the chapters, and no node has an artefact title

#### Scenario: Mixed level is kept

- **WHEN** the shallowest outline level has one artefact entry and one real heading
- **THEN** no level is dropped and the artefact entry is kept with `artefact_title: true`

#### Scenario: Other documents are unaffected

- **WHEN** a document's outline has no level made only of artefact titles
- **THEN** its detected tree and slugs are identical to before this change

### Requirement: Structure is reconciled with the printed contents list

The detected tree SHALL be reconciled with the document's printed contents list. For a matched node, the printed title, number and level SHALL win over the outline. A printed top-level entry nested by the outline SHALL be promoted. A printed numbered chapter missing from the tree SHALL be added when a matching body heading exists. Unmatched entries SHALL be listed in the step's audit output, never silently dropped. The list SHALL be stored as `printed_contents` for publishing.

#### Scenario: CAP 2025 Q4 lost chapters found

- **WHEN** the printed contents lists 8 chapters including "4 Electricity" and "7 Land Use, Land Use Change and Forestry (LULUCF)", and the outline places them as headings inside Transport and Industry
- **THEN** the reconciled tree has 8 chapters, with those two as top-level chapters, and the heading levels in the body are aligned to the ToC

#### Scenario: CAP 2024 top-level entries promoted

- **WHEN** the CAP 2024 printed contents lists "Glossary of Acronyms", "Executive Summary" and "Appendix 1 Sectoral Emissions Graphics" at top level, but the outline nests them under "Foreword" and "Adaptation"
- **THEN** those three are top-level chapters in the reconciled tree

#### Scenario: Printed number differs from position

- **WHEN** the CAP 2024 Transport chapter is the 16th node because the Foreword comes first, and the printed contents numbers it 15
- **THEN** the printed number 15 is recorded and published

#### Scenario: Unmatched printed entry is reported

- **WHEN** a printed contents entry has no heading found in the body
- **THEN** the audit output names the document, the entry title and its printed page, and the rest of the tree still publishes

### Requirement: Slug changes need the explicit opt-in

When reconciliation changes a document's chapter or section slugs, publishing SHALL require the existing per-document `allow_slug_changes` opt-in and SHALL NOT change any other document's slugs. The expected four re-cuts are the Q1–Q2 2026 legacy report, CAP25 Q2–Q3, CAP25 Q4 and CAP24. Each re-cut SHALL produce an old-to-new path list for the web redirect map.

#### Scenario: One document re-cut at a time

- **WHEN** the full corpus is published without the opt-in after reconciliation
- **THEN** only the four expected documents fail with `slug_changed`; every other document publishes unchanged

#### Scenario: Re-cut with opt-in

- **WHEN** each of the four is republished with its opt-in and the old-to-new path list is written
- **THEN** its old paths are listed for the web redirect map and the stale old section files are removed by the web seed
