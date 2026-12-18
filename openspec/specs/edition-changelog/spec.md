# edition-changelog Specification

## Purpose

Publishes a machine-readable "what changed" log for each pair of consecutive Plan editions, built from the same data the site publishes, so readers do not have to diff documents by hand.

## Requirements

### Requirement: changelog.json lists the changes between consecutive editions

For a crosswalk's pair, the newer edition SHALL publish `changelog.json` in the tar and loose with the same bytes. Its shape is `{from_doc, to_doc, contract_version, entries:[{item_type, item, field, old_value, new_value, status, note}]}`. `item_type` is `action`, `target`, `term` or `chapter`; entries are ordered chapter, action, target, term, then deterministically. `status` is `changed`, `added` or `removed`; `note` is empty unless curated.

#### Scenario: Deadline change between editions

- **WHEN** `EL/24/3` has original due "Q3 2024" in the 2024 edition and a reprint states "Q2 2024" in a later edition
- **THEN** the changelog has an `action` entry with `item: EL/24/3`, `field: original_due`, both values, and `status: changed`

#### Scenario: Deterministic output

- **WHEN** the changelog is built twice from the same release and curated files
- **THEN** both outputs are byte-identical

### Requirement: Changelog entries are built from published data

Chapters SHALL come from `crosswalk.json`; actions from both editions' `actions.json` and the dataset; targets from `targets.json`; terms from `term-aliases.json`/glossaries. Every value SHALL be a value the site already publishes, and the build SHALL NOT read source PDF text or write free-form diffs. Where a field has no published difference, no entry SHALL be produced. Curated notes may annotate an entry and SHALL NOT create a value.

#### Scenario: Metrics wording drift appears as a term entry

- **WHEN** `term-aliases.json` links an earlier edition's term to a later one
- **THEN** the changelog has a `term` entry with the old and new wording, and no edited prose

#### Scenario: No fabricated entries

- **WHEN** two editions have identical published action values for a field
- **THEN** no changelog entry exists for that field

### Requirement: The changelog is published only for a crosswalk pair

A bundle with no incoming crosswalk SHALL contain no `changelog.json`. The file SHALL be an additive optional bundle file.

#### Scenario: Older edition bundle

- **WHEN** the CAP25 bundle is built
- **THEN** it contains no `changelog.json`, and the build succeeds
