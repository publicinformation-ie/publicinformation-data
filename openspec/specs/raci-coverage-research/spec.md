# raci-coverage-research Specification

## Purpose

Defines the reviewable workflow that turns unassessed transport RACI rows into
evidenced assignments or explicit no-council-role findings, so coverage can grow
without guessing or bypassing human rulings.

## Requirements

### Requirement: A derived gap register drives the work

Research SHALL begin from a committed gap register derived from the generated
`rows.csv`. It SHALL list every row whose coverage is `not assessed`, with its
activity, stage and gap count, and SHALL be regenerated after each wave.

#### Scenario: Register matches the published rows
- **WHEN** a research wave starts
- **THEN** the gap register contains exactly the rows published as `not assessed` in `rows.csv`

### Requirement: Activity scope is triaged before row research

Every gap-bearing activity SHALL be classified as in-scope, no-council-role or
mixed, with evidence, before any of its rows are researched.

#### Scenario: A wholly unassessed transport activity is scoped
- **WHEN** an activity with no assessed rows is triaged and the evidence shows no Meath County Council function
- **THEN** its rows are recorded as no-council-role findings rather than researched one by one

### Requirement: Research is batched by provision

A research round SHALL target one provision — a statutory section, a guidance
document or a documented default rule — and a committed provision index SHALL
record every row the resulting ruling applies to.

#### Scenario: One provision resolves several rows
- **WHEN** a provision is found to settle the same stage across multiple activities
- **THEN** one recommendation is drafted and the provision index lists every affected row ID

### Requirement: The registered sources are checked first

Before seeking a new external source, a round SHALL check the sources already
cited for the row's stage and activity family in the committed source register.

#### Scenario: A stage already has cited sources
- **WHEN** a gap row's stage has sources cited on assessed rows
- **THEN** those sources are assessed for reuse before any new search

### Requirement: Every researched cell has a fail-closed outcome

Every researched row SHALL end in exactly one outcome: an evidenced assignment
line, a no-council-role finding with evidence, an `unverified` line with a note
naming the missing evidence, or an error logged for human review.

#### Scenario: Evidence cannot settle a role
- **WHEN** no source supports a confident role for a row
- **THEN** an `unverified` line is recorded with a note stating what is missing, or an error is logged for review

#### Scenario: A source value cannot be mapped
- **WHEN** a researched value cannot be mapped confidently to the master
- **THEN** the value is not guessed, nulled or rewritten, and an error records the row, provision, field and reason

### Requirement: Recommendations carry provenance

Each recommendation SHALL record its evidence level, the cited source IDs and a
confidence label. Any new source SHALL be added to the committed source register
with its citation and URL.

#### Scenario: A recommendation is drafted
- **WHEN** a provision is cited for a row group
- **THEN** the research log records the evidence level, source IDs and confidence label for that group

### Requirement: A human ruling gates publication

A recommendation SHALL NOT enter the master tables or published data until a
human ruling is committed with the ruler's identity, the date and a rationale.

#### Scenario: An unruled recommendation exists
- **WHEN** a research round finishes with draft recommendations
- **THEN** no published file changes until the rulings are committed

#### Scenario: A ruling is recorded
- **WHEN** the reviewer rules on a draft recommendation
- **THEN** the ruling is stored as data with the ruler, date and rationale, and the recommendation may be applied

### Requirement: Waves are bounded and sequenced

Research SHALL run in bounded waves in this order: activity triage, generic
lifecycle stages, consent and statutory stages, then residual rows. A wave SHALL
NOT start before the previous wave's rulings are recorded.

#### Scenario: A wave is complete
- **WHEN** the rules for a wave have been recorded
- **THEN** the next wave's gap register is regenerated from the updated rows

### Requirement: Regeneration restates coverage and pinned counts

After a wave's rulings are applied, the generator SHALL regenerate both published
dataset folders; published coverage SHALL match the master, and the pinned test
counts SHALL be restated to the new values.

#### Scenario: A wave adds assessed rows
- **WHEN** new assignment lines are committed
- **THEN** `rows.csv` reports the new assessed-row and assessed-line counts and the tests pin those new counts

### Requirement: Research context stays bounded

The research workflow SHALL operate from `rows.csv`, the gap register and the
provision index. It SHALL NOT require loading the nested JSON or combined exports
to make a ruling.

#### Scenario: A researcher needs a row's current state
- **WHEN** a row's coverage or evidence is needed
- **THEN** it is read from `rows.csv` or the generated reading view, not from the nested JSON
