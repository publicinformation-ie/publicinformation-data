# vocabulary-registry Specification

## Purpose
Gives people and agents one generated entry point listing every published vocabulary, its status and gaps, plus a glossary view that explains terms and warns where the same field name means different things in different datasets.

## Requirements

### Requirement: Registry covers every published scheme
The system SHALL publish `public/vocabularies/registry.json`, listing every vocabulary published under `public/vocabularies/`, including existing hand-authored CSV vocabularies, the COFOG schemes, the transport RACI schemes and the SPC schemes.

#### Scenario: Unregistered vocabulary
- **WHEN** a vocabulary file family exists in `public/vocabularies/` with no registry entry
- **THEN** the registry check fails and names the file

### Requirement: Registry entry fields
Each registry entry SHALL give: scheme id, scheme URI, title, version, licence, steward, status, links to each available distribution and to the resolver page (or `null`), whether every concept has a definition, the datasets and fields bound to it, and a list of known gaps.

#### Scenario: CSV-only vocabulary
- **WHEN** a consumer reads the entry for `motion-status`
- **THEN** its resolver link is `null` and its known gaps include "no SKOS serialisation" and "no resolver page"

### Requirement: Registry facts are derived, not typed
Distribution links, concept counts, definition presence, bound fields and the gaps "no SKOS serialisation", "no resolver page" and "no catalogue record" SHALL be computed from the published files and bindings. Only stewardship, licence and status MAY come from a hand-reviewed source.

#### Scenario: Resolver page added later
- **WHEN** a resolver page is published for a scheme that previously lacked one
- **THEN** regeneration fills its resolver link and drops the "no resolver page" gap without any hand edit to the registry source

### Requirement: Generated glossary view
The system SHALL publish a glossary page at `public/vocabularies/glossary.md`, generated from the registry, scheme sources and bindings. It SHALL list each term with its definition, scheme and concept URI. It SHALL NOT be edited by hand.

#### Scenario: Glossary matches schemes
- **WHEN** a concept's definition changes in its scheme source and the semantics are regenerated
- **THEN** the glossary shows the new definition

### Requirement: Same word, different meaning
The glossary SHALL contain a generated section for each field name that is bound in two or more datasets to different targets (for example `status`). It SHALL list each dataset's field, its target scheme and that scheme's definition, with a warning that the values are not comparable across datasets.

#### Scenario: Status across datasets
- **WHEN** `status` is bound in motions to `motion-status` and in public-body actions to `action-status`
- **THEN** the glossary's `status` entry lists both and warns that a motion status and an action status are different measures
