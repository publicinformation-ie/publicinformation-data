## Purpose

The published contract of the `public-body-actions` dataset: how a published action is identified, cited and addressed, how actions are assigned to the plan edition that declares them, how an edition's extracted actions are checked against an independent list before they publish, and how a change to that contract is versioned. No spec covers this dataset today; these requirements record the contract as this change leaves it, including the existing behaviour it must preserve.

## Requirements

### Requirement: Action identity is the reference its plan publishes

A published action SHALL be identified by its plan edition together with the action reference that edition itself prints — an ordinal such as `12` for a plan that numbers its actions, or a code such as `EL/23/1` or `EL/23/6/A` for a plan that codes them. `action_number` SHALL carry that reference as text, exactly as printed apart from whitespace normalisation. A row whose reference cannot be read confidently SHALL be excluded and logged, never given a synthetic or positional number.

#### Scenario: Coded plan reference

- **WHEN** a Climate Action Plan annex prints an action as `EL/23/1`
- **THEN** the published action has `action_number` `"EL/23/1"` and `action_id` `<plan_slug>#EL/23/1`

#### Scenario: Ordinal plan reference

- **WHEN** a plan prints an action as `12.`
- **THEN** the published action has `action_number` `"12"`, and its `action_id` is unchanged from the previous release

#### Scenario: Unreadable reference

- **WHEN** an action row carries no reference that can be read confidently
- **THEN** the row is excluded, an error names the document, page and raw cell text, and no number is invented for it

### Requirement: Printed flags are separated from identity and preserved

A reference printed with recognised flag suffixes SHALL be identified without them. The recognised flags are `*` and `(NR)` (non_reportable), `**` (duplicate), and `(TF)` or a bare `TF` after a space (taskforce), in any combination and order; spaces around the `/` separators are removed from the canonical identity. Every published action SHALL carry `action_reference_printed` (the reference as printed, whitespace-normalised) and `action_flags`, a list drawn from the closed set `non_reportable`, `duplicate`, `taskforce`. An unrecognised suffix SHALL NOT be stripped. Recognising a new flag is a reviewed change to this requirement.

#### Scenario: Flagged reference

- **WHEN** an annex prints `TR/23/46(TF)` or `TR/24/4 (TF)`
- **THEN** the action is identified as `TR/23/46` (or `TR/24/4`), `action_reference_printed` is `TR/23/46(TF)` (or `TR/24/4 (TF)`), and `action_flags` is `[taskforce]`

#### Scenario: Combined flags

- **WHEN** an annex prints `RE/23/2*` or `TR/23/26**(TF)`
- **THEN** the actions are identified as `RE/23/2` with `action_flags` `[non_reportable]` and `TR/23/26` with `action_flags` `[duplicate, taskforce]`

#### Scenario: Unflagged reference

- **WHEN** an action's reference carries no flag, including every ordinal reference
- **THEN** its `action_flags` is empty

#### Scenario: Same action printed both ways

- **WHEN** one source prints `TR/23/46(TF)` and another prints `TR/23/46`, or the CAP 2024 Plan prints `TR/24/17 TF` and the annex prints `TR/24/17 (TF)`
- **THEN** both resolve to the single actions `TR/23/46` and `TR/24/17`, and both printed forms appear in `id_variants` for the action in `actions.json`

#### Scenario: Bare TF and NR flags

- **WHEN** the CAP 2024 Plan prints `TR/24/8 (TF)` and `TR/24/23 (NR)`
- **THEN** their canonical references are `TR/24/8` with `[taskforce]` and `TR/24/23` with `[non_reportable]`, and their `action_reference_printed` values keep the printed forms

#### Scenario: Unrecognised suffix

- **WHEN** a reference carries a parenthesised suffix other than a recognised flag, such as `EL/23/4(X)`
- **THEN** it is not stripped, and the row is excluded and logged with the raw reference

### Requirement: Published identity is permanent

Once published, an action's `action_id` and URI SHALL NOT change on re-extraction or republication. A change to how identity is represented SHALL be published as a contract change at the version severity it warrants.

#### Scenario: Re-extraction keeps identity

- **WHEN** the corpus is re-extracted and republished with no change to the source documents
- **THEN** every previously published action keeps its `action_id` and URI

