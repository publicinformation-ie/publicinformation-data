# Spec Delta

## MODIFIED Requirements

### Requirement: Existing editions are unaffected

Adding a plan chapter action source SHALL NOT change the actions, status observations or relationships already published for any other edition, apart from the representation changes recorded in this contract: `action_number` becoming text, the addition of `action_reference_printed` and `action_flags`, the addition of `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector` and `recurring`, the correction of quarter-code deadlines such as "Q 4 2024", and the replacement of incorrect same-reference automatic `carried_forward_to` edges with `shares_reference_with` edges (listed in the changelog).

#### Scenario: Transport editions after the CAP editions are added

- **WHEN** the dataset is republished with the CAP23–CAP25 editions added
- **THEN** every transport action, observation and relationship row is identical to the previous release, except that `action_number` is text and each action gains `action_reference_printed` (equal to its `action_number` for ordinal plans) and an empty `action_flags`

#### Scenario: Existing rows after chapter actions are added

- **WHEN** the dataset is republished with the CAP25 Plan's chapter actions and the CAP26/27 actions added
- **THEN** every row published by the previous release is present with the same values in every existing column, and only gains the four new columns

## ADDED Requirements

### Requirement: An edition's action is published once, under its anchor

When a Plan names an anchor, a reference that the anchor declares SHALL be published only under the anchor's slug. The Plan SHALL publish only the references its anchor does not declare. Published identities SHALL NOT move when an anchor is added later. A later document of the same edition that prints an already-published reference SHALL NOT republish it.

#### Scenario: Reference in both plan and annex

- **WHEN** the CAP25 Plan and the CAP25 annex both print `AG/25/1`
- **THEN** the release has `climate-action-plan-2025-annex-of-actions#AG/25/1` and no `climate-action-plan-2025#AG/25/1`

#### Scenario: Reference only in the plan

- **WHEN** the CAP25 Plan prints `AG/25/6` and the annex does not
- **THEN** the release has `climate-action-plan-2025#AG/25/6`

#### Scenario: Annex published after the plan

- **WHEN** a CAP26/27 annex is later curated and prints `EL/26/1`
- **THEN** `climate-action-plan-2026-2027#EL/26/1` keeps its identity and URI, and no annex action is published for `EL/26/1`

#### Scenario: Count pins

- **WHEN** the CAP25 Plan is published with `expected_action_count: 85`
- **THEN** publication fails if the Plan publishes any other number of actions

### Requirement: Annex membership is published on every action

Every action SHALL carry `in_annex` (true, false or empty) and `in_annex_source` (`annex-document`, `bold-marker` or `not-applicable`). An annex's own actions SHALL be true from `annex-document`. A Plan action with a published anchor SHALL use anchor membership. A Plan action without one SHALL use its declared marker. An action of a plan with no annex concept SHALL be empty with `not-applicable`.

#### Scenario: CAP26/27 bold marker

- **WHEN** CAP26/27 publishes before its annex
- **THEN** 103 actions have `in_annex` true and 4 have false, all with `in_annex_source` `bold-marker`

#### Scenario: CAP25 plan-only action

- **WHEN** `climate-action-plan-2025#AG/25/6` is published
- **THEN** it has `in_annex` false and `in_annex_source` `annex-document`

#### Scenario: Transport plan action

- **WHEN** a Sustainable Mobility Policy action is published
- **THEN** its `in_annex` is empty and its `in_annex_source` is `not-applicable`

#### Scenario: Marker value unavailable

- **WHEN** a Plan without an anchor has no usable marker declaration
- **THEN** its actions have an empty `in_annex` and `in_annex_source` `bold-marker`, and an error names the document

### Requirement: Marker and annex disagreements are surfaced

Where a Plan has both a published anchor and a declared marker, every row SHALL be checked. A row the marker flags but the anchor lacks, or the reverse, SHALL be logged as a non-blocking `AnnexMembershipDisagreement` naming the reference. Membership in the anchor SHALL still decide `in_annex`.

#### Scenario: CAP25 cross-check

- **WHEN** the CAP25 Plan is published with its anchor and `annex_marker_font: Lato-Heavy`
- **THEN** zero disagreements are logged

#### Scenario: CAP26/27 annex arrives

- **WHEN** a CAP26/27 annex is curated as the Plan's anchor and omits a reference the bold marker flagged
- **THEN** that action's `in_annex` becomes false with source `annex-document`, and the disagreement is logged

### Requirement: Chapter placement is published on every action

