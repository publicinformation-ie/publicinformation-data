# Spec Delta

## ADDED Requirements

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
