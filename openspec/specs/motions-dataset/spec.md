## Purpose

Publishes the motions moved at Irish local-authority meetings as a curated, versioned Linked Data dataset, so they can be consumed and joined to public bodies like every other dataset in the catalogue.

## Requirements

### Requirement: Versioned and latest distributions

The motions dataset SHALL publish a versioned distribution at `public/v<version>/motions/` for its current version and a mirror at `public/latest/motions/`. Each SHALL contain a JSON-LD file, a CSV file, a CSVW metadata file, and a `README.md`. The `latest/` data files and metadata SHALL always be identical to those of the newest version. The `latest/` README MAY differ only in having absolute data links.

#### Scenario: Both distributions are present and mirrored

- **WHEN** the dataset is published at version 3.1.0
- **THEN** `public/v3.1.0/motions/` and `public/latest/motions/` each contain `motions.jsonld`, `motions.csv`, `motions.csv-metadata.json`, and `README.md`, and the data and metadata files are identical

### Requirement: Stable record identity and body linkage

Every motion record SHALL carry an `@id` derived from its canonical `motion_id`, and a `public_body` field whose value is the same URI published as `@id` for that body in the Public Bodies dataset. A `public_body_id` that cannot be resolved to a known body SHALL fail publication rather than be guessed or dropped.

#### Scenario: Record identity is derived from motion_id

- **WHEN** a canonical motion has `motion_id` `meath/navan/2026-05-20/m001`
- **THEN** its published `@id` is `https://data.publicinformation.ie/motion/meath/navan/2026-05-20/m001`

#### Scenario: Body linkage joins to public-bodies

- **WHEN** a motion belongs to the body with slug `meath`
- **THEN** its `public_body` is `https://data.publicinformation.ie/body/meath`, matching the `@id` published in the Public Bodies dataset

#### Scenario: Unresolvable body aborts publication

- **WHEN** a motion's `public_body_id` has no matching record in the Public Bodies data
- **THEN** the publisher raises an error and writes no dataset, rather than emitting a motion with a missing or invented `public_body`

### Requirement: JSON-LD and CSV serialisations

The dataset SHALL publish every motion as a node in a single JSON-LD `@context` + `@graph` document, and as one row per motion in a CSV file. The CSVW metadata SHALL declare the CSV's columns and types. Each motion SHALL retain `meeting_date`, `meeting_type`, `municipal_district`, `source_file_url`, `motion_text`, `proposer`, `seconder`, and `status`.

#### Scenario: JSON-LD wraps all records

- **WHEN** the dataset is published
- **THEN** the JSON-LD file contains one `@graph` array holding every motion record

#### Scenario: CSV has one row per motion

- **WHEN** the dataset contains N motions
- **THEN** `motions.csv` contains N data rows, one per motion, with the documented columns

### Requirement: Per-body and per-municipal-district CSV extracts

The dataset SHALL also publish, under `public/latest/motions/` only, one CSV per public body at `bodies/<body-slug>.csv` and one CSV per municipal district at `districts/<body-slug>/<district-slug>.csv`, with the same columns as `motions.csv`, plus `manifest.json` listing each file's `kind`, `public_body`, `municipal_district`, `path`, `url`, `row_count` and `sha256`. The files SHALL be committed as ordinary git, not LFS, ordered by `(meeting_date, motion_id)`. A motion with no `municipal_district` SHALL appear only in its body file. Two district names that share a slug within one body SHALL fail publication. Files for a body or district that no longer exists SHALL be removed, and any added, changed or removed file SHALL count as a payload change for `dct:modified`.

#### Scenario: Body and district files partition the motions

- **WHEN** the dataset is published
- **THEN** each body file holds all of that body's motions, each district file holds only motions of that district, and the manifest `row_count` and `sha256` match each file

#### Scenario: Unchanged splits leave the date untouched

- **WHEN** the publisher runs and every split file is byte-identical to disk
- **THEN** `dct:modified` is not rewritten

### Requirement: Closed status vocabulary

The `status` field SHALL be one of the terms in the published `motion-status` vocabulary: `carried`, `carried_as_amended`, `not_carried`, `withdrawn`, `deferred`, `not_recorded`. The JSON Schema SHALL constrain `status` to this set.

#### Scenario: Published statuses are all vocabulary terms

- **WHEN** every published motion record is validated
- **THEN** each `status` value is one of the six vocabulary terms

#### Scenario: Vocabulary and schema agree

- **WHEN** the `motion-status` vocabulary and the JSON Schema `status` enum are compared
- **THEN** they list exactly the same terms

### Requirement: Catalogue metadata and schema

The dataset SHALL publish DCAT-AP metadata at `public/catalog/dataset-motions.ttl`, related to the Public Bodies dataset via `dct:relation`, and a JSON Schema at `public/schemas/motions.schema.json`. Every published record SHALL validate against the schema.

#### Scenario: Records validate against the schema

- **WHEN** the JSON-LD `@graph` records are validated against `motions.schema.json`
- **THEN** every record passes

#### Scenario: Catalogue entry relates to public bodies

- **WHEN** the DCAT-AP metadata is read
- **THEN** it declares the dataset and includes a `dct:relation` to the Public Bodies dataset

### Requirement: Content-stamped modification date

`dct:modified` in the catalogue metadata SHALL be updated only when the published payload content actually changes, and `owl:versionInfo` SHALL be bumped by hand only for breaking or additive schema changes.

#### Scenario: Unchanged content leaves the date untouched

- **WHEN** the publisher runs and the generated payloads are byte-identical to those on disk
- **THEN** `dct:modified` is not rewritten

#### Scenario: Changed content stamps the date

- **WHEN** the publisher runs and any generated payload differs from disk
- **THEN** the payloads are written and `dct:modified` is set to the current date

### Requirement: Discoverability on the open-data entry pages

The dataset SHALL be linked from `public/get-the-data.html` (its CSV download with a plain-English description) and from the `#reference` list on `public/index.html` (its README), consistent with the existing discovery guard.

#### Scenario: Get the Data links the CSV

- **WHEN** a user opens `get-the-data.html`
- **THEN** the page links to `latest/motions/motions.csv` and describes what a motion is in plain English

#### Scenario: Reference list links the README

- **WHEN** a user opens `index.html`
- **THEN** the `#reference` list links to `latest/motions/README.md`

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
