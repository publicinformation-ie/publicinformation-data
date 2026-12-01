# Spec Delta

## ADDED Requirements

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