### Requirement: Action URIs are derived from the printed reference

An action's URI SHALL be `{base}/action/{plan_slug}/{reference}`, where each `/` in a coded reference is kept as a path separator, so a sub-action's URI sits beneath its parent's. A reference SHALL contain only ASCII letters, digits and `/`, with no empty segment; a reference outside that set SHALL be excluded and logged rather than escaped or rewritten.

#### Scenario: Coded reference URI

- **WHEN** action `EL/23/6/A` of `climate-action-plan-2023-annex-of-actions` is published
- **THEN** its URI ends `/action/climate-action-plan-2023-annex-of-actions/EL/23/6/A`

#### Scenario: Existing URIs unchanged

- **WHEN** the dataset is republished under this contract
- **THEN** every action URI published by the previous release is unchanged byte for byte

#### Scenario: Reference outside the permitted characters

- **WHEN** a reference contains a character other than an ASCII letter, a digit or `/`
- **THEN** the action is excluded and an error records the raw reference

### Requirement: Sub-actions are actions in their own right

A sub-action (a reference ending in a letter, as its own segment or attached to the final number) SHALL be published as its own action, distinct from its parent and any sibling letter. Attached and slashed spellings of one sub-action SHALL resolve to one action, with the identity taken from the form the edition's action source declares (`EL/23/10/A`, not `EL/23/10A`) and both spellings recorded as variants. Its parent is the reference with that letter removed. Where the parent is a published action of the same edition, the dataset SHALL record a `part_of` relationship from sub-action to parent; otherwise the sub-action publishes without one.

#### Scenario: Parent published

- **WHEN** both `EL/23/6` and `EL/23/6/A` are published actions of one edition
- **THEN** a `part_of` relationship links `…#EL/23/6/A` to `…#EL/23/6`

#### Scenario: Letter attached to the number

- **WHEN** CAP 2023's action source prints `EL/23/10/A` and a progress-report annex prints `EL/23/10A`
- **THEN** the action is `…#EL/23/10/A`, the observation joins it, `id_variants` lists both spellings, and a `part_of` relationship links it to `…#EL/23/10`

#### Scenario: Distinct lettered actions

- **WHEN** CAP 2023 prints `CP/23/4`, `CP/23/4/A` and `CP/23/4/B`
- **THEN** three actions publish with those distinct identities and no action overwrites another

#### Scenario: Parent not published

- **WHEN** `EL/23/6/A` is published and `EL/23/6` is not
- **THEN** `EL/23/6/A` is published and no `part_of` relationship is emitted for it

### Requirement: Actions belong to the edition that declares them

A row whose code year (its delivery year) is earlier than the edition's year is a legacy reprint, and SHALL be excluded from that edition and logged. Any other row SHALL be published under the edition that prints it. Where two editions print the same reference as their own, both SHALL publish it, linked by `carried_forward_to` from the earlier to the later.

#### Scenario: Legacy row in a later annex

- **WHEN** the 2025 annex reprints action `EL/23/1`
- **THEN** no 2025 action is published for that row, and the exclusion is logged with the document, page and reference

#### Scenario: Forward-year action in an earlier plan

- **WHEN** the 2023 annex prints `RE/24/1` as one of its actions
- **THEN** it is published as an action of the 2023 edition

#### Scenario: Same reference printed by two editions

- **WHEN** both the 2023 and the 2025 annex print `LU/25/1`
- **THEN** both editions publish it, and a `carried_forward_to` relationship links the 2023 action to the 2025 action

### Requirement: References to unpublished editions stay unresolved

A relationship whose target is an action of a plan edition not in the dataset SHALL keep a null `to_action_id`. It SHALL NOT be resolved by matching its number or code against an action of a different edition.

#### Scenario: Earlier Climate Action Plan cited by number

- **WHEN** a transport plan cites "CAP action 268" (a Climate Action Plan 2021 number) and only the CAP23–CAP25 editions are published
- **THEN** the relationship keeps `to_plan_hint` `CAP` and a null `to_action_id`

### Requirement: Source misprints are corrected only by curated, evidenced declarations

A misprinted reference MAY be corrected only by a correction declared on the document's entry, citing page, printed reference, opening words of the row's text, corrected reference and evidence. It SHALL apply only to the one row matching both printed reference and opening words; zero or several matches SHALL be fatal. The corrected reference SHALL be the identity, and `action_reference_printed` SHALL keep the misprint.

