# policy_library_pipeline

Upstream discovery, mapping and lifecycle-audit pipeline for the Irish
policy-domain library (Part 1). It searches official publication listings,
merges them with a one-off deep-research bootstrap seed, deduplicates
against the existing curatorial inventories, maps candidates to issue
domains, and emits four inventory artefacts. Only `document_candidates` is
a promotion queue for `document_pipeline`; this pipeline never writes to
`documents.yml`.

## Run

Run through the shared runner, from the pipeline directory:

```bash
cd pipelines/policy_library_pipeline
uv run python process.py --force --stop-on-error
```

From the repository root:

```bash
uv run python pipelines/policy_library_pipeline/process.py pipelines/policy_library_pipeline --force --stop-on-error
```

The runner's staleness check compares each step against its single
predecessor, so always pass `--force` after editing the hand-authored
inputs (`sources.json`, `cofog_groups.json`, `domains.json`,
`research_seed.json`) or when the external datasets change.

## Hand-authored inputs

- `sources.json` — official publication listing pages to fetch; schema
  `{"sources": [{"source_id", "public_body_name", "listing_url", "domain_hint"}]}`.
- `cofog_groups.json` — COFOG group skeleton and candidate NACE classes;
  schema `[{"cofog_code", "cofog_title", "candidate_nace_classes", "note"}]`.
- `domains.json` — issue-domain register with owners and motion keywords;
  schema `[{"domain_id", "title", "cofog_codes", "owner_public_body_names", "motion_keywords"}]`.
- `research_seed.json` — bootstrap candidate rows transcribed from the
  deep-research pilot report (created by the pilot task).

The three JSON inputs are committed empty in the skeleton; pilot content
lands in the pilot tasks.

## Outputs

The export step writes four files in `steps/export_inventory/`:

- `domain_register.json` — domains, COFOG codes, owners, motion evidence.
- `policy_candidates.json` — policies found, including non-document ones.
- `document_candidates.json` — Tier 0 promotion queue for
  `document_pipeline` (`match_status: new` only).
- `lifecycle_gaps.json` — sourced, date-bounded negative findings.

Exports and step outputs are local, gitignored artefacts. The repository is
public and the publication decision is post-pilot; a fresh clone must
re-run the pipeline to regenerate them.

## Tiers and promotion gate

- **Tier 0** — catalogue row evidenced by an official listing page (title
  as listed, publisher, URL). Listing evidence is sufficient; undated or
  unstaged items keep explicit nulls.
- **Tier 1** — full document bundle via `document_pipeline`, requiring a
  cover-read title, evidenced `published_date`, and looked-up
  `public_body_id` before entry in `documents.yml`.
- **Tier 2** — Tier 1 plus action/status extraction where already
  applicable.

No candidate enters `documents.yml` without the promotion gate. HTML-only
publications remain Tier 0 link-only rows; there is no HTML ingestion path.
EU material appears only as linkages cited inside Irish documents; no EU
documents are catalogued.
