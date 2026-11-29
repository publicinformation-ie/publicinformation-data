# Spec Delta

## MODIFIED Requirements

### Requirement: The dataset is published at latest and at a version

The generator SHALL write the dataset to `public/latest/transport-raci/` and `public/v0.3.0/transport-raci/`, with identical content. The catalogue SHALL declare `owl:versionInfo` `0.3.0`.

An earlier version folder SHALL remain published and unchanged once superseded; it SHALL NOT be rewritten by a later build.

#### Scenario: Both locations match

- **WHEN** the generator runs
- **THEN** every file under `latest/transport-raci/` is byte-identical to its counterpart under `v0.3.0/transport-raci/`

#### Scenario: The superseded versions are frozen

- **WHEN** version `0.3.0` is built
- **THEN** the files under `v0.2.0/transport-raci/` and `v0.1.0/transport-raci/` are unchanged by that build

#### Scenario: The released-version list names every release

- **WHEN** a reader opens the dataset's LLM entry point
- **THEN** it links the current version and the earlier `0.2.0` and `0.1.0` releases

### Requirement: Coverage is published for every row

The dataset SHALL publish `rows.csv` with every generated activity × stage row, its coverage state (`assessed` or `not assessed`) and its count of assessed lines. A row with no assignment SHALL read `not assessed` and SHALL NOT be presented as having no local authority role.

#### Scenario: Coverage totals

- **WHEN** `rows.csv` is read for the current release
- **THEN** it holds 613 rows, 486 of them `assessed`

#### Scenario: A no-role finding is assessed, not a gap

- **WHEN** a consumer reads `WT-02.S11`
- **THEN** its coverage is `assessed`, its Accountable party is Drogheda Port Company, and the flag records that no council organ holds a role

#### Scenario: Not assessed is not "no role"

- **WHEN** a consumer reads `RT-20.S2`
- **THEN** its coverage is `not assessed`, with no roles
