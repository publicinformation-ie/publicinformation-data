# bundle-action-files Specification

## Purpose
Publishes one machine-readable list of the actions a document prints, beside its bundle, so agents and the web site can query action IDs, annex membership, chapters, dates and status without parsing tables.

## Requirements

### Requirement: A document that prints actions publishes actions.json

A published document that is the source of at least one action, or that prints rows joined to another document's actions, SHALL include `actions.json` at the root of its `bundle.tar.gz`, and publish the same bytes loose at `documents/<doc_slug>/actions.json`. Any other document SHALL have neither. A held or failed document has no bundle, so it SHALL have no `actions.json`.

#### Scenario: CAP26/27 plan

- **WHEN** the CAP26/27 bundle is published
- **THEN** its `bundle.tar.gz` contains `actions.json` listing 107 actions, and the loose `documents/climate-action-plan-2026-2027/actions.json` has the same bytes

#### Scenario: Document with no actions

- **WHEN** a progress report is published
- **THEN** its bundle contains no `actions.json`, and the loose URL returns not found

#### Scenario: Held action source

- **WHEN** `climate-action-plan-2023-annex-of-actions` is held
- **THEN** no `actions.json` is published for it, and its 445 actions still publish in the dataset with empty chapter and section slugs

### Requirement: Action files are built before bundles are packed

`actions.json` SHALL be built from the actions pipeline output of the current run, before bundles are packed. Packing SHALL fail when that output was produced from a different action extraction than the current one, rather than pack stale actions.

#### Scenario: Stale actions output

- **WHEN** action extraction has re-run but the actions pipeline has not
- **THEN** building the action files fails with a message to run the actions pipeline first, and no bundle is repacked

### Requirement: toc.json counts come from actions.json

When a document has `actions.json`, each `toc.json` section's `action_count` SHALL be the number of its rows with that section's `chapter_slug` and `section_slug`, joined rows included. Chapter counts SHALL sum their sections; rows with null slugs count in no chapter. `action_count_by_theme` SHALL map sector code (from `cap-sector-taxonomy`) to count for the same rows. Without `actions.json`, both fields SHALL stay null.

#### Scenario: CAP25 agriculture chapter

- **WHEN** the CAP25 Plan's `toc.json` is built
- **THEN** `chapter-15-agriculture` has `action_count` 21: 5 joined annex rows and 16 plan-only rows

#### Scenario: Counts add up

- **WHEN** a document's `toc.json` is built from an `actions.json` with no null slugs
- **THEN** the chapter `action_count` values sum to the number of rows in `actions.json`, and each chapter's `action_count_by_theme` sums to its `action_count`

### Requirement: replaces lists lineage predecessors only

An action's `replaces` SHALL list, in sorted order, the `action_id` of every action with a lineage-family relationship (`renumbered_as`, `supersedes`, `split_into`, `merged_into`, `carried_forward_to`) to it. Reference-family (`shares_reference_with`) and structure-family relationships SHALL NOT appear. With no such relationship it SHALL be an empty list. Lineage SHALL come only from curated edges; automatic same-reference lineage SHALL NOT appear.

#### Scenario: Curated lineage

- **WHEN** `action_relationships.yml` records that `climate-action-plan-2026-2027#EL/26/1` supersedes `climate-action-plan-2025-annex-of-actions#EL/25/2`
- **THEN** the newer action's `actions.json` row has `replaces` `["climate-action-plan-2025-annex-of-actions#EL/25/2"]`

#### Scenario: Shared reference is not lineage

- **WHEN** CAP 2023 and CAP 2025 both print `AD/25/1` as different actions
- **THEN** the edge is `shares_reference_with`, and neither action's `replaces` lists the other

### Requirement: actions.json has a fixed shape

`actions.json` SHALL be `{doc_slug, contract_version, actions:[...]}`. Each action carries `id`, `id_printed`, `id_variants`, `action_id`, `text`, `lead_body`, `support`, `timeline`, `chapter_slug`, `section_slug`, `source_page`, `in_annex`, `in_annex_source`, `sector`, `original_due`, `stated_due`, `due_raw`, `recurring`, `status`, `status_as_of`, `status_source_doc` and `replaces`.

#### Scenario: File carries the fixed field set

- **WHEN** a document with actions publishes `actions.json`
- **THEN** the top level has `doc_slug`, `contract_version` and `actions`, and each action has the listed fields (null where the source has no value)

### Requirement: Action fields have fixed meanings and order

