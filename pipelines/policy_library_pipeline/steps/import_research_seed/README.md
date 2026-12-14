# import_research_seed

Reads the committed deep-research bootstrap seed (`research_seed.json`,
`--seed`) and validates it against `research_seed.schema.json` (schema
violations and inconsistent `date_evidence` are process-fatal). Seed rows
become candidates with `source_kind: "research_seed"` and a deterministic
`candidate_id` (hash of normalised URL). This is a one-off bootstrap input,
not a pipeline refresh mechanism; no fetching happens here.

The step carries the enumerated `sources` from its predecessor output
forward so `fetch_listings` can consume them alongside the seed candidates.

- Reads: predecessor output (`--input`), `research_seed.json` (`--seed`).
- Writes `output.json` (`sources`: carried forward; `results`: seed
  candidates), empty `errors.json`, `pipeline-status.json`.