Every action SHALL carry `chapter_slug` and `section_slug` of the section of its own source document's bundle that prints it, by the placement rule of `bundle-action-files`. Both SHALL be empty when the document has no published bundle or the placement cannot be decided.

#### Scenario: CAP25 plan-only action

- **WHEN** `climate-action-plan-2025#AG/25/6` is published
- **THEN** its `chapter_slug` is `chapter-15-agriculture`

### Requirement: Additive changes are a minor release

A change that only adds columns, rows or tables, and leaves every existing field's type and meaning unchanged, SHALL be published as a new MINOR version in its own versioned directory. The `latest` mirror, the catalog's `owl:versionInfo`, the changelog, the CSVW metadata and the JSON Schema SHALL be updated together.

#### Scenario: New columns and editions

- **WHEN** this change is published after 3.3.0
- **THEN** the dataset publishes as 3.4.0, `latest` mirrors it, and the changelog names the new columns and the new action sources (`climate-action-plan-2025` 85, `climate-action-plan-2024` 109, `climate-action-plan-2026-2027` 107)

### Requirement: Same printed references do not create lineage

A printed reference reused in two editions SHALL NOT automatically become a lineage edge. It SHALL create a reference-family `shares_reference_with` edge so the collision is listed, and lineage (`supersedes`, `renumbered_as`, `split_into`, `merged_into`, `carried_forward_to`) SHALL come only from the curated `action_relationships.yml`. Existing rule-based edges that join unrelated actions sharing a reference SHALL be replaced, with each correction named in the changelog.

#### Scenario: Colliding printed reference

- **WHEN** CAP 2024 and CAP 2025 both print `AD/25/1` for different actions
- **THEN** the release has a `shares_reference_with` edge between them and no lineage edge

#### Scenario: Curated lineage with evidence

- **WHEN** `action_relationships.yml` records one lineage edge with evidence
- **THEN** that edge is published, and the six incorrect automatic edges are replaced as listed in the changelog

### Requirement: Printed flags are recorded apart from the action ID

Flags such as `(TF)`, bare `TF`, `(NR)`, `*` and `**` SHALL be recorded as action flags and SHALL NOT enter the canonical `id`. Attached and slashed sub-action letters SHALL be variants only when the declaring edition publishes one form; each printed lettered action stays distinct. Duplicate references across editions SHALL remain identifiable through plan-scoped `action_id`s, with no collision overwriting one another.

#### Scenario: Trailing flag

- **WHEN** a table prints `TR/24/17 TF`
- **THEN** `action_flags` records the flag, `id` is `TR/24/17`, and `action_reference_printed` keeps `TR/24/17 TF`

#### Scenario: Distinct lettered actions

- **WHEN** CAP 2023 prints `CP/23/4`, `CP/23/4/A` and `CP/23/4/B`
- **THEN** three actions are published with distinct `action_id`s and no action overwrites another

### Requirement: Quarter-code deadlines are normalised and recurring schedules marked

Spaced quarter codes such as "Q 4 2024" SHALL be parsed as the stated quarter, not the whole year. Multi-quarter codes such as "Q1 and Q3" and annual schedules such as "Q2 and Q4 Annually" SHALL be parsed and marked `recurring: true`. Where two editions state different due dates for the same action, the disagreement SHALL be surfaced, not silently resolved.

#### Scenario: Spaced quarter code

- **WHEN** a table prints "Q 4 2024"
- **THEN** `original_deadline_end` is quarter 4 of 2024, and `original_deadline_raw` keeps the printed text

#### Scenario: Cross-edition due disagreement

- **WHEN** the CAP24 annex prints "Q3 2024" and the CAP25 annex reprint prints "Q2 2024" for `EL/24/3`
- **THEN** both values are kept (original on the action, stated on the reprint observation) and the disagreement is listed in the release check output

### Requirement: Sector codes and recurring schedules are published on every action

Every action SHALL carry `sector` (a code from `cap-sector-taxonomy`, or empty when unmapped) and `recurring` (true or false). `id_variants` SHALL list every distinct printed spelling of the action's reference when more than one appears across the corpus.

#### Scenario: Sector code populated

- **WHEN** CAP 2025 action `AG/25/6` is published
- **THEN** its `sector` equals the CAP agriculture sector code from `cap-sectors`

#### Scenario: Unmapped prefix

- **WHEN** a CAP action's prefix is absent from the vocabulary for its edition
- **THEN** its `sector` is empty and an error names the document and reference

#### Scenario: Recurring schedule marked

- **WHEN** a CAP action's deadline is printed "Q2 and Q4 Annually"
- **THEN** its `recurring` is true and `id_variants` lists any other printed spellings of its reference
