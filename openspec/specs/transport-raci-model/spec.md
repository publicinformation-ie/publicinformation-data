# transport-raci-model Specification

## Purpose
Holds the single canonical representation of who does what in local transport. Each axis of the RACI matrix is its own committed master table, and a sparse matrix records only assessed facts, so that every published view is derived from one source.

## Requirements

### Requirement: Each axis is a separate master table

The master SHALL hold stages, L4 groupings, activities, activity–grouping links, activity–COFOG links, activity–stage links, parties, variants, evidence levels, boundary rules, sources and jurisdictions as separate committed CSV tables under `reference/transport-raci/`. Each table SHALL have a unique key, and no axis's attributes SHALL be repeated in another table.

#### Scenario: Axis tables exist with unique keys

- **WHEN** the master is loaded
- **THEN** every axis table is present and no key repeats within its table

#### Scenario: Duplicate key fails

- **WHEN** `activities.csv` contains `RT-09` twice
- **THEN** validation fails and names the table and key

### Requirement: The sparse matrix holds only assessed facts

Assignments SHALL be stored only for assessed activity × stage × variant combinations, scoped to one jurisdiction. Roles SHALL be stored one per line as (assignment, role, party, qualifier), with role one of R, A, C or I. Sources SHALL be stored one per line as (assignment, source). The master SHALL NOT store "Not assessed" lines or the full row register.

#### Scenario: Unassessed row has no assignment

- **WHEN** `RT-01.S1` has not been assessed
- **THEN** no assignment line exists for it in the master

#### Scenario: Multi-party role cell becomes several lines

- **WHEN** an assessed assignment has two Consulted parties
- **THEN** the master holds two role lines with role `C`, one per party

### Requirement: The row register is generated from activity stages

The full set of RACI rows SHALL be generated as the activity–stage links. Each row ID SHALL be `<activity_id>.<stage_id>`. Retired and placeholder activities SHALL have no stages.

#### Scenario: Register matches the handoff

- **WHEN** the rows are generated from the migrated master
- **THEN** there are 613 rows and their IDs equal the handoff register's Section 7 row IDs

#### Scenario: Retired activity has no rows

- **WHEN** rows are generated
- **THEN** `RT-30`, `RT-31`, `RL-06`, `AT-05`, `OT-01` and `OT-02` produce no rows

### Requirement: COFOG is referenced, never copied

Groupings and activities SHALL reference COFOG 1999 only by code. Every referenced code SHALL exist in `public/vocabularies/cofog-1999.json`, and each link SHALL carry a status of `confirmed` or `candidate`. The master SHALL NOT store COFOG labels or hierarchy.

#### Scenario: Unknown COFOG code fails

- **WHEN** a grouping references `04.5.9`
- **THEN** validation fails and names the grouping

#### Scenario: Candidate placement is kept

- **WHEN** the master is migrated
- **THEN** `X-01` is linked to `03.1.0` with status `candidate`

### Requirement: Every activity has one primary grouping

An activity MAY belong to more than one L4 grouping, but exactly one link SHALL be marked primary.

#### Scenario: Multi-grouping activity

- **WHEN** `X-04` is linked to `X1` and `RT8`
- **THEN** exactly one of the two links is primary and validation passes

#### Scenario: No primary fails

- **WHEN** an active activity has grouping links but none is primary
- **THEN** validation fails and names the activity

### Requirement: Parties are typed and linked to public bodies

Each party SHALL have a kind of `body`, `organ` or `category`. A `body` SHALL carry its `public-bodies` URI where one exists, and that URI SHALL exist in `public/latest/public-bodies/public-bodies.csv`. An `organ` SHALL name its parent party or, for council organs, belong to the assignment's jurisdiction.

A `body` party SHALL be added only when a ruled role line or no-role finding names it, and SHALL carry its `public-bodies` URI when that dataset has an entry. A party SHALL NOT be modelled as a `category` to avoid the accountability rule: a body that must hold the Accountable role SHALL be a `body`.

#### Scenario: Body links to the public-bodies dataset

