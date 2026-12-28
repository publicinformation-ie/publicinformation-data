# Spec Delta

## ADDED Requirements

### Requirement: Rows from web pages are identified as such

A row extracted from a web page SHALL have `file_type` `html`, and its `file_url` SHALL be the URL of the page that holds the request, without a fragment. The dataset's documentation and machine-readable metadata SHALL list `html` as a file type.

#### Scenario: Page with many tables

- **WHEN** a page holds the log as 34 tables
- **THEN** every row from it has the same `file_url`, and no two rows share a `row_id`

#### Scenario: One page per year

- **WHEN** a body publishes one page per year
- **THEN** each row's `file_url` is the page for its year

### Requirement: Existing rows are unaffected by HTML extraction

Adding or updating rows from web pages SHALL NOT change any row of a body whose log comes from linked files.

#### Scenario: First release with HTML rows

- **WHEN** the dataset is rebuilt from the same source files with the HTML bodies added
- **THEN** every per-body file that existed before is byte-identical
