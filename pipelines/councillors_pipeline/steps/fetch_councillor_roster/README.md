# fetch_councillor_roster

Fetches the index page of https://www.contactyourtd.ie/councillors, then
each council page, then each LEA (local electoral area) page. Emits one raw
record per councillor:

`{authority_slug, public_body_id, council_slug, lea_name, lea_slug,
first_name, last_name, party_code, source_url, council_last_update,
fetched_at}`

**Emails and phone numbers are never stored.** The mail-merge CSV on each
LEA page carries emails; they are discarded while parsing.

Councillor names come from contactyourtd.ie, an independent, manually maintained aggregator that is not an official source. Its list may lag resignations and co-options. Treat each suggestion as a lead to confirm, not as proof.

## Input

`find_local_authorities` output: `results[]` with
`{public_body_id, slug, name}` for the 31 local authorities. Council ->
authority mapping is the committed `council_map.json` in this directory
(contactyourtd council slug -> authority slug).

## Errors (written to `errors.json`, that LEA/council skipped)

| error_type | meaning |
|---|---|
| `PageFetchFailed` | a page could not be fetched (including a bot challenge) |
| `LeaCountMismatch` | CSV rows, cards and the council-page count disagree |
| `CsvCardNameMismatch` | a CSV name differs from the card at the same position |
| `EmptyRoster` | no CSV rows (counts all zero) |
| `NoLeasFound` | council page lists no LEAs |
| `LastUpdateMissing` | no parseable "Last update" date (records still emitted) |
| `PartyCodeMissing` | a card has no party badge (record kept, `party_code: null`) |

Fatal (step exits 1, existing output untouched): `CouncilMapError` (a site
council is missing from `council_map.json`, or an authority has no entry),
`RosterLayoutChanged` (the index page has no council links),
`PageFetchFailed` on the index page itself, a run that produces zero
records, and a scoped run whose council page failed to fetch or lists no
LEAs (the body's previous records are kept rather than replaced by a
partial fetch).

A scoped run (`--public-body <id>`) replaces only that body's records in
the existing output.
