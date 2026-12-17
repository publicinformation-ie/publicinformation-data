# FOI known-issue type

This vocabulary holds 4 terms. It is generated from `reference/semantics/schemes/foi-known-issue.yml` and is not edited by hand.

The `issue_type` values in the `known_issues` entries of published FOI disclosure rows. Each entry is an extraction-confidence signal recorded where the pipeline could not map a cell to a canonical value or date; an empty list means none were flagged, not that the row is verified. The published schema declares `known_issues` as strings while the per-body files hold {field, issue_type, raw_value} objects; that mismatch is documented in the bindings and is not fixed here.

- Version: 1.0.0 (active); steward: PublicInformation.ie
- Namespace: `https://data.publicinformation.ie/ns/foi-known-issue#`
- JSON: [foi-known-issue.json](foi-known-issue.json)
- CSV: [foi-known-issue.csv](foi-known-issue.csv) (CSVW metadata: [foi-known-issue.csv-metadata.json](foi-known-issue.csv-metadata.json))
- SKOS Turtle: [foi-known-issue.ttl](foi-known-issue.ttl)
- Resolver page: [/ns/foi-known-issue/](https://data.publicinformation.ie/ns/foi-known-issue)

A term URI has the form `https://data.publicinformation.ie/ns/foi-known-issue#<notation>`, for example `https://data.publicinformation.ie/ns/foi-known-issue#UnrecognizedRequesterType`.

## `UnrecognizedRequesterType`: Unrecognized requester type

The requester cell held text that the pipeline's requester-type map does not recognise; the raw text is kept in the entry's raw_value and also stays in `requester_type`, which then holds a value that is not a canonical requester type.

Scope: Occurs on the field requester_type.

## `UnrecognizedDecisionStatus`: Unrecognized decision status

The decision cell held text that the pipeline's status map does not recognise; the raw text is kept in the entry's raw_value and also stays in `decision_status`, which then holds a value that is not a canonical decision status.

Scope: Occurs on the field decision_status.

## `UnparseableDate`: Unparseable date

A date cell held a value with digits that the pipeline could not parse as a date; the date field is left blank and the raw text is kept in raw_value.

Scope: Occurs on the fields date_received and decision_date.

## `TextInDateColumn`: Text in date column

A date cell held text with no digits, such as a header fragment or a description, which cannot be a date; the date field is left blank and the raw text is kept in raw_value.

Scope: Occurs on the fields date_received and decision_date.
