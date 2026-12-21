# Spec Delta

## Purpose

Defines which side of the repository owns each file and how the documents side and the data side may depend on each other, so that either can change, or move to another repository, without breaking the other.

## ADDED Requirements

### Requirement: Every file has one owner
One committed file SHALL assign each tracked file to exactly one of: documents, data, shared, or aggregate. An aggregate is a published file generated from both sides, such as `public/status.json`.

#### Scenario: New file without an owner
- **WHEN** a tracked file matches no ownership rule
- **THEN** the boundary test fails and names the file

#### Scenario: Conflicting rules
- **WHEN** a file matches rules for two owners and neither is more specific
- **THEN** the boundary test fails and names the file and both rules

### Requirement: Pipelines for documents are owned together
The document, actions and policy library pipelines, the datasets they publish, and the scripts and tests that serve only them SHALL be owned by the documents side.

#### Scenario: Owner of the actions dataset
- **WHEN** the owner of `public/latest/public-body-actions/` is looked up
- **THEN** it is the documents side

### Requirement: Sides exchange only published files
Code on one side SHALL NOT import code, or read unpublished files, owned by the other side. It SHALL read the other side's data only from files under `public/`.

#### Scenario: Direct read of a step output
- **WHEN** documents-side code refers to a path inside `pipelines/cso_pipeline/`
- **THEN** the boundary test fails and names the file, the line and the path

#### Scenario: Published input
- **WHEN** documents-side code reads `public/latest/public-bodies/public-bodies.csv`
- **THEN** the boundary test passes

### Requirement: Shared code is neutral
Shared code SHALL NOT import code, or read files, owned by either side.

#### Scenario: Shared module imports a pipeline
- **WHEN** a shared module imports from `pipelines/document_pipeline/`
- **THEN** the boundary test fails and names the module

### Requirement: Exceptions are explicit and temporary
A crossing that is not yet removed SHALL be listed as an exception with a reason. An exception that no longer matches a real crossing SHALL fail the boundary test.

#### Scenario: Stale exception
- **WHEN** the code behind a listed exception is fixed but the exception remains
- **THEN** the boundary test fails and names the stale entry

### Requirement: Replacing inputs does not change results
Moving a step from an unpublished input to a published one SHALL leave that step's results unchanged for the same source data.

#### Scenario: Policy library reads published data
- **WHEN** the policy library runs from the published Public Bodies and Motions datasets
- **THEN** its exported inventory has the same records as the run from pipeline outputs, apart from run timestamps
