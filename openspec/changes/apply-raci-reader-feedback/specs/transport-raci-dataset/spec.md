## MODIFIED Requirements

### Requirement: The dataset is published at latest and at a version

The generator SHALL write the dataset to `public/latest/transport-raci/` and `public/v<version>/transport-raci/` for the current version, with identical content. The catalogue SHALL declare that version in `owl:versionInfo`. The current version for this change is `0.14.0`.

An earlier version folder SHALL remain published and unchanged once superseded; it SHALL NOT be rewritten by a later build.

#### Scenario: Both locations match

- **WHEN** the generator runs
- **THEN** every file under `latest/transport-raci/` is byte-identical to its counterpart under `v0.14.0/transport-raci/`

#### Scenario: The superseded versions are frozen

- **WHEN** version `0.14.0` is built
- **THEN** the files under `v0.13.1/transport-raci/` and every earlier `v*/transport-raci/` folder are unchanged by that build

#### Scenario: The released-version list names every release

- **WHEN** a reader opens the dataset's LLM entry point
- **THEN** it links the current version and every earlier version that has a published `v*/transport-raci/` folder, newest first, with none omitted

### Requirement: Coverage is published for every row

The dataset SHALL publish `rows.csv` with every generated activity × stage row, its primary grouping ID, the COFOG code and COFOG label of that grouping (empty when the grouping has no COFOG class), its coverage state (`Assessed` or `Not assessed`) and its count of assessed lines. A row with no assignment SHALL read `Not assessed` and SHALL NOT be presented as having no local authority role.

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

### Requirement: A wide reading view is generated

The dataset SHALL publish `raci-wide.csv`, a generated view with one line per assignment. Its first column SHALL be `row_id`, and `assignment_id` SHALL remain as the unique key. It SHALL show the primary grouping ID, the COFOG code and COFOG label, the R, A, C and I parties as readable names, the evidence as its plain label, the variant label, the jurisdiction name, the source IDs and the public note. It SHALL be documented as a view that is never edited.

#### Scenario: Readable line

- **WHEN** the wide view line for `RT-09.S12` is read
- **THEN** A reads "Chief Executive and executive of Meath County Council", and evidence reads "Set by law"

#### Scenario: Row first, assignment kept

- **WHEN** the header of `raci-wide.csv` is read
- **THEN** the first column is `row_id` and `assignment_id` is present, with one distinct value per line

#### Scenario: COFOG in the wide view

- **WHEN** the wide view line for `RT-02.S2` is read
- **THEN** `cofog_code` is `04.5.1` and `cofog_label` is `Road transport`

#### Scenario: Party cells sort by name

- **WHEN** any R, A, C or I cell in the wide view is read
- **THEN** no party name in it starts with "the "

## ADDED Requirements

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
