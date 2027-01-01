# transport-raci-dataset Specification

## Purpose
The transport RACI is an open, analytical dataset compiled by publicinformation.ie. It is frozen at 0.17.0, the last open version, as of 1 January 2027.

## Requirements

### Requirement: The published files are frozen

The files under `public/latest/transport-raci/` and `public/v0.17.0/transport-raci/`, the JSON Schema and the five transport RACI vocabularies SHALL NOT change. Serious errors and personal data are still fixed: a safety fix SHALL be made from the tag `transport-raci-builder-0.17.0`, which holds the builder, and released as 0.17.1.

#### Scenario: A frozen file changes

- **WHEN** a frozen file is changed, added or removed
- **THEN** `tests/test_transport_raci_frozen.py` fails
