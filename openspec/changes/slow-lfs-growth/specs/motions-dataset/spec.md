# Spec Delta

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
