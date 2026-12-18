# action-register Specification

## Purpose

Shows every Climate Action Plan action across editions on one machine-readable register: identity, edition, text, lead, due dates, status timeline, lineage, progress-report mentions and reconciliation. It is derived from the actions dataset, so actions can be traced across editions without a separate, drifting table.

## Requirements

### Requirement: The register is a derived view of the actions release

The register SHALL be computed only from the actions, status observations and relationships of the actions dataset release built in the same run. It SHALL add no fact that the release lacks, and SHALL NOT be a table of the actions dataset. Building it twice from the same release SHALL give identical bytes.

#### Scenario: Reproducible

- **WHEN** the register is built twice from one release
- **THEN** both outputs are byte-identical

#### Scenario: Dataset tables unchanged

- **WHEN** the register is added
- **THEN** the actions dataset gains no table and no column because of it

### Requirement: The register covers every CAP action across editions

The newest edition of the Climate Action Plan series (a crosswalk's `to_doc` with no newer crosswalk entry) SHALL publish a register covering every CAP action in the release across all editions (annex and Plan-only), newest edition first, ordered within an edition by natural ID order then plan slug.

#### Scenario: CAP26/27 register

- **WHEN** the CAP26/27 register is built after changes 4 and 5 from a release with CAP23, CAP24, CAP25 and CAP26/27 actions
- **THEN** it holds rows for every CAP action in the release, including the CAP25 Plan-only 85, CAP24 Plan-only 109 and CAP26/27 107, with the annex actions marked via `in_annex`

#### Scenario: Transport actions excluded

- **WHEN** the release also holds transport actions
- **THEN** no transport action is a register row

### Requirement: Each row carries identity, dates, status timeline and lineage

Each row SHALL give `action_id`, `id`, `plan_slug`, `edition_year`, `in_annex`, `text`, `lead`, `chapter_slug`, `plan_chapter_slug`, `original_due`, `stated_due`, `latest_status`, `latest_status_as_of`, `latest_status_report`, `status_timeline`, `predecessors`, `successors`, `report_mentions`, `reconciliation` and `reviewed_without_successor`.

#### Scenario: Every row carries the fixed fields

- **WHEN** the register is built
- **THEN** every row has the listed fields (null or empty list where no value is recorded)

### Requirement: Row status, timeline and lineage follow the release

The latest status SHALL be the latest `as_of` observation; the timeline lists all observations oldest first as `{as_of, report_slug, status}`; predecessors and successors list sorted lineage edges as `{action_id, relationship}`. With no observation the latest fields are null and the timeline empty.

#### Scenario: CAP25 action observed by the legacy report

- **WHEN** a CAP25 annex action's latest observation is the Q1–Q2 2026 legacy report, with status Delayed
- **THEN** its row has `latest_status` `Delayed`, `latest_status_as_of` `2026-07-29` and `latest_status_report` `climate-action-plan-2026-q1-q2-legacy-progress-report`, and its timeline includes that report

#### Scenario: Chapter in the Plan that prints it

- **WHEN** CAP25 annex action `AG/25/1` is also printed in chapter 15 of the CAP25 Plan
- **THEN** its row has `plan_chapter_slug` `chapter-15-agriculture`, taken from the Plan's `actions.json`

#### Scenario: Two observations on the same date

- **WHEN** an action has two observations with the same latest `as_of`
- **THEN** the build fails, naming the action and both reports, rather than choosing one

### Requirement: Progress-report citations link to register rows

For each progress report in the library, the build SHALL read the action IDs cited in its text (references such as `AG/24/26`, in normalised canonical form) and SHALL attach each matched citation to the matching register row in `report_mentions` as `{report_slug, printed_form}`. A cited ID that matches no action SHALL appear in the register's `unmatched_ids` as `{id, printed_form, report_slug}`. Citations SHALL NOT create observations or actions.

#### Scenario: Cited action matched

- **WHEN** a progress report cites `AG/24/26` and that action is in the register
- **THEN** the `AG/24/26` row's `report_mentions` includes `climate-action-plan-2024-q1-q2-progress-report` with the printed form

#### Scenario: Cited ID matches no action

- **WHEN** a progress report cites an ID absent from the release
- **THEN** the register's `unmatched_ids` lists that ID and the citing report, and no row is created for it

### Requirement: Each row is classified for reconciliation

`reconciliation` SHALL be `complete` when the latest status is Complete. Otherwise it SHALL be `succeeded` when the row has a successor, `reviewed-no-successor` when the curator recorded a reviewed-without-successor decision, `open` when it has a status, and `unreported` when it has none. The register SHALL publish counts per value.

#### Scenario: Open legacy action

- **WHEN** a CAP25 annex action's latest status is Delayed, it has no successor and no review record
- **THEN** its `reconciliation` is `open`

#### Scenario: Delayed action with a curated successor

- **WHEN** a curated `carried_forward_to` edge links a Delayed CAP25 action to a CAP26/27 action
- **THEN** its `reconciliation` is `succeeded`, and the CAP26/27 action's `actions.json` row lists it in `replaces`

#### Scenario: Reviewed, no successor

- **WHEN** a curator records `reviewed_without_successor` for an open legacy action with evidence
- **THEN** its `reconciliation` is `reviewed-no-successor` and `reviewed_without_successor` is true

#### Scenario: Baseline counts

- **WHEN** the register is built from release 3.4.0 before any new curation
- **THEN** its counts are derived from the release, and equal the analysis file's baseline (complete 376, succeeded 1, open 120, unreported 156 across earlier-edition actions after change 4's corrections)

### Requirement: action-register.json is published with the newest edition

The register SHALL be published as `action-register.json` in the newest edition's `bundle.tar.gz` and as the same bytes loose beside it. Its shape SHALL be `{series, newest_doc, contract_version, dataset_version, counts, unmatched_ids, actions:[...]}`. The legacy-report subset is a view of the same file (rows with an observation from the legacy report), not a separate file.

#### Scenario: CAP26/27 bundle

- **WHEN** the CAP26/27 bundle is built
- **THEN** it holds `action-register.json` with `newest_doc` `climate-action-plan-2026-2027`, the `dataset_version` of the release it came from, `counts` per reconciliation value, and `unmatched_ids`

### Requirement: Successors are curated with evidence, never inferred

A successor SHALL enter the register only through a lineage edge in the curated relationships file, with evidence. A reviewed-without-successor record SHALL also live in the curated file with evidence and a review date. A tool MAY list candidate pairs for review. Candidates SHALL NOT be published in any dataset table or bundle file.

#### Scenario: Candidate list

- **WHEN** the candidate report pairs an open CAP25 action with a similar CAP26/27 action
- **THEN** the pair appears only in the review report, and the register is unchanged until a curator adds the edge or review record
