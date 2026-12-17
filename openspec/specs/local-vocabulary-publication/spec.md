# local-vocabulary-publication Specification

## Purpose
Defines how a project-owned controlled vocabulary goes from one reviewed source to the published, dereferenceable distributions, so every local scheme has the same shape, provenance and validation as the COFOG vocabulary.

## Requirements

### Requirement: One reviewed source per scheme
Each project-owned scheme published under this capability SHALL have exactly one hand-reviewed source file under `reference/semantics/schemes/`. All published distributions SHALL be generated from it, and a published distribution SHALL NOT be edited by hand.

#### Scenario: Hand edit detected
- **WHEN** a generated distribution in `public/vocabularies/` differs from what the generator produces from the source
- **THEN** the generator's check mode exits non-zero and names the differing file

### Requirement: Required scheme metadata
A scheme source SHALL declare: scheme identifier, title, scope note, licence, steward, semantic version, issued date, status (`draft`, `active` or `deprecated`), and changelog entries. The generator SHALL reject a source that lacks any of them.

#### Scenario: Missing steward
- **WHEN** a scheme source has no steward
- **THEN** generation fails with an error naming the scheme and the missing field, and no distribution is written

### Requirement: Required concept fields
Each concept SHALL have a notation, an English preferred label, a definition, and a status. It MAY have an Irish preferred label only when the source records who verified it. Concepts MAY carry alternative labels, hidden labels, scope notes, and `related` links within the scheme.

#### Scenario: Concept without definition
- **WHEN** a concept has an empty or missing definition
- **THEN** generation fails and names the concept; no placeholder definition is published

#### Scenario: Unverified Irish label
- **WHEN** a concept has an Irish label with no recorded verifier
- **THEN** generation fails rather than publishing the label

### Requirement: Labels are unambiguous within a scheme
Preferred, alternative and hidden labels SHALL be unique within a scheme after case-folding and whitespace normalisation, so that each label resolves to exactly one concept.

#### Scenario: Alias claimed by two concepts
- **WHEN** the same hidden label is listed under two concepts
- **THEN** generation fails and names both concepts and the label

### Requirement: Generated distributions
For each scheme the generator SHALL write SKOS Turtle (`.ttl`), JSON (`.json`), CSV (`.csv`) with CSVW metadata (`.csv-metadata.json`), and a Markdown page (`.md`) to `public/vocabularies/`. It SHALL also write a resolver page at `public/ns/<scheme>/index.html`. All distributions SHALL list the same concepts with the same URIs, notations and labels.

#### Scenario: Distributions agree
- **WHEN** the vocabulary tests run
- **THEN** the set of concept URIs, notations and preferred labels is identical across the Turtle, JSON and CSV for every scheme

#### Scenario: CSV shape matches existing vocabularies
- **WHEN** a consumer reads the CSV
- **THEN** its first four columns are `uri,notation,name,description`, as in the existing vocabulary CSVs

### Requirement: Stable hash URIs
Concept URIs SHALL take the form `https://data.publicinformation.ie/ns/<scheme>#<notation>`. A concept URI SHALL NOT change between versions, and version numbers SHALL NOT appear in concept URIs.

#### Scenario: Version bump keeps URIs
- **WHEN** a scheme's version changes from 1.0.0 to 1.1.0
- **THEN** every concept URI present in 1.0.0 is still present, unchanged, in 1.1.0

### Requirement: Deprecate, never delete
A concept that is no longer used SHALL stay in the scheme with status `deprecated` and, where a successor exists, a replaced-by link. The generator SHALL fail if a concept URI present in the previously published distribution is missing from the source.

#### Scenario: Concept removed from source
- **WHEN** a concept present in the committed `.ttl` is deleted from the source
- **THEN** check mode fails and says to deprecate the concept instead

### Requirement: Resolver page
The resolver page SHALL show the scheme metadata and, for each concept, an HTML element whose `id` equals the notation. That element SHALL hold the label, definition, scope note and status, so that a concept's hash URI lands on its entry. The page SHALL link to every distribution.

#### Scenario: Hash URI dereferences
- **WHEN** a user opens `https://data.publicinformation.ie/ns/<scheme>#<notation>`
- **THEN** the page contains an element with that `id` showing the concept's definition

### Requirement: Catalogue record per scheme
Each scheme SHALL have a DCAT-AP record at `public/catalog/dataset-<scheme>.ttl`. The record SHALL list each distribution, the licence, the version (`owl:versionInfo`), and `dct:relation` links to every dataset bound to the scheme. `dct:modified` SHALL be stamped only when content changes.

#### Scenario: Unchanged rerun
- **WHEN** the generator runs twice with no source change
- **THEN** no published file changes, including `dct:modified`
