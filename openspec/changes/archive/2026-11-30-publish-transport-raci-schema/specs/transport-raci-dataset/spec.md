# Spec Delta

## MODIFIED Requirements

### Requirement: The dataset is published at latest and at a version

The generator SHALL write the dataset to `public/latest/transport-raci/` and `public/v<version>/transport-raci/` for the current version, with identical content. The catalogue SHALL declare that version in `owl:versionInfo`. The current version for this change is `0.13.1`.

An earlier version folder SHALL remain published and unchanged once superseded; it SHALL NOT be rewritten by a later build.

#### Scenario: Both locations match

- **WHEN** the generator runs
- **THEN** every file under `latest/transport-raci/` is byte-identical to its counterpart under `v0.13.1/transport-raci/`

#### Scenario: The superseded versions are frozen

- **WHEN** version `0.13.1` is built
- **THEN** the files under `v0.13.0/transport-raci/` and every earlier `v*/transport-raci/` folder are unchanged by that build

#### Scenario: The released-version list names every release

- **WHEN** a reader opens the dataset's LLM entry point
- **THEN** it links the current version and every earlier version that has a published `v*/transport-raci/` folder, newest first, with none omitted

### Requirement: Normalised tables are published with CSVW

The dataset SHALL publish `assignments.csv`, `assignment-roles.csv`, `assignment-sources.csv`, `variants.csv`, `sources.csv` and `boundary-rules.csv`, each with CSVW metadata. Activities, stages, parties and evidence levels SHALL be referenced by their vocabulary URIs.

The CSVW metadata for every published CSV, including `rows.csv` and `raci-wide.csv`, SHALL describe the table and every column in plain English. It SHALL give each column its datatype, SHALL mark the columns that are never empty as required, and SHALL declare the separator of every multi-value cell. It SHALL also declare foreign keys from each child table to its parent table.

#### Scenario: Role lines reference vocabulary URIs

- **WHEN** `assignment-roles.csv` is read
- **THEN** each line carries an assignment ID, a role (R, A, C or I) and a party URI in `/ns/transport-raci-party#`

#### Scenario: Assessed line count

- **WHEN** `assignments.csv` is read for v0.1.0
- **THEN** it holds one line per migrated assessed line, and each line's jurisdiction is `https://data.publicinformation.ie/body/meath-county-council`

#### Scenario: Every column is described

- **WHEN** any `*.csv-metadata.json` under `latest/transport-raci/` is read
- **THEN** the table has a `dc:description`, and every column has a non-empty `dc:description` and a `datatype`
- **AND** its column names equal the header of the CSV it describes, in order

#### Scenario: Counts and flags are typed

- **WHEN** the CSVW metadata for `rows.csv` and `raci-wide.csv` is read
- **THEN** `assessed_lines` is declared `integer`, and `no_local_authority_role` is declared `boolean` with `null` `unknown`

#### Scenario: Multi-value cells declare a separator

- **WHEN** the CSVW metadata for `sources.csv` and `raci-wide.csv` is read
- **THEN** `sources.urls` and `raci-wide.sources` each declare the separator used in the published cells

#### Scenario: Foreign keys resolve

- **WHEN** the declared foreign keys are checked against the published CSVs
- **THEN** `assignment-roles.assignment_id`, `assignment-sources.assignment_id` and `raci-wide.assignment_id` each reference `assignments.assignment_id`
- **AND** `assignment-sources.source_id` references `sources.source_id`, `assignments.variant` references `variants.variant_id`, and `raci-wide.row_id` references `rows.row_id`
- **AND** every non-empty referencing value exists in the referenced table

### Requirement: Nested JSON serves programs and LLMs

The dataset SHALL publish `transport-raci.json`, nesting activity → stage → assignments → roles and sources. Each activity SHALL carry its definition, COFOG links and coverage counts, and each stage its plain name. The JSON SHALL agree with the CSV tables, and SHALL validate against the published JSON Schema for the dataset.

#### Scenario: JSON agrees with tables

- **WHEN** the assignments and roles in the JSON are compared with the CSV tables
- **THEN** the sets are equal

#### Scenario: JSON validates against its schema

- **WHEN** `latest/transport-raci/transport-raci.json` is validated against `schemas/transport-raci.schema.json`
- **THEN** it raises no validation error

### Requirement: The dataset is discoverable

The dataset SHALL be linked from the public data README, `GET_THE_DATA.md`, `get-the-data.html` (every CSV table, with a plain description) and the `index.html` reference list. It SHALL be recorded in `public/CHANGELOG.md` and `DATA_SOURCES.md`. Every distribution in the catalogue SHALL declare what it conforms to: each CSV its CSVW metadata, and the JSON its JSON Schema.

#### Scenario: Get the Data lists every table

- **WHEN** `get-the-data.html` is read
- **THEN** it links every CSV under `latest/transport-raci/`

#### Scenario: The JSON distribution names its schema

- **WHEN** `catalog/dataset-transport-raci.ttl` is parsed
- **THEN** the `transport-raci.json` distribution has `dct:conformsTo` `https://data.publicinformation.ie/schemas/transport-raci.schema.json`

## ADDED Requirements

### Requirement: A JSON Schema describes the nested JSON

The dataset SHALL publish `public/schemas/transport-raci.schema.json`, a JSON Schema (draft 2020-12) with `$id` `https://data.publicinformation.ie/schemas/transport-raci.schema.json`. It SHALL forbid undeclared properties, SHALL enumerate every closed value set, and SHALL describe each property in plain English. The README and `llms.txt` SHALL link it.

#### Scenario: The schema is a valid draft 2020-12 schema

- **WHEN** the schema is checked against the draft 2020-12 metaschema
- **THEN** it is valid

#### Scenario: Closed values are enumerated

- **WHEN** the schema is read
- **THEN** a role's `role` is one of `R`, `A`, `C`, `I`; a stage's `coverage` is one of `assessed`, `not assessed`; an activity's `status` is one of `active`, `retired`, `placeholder`; and `no_local_authority_role` is `true`, `false` or `null`

#### Scenario: An assignment may have no published roles

- **WHEN** an assignment whose roles are awaiting a ruling is validated
- **THEN** an empty `roles` array is valid

#### Scenario: Undeclared fields are rejected

- **WHEN** a copy of the published JSON with an extra property on an assignment is validated
- **THEN** validation fails

#### Scenario: The documentation links the schema

- **WHEN** the dataset README and `llms.txt` are read
- **THEN** each links the schema, and the link resolves in the published tree
