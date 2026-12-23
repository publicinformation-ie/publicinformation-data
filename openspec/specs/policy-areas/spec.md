# policy-areas Specification

## Purpose
Defines the reader-facing policy areas used to group policies and their documents, how each area is anchored to COFOG 1999, and how the list can change without breaking links that rely on it.

## Requirements

### Requirement: Policy areas are a published vocabulary

Policy areas SHALL be published as a project-owned vocabulary in the same distributions, and under the same rules, as the other local vocabularies. Each area SHALL have a permanent notation in lower-case kebab case, a plain-language label and a definition that says what belongs in it.

#### Scenario: Area is published
- **WHEN** the vocabularies are built
- **THEN** `walking-and-cycling` appears in every distribution with its label "Walking and cycling", its definition and its URI

### Requirement: Every area is anchored to COFOG

Each active policy area SHALL map to at least one COFOG 1999 code that exists in the published COFOG vocabulary. Several areas MAY map to the same code. An area whose subject has no exact COFOG equivalent SHALL say so in its scope note.

#### Scenario: Unknown code
- **WHEN** an area maps to a code that is not in the published COFOG vocabulary
- **THEN** the build fails and names the area and the code

#### Scenario: Area without a code
- **WHEN** an active area has no COFOG code
- **THEN** the build fails and names the area

#### Scenario: Climate has no COFOG group
- **WHEN** a reader opens the "Climate action" area
- **THEN** it maps to 05.6 and its scope note says that COFOG 1999 has no climate group

### Requirement: Areas can change without breaking links

A label or definition MAY change at any time; the notation SHALL NOT. An area that is no longer used SHALL be deprecated with a link to its successor or successors, never deleted.

#### Scenario: Label reworded
- **WHEN** "Transport strategy and funding" is given a new label
- **THEN** its notation and URI stay the same

#### Scenario: Area split
- **WHEN** one area is replaced by two
- **THEN** the old area stays published as deprecated and names both successors

### Requirement: Every policy with a document has one area

Each policy that has at least one curated document, including a held document, SHALL be assigned exactly one active policy area. A document SHALL take its area from its policy and SHALL NOT state its own. The area SHALL NOT replace a policy's `domain`, which continues to decide which published dataset a policy belongs to.

#### Scenario: New policy without an area
- **WHEN** a document is curated for a policy that has no area
- **THEN** the run stops and names the policy

#### Scenario: Deprecated area
- **WHEN** a policy is assigned a deprecated area
- **THEN** the run stops and names the policy and the area's successors

#### Scenario: Existing dataset is unaffected
- **WHEN** areas are assigned
- **THEN** the published `transport-policies` dataset is unchanged
