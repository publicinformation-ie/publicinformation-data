# enumerate_sources

Validates `sources.json` strictly (missing keys, bad slugs, duplicate
`source_id`, invalid URLs are process-fatal) and resolves each source's
`public_body_name` against the canonical bodies candidates file using
`domain_model.resolve_body` (exact name first, then the repo fuzzy matcher
at its threshold). Unresolved publishers keep `public_body_id: null` and
are recorded in `errors.json` as `UnresolvedPublisher`.

- Reads: `sources.json` (`--sources`); optional bodies candidates file
  (`--candidates`, default `pipelines/cso_pipeline/steps/resolve_website_urls/output.json`).
- Writes `output.json` (`results`: validated source rows plus
  `public_body_id`, `public_body_match`, `match_score`), `errors.json`,
  `pipeline-status.json`.
