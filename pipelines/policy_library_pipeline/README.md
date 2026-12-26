# policy_library_pipeline

Upstream discovery, mapping and lifecycle-audit pipeline for the Irish
policy-domain library (Part 1). It searches official publication listings,
merges them with a one-off deep-research bootstrap seed, deduplicates
against the existing curatorial inventories, maps candidates to issue
domains, links council motions by keyword, audits lifecycle stages with
evidence, and emits five inventory artefacts. Only `document_candidates`
is a promotion queue for `document_pipeline`; this pipeline never writes to
`documents.yml`.

The pilot domain is `pesticides-weed-control` (glyphosate/weedkiller).
The pilot acceptance test is in `pilot/glyphosate-briefing-test.md` and
its defect/error-triage log in `pilot/glyphosate-defects.md`; the
deep-research bootstrap report is at
`reports/Irish policy domains pilot.md` (notes under
`research_notes/Irish policy domains pilot/`).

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
predecessor, so always pass `--force` after editing hand-authored inputs
(`sources.json`, `cofog_groups.json`, `domains.json`, `research_seed.json`)
or when external datasets change. Tests: `uv run pytest
pipelines/policy_library_pipeline/tests -q`.

## Steps

`build_cofog_nace_crosswalk → enumerate_sources → import_research_seed →
fetch_listings → extract_candidates → normalize_candidates →
apply_exclusion_rules → map_domains → link_motion_topics → audit_lifecycle →
export_inventory`

Each step has a `README.md` under `steps/<step>/` describing its reads,
writes and error types. All step outputs (`output.json`, `errors.json`,
`pipeline-status.json`, listing cache) are local and gitignored.

## Inputs

### Hand-authored inputs (committed)

- `sources.json` — official publication listing pages to fetch; schema
  `{"sources": [{"source_id", "public_body_name", "listing_url",
  "domain_hint"}]}`. The 13 pilot owner pages carry `domain_hint: null`
  because they are broad departmental/agency indexes; they count as
  searched sources for a domain through their resolved owner
  `public_body_id`.
- `cofog_groups.json` — COFOG group skeleton and candidate NACE classes;
  schema `[{"cofog_code", "cofog_title", "candidate_nace_classes",
  "note"}]`. Codes/titles are from the published UN COFOG 1999
  classification; candidate NACE classes are hand-authored judgements.
- `domains.json` — issue-domain register with owners and motion keywords;
  schema `[{"domain_id", "title", "cofog_codes",
  "owner_public_body_names", "motion_keywords"}]`. The pilot has all 66
  Table A skeleton domains; verified motion keywords exist for domain 0
  (`glyphosat`, `herbicide`, `weedkiller`, `pesticide`), others empty
  until rollout.
- `research_seed.json` — 29 bootstrap candidate rows transcribed from
  Table B of the deep-research report, validated against
  `research_seed.schema.json`. Every row's `origins[].note` traces to a
  report Table B row. Cross-border All-Ireland Pollinator Plans were
  excluded under the Ireland-only rule. Deep research is a one-off
  bootstrap, not a pipeline step or refresh mechanism.

### External datasets consumed read-only

1. **Public bodies (CSO-derived)**:
   `pipelines/cso_pipeline/steps/resolve_website_urls/output.json` — 883
   NACE-tagged bodies; used for publisher/owner name resolution and the
   COFOG→NACE crosswalk.
2. **Council motions**:
   `pipelines/minutes_pipeline/steps/export_motions/output.json` — used by
   `link_motion_topics`; absence is a non-fatal `MotionsUnavailable` error
   with empty clusters, since coverage is uneven by design.
3. **Existing curatorial inventories**:
   `pipelines/document_pipeline/documents.yml` and
   `pipelines/document_pipeline/input_plans_*.md` (via
   `document_pipeline/policies.py`) — used by `normalize_candidates` for
   `existing_document`, `possible_duplicate`, `existing_policy` and
   `conflict` classification.

## Outputs

`export_inventory` writes five files in `steps/export_inventory/`:

- `domain_register.json` — domains, COFOG codes, owner body IDs, motion
  keywords/cluster IDs and expanded `motion_clusters`.
- `policy_candidates.json` — distinct policies found (including policies
  with only HTML/list-only candidate records).
- `document_candidates.json` — Tier 0 promotion queue for
  `document_pipeline` (`match_status: "new"` only; `possible_duplicate`,
  `existing_*`, `conflict`, rule-excluded and reviewer-excluded rows left out; each row
  tagged `evidence_tier: "Tier 0"` and `review_status`).
- `review_candidates.json` — every new candidate with its review status and
  reason, including excluded ones; read by the review page.
- `lifecycle_gaps.json` — sourced, date-bounded negative findings:
  `not_found` and `requires_verification` audit rows, each carrying
  `searched_sources` and `searched_on`.

The five export files and all step outputs are **local, gitignored
artefacts**. The repository is public and the publication decision is
post-pilot; a fresh clone must re-run the pipeline to regenerate them.

## Tiers and promotion gate

- **Tier 0** — catalogue row evidenced by an official listing page (title
  as listed, publisher, URL). Listing evidence is sufficient; undated or
  unstaged items keep explicit nulls.
- **Tier 1** — full document bundle via `document_pipeline`, requiring a
  cover-read title, evidenced `published_date`, and looked-up
  `public_body_id` before entry in `documents.yml`.
- **Tier 2** — Tier 1 plus action/status extraction where already
  applicable.

No candidate enters `documents.yml` without the promotion gate. The
existing `document_pipeline` and its curation model are unchanged.

## Non-goals

- **No EU corpus or EU-law verification.** EU instruments appear only as
  linkages stated inside Irish documents (`eu_linkage_as_stated`); no EU
  nodes/documents are catalogued and EU law is not verified.
- **No HTML ingestion path.** HTML-only publications remain Tier 0
  link-only rows; promoting one needs a separate capability decision.
- **No `documents.yml` writes** by this pipeline and no publishing/catalogue
  wiring in the pilot (publication is a post-pilot decision).
- **No deep archive** — current-chain snapshot only (current editions plus
  immediate predecessor/successor links).
- **No Northern Ireland / UK-only or cross-border documents** in the ROI
  inventory; excluded cross-border finds are recorded in the research
  report.
