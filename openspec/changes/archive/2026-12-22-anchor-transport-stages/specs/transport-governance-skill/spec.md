## ADDED Requirements

### Requirement: Outside terms are routed through the crosswalk

The skill SHALL send a term from an outside framework through the stage crosswalk to a stage before looking up a line, SHALL keep every stage the term matches, and SHALL NOT treat a match as evidence of who is Accountable.

#### Scenario: A gateway question

- **WHEN** a question uses "Gateway 5B"
- **THEN** the answer is read from the gateway stage's matrix line
