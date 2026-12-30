# FOI known-issue type

This vocabulary holds 7 terms. It is generated from `reference/semantics/schemes/foi-known-issue.yml` and is not edited by hand.

The `issue_type` values in the `known_issues` entries of published FOI disclosure rows. Each entry is an extraction-confidence signal recorded where the pipeline could not map a cell to a canonical value or date, or where a wrongly read value is withheld; an empty list means none were flagged, not that the row is verified. The published schema declares `known_issues` as strings while the per-body files hold {field, issue_type, raw_value} objects; that mismatch is documented in the bindings and is not fixed here.

- Version: 1.3.0 (active); steward: PublicInformation.ie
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

## `HtmlDecisionWithheld`: Decision withheld (web page log)

The request was read from a table on a public body's web page, and its decision cell held text that the pipeline's status map does not recognise. The text is not published, because it can name people: `decision_status` is blank and the entry has no raw_value.

Scope: Occurs on the field decision_status, in rows whose file_type is html.

## `CorrectedDecisionStatus`: Corrected decision status

The pipeline's status map read the decision cell wrongly, so `decision_status` was set by hand after a check against the source document; the source's own wording is kept in the entry's raw_value.

Scope: Occurs on the field decision_status.

## `ValueWithheld`: Value withheld

The value published earlier was read wrongly from the source log and is withheld until it is corrected: `request_description` holds a fixed notice instead of the text, other fields are blank, and the entry has no raw_value.

Scope: Occurs on the fields request_description, requester_type and decision_status.

## `UnparseableDate`: Unparseable date

A date cell held a value with digits that the pipeline could not parse as a date; the date field is left blank and the raw text is kept in raw_value.

Scope: Occurs on the fields date_received and decision_date.

## `TextInDateColumn`: Text in date column

A date cell held text with no digits, such as a header fragment or a description, which cannot be a date; the date field is left blank and the raw text is kept in raw_value.

Scope: Occurs on the fields date_received and decision_date.
