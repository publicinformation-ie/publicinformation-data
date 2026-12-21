# Spec Delta

## MODIFIED Requirements

### Requirement: Versioned and latest distributions

The motions dataset SHALL publish a versioned distribution at `public/v<version>/motions/` for its current version and a mirror at `public/latest/motions/`. Each SHALL contain a JSON-LD file, a CSV file, a CSVW metadata file, and a `README.md`. The `latest/` data files and metadata SHALL always be identical to those of the newest version. The `latest/` README MAY differ only in having absolute data links.

#### Scenario: Both distributions are present and mirrored

- **WHEN** the dataset is published at version 3.1.0
- **THEN** `public/v3.1.0/motions/` and `public/latest/motions/` each contain `motions.jsonld`, `motions.csv`, `motions.csv-metadata.json`, and `README.md`, and the data and metadata files are identical

## ADDED Requirements

### Requirement: Combined files of the current version are built
The combined motions CSV and JSON-LD of the current version SHALL be built from the committed per-council CSVs, and SHALL NOT be committed while that version is current. The version folder and `latest/` SHALL receive identical files at their existing URLs.

#### Scenario: Site is published
- **WHEN** the site is published
- **THEN** both locations serve the combined files, with every row of every per-council CSV exactly once

#### Scenario: Version is replaced
- **WHEN** a newer version becomes current
- **THEN** the final combined files of the old version are committed once and do not change afterwards

### Requirement: Combined files have a fixed row order
Rows in the combined motions files SHALL be sorted by council, meeting date and motion id.

#### Scenario: Rebuild with unchanged data
- **WHEN** the combined files are built twice from the same per-council CSVs
- **THEN** both builds are byte-identical
