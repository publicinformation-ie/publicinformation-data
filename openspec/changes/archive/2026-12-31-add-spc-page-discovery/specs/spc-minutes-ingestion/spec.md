# Spec Delta

## MODIFIED Requirements

### Requirement: Committees are declared in committed configuration

Each committee SHALL be declared in a committed list giving a committee ID, its `public_body_id`, its name as printed on its minutes, one or more minutes page URLs, the pattern that identifies minutes links, its header layout and, optionally, the years to ingest. The pipeline SHALL NOT ingest a committee absent from that list, and minutes ingestion SHALL NOT read pages other than those declared. A page found by SPC page discovery SHALL NOT cause a committee to be ingested. A `public_body_id` absent from the local-authority list SHALL be a fatal error.

#### Scenario: MVP committee is declared

- **WHEN** the pipeline runs with the committed list as shipped
- **THEN** it ingests Meath County Council's Transportation and Urban Regeneration SPC with committee ID `meath/transportation-urban-regeneration`, unchanged

#### Scenario: Shipped committees

- **WHEN** the pipeline runs with the committed list as shipped
- **THEN** it ingests exactly `meath/transportation-urban-regeneration`, `kildare/transport-mobility-open-spaces` and `westmeath/planning-regeneration-transportation`

#### Scenario: Published name is the name printed on the minutes

- **GIVEN** Kildare's web page calls the committee "Transportation, Safety and Emergency Services" and its minutes print "Transport, Mobility and Open Spaces Strategic Policy Committee"
- **WHEN** the committee is ingested
- **THEN** its published committee name is "Transport, Mobility and Open Spaces Strategic Policy Committee"

#### Scenario: Adding a committee is a configuration edit

- **WHEN** a new committee entry with a known header layout is added to the committed list
- **THEN** the next run discovers that committee's minutes with no code change

#### Scenario: Unknown body is fatal

- **WHEN** a committee entry names a `public_body_id` that is not a local authority
- **THEN** the run stops with an error naming the entry

#### Scenario: Unknown layout is fatal

- **WHEN** a committee entry names a header layout the pipeline does not define
- **THEN** the run stops with an error naming the entry

#### Scenario: Discovered page does not add a committee

- **WHEN** SPC page discovery records a page for a council with no entry in the committed list
- **THEN** no minutes are discovered or ingested for that council

#### Scenario: Minutes ingestion does not need page discovery

- **WHEN** the pipeline runs from minutes discovery onwards and SPC page discovery has never run
- **THEN** the declared committees are ingested as before