#### Scenario: Misprinted duplicate reference

- **WHEN** the 2023 annex prints `BE/23/36` on page 57 for the action the XLSX lists as `BE/23/38`, and a correction is declared
- **THEN** the action publishes as `BE/23/38` with `action_reference_printed` `BE/23/36`

#### Scenario: Stale correction

- **WHEN** no row on a declared correction's page matches both its printed reference and its opening words (for example, a reissued PDF has fixed the misprint, so only the genuine row with that reference remains)
- **THEN** extraction fails, naming the document and the correction, and no row is renamed

### Requirement: A "same as parent" action cell inherits the parent's text

An action row whose action text is printed as "-" SHALL publish the action text of its parent row in the same table. A "-" row with no parent row SHALL be excluded and logged.

#### Scenario: Sub-action printed with "-"

- **WHEN** `EL/23/6/A` prints "-" as its action text beneath `EL/23/6`
- **THEN** `EL/23/6/A` publishes with the action text of `EL/23/6`

### Requirement: The deadline label is what the plan prints

An action's `original_deadline_label` SHALL be its Timeline text as printed, whitespace-normalised, and SHALL be null when the plan prints no deadline for it ("-" or an empty cell). A label that can't be parsed into a date SHALL still publish, with a null precision and date.

#### Scenario: Recurring deadline

- **WHEN** an action's Timeline cell prints "Q1 and Q3"
- **THEN** its `original_deadline_label` is "Q1 and Q3" and its deadline precision is null

#### Scenario: No deadline printed

- **WHEN** a headline action's Timeline cell prints "-" and its sub-actions carry dates
- **THEN** its `original_deadline_label` is null, and it doesn't inherit a sub-action's or parent's deadline

### Requirement: Extracted actions are reconciled before they publish

Before a plan edition's actions first publish, they SHALL be reconciled against an independent list of that edition's actions published by the State, where one exists, by reference and by text. Every reference on the independent list SHALL resolve to an extracted action, and every text mismatch SHALL be either fixed or recorded with its reason. The edition's action count SHALL be pinned on its curated entry, and publication SHALL fail when the extracted count differs from the pin.

#### Scenario: Independent list names an action that was not extracted

- **WHEN** the independent list carries reference `MA/23/5` and no extracted action has it
- **THEN** reconciliation reports the missing reference and the edition does not publish until it is resolved

#### Scenario: Extracted action absent from a partial list

- **WHEN** the independent list covers only some of the edition's actions (for example, those due in one year)
- **THEN** extracted actions absent from it are reported for review but do not block publication

#### Scenario: Count drift

- **WHEN** an edition's extracted action count differs from its pinned count
- **THEN** publication fails, naming the edition, the expected count and the actual count

### Requirement: Existing editions are unaffected

Adding a plan chapter action source SHALL NOT change the actions, status observations or relationships already published for any other edition, apart from the representation changes recorded in this contract: `action_number` becoming text, the addition of `action_reference_printed` and `action_flags`, the addition of `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector` and `recurring`, the correction of quarter-code deadlines such as "Q 4 2024", the recovery of status observations whose attached sub-action spelling now resolves (`EL/23/10/A`, `EL/23/10/B`), and the replacement of incorrect same-reference automatic `carried_forward_to` edges with `shares_reference_with` edges (listed in the changelog).

#### Scenario: Transport editions after the CAP editions are added

- **WHEN** the dataset is republished with the CAP23–CAP25 editions added
- **THEN** every transport action, observation and relationship row is identical to the previous release, except that `action_number` is text and each action gains `action_reference_printed` (equal to its `action_number` for ordinal plans) and an empty `action_flags`

#### Scenario: Existing rows after chapter actions are added

- **WHEN** the dataset is republished with the CAP25 Plan's chapter actions and the CAP26/27 actions added
- **THEN** every row published by the previous release is present with the same values in every existing column, and only gains the six new columns

### Requirement: Breaking contract changes are versioned and staged

A change that alters the type or meaning of a published field SHALL be published as a new MAJOR version in its own versioned directory, with the `latest` mirror, the catalog's `owl:versionInfo` and the changelog updated together. The `latest` mirror SHALL NOT move to a new MAJOR version until known consumers of `latest` accept it.

