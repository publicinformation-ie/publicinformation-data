# transport-raci-dataset Specification

## Purpose
Publishes the transport RACI as an open, analytical dataset: who is Responsible, Accountable, Consulted and Informed for each assessed local transport activity and stage. Every assertion carries its confidence and sources, coverage is stated honestly, and the dataset is labelled throughout as analysis by publicinformation.ie.

## Requirements

### Requirement: The dataset is published at latest and at a version

The generator SHALL write the dataset to `public/latest/transport-raci/` and `public/v<version>/transport-raci/` for the current version, with identical content. The catalogue SHALL declare that version in `owl:versionInfo`. The current version for this change is `0.16.0`.

An earlier version folder SHALL remain published and unchanged once superseded; it SHALL NOT be rewritten by a later build.

#### Scenario: Both locations match

- **WHEN** the generator runs
- **THEN** every file under `latest/transport-raci/` is byte-identical to its counterpart under `v0.16.0/transport-raci/`

#### Scenario: The superseded versions are frozen

- **WHEN** version `0.16.0` is built
- **THEN** the files under `v0.15.0/transport-raci/` and every earlier `v*/transport-raci/` folder are unchanged by that build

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

### Requirement: Coverage is published for every row

The dataset SHALL publish `rows.csv` with every generated activity × stage row, its primary grouping ID, the COFOG code and COFOG label of that grouping (empty when the grouping has no COFOG class), the level 4 code and level 4 label of that grouping, its coverage state (`Assessed` or `Not assessed`) and its count of assessed lines. The level 4 code SHALL be the grouping's four-segment COFOG extension notation, or the reserved `x-none` when the grouping has no COFOG anchor.

A row with no assignment SHALL read `Not assessed` and SHALL NOT be presented as having no local authority role.

#### Scenario: Coverage totals

- **WHEN** `rows.csv` is read for the current release
- **THEN** it holds 613 rows, 605 of them `Assessed`

#### Scenario: A no-role finding is assessed, not a gap

- **WHEN** a consumer reads `WT-02.S11`
- **THEN** its coverage is `Assessed`, its Accountable party is Drogheda Port Company, and the flag records that no council organ holds a role

#### Scenario: Not assessed is not "no role"

- **WHEN** a consumer reads `RT-20.S2`
- **THEN** its coverage is `Not assessed`, with no roles

#### Scenario: COFOG on a row

- **WHEN** a consumer reads `RT-02.S2` in `rows.csv`
- **THEN** `grouping_id` is `RT1`, `cofog_code` is `04.5.1` and `cofog_label` is `Road transport`

#### Scenario: Level 4 notation on a row

- **WHEN** a consumer reads `RT-02.S2` in `rows.csv`
- **THEN** `l4_code` is `04.5.1.1` and `l4_label` is `Road network infrastructure`

#### Scenario: An unanchored grouping reads x-none

- **WHEN** a consumer reads the lines whose primary grouping has no COFOG anchor
- **THEN** each `l4_code` is `x-none` and `cofog_code` and `cofog_label` are empty

### Requirement: A wide reading view is generated

The dataset SHALL publish `raci-wide.csv`, a generated view with one line per assignment. Its first column SHALL be `row_id`, and `assignment_id` SHALL remain as the unique key. It SHALL show the primary grouping ID, the COFOG code and COFOG label, the level 4 code and level 4 label of that grouping, the R, A, C and I parties as readable names, the evidence as its plain label, the variant label, the jurisdiction name, the source IDs and the public note. The level 4 code and label SHALL sit immediately after `cofog_label`. It SHALL be documented as a view that is never edited.

#### Scenario: Readable line

- **WHEN** the wide view line for `RT-09.S12` is read
- **THEN** A reads "Chief Executive and executive of Meath County Council", and evidence reads "Set by law"

#### Scenario: Row first, assignment kept

- **WHEN** the header of `raci-wide.csv` is read
- **THEN** the first column is `row_id` and `assignment_id` is present, with one distinct value per line

#### Scenario: COFOG in the wide view

- **WHEN** the wide view line for `RT-02.S2` is read
- **THEN** `cofog_code` is `04.5.1` and `cofog_label` is `Road transport`

#### Scenario: Level 4 notation in the wide view

