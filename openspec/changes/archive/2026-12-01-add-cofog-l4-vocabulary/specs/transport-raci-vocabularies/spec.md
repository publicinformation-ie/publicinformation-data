# Spec Delta

## MODIFIED Requirements

### Requirement: Activities form one hierarchy under COFOG

`transport-activity` SHALL hold groupings and activities in one scheme. Each activity SHALL be `skos:broader` its primary grouping and `skos:related` any other grouping. Each grouping with a `confirmed` COFOG class SHALL be `skos:broader` that class's `/ns/cofog#<code>` URI. A `candidate` class SHALL be linked with `skos:related` only.

Each grouping SHALL also be `skos:exactMatch` its level 4 extension term, and the extension term SHALL match it back, as the level 4 vocabulary spec requires. The grouping's existing URI SHALL NOT change when the extension is published.

#### Scenario: Confirmed grouping links to COFOG

- **WHEN** grouping `RT3` is read from the Turtle
- **THEN** it is `skos:broader` `https://data.publicinformation.ie/ns/cofog#04.5.1`

#### Scenario: Candidate link is not broader

- **WHEN** grouping `X1` is read from the Turtle
- **THEN** it is `skos:related` `https://data.publicinformation.ie/ns/cofog#03.1.0`, and it has no `skos:broader` to COFOG

#### Scenario: A candidate target is still a class

- **WHEN** grouping `X6` is read from the Turtle
- **THEN** it is `skos:related` `https://data.publicinformation.ie/ns/cofog#09.6.0`, not the division `09`

#### Scenario: Grouping matches its level 4 term

- **WHEN** grouping `RT1` is read from the Turtle
- **THEN** it is `skos:exactMatch` `https://data.publicinformation.ie/ns/cofog-1999-x-transport#04.5.1.1`

#### Scenario: Grouping URIs are unchanged

- **WHEN** the extension is published
- **THEN** every grouping still resolves at `https://data.publicinformation.ie/ns/transport-activity#<grouping_id>`

#### Scenario: No COFOG labels are copied

- **WHEN** the `transport-activity` distributions are read
- **THEN** no official COFOG concept is declared in them, only referenced by URI, and level 4 terms are referenced by `skos:exactMatch` rather than restated