- **WHEN** party `NTA` is loaded
- **THEN** it has kind `body` and URI `https://data.publicinformation.ie/body/national-transport-authority-nta`

#### Scenario: Unknown body URI fails

- **WHEN** a body party's URI is not in `public-bodies`
- **THEN** validation fails and names the party

#### Scenario: Body without a public-bodies entry

- **WHEN** party `RMO` has no `public-bodies` entry
- **THEN** it is kind `body` with an empty URI and validation passes

#### Scenario: Added body carries its link

- **WHEN** party `IE` is added for a ruled railway line
- **THEN** it is kind `body` with URI `https://data.publicinformation.ie/body/irish-rail-iarnrod-eireann`

### Requirement: Accountability rules are enforced

Each assignment SHALL have at most one Accountable party. It SHALL have none only when its evidence is `unverified` and its note is not empty. No party SHALL be both A and C on one assignment. A `category` party SHALL NOT be Accountable, except `TP` under boundary rule B14.

#### Scenario: Two Accountable parties fail

- **WHEN** an assignment has two `A` role lines
- **THEN** validation fails and names the assignment

#### Scenario: Unverified line without A

- **WHEN** `RT-10.S12` (Royal Canal Greenway variant) has no A, evidence `unverified` and a note
- **THEN** validation passes

#### Scenario: Category Accountable fails

- **WHEN** an assignment has party `DA` as A
- **THEN** validation fails

### Requirement: A party addition re-rules the rows it unblocks

When a body is added to the vocabulary, every row that was recorded `unverified` because that body was missing SHALL be re-ruled. The new ruling SHALL be a concrete role line or a no-role finding, and SHALL record the ruling, the body and its source. A row SHALL NOT be left `unverified` for that reason once the body is in the vocabulary.

#### Scenario: Rows unblocked by a body

- **WHEN** the Commission for Railway Regulation is added as a party
- **THEN** the railway-safety-regulation rows ruled `unverified` for the missing body are re-ruled with a no-role finding naming that body

#### Scenario: A body holding the function is named, not represented

- **WHEN** Drogheda Port Company is added as a party
- **THEN** the commercial-port rows name it as Accountable for the development and operation stages, and the representative-body treatment is withdrawn

#### Scenario: A no-role finding rests on the jurisdiction, not on absence

- **WHEN** the pier and harbour rows are re-ruled
- **THEN** the note states whose statutory harbour limits cover the coast, and the council's own coastal role is published in the harbour-administration activity rather than dropped

### Requirement: References resolve and combinations are unique

Every foreign key in the sparse matrix SHALL resolve to its axis table. Each assignment's (activity, stage) SHALL be an activity–stage link. The pair (activity, stage, variant, jurisdiction) SHALL be unique.

#### Scenario: Assignment on a stage the activity lacks

- **WHEN** an assignment references `RT-19.S7a` and `RT-19` has no `S7a`
- **THEN** validation fails and names the assignment

#### Scenario: Unknown source fails

- **WHEN** an assignment cites `S999`
- **THEN** validation fails

### Requirement: Validation fails closed

A validation failure SHALL stop the build before any output is written, and SHALL report every failing line with its table and key.

#### Scenario: One bad line blocks all output

- **WHEN** one role line references an unknown party
- **THEN** no published file changes, and the error names `assignment_roles.csv` and the line

### Requirement: The handoff migrates deterministically

A one-off migration SHALL read the handoff register and CSV from paths given as arguments and write the master tables and a migration error log. It SHALL map values by exact rules only. Any value it cannot map SHALL be logged and left out, and the migration SHALL NOT guess. Running it twice on the same inputs SHALL produce identical bytes.

A rerun SHALL reproduce the committed master byte for byte, except for the tables the project hand-extends after migration. `parties.csv` is hand-extended: the rerun SHALL preserve every party the handoff supplied, and hand-added parties SHALL survive. The committed party table SHALL remain a superset of the handoff's.

#### Scenario: Unmappable party is logged

- **WHEN** a role cell contains a value that is neither a known party nor covered by a ruling
- **THEN** that role is not written, and the error log records the row ID, column and value

