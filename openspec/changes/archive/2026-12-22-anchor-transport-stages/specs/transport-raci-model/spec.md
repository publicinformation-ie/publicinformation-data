## ADDED Requirements

### Requirement: Each stage has one function placement

The master SHALL hold exactly one placement for every stage, naming a status of `confirmed`, `candidate` or `none`. A `confirmed` or `candidate` placement SHALL name a known management function and a source reference. A `none` placement SHALL name neither. A `candidate` or `none` placement SHALL give a reason. A failure SHALL stop the build before anything is written.

#### Scenario: A stage with no placement

- **WHEN** a stage has no placement line, or has two
- **THEN** the build fails and names the stage

#### Scenario: A candidate without a reason

- **WHEN** a `candidate` or `none` line has an empty reason
- **THEN** the build fails and names the stage

### Requirement: Every external term has a crosswalk line

Every term of a covered framework SHALL have at least one crosswalk line. A term with a `none` line SHALL have no other line, and that line SHALL carry a note and no stage. A link SHALL name a known framework, term, stage and comparison value (`same`, `wider`, `narrower`, `overlaps` or `none`). Every framework SHALL have an edition, a URL and a check date.

#### Scenario: A term with no line

- **WHEN** an external term has no crosswalk line
- **THEN** the build fails and names the framework and term

#### Scenario: A link to an unknown stage

- **WHEN** a link names a stage that does not exist
- **THEN** the build fails and names the line
