## RENAMED Requirements

- FROM: `### Requirement: Four vocabularies are published from the master`
- TO: `### Requirement: Five vocabularies are published from the master`

## MODIFIED Requirements

### Requirement: Five vocabularies are published from the master

The generator SHALL publish `transport-stage`, `transport-activity`, `transport-raci-party`, `raci-evidence-level` and `management-function` under `public/vocabularies/`, each built only from the master tables.

#### Scenario: Vocabularies exist

- **WHEN** the generator runs on a valid master
- **THEN** each of the five vocabularies is written

#### Scenario: Stage count

- **WHEN** `transport-stage` is read
- **THEN** it holds the 20 stages: S1, S2, S3, S4, S5, S5G, S6, S7a, S7b, S7c, S7D, S8, S9, S10, S11, S12, S13a, S13b, S14 and S15

## ADDED Requirements

### Requirement: A stage links to its function by placement status

A `confirmed` placement SHALL publish `skos:broader` to the function, a `candidate` placement SHALL publish `skos:related` only, and a `none` placement SHALL publish no link. The stage pages SHALL show the status and the reason. The function vocabulary SHALL say that it comes from a published framework, not an official standard.

#### Scenario: A candidate placement

- **WHEN** the Turtle for stage S14 is read
- **THEN** it is related to `regulation` and not narrower than it

#### Scenario: No placement

- **WHEN** the Turtle for stage S5G is read
- **THEN** it has no link to a management function
