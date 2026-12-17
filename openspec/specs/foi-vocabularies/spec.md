# foi-vocabularies Specification

## Purpose
Publishes the FOI disclosure outcome, requester and data-quality code lists that the pipeline already applies in code, as defined and versioned vocabularies that stay in step with that code.

## Requirements

### Requirement: Decision-status scheme
The system SHALL publish a `foi-decision-status` scheme with one concept per canonical decision status. Each concept's English preferred label SHALL equal the canonical value exactly as it appears in published `decision_status` fields.

#### Scenario: Scheme matches published values
- **WHEN** the vocabulary tests run
- **THEN** the set of preferred labels equals the nine canonical statuses defined by the pipeline (Granted, Refused, Part-Granted, Withdrawn, Handled outside of FOI, Transferred, Deemed Refused, Personal, Unknown)

### Requirement: Requester-type scheme
The system SHALL publish a `foi-requester-type` scheme with one concept per canonical requester type. Each preferred label SHALL equal the canonical value as published.

#### Scenario: Scheme matches published values
- **WHEN** the vocabulary tests run
- **THEN** the set of preferred labels equals the sixteen canonical requester types defined by the pipeline

### Requirement: Definitions describe source categories, not a harmonised scale
Each FOI concept definition SHALL say what the category means as public bodies report it. Where categories overlap (such as Journalist and Media, or Individual and Member of the Public), the scope note SHALL say they are not merged and must not be summed as if distinct.

#### Scenario: Overlapping requester types
- **WHEN** a reader opens the Journalist concept
- **THEN** its scope note names Media as an overlapping category and warns against treating the two as disjoint

### Requirement: Code maps and schemes agree
The canonical values in the pipeline's code maps and the published schemes SHALL be the same set. A test SHALL fail if either gains or loses a value without the other.

#### Scenario: New canonical status added in code only
- **WHEN** a canonical status is added to the pipeline's status map but not to the scheme source
- **THEN** the test fails, naming the missing value

### Requirement: Known aliases published as hidden labels
Each raw string the code maps translate to a canonical value SHALL be published as a hidden label on that concept. No-data sentinels (strings the requester map treats as "no data") SHALL NOT be published as aliases of a requester type.

#### Scenario: Alias lookup
- **WHEN** a consumer looks up a raw string that the pipeline maps to Part-Granted
- **THEN** the `foi-decision-status` scheme returns the Part-Granted concept for that string

#### Scenario: Sentinel is not an alias
- **WHEN** the pipeline treats a requester string as "no data"
- **THEN** that string is not a label of any `foi-requester-type` concept

### Requirement: Known-issue-type scheme
The system SHALL publish a `foi-known-issue` scheme with one concept per `issue_type` value that appears in published `known_issues` entries. Each concept's scope note SHALL list the fields on which the issue occurs.

#### Scenario: Unlisted issue type
- **WHEN** a published per-body file contains a `known_issues` entry whose `issue_type` is not a concept in the scheme
- **THEN** the vocabulary check fails and names the issue type and an example body file

### Requirement: Review handling not published without a canonical map
The system SHALL NOT publish a review-handling scheme until the pipeline has a canonical map for `review_status`. Until then, the binding for `review_status` SHALL record it as unbound raw text.

#### Scenario: Review status binding
- **WHEN** a consumer reads the FOI bindings
- **THEN** `review_status` has match level `unbound` and a caveat that its values are raw source text
