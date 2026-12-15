# canonicalize_roster

Turns `fetch_councillor_roster` raw records into one canonical record per
councillor (design D2 shape): `councillor_id`, `name`, `first_name`,
`last_name`, `authority_slug`, `public_body_id`, `lea_name`, `party_code`,
and a `provenance` block.

Councillor names come from contactyourtd.ie, an independent, manually maintained aggregator that is not an official source. Its list may lag resignations and co-options. Treat each suggestion as a lead to confirm, not as proof.

## IDs

`councillor_id` is `<authority_slug>/` plus a generic slug of the printed
name (de-accented, lowercased, apostrophes dropped, `O`/`Mc`/`Mac`
prefixes rejoined). No nickname table and no typo list are applied, so an
existing ID such as `meath/michael-bray` for printed "Mike Bray" shows up
as a consistency error until a maintainer pins it (below). Roster IDs are
provisional; existing published IDs always win.

## Overrides (`override.json`, committed, never overwritten by a re-run)

```json
{"pin":    [{"authority_slug", "printed_name", "councillor_id", "name", "reason"}],
 "add":    [{"authority_slug", "public_body_id", "first_name", "last_name",
             "lea_name", "party_code", "source_url", "reason"}],
 "remove": [{"authority_slug", "printed_name", "reason"}]}
```

`pin`/`remove` entries may also carry an optional `"lea_name"` to settle
two identically printed names in different LEAs of the same council.
Overrides apply in the order remove, pin, add. Overridden records carry
`"overridden": true` and `"source_method": "manual"`. A pin or remove that
matches no roster record is an `OverrideTargetMissing` error.

## Errors (written to `errors.json`)

| error_type | meaning |
|---|---|
| `DuplicateCouncillorId` | two records produce the same ID; both are dropped until an override settles them |
| `ExistingIdMissing` | an existing ID (current Meath rows of `minutes_pipeline/reference/councillors.csv`, or `spc_pipeline/reference/councillors.json`) whose council is in the roster but which matches no roster ID |
| `ExistingNameDiffers` | same ID, different name |
| `OverrideTargetMissing` | pin/remove `printed_name` not in the roster |

Existing-ID checks only apply to councils present in the roster, so a
scoped run does not report other councils.
