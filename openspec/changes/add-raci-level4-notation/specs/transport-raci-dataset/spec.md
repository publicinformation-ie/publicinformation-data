# Spec Delta

## MODIFIED Requirements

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
