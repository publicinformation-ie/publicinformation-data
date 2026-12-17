# companion-documents Specification

## Purpose
Records documents that a source document refers to, such as an Annex of Actions, says whether the source has published them yet, and checks the source for change so a maintainer can add them when they appear.

## Requirements

### Requirement: Companions are declared in documents.yml

A `documents.yml` entry MAY carry a `companions` list. Each companion SHALL give `kind` (`annex-of-actions`, `appendix` or `other`), `title`, `landing_url` (http or https), `status` (`pending` or `published`), `evidence` (a non-empty quote from the source) and `checked_on` (an ISO date). A malformed companion SHALL stop the run, naming the entry.

#### Scenario: Valid pending companion

- **WHEN** an entry declares a companion with `kind: annex-of-actions`, `status: pending`, a `landing_url`, an `evidence` quote and `checked_on: 2026-12-17`
- **THEN** the registry loads and the companion is carried to later steps unchanged

#### Scenario: Unknown kind is fatal

- **WHEN** a companion declares `kind: annexe`
- **THEN** loading `documents.yml` fails and the error names the entry and the allowed kinds

#### Scenario: Missing evidence is fatal

- **WHEN** a companion has no `evidence` or an empty one
- **THEN** loading `documents.yml` fails and the error names the entry

### Requirement: Published companions link to a curated document

A companion with `status: published` SHALL name a `doc_slug` that is another entry in `documents.yml`. A companion with `status: pending` SHALL NOT name a `doc_slug`.

#### Scenario: Published companion names a curated document

- **WHEN** a companion has `status: published` and `doc_slug: climate-action-plan-2025-annex-of-actions`, and that slug is in the registry
- **THEN** the registry loads

#### Scenario: Published companion names an unknown document

- **WHEN** a companion has `status: published` and a `doc_slug` that is not in the registry, or no `doc_slug`
- **THEN** loading `documents.yml` fails and the error names the entry

#### Scenario: Pending companion names a document

- **WHEN** a companion has `status: pending` and also a `doc_slug`
- **THEN** loading `documents.yml` fails and the error says a pending companion has no document yet

### Requirement: Companions name the fields they will supply

A companion MAY list `expected_fields`, a non-empty list of distinct values from `lead`, `deadline`, `output`, `kpi`, `steps` and `stakeholders`: the action details the companion is expected to give. Any other value SHALL stop the run. At publish time each companion SHALL report `expected_action_count`: the number of the document's actions recorded as appearing in that companion, or null when the document has no `actions.json`.

#### Scenario: CAP 2026/2027 lists the missing details

- **WHEN** the CAP 2026/2027 annex companion declares `expected_fields: [lead, deadline, output, kpi]`
- **THEN** its published companion lists those four fields in that order

#### Scenario: Unknown expected field

- **WHEN** a companion lists `expected_fields: [owner]`
- **THEN** loading `documents.yml` fails, naming the entry and the allowed values

#### Scenario: Count of bold-marked actions

- **GIVEN** CAP 2026/2027 has an `actions.json` in which 40 actions have `in_annex: true` from the bold marker
- **WHEN** the document is published
- **THEN** its annex companion has `expected_action_count: 40`

#### Scenario: No actions.json yet

- **WHEN** a document with a companion has no `actions.json`
- **THEN** the companion's `expected_action_count` is null and publishing succeeds

### Requirement: Companions are published with the document

`meta.json` SHALL carry a document-level `companions` list with each companion's curated fields: `kind`, `title`, `landing_url`, `status`, `doc_slug` (null when pending), `evidence`, `checked_on` and `expected_fields` (empty when not declared), plus `expected_action_count`. A document with no companions SHALL publish an empty list. The curated fields SHALL change only when `documents.yml` changes.

#### Scenario: Pending annex appears in meta.json

- **WHEN** a document with one pending companion is published
- **THEN** its `meta.json` `companions` holds one object with `status: "pending"`, `doc_slug: null` and the curated `evidence` and `checked_on`

#### Scenario: Watcher runs do not change the bundle

- **WHEN** `check_companions` runs again and records a newer check time, and nothing else changed
- **THEN** the document's `bundle_sha256` and `meta.json` are unchanged

### Requirement: The index reports each companion's last check

Each `index.json` `documents[]` entry SHALL carry `companions`: the fields published in `meta.json` plus `last_checked_at` (an ISO timestamp, or null when never checked) and `check_outcome` (`unchanged`, `changed`, `unreachable`, or null when never checked). The index SHALL reflect the latest check even when the document's bundle was not rebuilt.

#### Scenario: Index shows an unreachable check

- **WHEN** the last check of a pending companion got HTTP 403
- **THEN** its `index.json` companion has `check_outcome: "unreachable"`, the time of that check in `last_checked_at`, and the curated `checked_on` unchanged

#### Scenario: Index refreshes without a rebuild

- **WHEN** a document was published on an earlier run and only its companion check changed since
- **THEN** the newly written `index.json` carries the new `last_checked_at` and `check_outcome`

### Requirement: Pending companions are watched

On every pipeline run, the system SHALL fetch the `landing_url` of each pending companion and compare a fingerprint of the page's document links with the last fingerprint seen. It SHALL record `changed` when they differ, `unchanged` when they match, and `unreachable` when the fetch fails or is refused. The first successful check SHALL record `unchanged` and store the baseline.

#### Scenario: First check sets the baseline

- **WHEN** a pending companion is checked for the first time and the page loads
- **THEN** the outcome is `unchanged` and its fingerprint is stored

#### Scenario: Source page gains a document link

- **WHEN** the landing page lists a document link that was not there at the last successful check
- **THEN** the outcome is `changed` and the new links are recorded

#### Scenario: gov.ie refuses the request

- **WHEN** the landing page answers HTTP 403, times out or fails to resolve
- **THEN** the outcome is `unreachable`, the stored baseline is kept, and the run continues

#### Scenario: Published companions are not fetched

- **WHEN** a companion has `status: published`
- **THEN** it is not fetched, and its `last_checked_at` and `check_outcome` are null

### Requirement: A changed companion alerts a maintainer and adds nothing

A `changed` outcome SHALL raise a named alert that a maintainer sees in the pipeline's error triage, naming the document, the companion and the new links. The system SHALL NOT add a document to `documents.yml`, change a companion's `status`, or publish a new bundle because of a check.

#### Scenario: Annex link appears

- **WHEN** a check returns `changed` for the CAP 2026/2027 Annex of Actions
- **THEN** a `CompanionLandingChanged` entry names `climate-action-plan-2026-2027`, the companion title and the new links, and `documents.yml` and the published document list are unchanged

#### Scenario: Unreachable is not an alert

- **WHEN** a check returns `unreachable`
- **THEN** an informational `CompanionUnreachable` entry is recorded and no `CompanionLandingChanged` alert is raised
