# link_motion_topics

Links canonicalised council motions from `minutes_pipeline` to domains by
case-insensitive substring matching of each domain's `motion_keywords`
against `motion_text`. Motions are free text with no topic field, so
keyword matching is the pilot method (no embeddings or LLM); the verified
baseline is 19 glyphosate motions from 10 bodies. Unmatched motions stay
unlinked.

One cluster per (domain, matched keyword) with a match:
`{"cluster_id", "domain_id", "matched_keyword", "motion_ids": [...],
"public_body_ids": [...], "count"}`. A motion matching several keywords of
a domain appears in each matching cluster. Domain `motion_cluster_ids` are
rewritten to the cluster IDs attached to that domain.

Motions coverage is uneven across authorities: a missing cluster can mean
missing minutes, not absence of debate.

If the live motions export is absent or unreadable, the step writes a
`MotionsUnavailable` entry to `errors.json`, emits empty clusters, and
exits 0 — coverage is uneven by design and this must not fail the whole
pipeline.

- Reads: predecessor output (`--input`: normalized candidates and
  `domain_register`), motions file (`--motions`, default
  `pipelines/minutes_pipeline/steps/export_motions/output.json`).
- Writes `output.json` (`results` candidates carried forward,
  `domain_register` with rewritten `motion_cluster_ids`,
  `motion_clusters`), `errors.json`, `pipeline-status.json`.
