# Spec Delta

## Purpose

Shows, for each action of an earlier Plan edition, its latest reported status and the later action(s) that continue it. It is derived from the actions dataset, so legacy actions can be traced without a separate, drifting table.

## ADDED Requirements

### Requirement: The register is a derived view of the actions release

The register SHALL be computed only from the actions, status observations and relationships of the actions dataset release built in the same run. It SHALL add no fact that the release lacks, and SHALL NOT be a table of the actions dataset. Building it twice from the same release SHALL give identical bytes.

#### Scenario: Reproducible

- **WHEN** the register is built twice from one release
- **THEN** both outputs are byte-identical

#### Scenario: Dataset tables unchanged

- **WHEN** the register is added
- **THEN** the actions dataset gains no table and no column because of it

### Requirement: The register covers every earlier-edition annex action

A Plan that is a crosswalk's `to_doc` SHALL publish a register. It SHALL hold one row per action of the same policy with `in_annex` true and an edition year earlier than the Plan's. Rows SHALL be ordered by edition year, then plan slug, then reference.

#### Scenario: CAP26/27 register

- **WHEN** the CAP26/27 register is built from a release with the CAP23, CAP24 and CAP25 annexes
- **THEN** it has 653 rows: 445, 126 and 82

#### Scenario: Plan-only actions excluded

- **WHEN** the release holds the 85 CAP25 Plan-only actions
- **THEN** none of them is a register row

### Requirement: Each row carries its latest status and its successors

Each row SHALL give `action_id`, `id`, `plan_slug`, `edition_year`, `text`, `chapter_slug`, `plan_chapter_slug`, `latest_status`, `latest_status_as_of`, `latest_status_report` and `successors`. The latest status SHALL be the observation with the latest `as_of`. `successors` SHALL list `{action_id, relationship}` for every lineage-family relationship from the action, sorted. With no observation, the three status fields SHALL be null.

#### Scenario: CAP25 action observed by the legacy report

- **WHEN** a CAP25 annex action's latest observation is the Q1–Q2 2026 legacy report, with status Delayed
- **THEN** its row has `latest_status` `Delayed`, `latest_status_as_of` `2026-07-29` and `latest_status_report` `climate-action-plan-2026-q1-q2-legacy-progress-report`

#### Scenario: Chapter in the Plan that prints it

- **WHEN** CAP25 annex action `AG/25/1` is also printed in chapter 15 of the CAP25 Plan
- **THEN** its row has `plan_chapter_slug` `chapter-15-agriculture`, taken from the Plan's `actions.json`

#### Scenario: Two observations on the same date

- **WHEN** an action has two observations with the same latest `as_of`
- **THEN** the build fails, naming the action and both reports, rather than choosing one

### Requirement: Each row is classified for reconciliation

`reconciliation` SHALL be `complete` when the latest status is Complete. Otherwise it SHALL be `succeeded` when the row has a successor, `open` when it has a status, and `unreported` when it has none. The register SHALL publish counts per value.

#### Scenario: Open legacy action

- **WHEN** a CAP25 annex action's latest status is Delayed and it has no successor
- **THEN** its `reconciliation` is `open`

#### Scenario: Delayed action with a curated successor

- **WHEN** a curated `carried_forward_to` edge links a Delayed CAP25 action to a CAP26/27 action
- **THEN** its `reconciliation` is `succeeded`, and the CAP26/27 action's `actions.json` row lists it in `replaces`

#### Scenario: Baseline counts

- **WHEN** the register is built from release 3.4.0 before any new curation
- **THEN** its counts are complete 374, succeeded 7, open 120 and unreported 152

### Requirement: legacy-register.json is published with the newer edition

The register SHALL be published as `legacy-register.json` in the newer edition's `bundle.tar.gz` and as the same bytes loose beside it. Its shape SHALL be `{to_doc, contract_version, dataset_version, counts, actions:[...]}`.

#### Scenario: CAP26/27 bundle

- **WHEN** the CAP26/27 bundle is built
- **THEN** it holds `legacy-register.json` with `to_doc` `climate-action-plan-2026-2027` and the `dataset_version` of the release it came from

### Requirement: Successors are curated with evidence, never inferred

A successor SHALL enter the register only through a lineage edge in the curated relationships file, with evidence. A tool MAY list candidate pairs for review. Candidates SHALL NOT be published in any dataset table or bundle file.

#### Scenario: Candidate list

- **WHEN** the candidate report pairs an open CAP25 action with a similar CAP26/27 action
- **THEN** the pair appears only in the review report, and the register is unchanged until a curator adds the edge