#### Scenario: `action_number` becomes text

- **WHEN** `action_number` changes from integer to text
- **THEN** the dataset publishes as 3.0.0 under its own versioned directory, with a changelog entry that names the change

#### Scenario: Consumer not yet compatible

- **WHEN** a known consumer of `latest` still requires an integer `action_number`
- **THEN** `latest` stays on the previous MAJOR version

### Requirement: Interim milestones are published one per record
The dataset SHALL publish each action's interim milestones as separate records, in the order the plan prints them, each with a 1-based ordinal and an identifier derived from the action and ordinal.

#### Scenario: Two dated milestones
- **GIVEN** SMP 2026–2030 action 4 prints `Q1 2029 – Convene working group to review contract. Q3 2030 – Secure Ministerial sign-off on new contract…`
- **WHEN** the dataset is published
- **THEN** the milestone table holds two records for that action, ordinals 1 and 2, with due labels `Q1 2029` and `Q3 2030`

#### Scenario: Action with no milestone text
- **GIVEN** an action whose milestone cell is empty
- **WHEN** the dataset is published
- **THEN** no milestone record exists for that action

### Requirement: A milestone carries a due date only when the plan states one
A milestone record SHALL carry a due date range and precision only when its text opens with a date the plan printed; otherwise the date fields SHALL be empty. A date SHALL NOT be inferred from surrounding prose or from the action's deadline.

#### Scenario: Quarter and year markers
- **WHEN** a milestone opens with `Q1 2029 –` or `2023:`
- **THEN** its range is `2029-01-01`..`2029-03-31` (quarter) or `2023-01-01`..`2023-12-31` (year)

#### Scenario: Undated milestone
- **GIVEN** a milestone cell with no dated marker, such as `Convene Quarterly Monitoring meetings…`
- **WHEN** the dataset is published
- **THEN** one record exists with empty due label, range and precision

#### Scenario: Year range inside prose
- **GIVEN** the text `2024: Existing IMMAC reviewed. 2025: IMMAC 2025-2030 agreed.`
- **WHEN** it is split
- **THEN** exactly two milestones result and `2025-2030` is not treated as a date marker

#### Scenario: Date mentioned in prose
- **GIVEN** the text `Deliver the report by Q4 2030.`
- **WHEN** it is split
- **THEN** one undated milestone holds the whole text

### Requirement: Milestone records are a lossless split of the raw prose
The milestone records of an action SHALL together contain all of that action's `original_deadline_milestones` text, which remains published unchanged on the action. An action whose text cannot be split without loss SHALL fall back to one undated record holding the whole text and be logged.

#### Scenario: Round trip
- **WHEN** an action's milestone texts are rejoined with their markers
- **THEN** the result equals the whitespace-normalised `original_deadline_milestones`

#### Scenario: Existing tables unchanged
- **WHEN** the milestone table is introduced
- **THEN** `actions.csv`, `action-status-observations.csv` and `action-relationships.csv` have the same content as in the previous release

### Requirement: Milestone records reference published actions
Every milestone record SHALL reference an action present in the same release, its identifier SHALL be unique, ordinals SHALL be contiguous from 1 within an action, and a due range SHALL start on or before it ends. A release violating any of these SHALL NOT be written.

#### Scenario: Orphan milestone
- **GIVEN** a milestone whose `action_id` is not in the action table
- **WHEN** publication runs
- **THEN** it fails with the violation and writes nothing

#### Scenario: Repeated date in one action
- **GIVEN** an action with two milestones both due `Q3 2027`
- **WHEN** publication runs
- **THEN** both are accepted, distinguished by ordinal

### Requirement: The milestone table is described in every published schema surface
The milestone table SHALL be declared in the CSVW metadata (with a foreign key to actions), the JSON Schema, the JSON-LD (as a `milestones` array on each action) and the DCAT distribution list.

#### Scenario: Schema surfaces agree
- **WHEN** the release is validated
- **THEN** the CSVW, JSON Schema and DCAT entries each name `action-milestones.csv` and its eight columns

### Requirement: An edition's action is published once, under its anchor