- **WHEN** the wide view line for `RT-02.S2` is read
- **THEN** `l4_code` is `04.5.1.1` and `l4_label` is `Road network infrastructure`, and both follow `cofog_label` in the header

#### Scenario: Party cells sort by name

- **WHEN** any R, A, C or I cell in the wide view is read
- **THEN** no party name in it starts with "the "

### Requirement: "No local authority role" is derived

Each assessed line SHALL carry a derived three-valued `no_local_authority_role`: `false` when a council organ (LA-M or LA-CE) holds any role; `true` only when the line has an Accountable party and no council organ holds any role; `unknown` when the line has no Accountable party.

#### Scenario: Line with no council role

- **WHEN** an assessed line has an Accountable party and roles only for national bodies and third parties
- **THEN** its flag is `true`

#### Scenario: Line with no Accountable party

- **WHEN** an assessed line has no Accountable party and no council organ holds a role
- **THEN** its flag is `null` in the JSON and `unknown` in the wide view

### Requirement: The derived flag is typed for each format

In the JSON the `no_local_authority_role` value SHALL be a boolean, with `null` for unknown. In `raci-wide.csv` the cell SHALL read `true`, `false` or `unknown`, and the CSVW metadata SHALL declare the column as `boolean` with `null` `unknown`. Unknown SHALL be documented as "it is not established who is Accountable", never as "no role".

#### Scenario: CSV and JSON agree

- **WHEN** a line's flag is `unknown`
- **THEN** the wide view cell reads `unknown`, the JSON value is `null`, and the CSVW column declares `datatype` `boolean` with `null` `unknown`

### Requirement: Nested JSON serves programs and LLMs

The dataset SHALL publish `transport-raci.json`, nesting activity → stage → assignments → roles and sources. Each activity SHALL carry its definition, COFOG links, groupings and coverage counts, and each stage its plain name. Each grouping SHALL carry its grouping ID, its name, whether it is primary, its level 4 code and the URI of its level 4 term. The JSON SHALL agree with the CSV tables, and SHALL validate against the published JSON Schema for the dataset.

#### Scenario: JSON agrees with tables

- **WHEN** the assignments and roles in the JSON are compared with the CSV tables
- **THEN** the sets are equal

#### Scenario: JSON validates against its schema

- **WHEN** `latest/transport-raci/transport-raci.json` is validated against `schemas/transport-raci.schema.json`
- **THEN** it raises no validation error

#### Scenario: Grouping carries its level 4 term

- **WHEN** the grouping node for `RT1` is read from the JSON
- **THEN** `l4_code` is `04.5.1.1` and `l4_uri` is `https://data.publicinformation.ie/ns/cofog-1999-x-transport#04.5.1.1`

### Requirement: Non-public references are never published

No published file in the dataset or its vocabularies SHALL contain scenario references, F-numbers or Decision numbers. Published notes SHALL come from the master's `public_note`, and the internal fields SHALL be dropped.

#### Scenario: Leak check

- **WHEN** every published file is scanned for `\bF\d+\b`, `Decision \d+` and scenario references
- **THEN** none is found

#### Scenario: Missing public note blocks the build

- **WHEN** an assignment's note cites an internal reference and it has no `public_note`
- **THEN** the build fails and names the assignment

### Requirement: Roles awaiting rulings are listed, not published

A role logged as unresolved by the migration SHALL NOT appear in the published data. The README SHALL list each unresolved item by row and role as "role not yet published: awaiting review".

#### Scenario: Unresolved role listed

- **WHEN** the role on `X-02.S14` has no ruling
- **THEN** it is absent from `assignment-roles.csv`, and the README lists it as awaiting review

### Requirement: The dataset is labelled as analytical and derived

The DCAT record `public/catalog/dataset-transport-raci.ttl` SHALL:
- state in its description that this is an analysis compiled by publicinformation.ie, not official data and not republished source data;
- carry a `dct:provenance` statement linking the methodology;
- list `prov:wasDerivedFrom` for every cited source URL;
- set `dct:spatial` to Meath and a pre-release `adms:status`;
- licence the data CC BY 4.0;
- relate the dataset to `public-bodies` and COFOG.

#### Scenario: Catalogue parses with provenance

