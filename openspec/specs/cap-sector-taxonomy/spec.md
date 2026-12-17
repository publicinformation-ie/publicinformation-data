# cap-sector-taxonomy Specification

## Purpose
A stable sector vocabulary and ID grammar for Climate Action Plan actions across editions, replacing per-edition prefixes, box-drawing headings and ad hoc printed forms with canonical codes.

## Requirements

### Requirement: A curated cap-sectors vocabulary maps editions to sector codes

A curated vocabulary `cap-sectors` SHALL assign a stable code to each sector and map each edition's printed prefixes and section headings to it, including CAP24 box-drawing headings such as "TR │Transport" and newer two-letter prefixes. The vocabulary SHALL be published with the other vocabularies, and every action's `sector` SHALL be a code from it or null. Unmapped references or headings SHALL be logged, not guessed.

#### Scenario: CAP24 box-drawing heading

- **WHEN** the CAP24 annex prints the heading "TR │Transport"
- **THEN** actions under it resolve to the transport sector code, and `cap-sectors` lists the raw heading as a mapped alias

#### Scenario: Unknown prefix

- **WHEN** a reference carries a prefix absent from the vocabulary for its edition
- **THEN** the action's `sector` is null and an error names the document and reference

### Requirement: Canonical action IDs have a stable grammar

An action's canonical `id` SHALL be `<SECTOR>/<YY>/<N>` with no internal spaces. Printed flags such as `(TF)`, bare `TF`, `(NR)`, `*` and `**` SHALL be removed from `id` and recorded as flags. A sub-action letter (`/A`, `/B`) SHALL stay in `id` when the declaring edition publishes it as a distinct action; attached and slashed forms are variants only when one form is published. Every printed spelling SHALL appear in `id_variants` or `id_printed`.

#### Scenario: Flag forms collapse to one action

- **WHEN** an edition prints `TR/24/17 TF` and `TR/24/17 (TF)` for one action
- **THEN** the canonical `id` is `TR/24/17`, the flag is recorded, and both printed forms are retained

#### Scenario: Lettered sub-actions stay distinct

- **WHEN** CAP 2023 prints `CP/23/4`, `CP/23/4/A` and `CP/23/4/B`
- **THEN** the release has three actions with those three `id` values

#### Scenario: Prose references match the canonical form

- **WHEN** a reference in a table cell is printed with a space such as `IN/26/ 1`
- **THEN** the action's canonical `id` is `IN/26/1` and its printed reference is whitespace-normalised to `IN/26/1` (the prose text repair is in change `repair-document-text-and-tables`)
