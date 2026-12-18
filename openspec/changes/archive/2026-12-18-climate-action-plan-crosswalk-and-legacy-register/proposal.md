# Proposal

## Why

Analysts had to map CAP25's 22 chapters to CAP26/27's 10 by hand, had no list of "what changed", and could not trace earlier actions into the new plan (round-2 review #14 #15 #16 #17; analysts 01–03, 05–06, 11–18). Progress reports name only 5–33 action IDs each, mostly aggregate completion counts; each cited ID should link to its annex row for a delivery ledger (round-2 coordinator note). The web series page (change `2026-12-17-climate-action-plan-series`) needs data for all of this, plus each document's `role` and `reports_on`, which today exist only in `documents.yml`.

What we found on 2026-12-17:

- The Q1–Q2 2026 legacy report's "Appendix 1" is not in its PDF. It is the companion XLSX `Climate_Action_Plan_Q1__Q2_2026_Annex.xlsx`, which the report already declares as `status_annex`. All 74 rows are ingested as observations dated 2026-07-29: 36 CAP25, 24 CAP24 and 14 CAP23; 64 Delayed and 10 Complete. The data is not absent; it is not linked from the report or its chapters. The same is true of the other progress reports' status annexes.
- 74 legacy actions have a status but no successor. `action_relationships.yml` is empty, and no lineage edge leads into CAP26/27. 64 are still open (Delayed). Every one of CAP25's 82 annex actions has a status (51 Complete; 31 Delayed).
- CAP26/27 cites earlier actions only twice ("In addition to AG/25/5", "In addition to action AG/24/26"). Successors must be curated from evidence; they cannot be extracted.
- Chapter absence needs whole-file grep: CAP26/27 chapter 9 "Agriculture and the Marine" has no marine subheading, and no "not carried forward" list exists.
- Appendix 2 of the Q4 2023 legacy report is also not in its PDF; it is recorded as a coverage part in change `publish-document-coverage-manifest`, not a register input.

This change keeps its original folder name (`climate-action-plan-crosswalk-and-legacy-register`) but now covers the whole action register, the edition changelog and the crosswalk.

## What Changes

- Add a curated `plan_crosswalks.yml` mapping every chapter of one Plan edition to the next, with `relation` ∈ `carried|merged|split|dropped|new`, a stable `chapter_key`, a `note`, and for `dropped` mappings a `reason` ∈ `delivered|subsumed|deferred|discontinued|unknown`. Validate strictly against both bundles' chapter slugs. Structural absences (for example CAP26/27 ch9 with no marine subheading) are recorded as a mapping `note`.
- Publish `crosswalk.json` with `chapter_key` and `reason` in the newer edition's `bundle.tar.gz` and loose beside it. First pair: `climate-action-plan-2025` → `climate-action-plan-2026-2027`.
- Publish `changelog.json` on the newer edition's bundle and loose: the "what changed" log built from data, with entries `{item_type, item, field, old_value, new_value, status}` for `item_type` ∈ `action|target|term|chapter`. Curated fields are limited to `reason` and notes.
- Publish `action-register.json` on the newest edition's bundle and loose. It generalises the earlier legacy register: one row per CAP action across editions (identity, edition, text, lead, original and stated due dates per edition, status timeline, predecessors, successors, `report_mentions` and `reconciliation`), plus `unmatched_ids` (IDs cited in progress reports that match no action). It is a derived view of the same release, never a new dataset table. The legacy-report subset is read from it.
- Record "reviewed, no successor" decisions in curated `action_relationships.yml` (`reviewed_without_successor`), giving a `reviewed-no-successor` reconciliation value so closed legacy actions stop showing as simply `open` (owner decision).
- Link each progress report's cited IDs to their action register rows (`report_mentions`), and list citations that match no action.
- Publish `role`, `reports_on` and `status_annex_url` per document in `index.json`, so the series page can attach reports, link the status annex XLSX and show the document's policy place.
- Keep CAP 2026/2027's `policy_role: primary` decision in change `publish-climate-action-plan-chapter-actions` (owner confirmed).
- Non-goal: a crosswalk between annex sections (CAP25's annex has 15 sections).
- Non-goal: rewriting source wording; drifted terms and metric wording are handled as data in change `publish-plan-targets-and-glossary`.

## Capabilities

### New Capabilities

- `plan-edition-crosswalk`: the curated chapter mapping between consecutive Plan editions, its validation, chapter keys, dropped reasons, and the published `crosswalk.json`.
- `edition-changelog`: the derived "what changed" log comparing consecutive editions, published as `changelog.json`.
- `action-register`: the derived register of all CAP actions across editions with status timeline, due dates, lineage, report mentions and unmatched citations, published as `action-register.json`.

### Modified Capabilities

- `document-bundles`: the bundle layout gains optional `crosswalk.json`, `changelog.json` and `action-register.json` (as well as files from other changes); `index.json` documents gain `role`, `reports_on` and `status_annex_url`.

## Impact

- Depends on `publish-climate-action-plan-chapter-actions` (identities, `actions.json`, `cap-sectors`, `build_action_files` run order) and `publish-plan-targets-and-glossary` (`targets.json`, `glossary.json`, `term-aliases.json` for the changelog).
- Code: new `pipelines/document_pipeline/plan_crosswalks.yml` and validator; extend `build_series_files`/`build_action_files` to write `crosswalk.json`, `changelog.json` and `action-register.json`; `publish_bundles` (pack files, `index.json` fields); `pipelines/actions_pipeline/action_relationships.yml` (curated edges and reviewed-without-successor records); progress-report citation scan; candidate report script; `document-bundle-contract.md`.
- Data: CAP26/27 bundle gains three files. `index.json` gains three fields per document. The actions dataset gains curated lineage edges in `action-relationships.csv` (new content, no schema change) and relationship corrections from change 4.
- Consumers: web change `2026-12-17-climate-action-plan-series` (series page, chapter map, per-ID diff, changelog, action passports/register, targets/term comparison).
