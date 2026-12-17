# FOI decision status

This vocabulary holds 9 terms. It is generated from `reference/semantics/schemes/foi-decision-status.yml` and is not edited by hand.

The nine canonical outcomes the pipeline assigns to the `decision_status` field of FOI disclosure logs. Each describes a category as public bodies report it, after the pipeline maps their wording to a canonical value; it is not a harmonised legal scale, and bodies differ in what they log under each outcome.

- Version: 1.0.0 (active); steward: PublicInformation.ie
- Namespace: `https://data.publicinformation.ie/ns/foi-decision-status#`
- JSON: [foi-decision-status.json](foi-decision-status.json)
- CSV: [foi-decision-status.csv](foi-decision-status.csv) (CSVW metadata: [foi-decision-status.csv-metadata.json](foi-decision-status.csv-metadata.json))
- SKOS Turtle: [foi-decision-status.ttl](foi-decision-status.ttl)
- Resolver page: [/ns/foi-decision-status/](https://data.publicinformation.ie/ns/foi-decision-status)

A term URI has the form `https://data.publicinformation.ie/ns/foi-decision-status#<notation>`, for example `https://data.publicinformation.ie/ns/foi-decision-status#granted`.

## `granted`: Granted

The body reports that the request was granted in full: the records sought were released.

## `refused`: Refused

The body reports that the request was refused: access to the records was denied, whether on an exemption, because no records exist, or because the request was invalid.

Scope: Bodies log refusals for different reasons under this one label, so a count of Refused does not measure any single ground.

## `part-granted`: Part-Granted

The body reports that the request was granted in part: some records or parts of records were released and others withheld.

## `withdrawn`: Withdrawn

The body reports that the request was withdrawn by the requester, or closed without a decision after the requester did not progress it.

Scope: Some bodies use this label when the request was withdrawn and dealt with outside FOI; the pipeline keeps those spellings under Withdrawn, and Handled outside of FOI is a separate category.

## `handled-outside-of-foi`: Handled outside of FOI

The body reports that the request was dealt with outside the FOI process, for example because the information was provided informally or under another access regime.

## `transferred`: Transferred

The body reports that the request was transferred to another public body, so this body made no decision on it.

## `deemed-refused`: Deemed Refused

The body reports that the request is treated as refused because no decision was given within the statutory time limit, or a required fee was not paid.

Scope: A deemed refusal is a lapse of time, not a decision on the merits; it is counted separately from Refused.

## `personal`: Personal

The body logs the request only as a personal request, for the requester's own records, without a published outcome.

Scope: Not a decision outcome: it records the type of request. The log carries no grant or refusal for these rows.

## `unknown`: Unknown

No final outcome is available in the log: the request is still open, extended, queried, on hold, or the status cell was blank or unusable.

Scope: Unknown is not a refusal and not a grant. Exclude it from outcome rates, as with any missingness state.
