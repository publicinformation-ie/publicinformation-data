# Spec Delta

## ADDED Requirements

### Requirement: Documents side publishes its pipeline state
The documents side SHALL publish `public/documents/pipeline-state.json` with the pipeline-derived status of each dataset it owns: pipeline names, refresh target, data date, pipeline state, and error counts by step, type and category. It SHALL follow the same sanitising rules as error summaries.

#### Scenario: No raw values leak
- **WHEN** an error record holds a raw text value or a file path
- **THEN** the state file contains only its step, error type, category and count

### Requirement: Status is built from the published state file
For a dataset owned by the documents side, the status build SHALL take pipeline-derived fields from the state file and SHALL NOT need that side's pipeline outputs.

#### Scenario: Built without documents outputs
- **WHEN** status is built on a machine that has no document or actions pipeline outputs
- **THEN** the `public-body-actions` entry is complete and equal to one built from those outputs at the same data state

### Requirement: A missing or invalid state file is an error
The status build SHALL fail, and leave the existing status file unchanged, when the state file is missing, malformed, or lacks a dataset that depends on it.

#### Scenario: Dataset absent from the state file
- **WHEN** the state file has no entry for `public-body-actions`
- **THEN** the build fails naming the dataset, and `public/status.json` is unchanged
