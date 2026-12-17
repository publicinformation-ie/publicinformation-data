# plan-terminology Specification

## Purpose

Publishes each Plan edition's glossary terms and definitions as `glossary.json`, and a curated series-level `term-aliases.json` that links terms and metric wordings across editions, so terminology drift is visible without rewriting source text.

## Requirements

### Requirement: glossary.json is published for each Plan edition

Each published Plan edition with glossary or defined-terms content SHALL include `glossary.json` at its bundle root and loose at `/documents/{doc_slug}/glossary.json` with the same bytes. Shape: `{doc_slug, contract_version, terms:[{term, definition, source_page}]}`.

#### Scenario: Glossary file published with its shape

- **WHEN** a Plan edition with a glossary section is published
- **THEN** `glossary.json` exists in its tar and loose with identical bytes and carries `doc_slug`, `contract_version` and `terms` of `{term, definition, source_page}`

### Requirement: Glossary terms are extracted in source order without rewriting

Terms SHALL be extracted from the edition's glossary sections in source order, keep its wording and be deterministic. No glossary section means no `glossary.json`. Curated `glossary_overrides` entries are validated with evidence, cited, and never rewrite source HTML.

#### Scenario: Glossary extracted from a glossary chapter

- **WHEN** a Plan edition has a Glossary of Acronyms/Terms chapter
- **THEN** its bundle contains `glossary.json` loose and in the tar with one entry per defined term, definition and source page, in source order

#### Scenario: No glossary section

- **WHEN** a Plan edition has no glossary section
- **THEN** no `glossary.json` is published for it and the build succeeds

### Requirement: term-aliases.json links drifted terms across editions

Curated `term_aliases.yml` SHALL publish `term-aliases.json` on the newest edition's bundle and loose. Shape: `{series, contract_version, reviewed_on, aliases:[{key, kind, metric_key, terms:[{doc_slug, term, note}]}]}`. `kind` is `term` or `metric`; `terms` are in oldest-first edition order by `published_date`, keeping each edition's wording. For `metric`, `metric_key` is set and exists in at least one edition's `targets.json`; for `term` it is null. Alias `key` is unique.

#### Scenario: Drifted term linked

- **WHEN** the curated file links "Private wires" in an earlier edition to "privately owned electricity wires" in a later edition
- **THEN** `term-aliases.json` has a `term` alias listing both edition terms with their `doc_slug` and notes

#### Scenario: Metric wording drift linked

- **WHEN** the curated file links two metric wordings as a `metric` alias with `metric_key: installed-capacity`
- **THEN** the alias lists both wordings and the key exists in at least one edition's `targets.json`

### Requirement: term alias curation is validated

`term_aliases.yml` validation SHALL be strict and process-fatal: unique non-empty `key`; `kind` in `{term, metric}`; non-empty `terms` of `{doc_slug, term}` with a mapped edition `doc_slug` and non-empty `term`; optional string `note`; `metric` requires non-empty `metric_key`, `term` requires null; ISO `reviewed_on`; unknown top-level keys fatal. Aliases SHALL be curated with evidence, never inferred.

#### Scenario: Unknown edition slug is fatal

- **WHEN** an alias term names a `doc_slug` not in the mapped documents
- **THEN** validation fails, naming the alias key and slug

#### Scenario: Metric alias without key is fatal

- **WHEN** an alias has `kind: metric` and no `metric_key`
- **THEN** validation fails, naming the alias key

### Requirement: glossary and alias files are additive optional bundle files

`glossary.json` and `term-aliases.json` SHALL be published as additive optional files under the next minor contract version (3.6.0 in this landing). Missing files SHALL mean the document publishes no glossary/aliases, not an error. Both SHALL be deterministic (two builds give identical bytes). Source terminology in section HTML and `full.md` SHALL NOT be rewritten.

#### Scenario: Contract version

- **WHEN** `index.json` is written after these files are added
- **THEN** its `version` has major 3 and a higher minor than before, and the contract lists the files at §2 and §4
