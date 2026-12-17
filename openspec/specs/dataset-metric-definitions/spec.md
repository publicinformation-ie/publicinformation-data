# dataset-metric-definitions Specification

## Purpose
Publishes governed definitions of the quantities analysts compute from the datasets (formula, denominator, filters, unit and coverage), so a figure computed by a person or an LLM can be checked against one documented method.

## Requirements

### Requirement: Published metric definitions
The system SHALL publish `public/semantics/metrics.json`, generated from reviewed sources. It SHALL contain at least the metric definitions for active-travel allocations and motions listed in the design.

#### Scenario: Metric lookup
- **WHEN** a consumer reads `metrics.json`
- **THEN** each metric has an id, dataset id, plain-language definition, formula, unit, time grain, source columns, coverage caveat and version

### Requirement: Declarative, executable formula
Each formula SHALL be declarative data, not free text: an aggregate (`count`, `count_distinct`, `sum`, or `ratio` of two such aggregates), the measured field, filters (field, operator, value), and optional group-by fields. Filter values on bound fields SHALL be concept URIs or values that resolve through the field's binding.

#### Scenario: Unknown field in formula
- **WHEN** a formula refers to a field not in the dataset's JSON Schema
- **THEN** generation fails and names the metric and the field

### Requirement: Explicit denominators for ratios
A `ratio` metric SHALL define its numerator and denominator separately. The denominator SHALL exclude every value bound to a missingness concept, unless the definition explicitly says it includes them and why.

#### Scenario: Carried rate excludes not recorded
- **WHEN** the motions carried-rate metric is evaluated
- **THEN** motions with status `not_recorded` are excluded from both numerator and denominator, and the definition says so

### Requirement: Coverage caveat
Each metric SHALL state its coverage caveat in words and link to the dataset's `coverage` entry in `public/status.json`.

#### Scenario: Active-travel total
- **WHEN** a consumer reads the active-travel total-allocation metric
- **THEN** its caveat says that withheld rows are excluded from the total, and it links to the active-travel coverage entry, which gives their count or the reason the count is unavailable

### Requirement: Worked examples computed from the published data
Each metric SHALL include at least one worked example: the parameters, the computed value, and the `content_sha256` of the dataset build it was computed from. The generator SHALL compute the value by evaluating the formula against the published data, never by hand entry.

#### Scenario: Data changes
- **WHEN** the published dataset changes and the semantics are regenerated
- **THEN** each worked example's value and `content_sha256` are updated together, and the check mode fails if the committed values no longer match the published data

### Requirement: Evaluator correctness
The formula evaluator SHALL be tested against small hand-computed fixtures that cover each aggregate, each filter operator, group-by, and missingness exclusion.

#### Scenario: Fixture ratio
- **WHEN** the evaluator runs a ratio formula over a fixture with known counts, including `not_recorded` rows
- **THEN** it returns the hand-computed value
