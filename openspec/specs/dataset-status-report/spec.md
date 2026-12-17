# dataset-status-report Specification

## Purpose
Defines the published `public/status.json` contract: per-dataset freshness, size, pipeline state, errors and coverage, so consumers can tell a partial corpus from a census and find a dataset's known limitations.

## Requirements

### Requirement: Versioned, schema-validated status file
`public/status.json` SHALL declare `schema_version: 2`, and SHALL validate against `public/schemas/status.schema.json`. A change to its field names or types SHALL bump `schema_version` and add a `public/CHANGELOG.md` entry.

#### Scenario: Status file validates
- **WHEN** the status tests run
- **THEN** `public/status.json` validates against the published status schema with no errors

### Requirement: Existing fields retained
Version 2 SHALL keep every version 1 field with the same name, type and meaning.

#### Scenario: Version 1 reader
- **WHEN** a consumer that reads only version 1 fields processes a version 2 file
- **THEN** every field it reads is present with the same type

### Requirement: Coverage block
Each dataset entry SHALL have a `coverage` object giving: the unit counted (for example "local authority"), a denominator, the source of the denominator, the covered count, the held count and the withheld count.

#### Scenario: Motions coverage
- **WHEN** a consumer reads the motions entry
- **THEN** `coverage` gives local authorities as the unit, a denominator with its source, how many authorities have published motions, and how many motions are held back

### Requirement: No guessed denominators
When no defensible denominator exists for a dataset, its `denominator` and `covered` SHALL be `null`, with a `null_reason` explaining why. The build SHALL NOT estimate one.

#### Scenario: Curated dataset with no population
- **WHEN** a dataset's specification declares no denominator
- **THEN** its `coverage.denominator` is `null` and `coverage.null_reason` is a non-empty string

### Requirement: Held and withheld counts derive from pipeline outputs
Held and withheld counts SHALL be computed from the files that decide them (for example the motions hold list, withheld active-travel rows, held document index entries). A count that cannot be computed SHALL be `null` with a reason, never `0`.

#### Scenario: Hold list missing
- **WHEN** the file that records held motions is unavailable at build time
- **THEN** `coverage.held` is `null` with a reason, and the build reports it

### Requirement: Known limitations links
Each dataset entry SHALL have a `known_limitations` list of `{title, url}` entries pointing to published documentation of caveats (README sections, bindings caveats, metric caveats). An empty list SHALL mean that none have been documented, not that none exist.

#### Scenario: Limitation link resolves
- **WHEN** the status tests run
- **THEN** every `known_limitations` URL under `https://data.publicinformation.ie/` corresponds to a file in `public/`

### Requirement: Sanitised error summaries
For each dataset with errors, the system SHALL publish `public/status-errors/<dataset>.json` with error counts grouped by step and error type only, and `status.json` SHALL link to it from `errors.summary_url`. Summaries SHALL NOT contain raw values, messages, file paths or URLs from error records.

#### Scenario: No raw values leak
- **WHEN** an error record holds a raw FOI cell value
- **THEN** the published error summary contains only its step, error type and count
