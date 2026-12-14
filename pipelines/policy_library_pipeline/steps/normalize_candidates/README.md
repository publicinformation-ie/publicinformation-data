# normalize_candidates

Merges candidates that share a normalised-URL `candidate_key` before
deduplication. All contributing `origins` are kept; stated values are never
overwritten by nulls; two different stated values for one field mark the
record `match_status: "conflict"` and add a `CandidateConflict` entry to
`errors.json` (the record stays in output for inspection/counting but is
quarantined from canonical exports). `domain_hint` is additive traversal
metadata, not a bibliographic conflict field: hints from all merged
sources are unioned (string → single-element list) so many-to-many domain
membership survives merging.

Resolves each merged candidate's publisher to `public_body_id` with
`domain_model.resolve_body` (exact normalised name, then fuzzy match at
`MATCH_THRESHOLD`; match kind and score recorded). No match leaves
`public_body_id: null` and logs `UnresolvedPublisher` — never guessed.

Dedupe against existing inventories (in order):

1. Normalised URL equal to a `documents.yml` document ⇒
   `existing_document`, `matched_doc_slug`.
2. Different URL but same normalised title and same `public_body_id` as an
   existing document ⇒ `possible_duplicate`, `matched_doc_slug` (a human
   confirms on promotion; `documents.yml` has no content hash).
3. Normalised title (policy title or listed title) matching an existing
   `input_plans_*.md` policy with the same publisher ⇒ `existing_policy`,
   `matched_policy_id`. Same policy title but a different publisher ⇒
   `conflict` (`PolicyConflict` in `errors.json`).
4. Otherwise `new`.

`summary` records input/merged counts and `by_match_status`.

- Reads: predecessor candidates (`--input`); `documents.yml` via
  `--existing-documents` (default repo `pipelines/document_pipeline/documents.yml`);
  policies via `--existing-policies` (default `policies.load_policies()` over
  the repo's `input_plans_*.md`; a directory or single file can be passed
  for tests); public-bodies candidates via `--candidates` (default
  `pipelines/cso_pipeline/steps/resolve_website_urls/output.json`).
- A malformed existing inventory or duplicate `policy_id` in
  `input_plans_*.md` is process-fatal.
- Writes `output.json` (`summary`, `results`), `errors.json`,
  `pipeline-status.json`.
