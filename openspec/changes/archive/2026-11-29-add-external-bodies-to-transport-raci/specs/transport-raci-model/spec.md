# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: A party addition re-rules the rows it unblocks

When a body is added to the vocabulary, every row that was recorded `unverified` because that body was missing SHALL be re-ruled. The new ruling SHALL be a concrete role line or a no-role finding, and SHALL record the ruling, the body and its source. A row SHALL NOT be left `unverified` for that reason once the body is in the vocabulary.

#### Scenario: Rows unblocked by a body

- **WHEN** the Commission for Railway Regulation is added as a party
- **THEN** the railway-safety-regulation rows ruled `unverified` for the missing body are re-ruled with a no-role finding naming that body
