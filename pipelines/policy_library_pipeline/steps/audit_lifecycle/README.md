# audit_lifecycle

Produces one audit row per domain per `STAGES` entry:

- `present_listing` — at least one non-conflict candidate at that stage.
- `present_verified` — at least one of those candidates has
  `match_status: existing_document` (or a promoted doc exists).
- `not_found` — no candidate, and at least one source for the domain was
  fetched successfully.
- `requires_verification` — no candidate and no successful source (all
  fetches failed, or the domain lists none). A stage is never claimed
  "not found" where nothing could be searched.

`searched_sources` lists source IDs from `fetch_listings` whose fetch
succeeded and whose `domain_hint` matches the domain (or, for sources with
no hint, whose publisher is a domain owner). Failed fetches are excluded.
Conflict candidates are quarantined and never count as present evidence.

The step reads `steps/fetch_listings/output.json` for source fetch
outcomes (fetch statuses are not candidate fields). The hand-authored
audit period date is the run date.

- Reads: predecessor output (`--input`: candidates with `domain_refs`,
  `domain_register`, `motion_clusters`) and `fetch_listings/output.json`.
- Writes `output.json` (`results`, `domain_register`, `motion_clusters`
  carried forward; `lifecycle_audit` rows), `errors.json`
  (`FetchOutputMissing`/`FetchOutputUnreadable` if applicable),
  `pipeline-status.json`.