`id` SHALL be canonical with no flags or spaces; `action_id` is the dataset identity; `sector` is a sector code or null; the three status fields are the latest observation or null. Actions SHALL be listed in source page order, then printed order.

#### Scenario: Reference printed with a space

- **WHEN** the plan prints `IN/26/ 1`
- **THEN** the action has `id` `IN/26/1`, `id_printed` `IN/26/1` (the printed cell is whitespace-normalised), `action_id` `climate-action-plan-2026-2027#IN/26/1`, and no duplicate variant is listed

#### Scenario: Printed variant with a flag or letter

- **WHEN** the annex prints `TR/24/17 TF`, `TR/24/17 (TF)` and `CP/23/4/A`
- **THEN** `TR/24/17` has `id` `TR/24/17`, flags recorded, and both printed forms in `id_variants`; `CP/23/4/A` remains its own distinct action with `id` `CP/23/4/A`

#### Scenario: Due dates and recurring

- **WHEN** a row prints "Q 4 2024" or "Q1 and Q3"
- **THEN** it has `due_raw` as printed, a normalised `original_due` (quarter, or no bounds for an annual recurring schedule), `stated_due` when a report states a different date, and `recurring: true` for multi-quarter or annual schedules

#### Scenario: Latest status

- **WHEN** the latest status observation for an action is Delayed as of 2026-07-29 from the legacy progress report
- **THEN** its row has `status: "Delayed"`, `status_as_of: "2026-07-29"`, `status_source_doc: "climate-action-plan-2026-q1-q2-legacy-progress-report"`

#### Scenario: Field absent in the source

- **WHEN** the source table prints no lead body, support or timeline column
- **THEN** those fields are null, never an empty string or a guess

#### Scenario: Consumers ignore unknown fields

- **WHEN** a later minor version adds a field to an action
- **THEN** every field listed here keeps its name and meaning

### Requirement: actions.json agrees with the dataset release

Every `action_id` in an `actions.json` SHALL be an action in the dataset release published in the same run. `text`, `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector`, `original_due` and `recurring` SHALL equal the dataset's values for that action, unless the row is a joined row. A release that breaks this SHALL NOT be written.

#### Scenario: Orphan action_id

- **WHEN** an `actions.json` row names an `action_id` that is not in the release
- **THEN** publication fails, naming the document and the `action_id`, and writes nothing

### Requirement: A plan row already published by its annex is listed as a joined row

When a plan's chapter table prints a reference that its edition's annex publishes, the plan's `actions.json` SHALL list the row with the annex `action_id`, and the plan's own printed `text`, chapter, section and page. `lead_body`, `support` and `timeline` SHALL come from the annex action. The row SHALL NOT create a second dataset action.

#### Scenario: CAP25 plan row in the annex

- **WHEN** chapter 15 of the CAP25 plan prints `AG/25/1`
- **THEN** the CAP25 plan's `actions.json` lists `AG/25/1` with `action_id` `climate-action-plan-2025-annex-of-actions#AG/25/1`, `chapter_slug` `chapter-15-agriculture`, and the annex's lead body and timeline

#### Scenario: Text differs between plan and annex

- **WHEN** a joined row's whitespace-normalised plan text differs from the annex text
- **THEN** both texts stay as printed, and a non-blocking warning names the reference and both texts

### Requirement: Rows are placed in the chapter and section that hold their page

`chapter_slug` and `section_slug` SHALL be the slugs of the one bundle section whose `source_pages` range holds the row's `source_page`. When several sections hold the page, the row SHALL take the one whose text on that page contains the printed reference. When that still leaves zero or several sections, both slugs SHALL be null and an error SHALL be logged.

#### Scenario: Action in a sector chapter

- **WHEN** CAP26/27 prints `TR/26/1` on page 65
- **THEN** its `chapter_slug` is `chapter-6-transport`

#### Scenario: Page shared by two chapters

- **WHEN** a page ends one chapter and starts the next (as page 108 of CAP26/27 does), and an action row is printed on it
- **THEN** the row takes the section whose text on that page contains its reference

#### Scenario: Placement cannot be decided

- **WHEN** no section, or more than one, can be chosen for a row
- **THEN** its slugs are null, and an error names the document, page and reference

### Requirement: actions.json is a minor contract addition

Adding `actions.json` SHALL be published as an additive minor version of the bundle contract (`3.5.0` for this change). The contract SHALL document its URL, shape and the rule that a missing file means the document has no actions.

#### Scenario: Contract version

- **WHEN** `index.json` is written after this change
- **THEN** its `version` has major 3 and is at least `3.5.0`, and the contract's version history names `actions.json`
