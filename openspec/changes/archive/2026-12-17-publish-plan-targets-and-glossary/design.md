# Design

## Context

See proposal.md for the round-2 review (#10, #15 alias half). Measured cases that motivate curation:

- Garbled/split KPI cells: CAP24 Table 15.5 (split cells) and Tables 14.5/14.6 ("280,0006"); these are repaired only when unambiguous by `repair-document-text-and-tables`; otherwise `targets.json` publishes `value: null`, `confidence: low` for curators to override with evidence.
- Metric wording drift: "installed capacity" vs "per year"; 2.5 vs 2.7 TWh (EPA projection figures also have unlabelled vintages; the target row keeps only what the document prints).
- Term drift: "Private wires" → "privately owned electricity wires"; "micro-generation" → "Microgeneration"; "zero-emission gas" → "biomethane"; "inhibited urea" vs "replacement of CAN".
- Documents without a glossary section publish no `glossary.json`; documents without target tables publish no `targets.json`.

The pipeline is HTML-first (contract 3.1.0+): section HTML is the published text, the PDF text layer is evidence. Extraction here reads both; it never rewrites section HTML or source wording. It depends on `repair-document-text-and-tables` for table-cell repairs and on `document-toc-and-section-titles` for section slugs/pages in source metadata.

## Goals / Non-Goals

**Goals:**
- Publish every Plan edition's targets and glossary terms as small deterministic JSON files with source citations.
- Give targets a stable `metric_key` across editions even when wording drifts.
- Link drifted terms and metric wordings across editions in one curated series-level alias file.
- Never guess a value: ambiguous cells are low confidence and null, curated overrides carry evidence.

**Non-Goals:**
- Editing source wording in HTML, `full.md` or `meta.json` (source stays as printed).
- A web display of targets/glossaries/aliases (web change `2026-12-17-climate-action-plan-series`).
- Publishing an edition changelog file (change `climate-action-plan-crosswalk-and-legacy-register` consumes these files).
- Automatic NLP alias inference; aliases are curated.
- Extracting EPA projection chart series or unlabelled vintages beyond the target table rows.

## Decisions

### D1. Curated files and validation

`pipelines/document_pipeline/plan_targets.yml` and `term_aliases.yml` sit next to `documents.yml` and share its strict loader style: unknown top-level keys and malformed entries are process-fatal, naming the entry.

`plan_targets.yml` shape:

```yaml
reviewed_on: "2026-12-.."   # optional per section
metric_aliases:
  - {raw: "installed capacity", sector: EL, doc: "", metric_key: installed-capacity-capacity, reason: "same metric wording"}
target_overrides:
  - doc: climate-action-plan-2024
    source_table: "Table 14.5"
    source_cell: "KPI row ..."
    source_page: 200
    value: 280000
    unit: "homes"
    metric: "..."
    evidence: "PDF p.200 text: ..."
    reviewed_on: "2026-12-.."
glossary_overrides:
  - doc: climate-action-plan-2025
    term: "..."
    definition: "..."
    source_page: 20
    evidence: "..."
```

`term_aliases.yml` shape:

```yaml
reviewed_on: "2026-12-.."
aliases:
  - key: private-wires
    kind: term
    metric_key: null
    terms:
      - {doc_slug: climate-action-plan-2024, term: "Private wires", note: ""}
      - {doc_slug: climate-action-plan-2026-2027, term: "privately owned electricity wires", note: ""}
  - key: installed-capacity-words
    kind: metric
    metric_key: installed-capacity-capacity
    terms:
      - {doc_slug: climate-action-plan-2024, term: "installed capacity", note: ""}
      - {doc_slug: climate-action-plan-2026-2027, term: "per year", note: "..."}
```

Validation rules are in the specs. `reviewed_on` dates and evidence are recorded; the owner reviews the draft aliases and overrides before release.

### D2. Target extraction

New step `extract_targets_glossary` (name TBD in task 1; runs after assembly/section metadata and before `publish_bundles`), reading each published Plan edition:

- Locate target/KPI tables using the document's section HTML tables and the PDF text layer: headings/labels matching `KPI`, `Target`, `Key Targets`, `Abatement Potential`, `Table ...`, or curated `target_tables` declarations in `plan_targets.yml` when auto-detection is ambiguous. Start with a deterministic candidate list and require curated confirmation for any table the review names (CAP24 Tables 14.5/14.6/15.5; CAP26/27 target/KPI tables).
- Rows: parse `metric`, `year`, `value`, `unit`, `baseline_year`, `baseline_value`, `sector` (from surrounding chapter/section + `cap-sectors`, else null). Use the PDF text-layer cell geometry to confirm one reading; if the cell is split/garbled or the conversion was repaired to a low-confidence state, publish `value: null`/`confidence: low`; if `target_overrides` supplies a curated value with evidence, publish it with `confidence: high`.
- `metric_key`: canonicalise with `metric_aliases`: match raw wording + sector/doc context; fallback is a deterministic kebab from the wording (ASCII lowercase, non-alnum → `-`). Log fallbacks in the audit so curators can add aliases.
- Numbers: store `value` and `baseline_value` as JSON numbers when numeric and unambiguously parsed; keep `unit` as printed (normalised whitespace only). Preserve original strings in the override evidence, not in `targets.json` (no invented normalisation). A row's `source_table` is the nearest caption/heading text (or `Table N` from preceding text), `source_cell` is a human-readable cell reference (row label + column heading, e.g. `"Target 2030 · TWh"`), `source_page` integer.
- Output: `targets.json` with keys in fixed order, rows sorted by source page, source table order, row order; no timestamps → deterministic.

### D3. Glossary extraction

For each published Plan edition, find glossary/defined-terms sections (section titles matching `Glossary`, `Glossary of Acronyms`, `Definitions`, `Terms`) and extract each definition item (`term` + definition) from the section HTML, using the text layer only to resolve split inline markup. Rows keep `term` exactly as printed (normalised whitespace/case as printed), `definition` as published paragraph text, `source_page` from the block's `data-page`. Curated `glossary_overrides` add missing terms or fix split definitions with evidence. If no glossary section exists, publish no `glossary.json`. Deterministic source order.

`term-aliases.json` is published on the newest edition only (the same `newest_doc` rule as the action register), built from `term_aliases.yml` in curated alias order; `terms` ordered by edition `published_date` oldest first, with each `doc_slug`, `term`, `note`. `key` unique; `kind` `term`/`metric`; metric aliases carry `metric_key` and it must exist in at least one edition's `targets.json`. No timestamps other than `reviewed_on` from curation. Deterministic bytes.

### D4. Ordering and files

The step writes into its step directory; `publish_bundles` packs `targets.json`/`glossary.json` in each edition that has rows and writes loose copies, and writes `term-aliases.json` on the newest edition (inside bundle and loose). The step depends on `build_action_files`/section metadata only for sector codes/pages; missing `actions.json` or `cap-sectors` yields `sector: null` and a logged note, not a failure.

### D5. Contract

Additive optional files under the next minor contract version (3.6.0 in this landing). Contract §2 URLs (`targets.json`, `glossary.json`, `term-aliases.json`), §4 interior list and schemas/examples for each, §8 changelog + migration note: missing file means none published; ignore unknown fields; source terminology is not rewritten. The last change to archive merges the optional-file list.

## Risks / Trade-offs

- [Auto-detecting target tables is fuzzy across 15+ documents] → Start with a deterministic candidate scan + audit, require curator confirmation for the review-named tables, fall back to `target_tables` declarations; rows without a certain reading are low confidence, never guesses.
- [Garbled KPI cells tempt over-repair] → Repair only unambiguous text-layer readings (change 3); ambiguous cells publish `value: null, confidence: low` and wait for curated override with evidence.
- [Metric key drift produces duplicate keys] → `metric_aliases` curated mapping; fallback keys listed in the audit for review; web comparison matches only on `metric_key`+`year`, so a wrong key shows as added/removed rather than silently merging.
- [Term alias curation is incomplete] → Initial aliases are the round-2 examples; more can be added with no code change. Aliases never rewrite source text.
- [Newest edition changes] → `term-aliases.json` moves with `newest_doc`; old edition bundles keep their own `targets.json`/`glossary.json`, and the web reads from the newest edition.
- [Contract version overlap] → D5 union-file rule.

## Migration Plan

1. Land after or alongside change 3 (table repairs) and change 2 (section metadata); the step runs on cached conversions.
2. Publish the next minor contract with the new files; build all Plan bundles. Documents without targets/glossary produce no files and still build.
3. Curate initial `metric_aliases`, `term_aliases.yml` examples and any unambiguous overrides; owner reviews the audit and curated files. Re-run the pipeline.
4. Rollback: remove the step from `pipeline.json` and the file list; bundles lose the optional files, and the web hides the sections.

## Open Questions

- Resolved by the owner: terminology drift is handled as data, not by rewriting source wording; no wider sweep beyond the review's named cases.
- The owner reviews the draft metric aliases, term aliases, target table list and any overrides before release. Display wording for target columns belongs to web change `2026-12-17-climate-action-plan-series`.
