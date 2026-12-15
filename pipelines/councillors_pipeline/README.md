# councillors_pipeline

Builds the list of **current** councillors (elected June 2024, plus
co-options since) for all 31 local authorities. The minutes pipeline uses
this list to settle ambiguous proposer/seconder names; see
`openspec/changes/minutes-councillor-list-resolution/design.md`.

Councillor names come from contactyourtd.ie, an independent, manually maintained aggregator that is not an official source. Its list may lag resignations and co-options. Treat each suggestion as a lead to confirm, not as proof.

This is a **temporary source** pending the maintainer's official
per-council source, which will produce the same record shape with
`provenance.official: true`. Nothing is published to `public/` and there
is no catalogue entry. Earlier terms (before June 2024) are out of scope.
Emails and phone numbers are never stored.

## Steps

| # | Step |
|---:|---|
| 1 | `/pipelines/minutes_pipeline/steps/find_local_authorities` (reused) |
| 2 | `fetch_councillor_roster` — contactyourtd.ie index → council pages → LEA pages |
| 3 | `canonicalize_roster` — IDs, overrides, consistency with existing reference IDs |

No paid steps (no LLM, no Apify).

## Run

```bash
# From the repo root — pass the pipeline dir explicitly:
uv run python pipelines/councillors_pipeline/process.py pipelines/councillors_pipeline --force --stop-on-error
```

A full run makes about 200 requests to contactyourtd.ie (rate-limited by
`lib.http_utils`). `--public-body <id>` re-fetches one council.

## Manual corrections

`steps/canonicalize_roster/override.json` (committed) can pin a
councillor's ID/name, add a councillor the site misses, or remove one it
lists wrongly. Overrides are never overwritten by a re-run; see that
step's README. Council -> authority mapping is
`steps/fetch_councillor_roster/council_map.json`.

## Tests

```bash
uv run pytest pipelines/councillors_pipeline/tests -q
```

Tests run against committed, redacted HTML fixtures; no network is needed.
