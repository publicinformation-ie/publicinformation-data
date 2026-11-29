# Spec Delta

## MODIFIED Requirements

### Requirement: The dataset is published at latest and at a version

The generator SHALL write the dataset to `public/latest/transport-raci/` and `public/v0.2.0/transport-raci/`, with identical content. The catalogue SHALL declare `owl:versionInfo` `0.2.0`.

An earlier version folder SHALL remain published and unchanged once superseded; it SHALL NOT be rewritten by a later build.

#### Scenario: Both locations match

- **WHEN** the generator runs
- **THEN** every file under `latest/transport-raci/` is byte-identical to its counterpart under `v0.2.0/transport-raci/`

#### Scenario: The superseded version is frozen

- **WHEN** version `0.2.0` is built
- **THEN** the files under `v0.1.0/transport-raci/` are unchanged by that build

#### Scenario: The released-version list names both

- **WHEN** a reader opens the dataset README
- **THEN** it links the current version and the earlier `0.1.0` release