When a Plan names an anchor, a reference that the anchor declares SHALL be published only under the anchor's slug. The Plan SHALL publish only the references its anchor does not declare. Published identities SHALL NOT move when an anchor is added later. A later document of the same edition that prints an already-published reference SHALL NOT republish it.

#### Scenario: Reference in both plan and annex

- **WHEN** the CAP25 Plan and the CAP25 annex both print `AG/25/1`
- **THEN** the release has `climate-action-plan-2025-annex-of-actions#AG/25/1` and no `climate-action-plan-2025#AG/25/1`

#### Scenario: Reference only in the plan

- **WHEN** the CAP25 Plan prints `AG/25/6` and the annex does not
- **THEN** the release has `climate-action-plan-2025#AG/25/6`

#### Scenario: Annex published after the plan

- **WHEN** a CAP26/27 annex is later curated and prints `EL/26/1`
- **THEN** `climate-action-plan-2026-2027#EL/26/1` keeps its identity and URI, and no annex action is published for `EL/26/1`

#### Scenario: Count pins

- **WHEN** the CAP25 Plan is published with `expected_action_count: 85`
- **THEN** publication fails if the Plan publishes any other number of actions

### Requirement: Annex membership is published on every action

Every action SHALL carry `in_annex` (true, false or empty) and `in_annex_source` (`annex-document`, `bold-marker` or `not-applicable`). An annex's own actions SHALL be true from `annex-document`. A Plan action with a published anchor SHALL use anchor membership. A Plan action without one SHALL use its declared marker. An action of a plan with no annex concept SHALL be empty with `not-applicable`.

#### Scenario: CAP26/27 bold marker

- **WHEN** CAP26/27 publishes before its annex
- **THEN** 103 actions have `in_annex` true and 4 have false, all with `in_annex_source` `bold-marker`

#### Scenario: CAP25 plan-only action

- **WHEN** `climate-action-plan-2025#AG/25/6` is published
- **THEN** it has `in_annex` false and `in_annex_source` `annex-document`

#### Scenario: Transport plan action

- **WHEN** a Sustainable Mobility Policy action is published
- **THEN** its `in_annex` is empty and its `in_annex_source` is `not-applicable`

#### Scenario: Marker value unavailable

- **WHEN** a Plan without an anchor has no usable marker declaration
- **THEN** its actions have an empty `in_annex` and `in_annex_source` `bold-marker`, and an error names the document

### Requirement: Marker and annex disagreements are surfaced

Where a Plan has both a published anchor and a declared marker, every row SHALL be checked. A row the marker flags but the anchor lacks, or the reverse, SHALL be logged as a non-blocking `AnnexMembershipDisagreement` naming the reference. Membership in the anchor SHALL still decide `in_annex`.

#### Scenario: CAP25 cross-check

- **WHEN** the CAP25 Plan is published with its anchor and `annex_marker_font: Lato-Heavy`
- **THEN** zero disagreements are logged

#### Scenario: CAP26/27 annex arrives

- **WHEN** a CAP26/27 annex is curated as the Plan's anchor and omits a reference the bold marker flagged
- **THEN** that action's `in_annex` becomes false with source `annex-document`, and the disagreement is logged

### Requirement: Chapter placement is published on every action

Every action SHALL carry `chapter_slug` and `section_slug` of the section of its own source document's bundle that prints it, by the placement rule of `bundle-action-files`. Both SHALL be empty when the document has no published bundle or the placement cannot be decided.

#### Scenario: CAP25 plan-only action

- **WHEN** `climate-action-plan-2025#AG/25/6` is published
- **THEN** its `chapter_slug` is `chapter-15-agriculture`

### Requirement: Additive changes are a minor release

A change that only adds columns, rows or tables, and leaves every existing field's type and meaning unchanged, SHALL be published as a new MINOR version in its own versioned directory. The `latest` mirror, the catalog's `owl:versionInfo`, the changelog, the CSVW metadata and the JSON Schema SHALL be updated together.

#### Scenario: New columns and editions

- **WHEN** this change is published after 3.3.0
- **THEN** the dataset publishes as 3.4.0, `latest` mirrors it, and the changelog names the new columns and the new action sources (`climate-action-plan-2025` 85, `climate-action-plan-2024` 109, `climate-action-plan-2026-2027` 107)

### Requirement: Same printed references do not create lineage