- **WHEN** the catalogue record is parsed as Turtle
- **THEN** it has `dct:provenance`, at least one `prov:wasDerivedFrom` per cited source URL, `dct:spatial` and `adms:status`

### Requirement: Scope to Meath is stated everywhere

The README, the methodology, `llms.txt` and the catalogue description SHALL each state that assignments have been analysed only for Meath County Council, that they may differ for other councils, and that Meath is in the Greater Dublin Area.

#### Scenario: Scope statement present

- **WHEN** the README and `llms.txt` are read
- **THEN** each contains the Meath-only scope statement

### Requirement: Documentation and LLM entry point

The dataset SHALL publish:
- `README.md`: contents, how to read RACI and the evidence levels, coverage, unresolved items, a not-legal-advice statement and how to report a correction;
- `METHODOLOGY.md`: hand-authored and reviewed;
- `llms.txt`: links the README, methodology, JSON and wide view with absolute URLs, and explains how to answer a question from them.

#### Scenario: llms.txt links resolve

- **WHEN** every link in `llms.txt` is checked against the published tree
- **THEN** each one points to a file that exists

### Requirement: The dataset is discoverable

The dataset SHALL be linked from the public data README, `GET_THE_DATA.md`, `get-the-data.html` (every CSV table, with a plain description) and the `index.html` reference list. It SHALL be recorded in `public/CHANGELOG.md` and `DATA_SOURCES.md`. Every distribution in the catalogue SHALL declare what it conforms to: each CSV its CSVW metadata, and the JSON its JSON Schema.

#### Scenario: Get the Data lists every table

- **WHEN** `get-the-data.html` is read
- **THEN** it links every CSV under `latest/transport-raci/`

#### Scenario: The JSON distribution names its schema

- **WHEN** `catalog/dataset-transport-raci.ttl` is parsed
- **THEN** the `transport-raci.json` distribution has `dct:conformsTo` `https://data.publicinformation.ie/schemas/transport-raci.schema.json`

### Requirement: Benchmark questions are answerable honestly

Following only `llms.txt` and the files it links, a reader SHALL be able to answer the six benchmark questions in the brief. Questions on bus routes, active travel maintenance and greenways get answers from the data with their confidence. Questions on congestion, non-Local Link fares and train timetables get an explicit "not yet assessed" answer.

#### Scenario: Train timetables

- **WHEN** a reader asks who is responsible for public train timetables
- **THEN** the data shows that `RL-03` is entirely not assessed, and no role is invented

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

### Requirement: Public notes are in plain English with citations unchanged

Each assignment public note SHALL be written in plain English: short sentences, active voice, no semicolons. A rewrite SHALL keep every legal citation, section number, date and figure from the note it replaces, and SHALL NOT introduce a banned term from the transport-governance vocabulary. A banned term the replaced note already used is kept, because it can be a proper name, a title, a defined term or literal ownership.

#### Scenario: A citation survives a rewrite

- **WHEN** the 0.13.1 note for `RT-26.S14` cites `s.204` and `s.206 LGA 2001`
- **THEN** the 0.14.0 note contains `s.204`, `s.206` and `LGA 2001`

#### Scenario: A dropped citation fails the check

- **WHEN** a rewritten note omits a section number that the previous note held
- **THEN** the public-note check fails and names the assignment and the missing token

#### Scenario: Human-readable labels start with a capital

- **WHEN** any label, plain label, variant label, stage name, activity name or coverage value in the published CSV files is read
- **THEN** it starts with a capital letter or a digit, except a proper name whose own form is lowercase (`daa`, `daa plc`) or a label that opens with a legal section reference (`s.38 route`)

### Requirement: A stage crosswalk is published

The dataset SHALL publish the crosswalk as CSV with CSVW metadata, JSON and Markdown, at `latest/` and the version folder. The Markdown SHALL lead with each framework in its own order and SHALL also list every stage with its matching terms. A missing match SHALL read "no equivalent". The page SHALL state that the links do not say who is responsible.

#### Scenario: A term we do not cover

- **WHEN** a reader looks up OC4IDS "Decommissioning"
- **THEN** the page says "no equivalent" and gives a reason

#### Scenario: A stage with no match

- **WHEN** the reverse table row for S1 is read
- **THEN** every framework column reads "no equivalent"
