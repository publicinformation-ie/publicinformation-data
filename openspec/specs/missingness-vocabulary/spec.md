# missingness-vocabulary Specification

## Purpose
Gives every kind of absence in the published datasets one shared, defined vocabulary, so a missing, withheld or unassessed value cannot be read as zero, "no" or a negative outcome.

## Requirements

### Requirement: Missingness scheme
The system SHALL publish a `missingness` scheme with these concepts: `not_recorded`, `not_assessed`, `not_stated`, `unknown`, `unmatched`, `withheld`, `held`, `failed`, `not_applicable`.

#### Scenario: Scheme contents
- **WHEN** the vocabulary tests run
- **THEN** the scheme contains exactly those nine notations, each with a definition

### Requirement: Verified or unverified absence
Each missingness concept SHALL state, in a dedicated field, whether the absence is verified (the source was checked and the value is truly absent or not applicable) or unverified (the project could not determine the value).

#### Scenario: Unmatched is unverified
- **WHEN** a consumer reads the `unmatched` concept
- **THEN** it is marked unverified, and its definition says that linkage failed, not that no matching entity exists

### Requirement: Absence is never zero
Each missingness concept's scope note SHALL say that values in that state must be excluded from totals and averages, not counted as zero, false or a negative outcome.

#### Scenario: Not recorded motion
- **WHEN** a consumer reads the `not_recorded` concept
- **THEN** its scope note says a motion with this state must not be counted as carried or not carried

### Requirement: Dataset absence values are mapped
Every published field value or row state that expresses absence in a bound dataset SHALL be mapped to a missingness concept through a binding. This includes motion status `not_recorded`, RACI `not_assessed`, SPC `not_stated`, staff-numbers `unmatched`, active-travel withheld rows, held documents and held motions, and blank FOI fields.

#### Scenario: Unmapped absence value
- **WHEN** an enum value in a bound dataset's JSON Schema has the same notation as a missingness concept, but has no missingness binding
- **THEN** the test fails, naming the dataset, field and value

### Requirement: Blank is distinguished from not applicable
A binding SHALL map a blank value to `unknown` unless the dataset's documentation states that the field does not apply in that case, in which case it SHALL map it to `not_applicable` and cite that documentation.

#### Scenario: Blank FOI decision date
- **WHEN** an FOI row has a blank `decision_date`
- **THEN** the binding maps it to `unknown`, not to `not_applicable`
