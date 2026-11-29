# Spec Delta

## MODIFIED Requirements

### Requirement: The master is pinned in tests

Tests SHALL pin the generated row count (613), the count of assessed rows (486) and the count of assessed lines (529 less the lines excluded by recorded rulings), without reading the gitignored handoff.

#### Scenario: Hand edit changes counts

- **WHEN** an assignment is deleted from the master without a matching ruling
- **THEN** the pinned-count test fails

### Requirement: A party addition re-rules the rows it unblocks

When a body is added to the vocabulary, every row that was recorded `unverified` because that body was missing SHALL be re-ruled. The new ruling SHALL be a concrete role line or a no-role finding, and SHALL record the ruling, the body and its source. A row SHALL NOT be left `unverified` for that reason once the body is in the vocabulary.

#### Scenario: Rows unblocked by a body

- **WHEN** the Commission for Railway Regulation is added as a party
- **THEN** the railway-safety-regulation rows ruled `unverified` for the missing body are re-ruled with a no-role finding naming that body

#### Scenario: A body holding the function is named, not represented

- **WHEN** Drogheda Port Company is added as a party
- **THEN** the commercial-port rows name it as Accountable for the development and operation stages, and the representative-body treatment is withdrawn

#### Scenario: A no-role finding rests on the jurisdiction, not on absence

- **WHEN** the pier and harbour rows are re-ruled
- **THEN** the note states whose statutory harbour limits cover the coast, and the council's own coastal role is published in the harbour-administration activity rather than dropped
