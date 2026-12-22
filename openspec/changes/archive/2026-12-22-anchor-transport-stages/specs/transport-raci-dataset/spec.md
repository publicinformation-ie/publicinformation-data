## ADDED Requirements

### Requirement: A stage crosswalk is published

The dataset SHALL publish the crosswalk as CSV with CSVW metadata, JSON and Markdown, at `latest/` and the version folder. The Markdown SHALL lead with each framework in its own order and SHALL also list every stage with its matching terms. A missing match SHALL read "no equivalent". The page SHALL state that the links do not say who is responsible.

#### Scenario: A term we do not cover

- **WHEN** a reader looks up OC4IDS "Decommissioning"
- **THEN** the page says "no equivalent" and gives a reason

#### Scenario: A stage with no match

- **WHEN** the reverse table row for S1 is read
- **THEN** every framework column reads "no equivalent"
