# dataset-semantic-bindings Specification

## Purpose
Publishes machine-readable links from dataset fields and values to the concepts they mean, so an analyst or LLM can find what a column and its values signify without inferring it from prose.

## Requirements

### Requirement: Published bindings file
The system SHALL publish `public/semantics/bindings.json`, generated from a reviewed source. Each binding SHALL record: dataset id, field, optional source value, target (a concept URI or a scheme URI), match level, vocabulary version, caveat, evidence, reviewer and last-verified date.

#### Scenario: Binding for a field
- **WHEN** a consumer looks up the motions `status` field
- **THEN** a binding targets the `motion-status` scheme with match level `scheme`, and it states the scheme version and reviewer

### Requirement: Match levels
A binding's match level SHALL be one of `scheme` (every value of the field is a concept in the target scheme), `exact`, `close`, `broad`, `narrow` (a single value mapped to a single concept, with SKOS mapping meaning), or `unbound` (no vocabulary exists yet; the caveat says why).

#### Scenario: Invalid match level
- **WHEN** a binding source uses a match level outside that list
- **THEN** generation fails and names the binding

### Requirement: Fully bound datasets
For motions, active-travel allocations and FOI disclosures, every field that the dataset's JSON Schema constrains with `enum`, and every FOI canonicalised field, SHALL have a binding. A field with no vocabulary SHALL have an `unbound` binding with a caveat instead of being omitted.

#### Scenario: Enum field without vocabulary
- **WHEN** the bindings are generated for active-travel allocations
- **THEN** `funding_stream` has an `unbound` binding whose caveat lists its allowed values and says no published vocabulary exists yet

#### Scenario: New enum field added
- **WHEN** a schema for a fully bound dataset gains an enum field with no binding
- **THEN** the bindings test fails, naming the dataset and field

### Requirement: Values covered by scheme bindings
For a `scheme` binding, every distinct value of the field in the published data SHALL resolve to a concept in the target scheme, by preferred label, notation or hidden label, or SHALL have its own missingness binding.

#### Scenario: Unresolvable value
- **WHEN** a published motion has a `status` value that is neither a `motion-status` concept nor bound to a missingness concept
- **THEN** the bindings test fails and reports the value and its count

### Requirement: Targets exist
Every binding target SHALL be a concept or scheme URI present in a published scheme listed in the vocabulary registry.

#### Scenario: Dangling target
- **WHEN** a binding targets a URI that no registered scheme contains
- **THEN** generation fails and names the binding and the URI

### Requirement: Mappings are not inferred
A binding with match level `exact` or `close` SHALL cite evidence (a source document, a code map or a reviewed decision). The generator SHALL NOT create mappings from label similarity.

#### Scenario: Exact match without evidence
- **WHEN** an `exact` binding has empty evidence
- **THEN** generation fails
