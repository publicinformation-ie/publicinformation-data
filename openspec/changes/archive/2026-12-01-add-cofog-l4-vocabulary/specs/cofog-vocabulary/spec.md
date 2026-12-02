# Spec Delta

## ADDED Requirements

### Requirement: The vocabulary links to its level 4 extensions

The official vocabulary SHALL point to each published level 4 extension of it. The README SHALL name the extension and link its resolver page, the resolver page SHALL link it, and the catalogue record SHALL relate the extension's dataset with `dct:relation`.

These links are documentation. They SHALL NOT add a term, change a term, or alter any distribution.

#### Scenario: README names the extension

- **WHEN** a reader opens `public/vocabularies/cofog-1999.md`
- **THEN** it links the `cofog-1999-x-transport` resolver page and says the terms there are project-defined, not official COFOG

#### Scenario: Resolver page links it

- **WHEN** a browser opens `https://data.publicinformation.ie/ns/cofog`
- **THEN** the page links the level 4 extension

#### Scenario: Catalogue relates it

- **WHEN** `public/catalog/dataset-cofog-1999.ttl` is parsed
- **THEN** it carries `dct:relation` to the extension's dataset

### Requirement: An extension does not enlarge this vocabulary

Publishing a level 4 extension SHALL leave this vocabulary unchanged: the same 188 terms, the same notation set, the same URIs, the same `owl:versionInfo` and byte-identical distributions. A level 4 term SHALL NOT appear in any COFOG 1999 distribution, and `/ns/cofog#<code>` SHALL continue to mean the COFOG 1999 concept.

#### Scenario: Distributions are unchanged

- **WHEN** an extension is generated
- **THEN** `cofog-1999.json`, `.csv`, `.csv-metadata.json` and `.ttl` are byte-identical to before

#### Scenario: Extension terms are absent from COFOG

- **WHEN** the COFOG 1999 notation set is compared with an extension's notation set
- **THEN** the two sets are disjoint