#### Scenario: Not assessed lines produce nothing

- **WHEN** the handoff CSV line has evidence `Not assessed`
- **THEN** no assignment is written for it

#### Scenario: Migration acceptance counts

- **WHEN** the migration runs on the v0.4 register and the v0.1 CSV
- **THEN** 184 distinct rows have assignments, and 224 assessed lines are written or logged

#### Scenario: Rerun reproduces the master

- **WHEN** the migration is rerun against the committed handoff
- **THEN** every committed master file is reproduced byte for byte, except the hand-extended party table

#### Scenario: Hand-added party survives a rerun

- **WHEN** a body party is added by hand and the migration is rerun
- **THEN** the party is still present in the committed table

### Requirement: Human rulings are recorded as data

Rulings on migration errors SHALL be held in a committed `migration_resolutions.csv` with the error key, the ruling, who ruled and the date, plus optional evidence, sources and rationale. The migration SHALL apply rulings it finds and SHALL log any error that has no ruling. A ruling that matches no error SHALL fail the migration.

#### Scenario: Ruling applied

- **WHEN** a resolution maps `GS` on `X-02.S14` to `AGS`
- **THEN** the migrated role line has party `AGS`, and the error is not in the log

#### Scenario: Stale ruling fails

- **WHEN** a resolution's error key matches nothing in the handoff
- **THEN** the migration fails and names the resolution

### Requirement: A ruled role carries its own evidence

A ruling MAY record an `evidence_id`, the sources it relies on and a rationale. A role that a ruling creates SHALL publish that evidence; a role without one SHALL take its assignment line's evidence. The published wide view SHALL mark a role whose evidence differs from its line.

#### Scenario: Ruling on a different basis

- **WHEN** a ruling adds a party on the strength of official guidance to a line whose evidence is the s.149(4) default
- **THEN** the published role line records `source`, its sources are linked to the assignment, and the wide view marks the role with that evidence

#### Scenario: Role inherits the line

- **WHEN** a ruling or handoff role records no evidence of its own
- **THEN** the role publishes the assignment line's evidence, and the wide view does not mark it

### Requirement: Corrections to handoff facts are recorded as data

A fact in the handoff that is wrong (as distinct from prose that cites an internal reference) SHALL be corrected through a committed `corrections.csv` that names the table, key, field, the exact original text, the corrected value, evidence, sources, rationale, who ruled and the date. The correction SHALL fail the migration when the original no longer matches, the record does not exist, or the field is not correctable. Every correction SHALL be listed in the published README with its reason.

#### Scenario: Correction is applied and published

- **WHEN** a correction changes an assignment line's role from C to R with statute evidence
- **THEN** the published role line reads R, and the README lists the correction with its reason and sources

#### Scenario: Stale correction fails

- **WHEN** the source text a correction names has changed
- **THEN** the migration fails and names the correction

### Requirement: Reviewed ambiguities are recorded as decisions

A logged ambiguity that is not a role (a proposed variant merge, an ambiguous grouping) SHALL be resolved through a committed `review_decisions.csv` recording the error key, the decision, a reason, who ruled and the date. The migration SHALL remove a decided item from the error log and keep the decision. A decision on an error key that no longer exists SHALL fail the migration, and a decision SHALL NOT clear a role error.

#### Scenario: Ambiguity kept as it is

- **WHEN** a decision keeps two similar variant labels separate
- **THEN** the error log no longer lists the pair, and the published README lists the decision with its reason

#### Scenario: Decision may not clear a role

- **WHEN** a decision names an unresolved role cell
- **THEN** the migration fails and points to `migration_resolutions.csv`

### Requirement: The master is pinned in tests

Tests SHALL pin the generated row count (613), the count of assessed rows (486) and the count of assessed lines (529 less the lines excluded by recorded rulings), without reading the gitignored handoff.

#### Scenario: Hand edit changes counts

- **WHEN** an assignment is deleted from the master without a matching ruling
- **THEN** the pinned-count test fails

