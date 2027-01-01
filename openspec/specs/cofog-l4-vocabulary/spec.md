# cofog-l4-vocabulary Specification

## Purpose
Publishes project-defined fourth-level terms beneath COFOG 1999 classes, as a family of extension vocabularies that link to the official classification without altering it, so that data classified below class level has stable, dereferenceable terms to point at.

## Requirements

### Requirement: Extensions are named for their subject, not for one class

An extension vocabulary SHALL be named `cofog-1999-x-<subject>`, where `<subject>` is a kebab-case description of the area the extension covers. The subject SHALL identify the extension, not the COFOG concept it hangs from, because one extension MAY add terms beneath more than one class.

Its namespace SHALL be `https://data.publicinformation.ie/ns/cofog-1999-x-<subject>` and a term's URI SHALL be that namespace plus `#<notation>`.

The first extension is `cofog-1999-x-transport`.

#### Scenario: One extension spans several classes

- **WHEN** `cofog-1999-x-transport` is published
- **THEN** its terms sit beneath eleven different COFOG codes, and the vocabulary name is unchanged by that

#### Scenario: A class-keyed name is not used

- **WHEN** an extension adds terms beneath more than one COFOG concept
- **THEN** it is not named after a single code such as `cofog-1999-x-451`

#### Scenario: Term URI shape

- **WHEN** the term `04.5.1.1` is published
- **THEN** its URI is `https://data.publicinformation.ie/ns/cofog-1999-x-transport#04.5.1.1`

### Requirement: Every anchor is a COFOG class

A term's anchor SHALL be a COFOG class, or absent. An anchor at division or group level SHALL be re-anchored to the class that contains it before the term is published, because a term anchored above class level has no notation segment available that would not collide with an official code.

#### Scenario: Division anchor is re-anchored first

- **WHEN** a grouping is anchored at COFOG division `09`
- **THEN** it is re-anchored to a class under `09` before publication, and the term carries that class's code

#### Scenario: An unanchored term is permitted

- **WHEN** a grouping has no COFOG anchor
- **THEN** its term is published with no anchor and no COFOG link

#### Scenario: Anchor level is published

- **WHEN** any term is read
- **THEN** its anchor's COFOG level is `class`, or it states that it has no anchor

### Requirement: Notations are dotted and four-segment

A term SHALL carry a notation of the form `<class code>.<n>`, for example `04.5.1.1`. Four segments SHALL be used so that an extension notation can never equal an official COFOG notation, which has at most three.

#### Scenario: Dotted notation cannot collide

- **WHEN** the extension publishes `04.5.1.1`
- **THEN** that notation does not exist in the official COFOG 1999 vocabulary, whose deepest terms have three segments

### Requirement: Notations are permanent

The sequence number SHALL be assigned once and recorded in the source table. A notation SHALL NOT be renumbered, reused or withdrawn: a term that stops being current SHALL keep its notation and be published with a status of `retired`.

#### Scenario: Renumbering is refused

- **WHEN** a term is inserted before an existing term in the same class
- **THEN** the existing term keeps its notation and the new term takes the next unused sequence number

### Requirement: An unanchored term takes a reserved notation

A term with no COFOG anchor SHALL carry the notation `x-none`, which no other term may use.

#### Scenario: No anchor

- **WHEN** a term has no COFOG anchor
- **THEN** its notation is `x-none` and it states that it has no anchor

### Requirement: The link to COFOG states how firm the placement is

Every term SHALL publish its anchor code, the anchor's COFOG level and a placement status of `confirmed`, `candidate` or `none`.

A term whose placement is `confirmed` SHALL be `skos:broader` its anchor's `/ns/cofog#<code>` URI. A term whose placement is `candidate` SHALL be linked with `skos:related` only. A term with no anchor SHALL link to no COFOG concept.

#### Scenario: Confirmed term is a child

- **WHEN** the term `04.5.1.1` is read from the Turtle
- **THEN** it is `skos:broader` `https://data.publicinformation.ie/ns/cofog#04.5.1`

#### Scenario: Candidate term is not a child

- **WHEN** the term anchored on the candidate class `06.2.0` is read
- **THEN** it is `skos:related` `https://data.publicinformation.ie/ns/cofog#06.2.0` and carries no `skos:broader` to COFOG

#### Scenario: Unanchored term claims nothing

- **WHEN** the term with notation `x-none` is read
- **THEN** it has no COFOG URI in any predicate

