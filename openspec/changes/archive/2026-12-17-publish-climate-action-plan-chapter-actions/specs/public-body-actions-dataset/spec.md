# Spec Delta

## MODIFIED Requirements

### Requirement: Printed flags are separated from identity and preserved

A reference printed with recognised flag suffixes SHALL be identified without them. The recognised flags are `*` and `(NR)` (non_reportable), `**` (duplicate), and `(TF)` or a bare `TF` after a space (taskforce), in any combination and order; spaces around the `/` separators are removed from the canonical identity. Every published action SHALL carry `action_reference_printed` (the reference as printed, whitespace-normalised) and `action_flags`, a list drawn from the closed set `non_reportable`, `duplicate`, `taskforce`. An unrecognised suffix SHALL NOT be stripped. Recognising a new flag is a reviewed change to this requirement.

#### Scenario: Flagged reference

- **WHEN** an annex prints `TR/23/46(TF)` or `TR/24/4 (TF)`
- **THEN** the action is identified as `TR/23/46` (or `TR/24/4`), `action_reference_printed` is `TR/23/46(TF)` (or `TR/24/4 (TF)`), and `action_flags` is `[taskforce]`

#### Scenario: Combined flags

- **WHEN** an annex prints `RE/23/2*` or `TR/23/26**(TF)`
- **THEN** the actions are identified as `RE/23/2` with `action_flags` `[non_reportable]` and `TR/23/26` with `action_flags` `[duplicate, taskforce]`

#### Scenario: Unflagged reference

- **WHEN** an action's reference carries no flag, including every ordinal reference
- **THEN** its `action_flags` is empty

#### Scenario: Same action printed both ways

- **WHEN** one source prints `TR/23/46(TF)` and another prints `TR/23/46`, or the CAP 2024 Plan prints `TR/24/17 TF` and the annex prints `TR/24/17 (TF)`
- **THEN** both resolve to the single actions `TR/23/46` and `TR/24/17`, and both printed forms appear in `id_variants` for the action in `actions.json`

#### Scenario: Bare TF and NR flags

- **WHEN** the CAP 2024 Plan prints `TR/24/8 (TF)` and `TR/24/23 (NR)`
- **THEN** their canonical references are `TR/24/8` with `[taskforce]` and `TR/24/23` with `[non_reportable]`, and their `action_reference_printed` values keep the printed forms

#### Scenario: Unrecognised suffix

- **WHEN** a reference carries a parenthesised suffix other than a recognised flag, such as `EL/23/4(X)`
- **THEN** it is not stripped, and the row is excluded and logged with the raw reference

### Requirement: Sub-actions are actions in their own right

A sub-action (a reference ending in a letter, as its own segment or attached to the final number) SHALL be published as its own action, distinct from its parent and any sibling letter. Attached and slashed spellings of one sub-action SHALL resolve to one action, with the identity taken from the form the edition's action source declares (`EL/23/10/A`, not `EL/23/10A`) and both spellings recorded as variants. Its parent is the reference with that letter removed. Where the parent is a published action of the same edition, the dataset SHALL record a `part_of` relationship from sub-action to parent; otherwise the sub-action publishes without one.

#### Scenario: Parent published

- **WHEN** both `EL/23/6` and `EL/23/6/A` are published actions of one edition
- **THEN** a `part_of` relationship links `…#EL/23/6/A` to `…#EL/23/6`

#### Scenario: Letter attached to the number

- **WHEN** CAP 2023's action source prints `EL/23/10/A` and a progress-report annex prints `EL/23/10A`
- **THEN** the action is `…#EL/23/10/A`, the observation joins it, `id_variants` lists both spellings, and a `part_of` relationship links it to `…#EL/23/10`

#### Scenario: Distinct lettered actions

- **WHEN** CAP 2023 prints `CP/23/4`, `CP/23/4/A` and `CP/23/4/B`
- **THEN** three actions publish with those distinct identities and no action overwrites another

#### Scenario: Parent not published

- **WHEN** `EL/23/6/A` is published and `EL/23/6` is not
- **THEN** `EL/23/6/A` is published and no `part_of` relationship is emitted for it

### Requirement: Existing editions are unaffected

Adding a plan chapter action source SHALL NOT change the actions, status observations or relationships already published for any other edition, apart from the representation changes recorded in this contract: `action_number` becoming text, the addition of `action_reference_printed` and `action_flags`, the addition of `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector` and `recurring`, the correction of quarter-code deadlines such as "Q 4 2024", the recovery of status observations whose attached sub-action spelling now resolves (`EL/23/10/A`, `EL/23/10/B`), and the replacement of incorrect same-reference automatic `carried_forward_to` edges with `shares_reference_with` edges (listed in the changelog).

#### Scenario: Transport editions after the CAP editions are added

- **WHEN** the dataset is republished with the CAP23–CAP25 editions added
- **THEN** every transport action, observation and relationship row is identical to the previous release, except that `action_number` is text and each action gains `action_reference_printed` (equal to its `action_number` for ordinal plans) and an empty `action_flags`

#### Scenario: Existing rows after chapter actions are added

- **WHEN** the dataset is republished with the CAP25 Plan's chapter actions and the CAP26/27 actions added
- **THEN** every row published by the previous release is present with the same values in every existing column, and only gains the six new columns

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

### Requirement: Quarter-code deadlines are normalised and recurring schedules marked

Spaced quarter codes such as "Q 4 2024" SHALL be parsed as the stated quarter, not the whole year. Multi-quarter codes such as "Q1 and Q3" and annual schedules such as "Q2 and Q4 Annually" SHALL be parsed as recurring schedules (precision `annual`, no date bounds) and marked `recurring: true`. Where two editions state different due dates for the same action, the disagreement SHALL be surfaced, not silently resolved.

#### Scenario: Spaced quarter code

- **WHEN** a table prints "Q 4 2024"
- **THEN** `original_deadline_end` is quarter 4 of 2024, and `original_deadline_raw` keeps the printed text

#### Scenario: Quarter schedule recurring

- **WHEN** a table prints "Q1 and Q3" or "Q2 and Q4 Annually"
- **THEN** the deadline has precision `annual` with no start or end, and `recurring` is true

#### Scenario: Cross-edition due disagreement

- **WHEN** the CAP24 annex prints "Q3 2024" and the CAP25 annex reprint prints "Q2 2024" for `EL/24/3`
- **THEN** both values are kept (original on the action, stated on the reprint observation) and the disagreement is listed in the release check output

### Requirement: Sector codes and recurring schedules are published on every action

Every action SHALL carry `sector` (a code from `cap-sector-taxonomy`, or empty when unmapped) and `recurring` (true or false). `recurring` SHALL be true only for a repeating schedule. Distinct printed spellings of an action's reference are published in the `id_variants` of its row in a published document's `actions.json` (`bundle-action-files`).

#### Scenario: Sector code populated

- **WHEN** CAP 2025 action `AG/25/6` is published
- **THEN** its `sector` equals the CAP agriculture sector code from `cap-sectors`

#### Scenario: Unmapped prefix

- **WHEN** a CAP action's prefix is absent from the vocabulary for its edition
- **THEN** its `sector` is empty and an error names the document and reference

#### Scenario: Recurring schedule marked

- **WHEN** a CAP action's deadline is printed "Q2 and Q4 Annually"
- **THEN** its `recurring` is true
