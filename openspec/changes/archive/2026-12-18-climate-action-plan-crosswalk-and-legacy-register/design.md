# Design

## Context

See proposal.md for motivation. This change builds on `publish-climate-action-plan-chapter-actions` (change 4): its identities, `actions.json`, sector taxonomy and `build_action_files` step, which runs after the actions pipeline and before `publish_bundles`. It also consumes `targets.json`, `glossary.json` and `term-aliases.json` from `publish-plan-targets-and-glossary`.

Current state, checked on 2026-12-17:

- `action_relationships.yml` ships empty (`relationships: []`); `relationships.py` validates it strictly. It is the only way a lineage edge can be curated; change 4 removes automatic same-reference lineage and publishes `shares_reference_with` edges instead.
- `extract_relationships` publishes `references` and `complements` from parentheticals, and `part_of` for sub-actions.
- The legacy report (`climate-action-plan-2026-q1-q2-legacy-progress-report`) declares `status_source: annex`, `reports_on` the 2025/2024/2023 annexes, and `status_annex` `…/Climate_Action_Plan_Q1__Q2_2026_Annex.xlsx` (`Sheet1`, 74 rows; header `Action Number | Actions | Steps necessary for delivery | Output | Timeline | Lead`). All 74 rows are attributed: CAP25 36, CAP24 24, CAP23 14; Delayed 64, Complete 10. The report text says "Information on each reportable action is contained at Appendix 1"; that XLSX is Appendix 1, not a missing part. The same status-annex pattern applies to the other 2025–2026 progress reports.
- Progress reports cite only 5–33 action IDs each in prose, mostly aggregate completion counts. Those citations can be matched to register rows so each cited ID links to its action passport/annex row.
- `index.json` has `policy_id` and `policy_role` but no `role`, `reports_on` or `status_annex_url`; `climate-action-plan-2023` and its annex are held.
- Chapters: CAP25 `meta.json` has 27 chapters (front matter, foreword, glossary, executive summary, chapters 1–22, appendix 1); CAP26/27 has 13 (front matter, glossary, chapters 1–10, appendix 1).

### Checking "74 legacy actions unreconciled"

| Set | Count | Status | Successor |
|---|---|---|---|
| Legacy report rows | 74 | 64 Delayed, 10 Complete | 0 |
| CAP25 annex actions | 82 | 51 Complete, 31 Delayed (all 31 as of the legacy report) | 0 |
| Earlier-edition annex actions (CAP23+24+25) | 653 | 374 Complete; 120 Delayed or OnSchedule; 159 never observed | 7 (CAP23 forward-year actions, all never observed in 3.3.0) |

The 74 figure is correct as "legacy-report actions with no successor"; 64 are open. Change 4 replaces the six incorrect automatic edges, so after change 4 the baseline successor count is 1 (the curated `LU/25/1` edge) unless more curated edges land in this change; the analysis file records the exact baseline at run time.

## Goals / Non-Goals

**Goals:**
- A reviewed chapter map with stable cross-edition chapter keys, not-carried-forward reasons and structural-absence notes.
- A derived register that cannot drift from the dataset, covering every CAP action across editions with status timeline, due dates, lineage, report mentions and unmatched citations.
- A reproducible edition changelog built from published data.
- A clear workflow to curate successors or "reviewed, no successor" decisions for open legacy actions.
- `role`, `reports_on` and `status_annex_url` in `index.json` for the series page.

**Non-Goals:**
- Crosswalks for annex sections, or for CAP23→CAP24 and CAP24→CAP25. The file format allows them later.
- Automatic successor inference. Text similarity only proposes candidates.
- Writing free-form prose diffs or reading source PDF text for the changelog.

## Decisions

### D1. Crosswalk file: `pipelines/document_pipeline/plan_crosswalks.yml`

Sits next to `documents.yml` because it maps document chapters, not actions. Validated at load time, process-fatal like `documents.yml`. Shape:

