# Spec Delta

## Purpose

Defines which checks run for a change and what the required check guarantees, so that a PR waits only for suites it can affect while `main` stays fully tested.

## ADDED Requirements

### Requirement: Pull requests run the suites they can affect
A pull request SHALL run the documents suites when it changes documents-owned or shared files, and the data suites when it changes data-owned or shared files. Ownership SHALL come from the repository boundary file.

#### Scenario: Data-only pull request
- **WHEN** a PR changes only files owned by the data side
- **THEN** the data suites run and the documents suites are skipped

#### Scenario: Shared code changed
- **WHEN** a PR changes a shared file
- **THEN** both groups of suites run

### Requirement: Aggregates do not widen the scope
A change to an aggregate file SHALL NOT by itself cause either side's suites to run. The checks that validate aggregates SHALL run on every pull request.

#### Scenario: Data PR with refreshed status
- **WHEN** a PR changes data-owned files and the regenerated `public/status.json`
- **THEN** the documents suites are skipped and the status checks run

### Requirement: Uncertain scope runs everything
When the scope of a change cannot be determined, all suites SHALL run.

#### Scenario: Unowned file
- **WHEN** a PR changes a file that has no owner
- **THEN** both groups of suites run

#### Scenario: Workflow changed
- **WHEN** a PR changes a CI workflow or the boundary file
- **THEN** both groups of suites run

### Requirement: Main is always fully tested
A push to `main` and a manual run SHALL run every suite, whatever files changed.

#### Scenario: Merge of a data-only change
- **WHEN** a data-only PR is merged to `main`
- **THEN** the documents suites also run on `main`

### Requirement: One required check reports the result
The check named `verify` SHALL succeed only when every suite in scope succeeded. A suite that was in scope but failed, was cancelled or did not run SHALL make `verify` fail.

#### Scenario: Suite out of scope
- **WHEN** the documents suites are skipped because they are out of scope and all others pass
- **THEN** `verify` succeeds

#### Scenario: Suite in scope is cancelled
- **WHEN** a suite in scope is cancelled
- **THEN** `verify` fails

### Requirement: Checks run outside the CI provider
Every check that `verify` depends on SHALL be runnable with one documented command on any machine with the project's dependencies, without a CI provider's environment variables. The CI workflow SHALL run its checks through that command.

#### Scenario: Full run on a local machine
- **WHEN** the command runs outside CI with no scope given
- **THEN** it runs every check that `main` runs, and exits non-zero if any of them fails

#### Scenario: Check added to the workflow only
- **WHEN** a check is added to the CI workflow but not to the command
- **THEN** the workflow tests fail
