# Spec Delta

## Purpose

Defines the identifiers in the published Public Bodies dataset that other datasets and pipelines use to join to a body without reading unpublished pipeline outputs.

## ADDED Requirements

### Requirement: Numeric body id is published
Each record of the Public Bodies dataset SHALL include `public_body_id`, the integer id that other published datasets use for the same body, alongside its existing URI.

#### Scenario: Join from motions
- **WHEN** a consumer joins `motions.csv` to `public-bodies.csv` on `public_body_id`
- **THEN** every motion matches one body, and that body's URI equals the motion's `public_body`

#### Scenario: Ids are complete and unique
- **WHEN** the dataset is validated
- **THEN** every record has a `public_body_id` and no two records share one

### Requirement: Adding the id is backward compatible
The release that adds `public_body_id` SHALL keep every existing field's name, type and value, and SHALL be published as a minor version with a changelog entry.

#### Scenario: Existing consumer
- **WHEN** a consumer reads only the fields of version 2.0.0
- **THEN** it gets the same values from version 2.1.0 for the same source data
