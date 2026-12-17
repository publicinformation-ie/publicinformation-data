# Proposal

## Why

Analysts comparing Climate Action Plan editions could not query targets or check term drift (round-2 review #10 and #15 alias half; analysts 11–16). KPI cells are garbled or split (CAP24 Table 15.5; Tables 14.5/14.6 "280,0006"); target wording drifts between editions ("installed capacity" vs "per year"; 2.5 vs 2.7 TWh); and terms change ("Private wires" → "privately owned electricity wires"; "micro-generation" → "Microgeneration"; "zero-emission gas" → "biomethane"; "inhibited urea" vs "replacement of CAN"). Source wording is never rewritten.

This change publishes the machine-readable side of #10 (targets and glossary per edition) and the alias half of #15 (a series-level curated alias index), so the web comparison page can show old and new values and term drift side by side.

It depends on `repair-document-text-and-tables` for unambiguous table-cell repairs and low-confidence flags, and on `document-toc-and-section-titles` for section/page metadata. The edition changelog file is published by `climate-action-plan-crosswalk-and-legacy-register`, which consumes this change's files.

## What Changes

- New curated mapping inputs (in `pipelines/document_pipeline/plan_targets.yml`, validated strictly): per-document KPI/target table corrections for garbled cells (`target_overrides`), a stable `metric_key` alias map (`metric_aliases`: raw metric wording + sector → key and canonical wording), and curated glossary corrections (`glossary_overrides`).
- New per-bundle `targets.json`, in `bundle.tar.gz` and loose at `/documents/{doc_slug}/targets.json`: `{doc_slug, contract_version, targets:[{metric, metric_key, sector, year, value, unit, baseline_year, baseline_value, source_table, source_cell, source_page, confidence}]}`. Extraction reads the document's published tables and text layer for KPI/target tables; a cell is emitted only with a single text-layer reading; ambiguous or garbled cells stay as published (null `value`) and are flagged with `confidence: low`, never guessed. `metric_key` is stable across editions through `metric_aliases`.
- New per-bundle `glossary.json`, in bundle and loose at `/documents/{doc_slug}/glossary.json`: `{doc_slug, contract_version, terms:[{term, definition, source_page}]}` from each edition's glossary/defined-terms sections, with curated overrides where needed. Terms keep the edition's own wording.
- New curated `pipelines/document_pipeline/term_aliases.yml`, published as `term-aliases.json` on the newest edition's bundle and loose: `{series, contract_version, reviewed_on, aliases:[{key, kind: term|metric, metric_key, terms:[{doc_slug, term, note}]}]}`. Each alias entry links the wording used by each edition in edition order. Metric wording drift uses `kind: metric` and `metric_key`; term drift uses `kind: term`. Validation checks doc slugs, `kind`, non-empty terms, and that a metric alias's `metric_key` exists in at least one edition's `targets.json`.
- Initial curated examples: the round-2 term drift pairs and the metric wording drift pair(s); initial target extraction covers the KPI/target tables the review names (CAP24 Tables 14.5/14.6/15.5; CAP26/27 KPI targets) with coverage recorded by the audit.
- Additive minor bump of the bundle contract (next minor, 3.2.0 if it lands first). Consumers ignore unknown fields.

Out of scope: rewriting source wording; the web targets/term comparison display (web change `2026-12-17-climate-action-plan-series`); the edition changelog (change `climate-action-plan-crosswalk-and-legacy-register`); automatic NLP inference of aliases (curated with evidence); re-running the converter.

## Capabilities

### New Capabilities

- `plan-targets`: the curated target inputs, extraction and verification rules, and the per-bundle `targets.json` shape.
- `plan-terminology`: the per-bundle `glossary.json` and the curated series-level `term-aliases.json` index, with validation.

### Modified Capabilities

- `document-bundles`: the bundle layout gains optional `targets.json`, `glossary.json` and `term-aliases.json`.

## Impact

- Code: `pipelines/document_pipeline/documents.py` (or a dedicated loader) for `plan_targets.yml`/`term_aliases.yml` validation; target/glossary extraction step (using section tables + PDF text layer); `publish_bundles` (pack the files, loose copies, contract version); `document-bundle-contract.md`.
- Data: new curated `plan_targets.yml` and `term_aliases.yml`; new files in every published Plan bundle (targets/glossary where extraction finds tables/sections) and newest edition (term aliases).
- Consumers: change `climate-action-plan-crosswalk-and-legacy-register` builds changelog entries from these files; web change `2026-12-17-climate-action-plan-series` displays targets, glossaries and term aliases.
- No converter re-run; no slug changes; no change to action extraction or the actions dataset.
