# Missingness and coverage states

This vocabulary holds 9 terms. It is generated from `reference/semantics/schemes/missingness.yml` and is not edited by hand.

The ways a published value or row can be absent from a PublicInformation.ie dataset. Each state says whether the absence was verified at the source or whether the project could not determine the value. A value in any of these states is not a zero, a "no" or a negative outcome.

- Version: 1.0.0 (active); steward: PublicInformation.ie
- Namespace: `https://data.publicinformation.ie/ns/missingness#`
- JSON: [missingness.json](missingness.json)
- CSV: [missingness.csv](missingness.csv) (CSVW metadata: [missingness.csv-metadata.json](missingness.csv-metadata.json))
- SKOS Turtle: [missingness.ttl](missingness.ttl)
- Resolver page: [/ns/missingness/](https://data.publicinformation.ie/ns/missingness)

A term URI has the form `https://data.publicinformation.ie/ns/missingness#<notation>`, for example `https://data.publicinformation.ie/ns/missingness#not_recorded`.

## `not_recorded`: Not recorded

The source document was checked and does not record this value, for example a council minute that names a motion but not its outcome.

Scope: Exclude from totals and averages; never count as zero, false or a negative outcome. A motion with this status must not be counted as carried or as not carried.

Absence verified: yes

## `not_assessed`: Not assessed

The project has not yet assessed this item, so no judgement exists, for example a transport RACI cell no reviewer has examined.

Scope: Exclude from totals and averages; never count as zero, or read as "no role", "no evidence" or any negative finding. The value may exist once the item is assessed.

Absence verified: no

## `not_stated`: Not stated

The source was checked and does not state this value, for example an SPC agenda that gives no attendance mode.

Scope: Exclude from totals and averages; never count as zero, false or a negative outcome. It differs from not_recorded in that the source gives no value rather than no outcome.

Absence verified: yes

## `unknown`: Unknown

The value is blank and the project could not determine why, or what the value is. Used for a blank field where the dataset documentation does not say the field is inapplicable.

Scope: Exclude from totals and averages; never count as zero, false or a negative outcome. Do not assume the source lacked the value: it may have been lost in extraction or never reported.

Absence verified: no

## `unmatched`: Unmatched

The project's linkage to another record failed, for example a staff-numbers row that could not be matched to a public body. It says the link failed, not that no matching entity exists.

Scope: Exclude from totals and averages computed over the linked attribute; never count as zero, false or "no such body". Counting unmatched rows as absent entities understates coverage.

Absence verified: no

## `withheld`: Withheld

The source withheld the value, or the value in the source was unreadable. The project recorded that this value exists but is not available to it.

Scope: Exclude from totals and averages; never count as zero. Totals that omit withheld values are lower bounds, so state that when reporting them.

Absence verified: yes

## `held`: Held

The project holds the item back from publication pending review, for example a motion or a document that failed a quality or scope check. The source has the item; this dataset does not yet publish it.

Scope: Exclude from totals and averages; never count as zero or as an item that does not exist. Held items are absent from the published rows, so counts omit them until release.

Absence verified: no

## `failed`: Failed

A pipeline step tried to produce this value and failed, so it is empty because of a processing error rather than because of the source.

Scope: Exclude from totals and averages; never count as zero, false or a negative outcome. The value may be recoverable by fixing and re-running the step.

Absence verified: no

## `not_applicable`: Not applicable

The field does not apply to this record, as the dataset documentation states, so no value is expected.

Scope: Exclude from totals and averages of that field; never count as zero or false. Use it only where the documentation says the field does not apply; otherwise use unknown.

Absence verified: yes
