# document-coverage Specification

## Purpose

Publishes, per document, a machine-readable coverage manifest comparing what the source says it contains with what was extracted, and flags gaps and notes on the index, so silent omissions are visible.

## Requirements

### Requirement: Expected in-document parts are curated

A `documents.yml` entry MAY carry `expected_parts`, a list of in-document parts the document says it has. Each part SHALL give `label` (non-empty), `evidence` (non-empty quote or reference) and `absent_from_pdf` (boolean, default false). A malformed entry SHALL stop the run naming the document and part. `absent_from_pdf: true` records a curator-confirmed source-PDF absence; otherwise the part is expected as a published section or body heading.

#### Scenario: Progress-report Appendix 1 absent in source

- **WHEN** `climate-action-plan-2025-q4-progress-report` declares `expected_parts: [{label: "Appendix 1", evidence: "Information on each reportable action is contained at Appendix 1", absent_from_pdf: true}]`
- **THEN** validation passes and the published part is `absent-in-source`

#### Scenario: Malformed part is fatal

- **WHEN** an expected part has an empty label or an empty evidence string
- **THEN** loading `documents.yml` fails, naming the document and part

### Requirement: coverage.json reports expected against extracted for each document

Each published document SHALL have `coverage.json` at its bundle root and loose at `/documents/{doc_slug}/coverage.json` with the same bytes. Shape: `{doc_slug, contract_version, pages:{expected, extracted}, sections:{printed_toc, extracted}, actions:{expected, extracted, missing_ids}, parts:[{label, status, evidence}], image_placeholders}`.

#### Scenario: Manifest is published in bundle and loose

- **WHEN** a document is published
- **THEN** `coverage.json` exists in its tar and loose with identical bytes and carries the fields of the stated shape

### Requirement: Coverage metrics compare source expectations with extraction

Pages SHALL compare source count with pages covered by section ranges; sections SHALL compare printed contents entries with matched top-level chapters; actions SHALL compare curated `expected_action_count` (or null) with published rows and list sorted unpublished source IDs; `image_placeholders` counts image-only placeholder cells in action/annex tables.

#### Scenario: Complete document

- **WHEN** a document has every page covered, every printed contents chapter extracted, expected actions equal to published actions and no expected parts missing
- **THEN** its `coverage.json` has zero gaps, `missing_ids` empty and `image_placeholders` 0

#### Scenario: Page gap

- **WHEN** a section range stops before the last source page
- **THEN** `pages.extracted` is lower than `pages.expected`

#### Scenario: Missing action IDs

- **WHEN** the source action tables yield an action ID not published for that document in this run
- **THEN** `actions.missing_ids` lists that ID and `actions.extracted` is lower than `actions.expected` (when expected is known)

### Requirement: Part statuses are computed from published structure and curated absence

For each expected part: if its `label` matches a published section title or body heading, status SHALL be `present`; otherwise if `absent_from_pdf` is true, status SHALL be `absent-in-source`; otherwise status SHALL be `missing-from-extraction`; a part not yet checked SHALL be `unverified`. `evidence` SHALL be copied from the curated entry. The statuses SHALL NOT invent parts not declared in `expected_parts`.

#### Scenario: Expected part appears as a heading

- **WHEN** an expected part "Appendix 1" matches a published chapter or section title
- **THEN** its status is `present`

#### Scenario: Expected part missing without absence evidence

- **WHEN** an expected part is not found in the published structure and `absent_from_pdf` is false
- **THEN** its status is `missing-from-extraction`

### Requirement: index.json flags coverage gaps

Each `index.json` `documents[]` entry SHALL carry sorted `coverage_flags` derived from its `coverage.json`: `pages_gap`, `sections_missing`, `actions_missing`, `part_missing`, `part_absent_in_source`, `part_unverified` and `image_placeholders`. A code appears when its condition holds (lower extracted count, non-empty `missing_ids`, that part status, non-zero placeholders); with none the list is empty. The index shall reflect the latest coverage even when the bundle was not rebuilt.

#### Scenario: Progress report with Appendix 1 absent

- **WHEN** `index.json` is written for `climate-action-plan-2025-q4-progress-report` with Appendix 1 `absent-in-source`
- **THEN** its entry has `coverage_flags` containing `part_absent_in_source`

#### Scenario: Flags update without a rebuild

- **WHEN** the only change is a document's coverage result and its bundle checksum is unchanged
- **THEN** the newly written `index.json` carries the new `coverage_flags` and the bundle is unchanged

### Requirement: coverage.json is an additive optional bundle file

`coverage.json` SHALL be published for every document as an additive optional file under the next minor contract version (3.2.0 if it lands first). A missing file in an older bundle SHALL mean no coverage was published, not an error. The build SHALL be reproducible: two runs on the same inputs give identical `coverage.json` bytes.

#### Scenario: Contract version

- **WHEN** `index.json` is written after `coverage.json` is added
- **THEN** its `version` has major 3 and a minor higher than before, and the contract lists `coverage.json` at §2 and §4