### Requirement: A grouping's COFOG anchor is a class or empty

`groupings.csv` SHALL anchor each grouping at a COFOG **class**, or leave it empty. An anchor at division or group level SHALL fail validation: it cannot carry a level 4 code without colliding with an official one.

#### Scenario: Division anchor is refused

- **WHEN** a grouping's `cofog_class` is `09`, a division
- **THEN** validation fails and names the grouping, because `09` is not a class

#### Scenario: Class anchor passes

- **WHEN** grouping `X6` is anchored at `09.6.0`
- **THEN** validation passes and the anchor's level is `class`

#### Scenario: Empty anchor is permitted

- **WHEN** a grouping has no COFOG anchor
- **THEN** validation passes and the grouping carries `x-none`

### Requirement: Each grouping carries a stable level 4 code

`groupings.csv` SHALL carry an `l4_code` for every grouping. The code SHALL be unique across the table, and a grouping with an anchor SHALL carry a code that begins with that anchor's code. A grouping with no anchor SHALL carry the reserved `x-none`.

A retired grouping SHALL keep its code. A code SHALL NOT be reassigned to a different grouping.

#### Scenario: Code follows the anchor

- **WHEN** grouping `RT1` is read
- **THEN** its `l4_code` begins `04.5.1.`, the code of its COFOG anchor

#### Scenario: Re-anchored grouping takes the new prefix

- **WHEN** grouping `X6`, re-anchored at class `09.6.0`, is read
- **THEN** its `l4_code` is `09.6.0.1`

#### Scenario: Unanchored grouping

- **WHEN** grouping `X7`, which has no COFOG anchor, is read
- **THEN** its `l4_code` is `x-none`

#### Scenario: Duplicate code fails

- **WHEN** two groupings carry `04.5.1.1`
- **THEN** validation fails and names both groupings

#### Scenario: Missing code fails

- **WHEN** an active grouping has an empty `l4_code`
- **THEN** validation fails and names the grouping

#### Scenario: Code inconsistent with the anchor fails

- **WHEN** a grouping anchored at `04.5.2` carries an `l4_code` beginning `04.5.1.`
- **THEN** validation fails and names the grouping

### Requirement: The migration reproduces the level 4 codes

The one-off handoff migration SHALL write the `l4_code` values, and a rerun against the same inputs SHALL reproduce them byte for byte. The migration SHALL NOT leave a code empty for a grouping it writes, and a code it cannot assign SHALL fail the run rather than be guessed.

#### Scenario: Rerun is identical

- **WHEN** the migration is rerun against the committed handoff
- **THEN** `groupings.csv`, including every `l4_code`, is reproduced byte for byte

#### Scenario: Unassignable code fails

- **WHEN** a grouping has no anchor and is not the single unanchored grouping
- **THEN** the migration fails and names it rather than inventing a code

### Requirement: Each stage has one function placement

The master SHALL hold exactly one placement for every stage, naming a status of `confirmed`, `candidate` or `none`. A `confirmed` or `candidate` placement SHALL name a known management function and a source reference. A `none` placement SHALL name neither. A `candidate` or `none` placement SHALL give a reason. A failure SHALL stop the build before anything is written.

#### Scenario: A stage with no placement

- **WHEN** a stage has no placement line, or has two
- **THEN** the build fails and names the stage

#### Scenario: A candidate without a reason

- **WHEN** a `candidate` or `none` line has an empty reason
- **THEN** the build fails and names the stage

### Requirement: Every external term has a crosswalk line

Every term of a covered framework SHALL have at least one crosswalk line. A term with a `none` line SHALL have no other line, and that line SHALL carry a note and no stage. A link SHALL name a known framework, term, stage and comparison value (`same`, `wider`, `narrower`, `overlaps` or `none`). Every framework SHALL have an edition, a URL and a check date.

#### Scenario: A term with no line

- **WHEN** an external term has no crosswalk line
- **THEN** the build fails and names the framework and term

#### Scenario: A link to an unknown stage

- **WHEN** a link names a stage that does not exist
- **THEN** the build fails and names the line
