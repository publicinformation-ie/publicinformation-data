# dataset-readme-accuracy Specification

## Purpose
Keeps record and dataset counts stated in published READMEs consistent with the published data, so people and LLMs that learn from the prose are not taught wrong numbers.

## Requirements

### Requirement: Root README lists every dataset
The root `README.md` SHALL state the number of published datasets, and its dataset table SHALL have one row per dataset in `public/status.json`.

#### Scenario: Dataset missing from table
- **WHEN** `public/status.json` lists a dataset that has no row in the root README table
- **THEN** the README test fails and names the dataset

#### Scenario: Stated dataset count
- **WHEN** the root README states the number of datasets
- **THEN** the number equals the number of datasets in `public/status.json`

### Requirement: Checked count claims
A count about dataset contents in a published README SHALL be wrapped in a count marker that names a computed quantity. A test SHALL recompute each marked quantity from the published data and fail on any mismatch.

#### Scenario: Stale observation count
- **WHEN** the public-body-actions README's marked observation count differs from the number of observation rows in the published dataset
- **THEN** the test fails, giving the README path, the stated value and the computed value

#### Scenario: Unknown marker
- **WHEN** a README contains a count marker whose name the test does not know
- **THEN** the test fails rather than skipping the marker

### Requirement: Known drift corrected
The following SHALL be corrected and marked:
- the root README's dataset count and table;
- the public-bodies README's crawled-body count;
- the public-body-actions README's observation count.

#### Scenario: Corrected values
- **WHEN** the README tests run after this change
- **THEN** all three claims pass against the published data
