# plan-edition-crosswalk Specification

## Purpose

Maps the chapters of one Plan edition to the next from a curated and validated file, recording why chapters were dropped or structurally absent, so readers and agents can compare editions without building the mapping by hand.

## Requirements

### Requirement: Crosswalks are curated per pair of consecutive Plan editions

A curated crosswalk file SHALL hold one entry per pair of Plan editions. Each entry SHALL give `from_doc`, `to_doc`, `reviewed_on` and `mappings`. Both documents SHALL be published Plans of the same `policy_id`, and `to_doc` SHALL be the later edition. A newer edition SHALL have at most one crosswalk.

#### Scenario: CAP25 to CAP26/27

- **WHEN** an entry maps `climate-action-plan-2025` to `climate-action-plan-2026-2027`
- **THEN** validation passes

#### Scenario: Pair in the wrong order or across policies

- **WHEN** an entry's `to_doc` is the earlier edition, or the two documents have different `policy_id` values
- **THEN** validation fails process-fatally, naming the entry

### Requirement: Every chapter of both editions is accounted for

Each mapping SHALL give `from_chapter_slug` (or null), `to_chapter_slug` (or null), `chapter_key`, `relation`, `note` and, for `dropped` mappings, `reason`. Every chapter slug in both documents' published `meta.json` SHALL appear at least once; a slug absent from `meta.json` is a fatal error. `chapter_key` is a stable non-empty topic identifier; one key SHALL NOT map to different `to_chapter_slug` values.

#### Scenario: Unmapped chapter

- **WHEN** CAP25's `chapter-19-the-circular-economy-and-other-emissions` appears in no mapping
- **THEN** validation fails, naming the chapter

#### Scenario: Unknown slug

- **WHEN** a mapping names `chapter-23-foo`, which `meta.json` does not list
- **THEN** validation fails, naming the slug and the document

#### Scenario: Shared chapter key across editions

- **WHEN** CAP25 `chapter-11-electricity` and CAP26/27 `chapter-5-electricity` are mapped as carried
- **THEN** the mapping gives one `chapter_key` (for example `electricity`) used by both sides of the pair

### Requirement: Relations match the shape of the mapping

`relation` SHALL be one of `carried`, `merged`, `split`, `dropped` or `new`. `dropped` SHALL have a null `to_chapter_slug`, a non-null `from_chapter_slug` and a `reason`; `new` SHALL have a null `from_chapter_slug` and no `reason`. The others SHALL have both slugs and no `reason`. `merged` SHALL be used only when two or more mappings share the same `to_chapter_slug`. `split` SHALL be used only when two or more share the same `from_chapter_slug`. `carried` SHALL be one to one.

#### Scenario: Two CAP25 chapters into one

- **WHEN** CAP25 `chapter-15-agriculture` and `chapter-17-the-marine-environment` both map to CAP26/27 `chapter-9-agriculture-and-the-marine`
- **THEN** both mappings use `merged`, and validation passes

#### Scenario: Carried used for a many-to-one map

- **WHEN** two mappings share a `to_chapter_slug` and one says `carried`
- **THEN** validation fails, naming both mappings

#### Scenario: Dropped with a target or no reason

- **WHEN** a mapping says `dropped` and names a `to_chapter_slug`, or has no `reason`
- **THEN** validation fails, naming the mapping

### Requirement: Dropped reasons are from a closed set

A `dropped` mapping's `reason` SHALL be one of `delivered`, `subsumed`, `deferred`, `discontinued` or `unknown`. Any other value SHALL fail validation. `unknown` is used until a curator records why the chapter was not carried forward; the published row then shows "reason not recorded" on the web.

#### Scenario: Subsumed chapter

- **WHEN** a CAP25 chapter is mapped as `dropped` with `reason: subsumed` and a note
- **THEN** validation passes and `crosswalk.json` carries the reason and note

#### Scenario: Invented reason

- **WHEN** a mapping uses `reason: dropped-forever`
- **THEN** validation fails, naming the mapping and the allowed values

### Requirement: Structural absences are recorded as mapping notes

Absences inside a carried/merged chapter (for example CAP26/27 chapter 9 "Agriculture and the Marine" having no marine subheading) SHALL be recorded in the mapping `note` so the comparison page can show them; the note SHALL NOT invent a dropped chapter.

#### Scenario: Marine subheading absent

- **WHEN** the CAP25 marine chapter is merged into CAP26/27 chapter 9 and that chapter has no marine subheading
- **THEN** the mapping carries a note saying so, and the note appears in `crosswalk.json`

### Requirement: crosswalk.json is published with the newer edition

The newer edition SHALL include `crosswalk.json` in its `bundle.tar.gz` and publish the same bytes loose beside it. Its shape SHALL be `{from_doc, to_doc, contract_version, reviewed_on, mappings:[{from_chapter_slug, from_title, to_chapter_slug, to_title, chapter_key, relation, reason, note}]}`. Titles SHALL be copied from the published `meta.json` at build time, not curated. Mappings SHALL keep curated order.

#### Scenario: CAP26/27 bundle

- **WHEN** the CAP26/27 bundle is built
- **THEN** it holds `crosswalk.json` with `from_doc` `climate-action-plan-2025`, every CAP25 chapter slug at least once, and every CAP26/27 chapter slug at least once, each with `chapter_key`

#### Scenario: A chapter title is corrected later

- **WHEN** a CAP25 chapter's published title changes and its slug does not
- **THEN** the next build's `crosswalk.json` carries the new title with no change to the curated file

#### Scenario: Edition with no crosswalk

- **WHEN** a Plan bundle is built and no crosswalk names it as `to_doc`
- **THEN** its bundle contains no `crosswalk.json`
