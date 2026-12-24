# export_inventory

Builds and writes the policy-library inventory artefacts into the
output directory (default: this step directory):

- `domain_register.json` — domain records with COFOG codes, owner body
  IDs, motion keywords and cluster IDs, plus their expanded
  `motion_clusters`.
- `policy_candidates.json` — distinct policies (grouped by
  `policy_title` slug) drawn from `match_status: "new"` candidates,
  including policies whose only candidates are HTML-only/list-only rows.
  Excluded candidates do not count.
- `document_candidates.json` — Tier 0 promotion queue for
  `document_pipeline`: `match_status: "new"` only, each row tagged
  `evidence_tier: "Tier 0"`. `possible_duplicate`, `existing_document`,
  `existing_policy` and `conflict` rows are excluded, and so is any
  candidate marked `Not OK` / `exclusion` in `review/decisions.json`, or
  tagged by `apply_exclusion_rules` and not marked `OK` by a reviewer. Each
  row carries `review_status` (`accepted`, `needs_change` or `unreviewed`)
  and `review_reason`. Only `accepted` rows are ready for promotion.
- `review_candidates.json` — every `match_status: "new"` candidate, including
  `review_status: "excluded"` rows with their reason. The review page reads
  this file, so an exclusion can be seen and reversed.
- `lifecycle_gaps.json` — audit rows whose status is not
  `present_listing`/`present_verified` (`not_found` and
  `requires_verification`), each carrying `searched_sources` and
  `searched_on`.

`output.json` carries summary counts and per-file record counts. Exports
are local, gitignored artefacts (the repository is public; publication is
a post-pilot decision). This step never writes `documents.yml`; promotion
is a separate gated human action requiring cover-read title, evidenced date
and looked-up `public_body_id`.

- Reads: predecessor output (`--input`: candidates, `domain_register`,
  `motion_clusters`, `lifecycle_audit`).
- Reads: `review/decisions.json` (`--decisions`). A missing or malformed file,
  or an unrecognised decision, stops the step. The runner does not track this
  file, so after changing decisions rerun with
  `--from export_inventory --force`.
- Writes: the five export files under `--output-dir` (default step dir),
  `output.json`, empty `errors.json`, `pipeline-status.json`.
