## MODIFIED Requirements

### Requirement: Parties link to public bodies and carry plain labels

Each party term SHALL carry a name, a plain label, its kind, and, for bodies with an entry, `skos:exactMatch` to the `public-bodies` URI. Council organs SHALL state that they stand for an organ of the council named by each assignment. A plain label SHALL NOT start with an article and SHALL start with a capital letter, unless it is a proper name whose own form is lowercase.

#### Scenario: Party exact match

- **WHEN** party `TII` is read from the Turtle
- **THEN** it has `skos:exactMatch` `https://data.publicinformation.ie/body/transport-infrastructure-ireland`

#### Scenario: Plain label without article

- **WHEN** party `DoT` is read
- **THEN** its plain label is "Department of Transport"

#### Scenario: Proper name keeps its own form

- **WHEN** party `DAA` is read
- **THEN** its plain label is "daa"

### Requirement: Evidence levels carry plain-words confidence

Each evidence-level term SHALL carry a plain label that starts with a capital letter. The labels are: `statute` "Set by law"; `source` "Stated in official guidance or observed practice"; `default-s149-4` "Assumed by default (an executive function because it is not reserved to elected members)"; `unverified` "Not yet confirmed". The register label of `unverified` SHALL be "Unverified". The vocabulary SHALL also publish `not-assessed` "Not yet assessed", marked as a coverage state that is never stored on an assignment. Term IDs and URIs SHALL stay lowercase.

#### Scenario: Plain label lookup

- **WHEN** a consumer looks up `statute`
- **THEN** the plain label is "Set by law" and the term URI ends `#statute`