A printed reference reused in two editions SHALL NOT automatically become a lineage edge. It SHALL create a reference-family `shares_reference_with` edge so the collision is listed, and lineage (`supersedes`, `renumbered_as`, `split_into`, `merged_into`, `carried_forward_to`) SHALL come only from the curated `action_relationships.yml`. Existing rule-based edges that join unrelated actions sharing a reference SHALL be replaced, with each correction named in the changelog.

#### Scenario: Colliding printed reference

- **WHEN** CAP 2024 and CAP 2025 both print `AD/25/1` for different actions
- **THEN** the release has a `shares_reference_with` edge between them and no lineage edge

#### Scenario: Curated lineage with evidence

- **WHEN** `action_relationships.yml` records one lineage edge with evidence
- **THEN** that edge is published, and the six incorrect automatic edges are replaced as listed in the changelog

### Requirement: Delivery-step redirects are published as reference edges

Where a plan row's delivery-steps cell explicitly says the action is reported under or delivered through one or more printed action references, the dataset SHALL record a `reported_under` relationship (family `reference`, never lineage) from the redirecting action to each named target action in the same edition. A named target that resolves to no published action SHALL NOT be guessed: the action id, target reference, page and verbatim text SHALL be logged as `RedirectTargetUnresolved`, and no edge published. Progress-report prose SHALL NOT produce these edges.

#### Scenario: Delivery step names target actions

- **WHEN** a CAP 2023 annex row's "Steps necessary for delivery" states "Action will be reported under BE/23/18"
- **THEN** a reference-family `reported_under` edge links the row to `BE/23/18`, with the verbatim phrase as evidence

#### Scenario: Delivery step list of targets

- **WHEN** a CAP 2023 annex row's delivery-steps cell states "Action will be delivered through BE/23/3, BE/23/5 and BE/23/12 and BE/23/13"
- **THEN** four `reported_under` edges link the row to those four published actions, each carrying the verbatim phrase as evidence

#### Scenario: Unresolved redirect target

- **WHEN** a delivery-steps phrase names a printed action reference that resolves to no published action
- **THEN** `RedirectTargetUnresolved` is logged with the action id, target reference, page and verbatim text, and no edge is published

### Requirement: Quarter-code deadlines are normalised and recurring schedules marked

Spaced quarter codes such as "Q 4 2024" SHALL be parsed as the stated quarter, not the whole year. Multi-quarter codes such as "Q1 and Q3" and annual schedules such as "Q2 and Q4 Annually" SHALL be parsed as recurring schedules (precision `annual`, no date bounds) and marked `recurring: true`. Where two editions state different due dates for the same action, the disagreement SHALL be surfaced, not silently resolved.

#### Scenario: Spaced quarter code

- **WHEN** a table prints "Q 4 2024"
- **THEN** `original_deadline_end` is quarter 4 of 2024, and `original_deadline_raw` keeps the printed text

#### Scenario: Quarter schedule recurring

- **WHEN** a table prints "Q1 and Q3" or "Q2 and Q4 Annually"
- **THEN** the deadline has precision `annual` with no start or end, and `recurring` is true

#### Scenario: Cross-edition due disagreement

- **WHEN** the CAP24 annex prints "Q3 2024" and the CAP25 annex reprint prints "Q2 2024" for `EL/24/3`
- **THEN** both values are kept (original on the action, stated on the reprint observation) and the disagreement is listed in the release check output

### Requirement: Sector codes and recurring schedules are published on every action

Every action SHALL carry `sector` (a code from `cap-sector-taxonomy`, or empty when unmapped) and `recurring` (true or false). `recurring` SHALL be true only for a repeating schedule. Distinct printed spellings of an action's reference are published in the `id_variants` of its row in a published document's `actions.json` (`bundle-action-files`).

#### Scenario: Sector code populated

- **WHEN** CAP 2025 action `AG/25/6` is published
- **THEN** its `sector` equals the CAP agriculture sector code from `cap-sectors`

#### Scenario: Unmapped prefix

- **WHEN** a CAP action's prefix is absent from the vocabulary for its edition
- **THEN** its `sector` is empty and an error names the document and reference

#### Scenario: Recurring schedule marked

- **WHEN** a CAP action's deadline is printed "Q2 and Q4 Annually"
- **THEN** its `recurring` is true
