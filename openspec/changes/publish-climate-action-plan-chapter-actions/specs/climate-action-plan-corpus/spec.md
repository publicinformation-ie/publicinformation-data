# Spec Delta

## MODIFIED Requirements

### Requirement: Annex of Actions documents are the corpus's action sources

Each plan year's Annex of Actions document SHALL be curated as that edition's action source, so the actions it declares publish in the actions dataset under the annex's own slug (`climate-action-plan-<year>-annex-of-actions`). A Plan document whose chapter tables print action references SHALL also be curated as an action source, and SHALL name its edition's annex as its anchor where the annex is published. Only the references its anchor does not declare SHALL publish under the Plan's own slug. A Plan whose edition has no published annex SHALL be its edition's only action source. Progress reports SHALL remain non-sources, so each action is extracted once and published under one identity. A `primary` Plan SHALL be an action source only when it declares a `table_format` explicitly (curated opt-in, never auto-detected); `policy_role` keeps its meaning as the document's place in the policy. CAP 2026/2027 SHALL be `policy_role: primary` (owner decision), with its action extraction driven by the explicit `table_format` declaration.

#### Scenario: Annex yields the edition's actions

- **WHEN** a plan year's Annex of Actions is processed end to end
- **THEN** its declared actions publish in the actions dataset under the annex's slug

#### Scenario: Plan chapter actions not in the annex

- **WHEN** the CAP25 Plan, anchored on the CAP25 annex, is processed end to end
- **THEN** its 85 references that the annex does not declare publish as `climate-action-plan-2025#<reference>`, and its 82 references that the annex declares publish no new action

#### Scenario: CAP24 plan-only chapter actions

- **WHEN** the CAP24 Plan is processed end to end, anchored on the CAP24 annex
- **THEN** its 109 references that the annex does not declare publish under the Plan slug, and the annex's 126 references stay published under the annex slug (the plan's 14 of 60 sector actions printed in the annex are joined rows only)

#### Scenario: Plan with no published annex

- **WHEN** the CAP26/27 Plan is processed and no CAP26/27 annex is curated
- **THEN** all 107 of its references publish as `climate-action-plan-2026-2027#<reference>`

#### Scenario: Plan and report documents yield no actions

- **WHEN** a CAP progress report, or a CAP Plan that is not curated as an action source, is processed
- **THEN** action extraction emits no rows for it

## ADDED Requirements

### Requirement: A Plan's anchor is declared and checked

A Plan action source MAY declare `action_anchor` naming one curated document. The anchor SHALL be an action source of the same `policy_id` and the same edition year. Any other anchor SHALL be a fatal validation error that names the entry.

#### Scenario: Valid anchor

- **WHEN** the CAP25 Plan declares `action_anchor: climate-action-plan-2025-annex-of-actions`
- **THEN** validation passes

#### Scenario: Anchor from another edition

- **WHEN** a Plan declares an anchor whose edition year differs from its own
- **THEN** validation fails process-fatally, naming the entry and the anchor

### Requirement: The annex marker font is declared per document

A Plan action source whose tables mark annex actions by font weight SHALL declare `annex_marker_font`, the exact font name of a marked reference cell, with evidence from the PDF. Without the declaration, no row SHALL be read as marked. A declared font that marks no row, or marks every row, SHALL be a logged error, and the document's marker values SHALL be null.

#### Scenario: CAP26/27 bold marker

- **WHEN** CAP26/27 declares `annex_marker_font: Arial-BoldMT`
- **THEN** 103 rows read as marked and 4 rows (`LU/26/1`, `TR/26/4`, `TR/26/5`, `TR/26/6`) read as unmarked

#### Scenario: CAP25 heavier weight marker

- **WHEN** the CAP25 Plan declares `annex_marker_font: Lato-Heavy`
- **THEN** exactly its 82 annex references read as marked

#### Scenario: Marker that separates nothing

- **WHEN** a declared font marks every row of a document, or none
- **THEN** an error names the document and font, and no row of that document gets a marker value