```yaml
crosswalks:
  - from_doc: climate-action-plan-2025
    to_doc: climate-action-plan-2026-2027
    reviewed_on: "2026-12-.."
    mappings:
      - {from_chapter_slug: chapter-11-electricity, to_chapter_slug: chapter-5-electricity, chapter_key: electricity, relation: carried, note: ""}
      - {from_chapter_slug: chapter-15-agriculture, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: merged, note: "with chapter 17"}
      - {from_chapter_slug: chapter-17-the-marine-environment, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: merged, note: "with chapter 15; CAP26/27 chapter 9 has no marine subheading"}
      - {from_chapter_slug: chapter-19-..., to_chapter_slug: null, chapter_key: circular-economy, relation: dropped, reason: subsumed, note: "..."}
```

`chapter_key` is a stable topic identifier (lowercase kebab). It is unique per `to_chapter_slug` within a mapping set; a carried pair uses one key. Every chapter slug of both editions appears at least once. `relation` ∈ `carried|merged|split|dropped|new`; `dropped` has no target and a `reason` ∈ `delivered|subsumed|deferred|discontinued|unknown`; `new` has no source and no reason. Titles are copied from `meta.json` at build time, never curated. Slugs are stable by "Slug sets are stable across publication".

Draft for the curator (task 2.3) with the same starter rows as before; the remaining chapters (foreword, executive summary, chapters 1, 3, 4, 6–10, 18–22) are read and mapped, each dropped one given a reason and evidence. Structural absences inside merged chapters go in `note`.

### D2. Build order and where files are written

