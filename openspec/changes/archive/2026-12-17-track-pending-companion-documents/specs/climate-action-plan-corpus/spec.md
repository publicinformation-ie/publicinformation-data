# Spec Delta

## ADDED Requirements

### Requirement: Unpublished CAP companions are declared

A CAP document that refers to a companion its publisher has not released SHALL declare that companion as pending, with evidence quoted from the source. Climate Action Plan 2026/2027 SHALL declare its Annex of Actions as a pending `annex-of-actions` companion until the Annex is curated as its own document.

#### Scenario: CAP 2026/2027 annex is pending

- **WHEN** the corpus is validated before the CAP 2026/2027 Annex of Actions is published
- **THEN** `climate-action-plan-2026-2027` has exactly one `annex-of-actions` companion with `status: pending`, evidence quoting "(Actions in bold appear in the Annex)" or the gov.ie "Once finalised" sentence, a `checked_on` date, and `expected_fields: [lead, deadline, output, kpi]`

#### Scenario: Annex is published and curated

- **WHEN** the Annex of Actions is added to `documents.yml` as its own document
- **THEN** the companion changes to `status: published` with that document's `doc_slug`, in the same curation edit