### Requirement: Terms are generated from one grouping table, never hand-authored twice

The terms' labels, anchors, placement statuses and term statuses SHALL come from the committed grouping table `reference/cofog-l4/transport_groupings.csv`. The extension SHALL NOT hold a second hand-edited copy of any of those fields.

Generation SHALL fail rather than publish when a grouping is missing a notation, two terms share a notation or a URI, or a placement status is not one of the three permitted values.

#### Scenario: Label follows the table

- **WHEN** a grouping's name is changed in the table and the generator is rerun
- **THEN** the published term's label changes and nothing else does

#### Scenario: Duplicate notation fails

- **WHEN** two terms claim the notation `04.5.1.1`
- **THEN** generation fails and names both

#### Scenario: Missing notation fails

- **WHEN** an active grouping has no notation
- **THEN** generation fails and names the grouping

### Requirement: The extension and the RACI vocabulary name each other

Each term SHALL be `skos:exactMatch` the transport activity vocabulary's grouping term for the same grouping, and that grouping term SHALL be `skos:exactMatch` the extension term. The link SHALL exist in both published vocabularies and SHALL name the same pair of URIs.

#### Scenario: Mutual match

- **WHEN** the extension's `04.5.1.1` is read
- **THEN** it is `skos:exactMatch` `https://data.publicinformation.ie/ns/transport-activity#RT1`, and that term matches back

#### Scenario: Retired grouping still matches

- **WHEN** a grouping is retired and still published
- **THEN** its extension term and its activity grouping term still match each other

### Requirement: Current and retired terms are both published

Each term SHALL carry a status of `active` or `retired`. A retired term SHALL remain published with its notation and label, and SHALL NOT be deleted.

#### Scenario: Retired term is visible

- **WHEN** the term for a retired grouping is looked up
- **THEN** it exists with status `retired` and keeps its notation

### Requirement: Three distributions agree

The extension SHALL be published as JSON, as a CSV with the columns `uri`, `notation`, `name` and `description` plus CSVW metadata declaring `uri` as the primary key and `{uri}` as the about URL, and as SKOS Turtle with one `skos:ConceptScheme` and one `skos:Concept` per term. The three distributions SHALL hold the same set of notations.

#### Scenario: Distributions agree

- **WHEN** the CSV notations, JSON notations and Turtle notations are compared
- **THEN** the three sets are equal

### Requirement: The namespace resolves to a page that states the provenance

The namespace base SHALL resolve to an HTML page that names the extension, states that its terms are defined by PublicInformation.ie and are not official COFOG, and links every distribution.

#### Scenario: Resolver states the provenance

- **WHEN** a browser opens the extension's namespace base
- **THEN** the page names the extension, says the terms are project-defined, and links JSON, CSV, CSVW metadata and Turtle

### Requirement: The extension is catalogued and discovered from COFOG

The extension SHALL have its own DCAT catalogue record naming its distributions, licence, version and the fact that it is an analytical extension compiled by Publicinformation.ie rather than republished official data. The official COFOG vocabulary's README, resolver page and catalogue record SHALL link to it.

#### Scenario: Catalogue names the extension

- **WHEN** the catalogue record is parsed as Turtle
- **THEN** it describes the extension with its JSON, CSV and Turtle distributions

#### Scenario: COFOG points at the extension

- **WHEN** a reader opens the official COFOG vocabulary's README
- **THEN** it links to the level 4 extension

### Requirement: An extension never changes the official classification

Publishing an extension SHALL NOT change any official COFOG term, label, URI, count or version, and SHALL NOT change the SPC meetings schema's COFOG enum. The official vocabulary SHALL continue to publish its 188 terms.

#### Scenario: Official vocabulary is untouched

- **WHEN** the extension is generated
- **THEN** every file of the official COFOG vocabulary is byte-identical to before, and the SPC schema enum still holds 188 codes

### Requirement: One generator writes every distribution, with a check mode

A single generation command SHALL write the JSON, CSV, CSVW metadata, Turtle and resolver page from the table. A check mode SHALL exit non-zero and name each committed file that differs from what the command would write. Generation SHALL write nothing when validation fails.

#### Scenario: Regeneration is a no-op

- **WHEN** the generator runs against an unchanged table
- **THEN** every committed file is byte-identical and the check mode exits zero

#### Scenario: Hand edit is detected

- **WHEN** a published extension file is edited by hand
- **THEN** the check mode exits non-zero and names it