A new document step, `build_series_files`, runs after `build_action_files` and before `publish_bundles`. It writes for each crosswalk's `to_doc`:
- `crosswalk.json` (from curated `plan_crosswalks.yml` + both `meta.json`s),
- `changelog.json` (from both editions' published data files and `targets.json`/`glossary.json`/`term-aliases.json`),
- `action-register.json` for the newest edition (a `to_doc` with no newer crosswalk entry).

`publish_bundles` packs them and writes them loose, as it packs `actions.json`. The register needs the dataset's `dataset_version` and the same records the transform publishes; both come from one shared module (version constant and record builders already used by `transform_public_body_actions.py`). The transform rebuilds the register from its finished release and fails if the published file differs. Same check as change 4's `actions.json`.

Alternative: write the register loose only in the transform after bundles exist. Rejected: the web seed reads optional files from the bundle.

### D3. The action register is a derived view

Every fact is already in the dataset: identity/chapters (`actions.csv`), status and timeline (`action-status-observations.csv`), lineage (`action-relationships.csv`), due dates (`actions.csv`/reprints). A new table would copy them and could disagree; a derived view cannot. No schema version is added, and a JSON-LD consumer can recompute it. The published `action-register.json` is a convenience for agents and the web seed; the build proves reproducibility.

Coverage: every CAP action across editions (annex and Plan-only), newest edition first, natural ID order per edition. Row fields: `action_id`, `id`, `plan_slug`, `edition_year`, `in_annex`, `text`, `lead`, `chapter_slug`, `plan_chapter_slug`, `original_due`, `stated_due`, `latest_status`, `latest_status_as_of`, `latest_status_report`, `status_timeline` [{as_of, report_slug, status}], `predecessors`/`successors` [{action_id, relationship}], `report_mentions` [{report_slug, printed_form}], `reconciliation`, `reviewed_without_successor`. Top level: `{series, newest_doc, contract_version, dataset_version, counts, unmatched_ids, actions}`. An action with two observations on the same latest date fails the build.

The legacy-report subset used by the 2026 series page is simply register rows with an observation from `climate-action-plan-2026-q1-q2-legacy-progress-report`; no separate `legacy-register.json` is published.

### D4. Reconciliation values

Checked in order: `complete` (latest status Complete) → `succeeded` (has a lineage successor) → `reviewed-no-successor` (curated review record) → `open` (has a status, no successor) → `unreported` (no status). A Complete action with a successor stays `complete` and still lists its successor. `plan_chapter_slug` comes from the earlier Plan's `actions.json` joined row; today only CAP25 and CAP24 Plans have `actions.json`, CAP23 rows have it null. Counts are published per value.

The "reviewed, no successor" decision is curated (owner decision): `pipelines/actions_pipeline/action_relationships.yml` gains a `reviewed_without_successor` list of `{action_id, reviewed_on, evidence}` entries. Validation mirrors the edges (known action, not already succeeded, evidence non-empty). The register reports `reviewed_without_successor: true` and the count. Removing an entry reverses the classification.

### D5. Progress-report citations

For each progress report in the library, scan its published section HTML/text for action ID tokens (canonical forms like `AG/24/26`; also spaced forms normalised by change 3), excluding IDs that appear only as page numbers or other patterns by requiring the sector prefix known to `cap-sectors` and a 2-digit year. Match against the register by `id` and `plan_slug` context when present; when a report covers one edition and the ID is unique in that edition, match that action. Each match appends `{report_slug, printed_form}` to `report_mentions` on the row. A cited token matching no action is appended to top-level `unmatched_ids` `{id, printed_form, report_slug}` with the count. Citations never create observations or actions. Only progress reports are scanned; Plans are not.

### D6. Changelog from published data

For each crosswalk pair, compare the two editions' published files:
- **chapters**: every crosswalk mapping gives entry `{item_type: chapter, item: chapter_key, field: relation, old_value: from_title, new_value: to_title, status: changed|removed|added}` (dropped → removed with from title; new → added with to title); curated `note` is copied.
- **actions**: compare `actions.json` rows matched by lineage (`replaces`) and by canonical `id`+sector only where the same action is carried; fields `text`, `lead_body`, `timeline`, `original_due`, `stated_due`, `in_annex`, `sector`, `stated_due` plus status if changed from the register timeline. An action with no counterpart and no predecessor is `added`; one with no successor and not carried is `removed`. Differences only: equal values produce no entry.
- **targets**: compare `targets.json` matched by `metric_key` and `year`; fields `value`, `unit`, `baseline_year`, `baseline_value`, metric wording; one-edition-only targets are `added`/`removed`.
- **terms**: compare `term-aliases.json` and each edition's `glossary.json`; drifted term links and definition changes are entries; metric wording changes are terms too.
Every value is a published value. `old_value`/`new_value` are strings or null. `note` is curated-or-empty. Entry order: chapter, action, target, term; then crosswalk order / natural action ID order / sector+metric_key+year / newest-term A–Z, with a final deterministic field order. Shape: `{from_doc, to_doc, contract_version, entries}`. If a source file is missing, that group is empty, not an error. Building twice gives identical bytes.

### D7. `index.json` fields

`publish_bundles` copies `role`, `reports_on` (always a list) and `status_annex_url` from the curated entry (next to `policy_role`). Additive minor contract fields; missing values are null.

### D8. Contract and file lists

`document-bundle-contract.md` documents `crosswalk.json`, `changelog.json` and `action-register.json` (URLs, shapes, §4 interior list, §3 `index.json` field notes), and a §8 version history entry for the next minor (3.2.0 if first). All data changes bump the same minor; the last to archive restates the union of optional files and fields. The `legacy-register.json` name is not published.

## Risks / Trade-offs

- [Curating 64 successors is slow and needs judgement] → The register publishes honestly before curation (`open`); `reviewed-no-successor` records closure; curation lands in batches with no code change.
- [The crosswalk becomes invalid when a chapter is re-split] → Load-time validation names the unknown or missing slug, stopping the build rather than publishing a wrong map.
- [The CAP23 annex is held, so 445 rows have no chapter] → They still appear with null chapters and the register counts them.
- [Citation scanning produces false matches] → Require `cap-sectors` prefix + 2-digit year; list `unmatched_ids` and log every match for review; the first run's counts are checked against the analysts' 5–33 per report.
- [Several changes modify "Bundle layout 3.1.0"] → The change that archives last restates the union of file lists (change 4's migration plan).
- [Changelog values on missing data] → A missing source file yields an empty group, never a fatal build.

## Migration Plan

1. Land after change 4 and after `publish-plan-targets-and-glossary`'s files are available (changelog groups degrade when absent).
2. Publish the crosswalk, changelog and register with the baseline counts recorded in the analysis file.
3. Curate successors and reviewed-no-successor decisions in batches; each batch is a data-only rebuild.
4. Rollback: remove the crosswalk entry. `build_series_files` writes nothing for it, and bundles return to change 4's contents. Remove the register and changelog files likewise.
5. Owner decisions folded in: CAP 2026/2027 `policy_role: primary` (in change 4), "reviewed, no successor" recorded (D4), the owner reviews the draft crosswalk mapping and reasons before release.

## Open Questions

- None blocking. Display wording for `reviewed-no-successor` belongs to web change `2026-12-17-climate-action-plan-series`.
