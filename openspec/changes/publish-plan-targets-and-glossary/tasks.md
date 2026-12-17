# Tasks

## 1. Audit and curated input loaders

- [ ] 1.1 Add a read-only audit/test that scans the published Plan editions (`public/documents/climate-action-plan-*`) for target/KPI tables and glossary/defined-terms sections and records candidates in `docs/analysis/2026-12-plan-targets-glossary-baseline.md`. Verify it names: CAP24 Tables 14.5, 14.6, 15.5; CAP26/27 KPI/target tables; each edition's glossary section; the examples of garbled cells and no candidate is silently skipped.
- [ ] 1.2 Write failing tests in `tests/test_plan_targets.py` (or the loader's test module) for `plan_targets.yml`: valid `metric_aliases`, `target_overrides`, `glossary_overrides`; unknown top-level key; empty reason/evidence; unknown metric alias shape; override naming a missing document; override missing source table/cell/page or reviewed_on. Implement strict loader/validation, fatal naming the entry. Verify tests pass.
- [ ] 1.3 Write failing tests for `term_aliases.yml`: valid term and metric aliases; unique key; `kind` not in `{term, metric}`; missing metric_key on metric; non-null metric_key on term; unknown doc_slug; empty term; unknown top-level key; reviewed_on invalid. Implement validation. Verify tests pass.
- [ ] 1.4 Check cross-file validation: a metric alias `metric_key` must exist in at least one edition's `targets.json` (or in the alias map's derived keys); a term alias doc_slug must be a mapped Plan edition of the series. Write failing tests and implement. Verify tests pass.

## 2. Target extraction (targets.json)

- [ ] 2.1 Write failing tests for target table/row extraction using a table fixture + text-layer spans: clean row yields metric, year, value, unit, baseline fields, sector, source_table, source_cell, source_page, `confidence: high`; split/garbled cell ("280,0006") yields `value: null`, `confidence: low`; curated `target_overrides` fixes it to `confidence: high` with evidence; missing baseline/year fields are null, never guessed; rows in source page/table order; two builds equal bytes. Verify tests fail.
- [ ] 2.2 Implement extraction in the new step (`extract_targets_glossary` or the agreed name), with README: locate candidate KPI/target tables from section HTML + PDF text layer, parse rows, apply `plan_targets.yml` aliases/overrides, emit `targets.json`. Verify 2.1 tests pass.
- [ ] 2.3 Write failing tests for `metric_key`: raw wording matched via `metric_aliases` (with sector/doc context) maps to the curated key; unknown wording gets a deterministic kebab fallback and is listed in the audit; the edition's own `metric` wording is kept. Implement; verify pass.
- [ ] 2.4 Start the curated `plan_targets.yml` `metric_aliases` with the review's metric wording drift examples and `target_tables` declarations for the named CAP24/CAP26/27 tables if auto-detection is ambiguous. Curate any `target_overrides` only from unambiguous text-layer evidence. Verify owner reviews and the extraction yields no guessed values; record counts per edition in the analysis file.

## 3. Glossary extraction and term aliases

- [ ] 3.1 Write failing tests for `glossary.json`: glossary section extraction yields one row per defined term with term, definition, source_page in source order; a document with no glossary section yields no file; `glossary_overrides` adds/fixes with evidence; source HTML/`full.md` wording is unchanged; deterministic bytes. Verify tests fail.
- [ ] 3.2 Implement glossary extraction and overrides in the step; verify tests pass.
- [ ] 3.3 Write failing tests for `term-aliases.json`: shape `{series, contract_version, reviewed_on, aliases:[{key, kind, metric_key, terms:[{doc_slug, term, note}]}]}`; terms ordered by edition published_date oldest first; published on the newest edition only, inside its bundle and loose with equal bytes; `kind: term` has null metric_key; `kind: metric` key exists in an edition's targets.json; curated order and deterministic bytes. Implement; verify tests pass.
- [ ] 3.4 Curate `term_aliases.yml` initial entries from the round-2 term drift examples and metric wording drift: "Private wires" → "privately owned electricity wires", "micro-generation" → "Microgeneration", "zero-emission gas" → "biomethane", "inhibited urea" vs "replacement of CAN"; the metric wording pair(s) with keys matching `plan_targets.yml`. Owner reviews each entry with edition slugs and notes. Verify loader passes and `term-aliases.json` contains each entry.

## 4. Pack, contract and consumers

- [ ] 4.1 Write failing tests in `publish_bundles`: `targets.json`/`glossary.json` packed and loose with identical bytes when present, absent otherwise; `term-aliases.json` on the newest edition only; two builds give identical tars. Implement; verify pass.
- [ ] 4.2 Update `document-bundle-contract.md`: §2 URLs (`targets.json`, `glossary.json`, `term-aliases.json`), §4 interior list and schemas for the three files, §8 changelog and migration note; bump `index.json` version to the shared next 3.x minor (or confirm the target). Verify contract examples parse and version matches.
- [ ] 4.3 Verify the web seed on `origin/main` tolerates the new optional files/fields (or quote the validate/schema lines in the PR) and note any follow-up for web change `2026-12-17-climate-action-plan-series`.

## 5. Integration check

- [ ] 5.1 Run the step over the published Plan editions after change 3's repairs. Verify and record in the change: each Plan edition with target tables has `targets.json` in tar and loose with equal sha256; each glossary section has `glossary.json`; the newest edition has `term-aliases.json`; documents without a glossary/targets have no such file; a sample row from CAP24 and CAP26/27 quotes metric, metric_key, value, unit, source_page/table/cell, confidence and matches the PDF; no `value` is guessed for a low-confidence row.
- [ ] 5.2 Verify the `metric_aliases` / alias audit lists every fallback key and the owner has reviewed the curated aliases, overrides and initial entries; record the review date in the change.
- [ ] 5.3 Run the full test suites (`uv run pytest` document pipeline, actions pipeline, root `tests/`, `pyright` 0 errors).

## Workflow follow-up

- Tell web change `2026-12-17-climate-action-plan-series` the final contract minor version, the three file shapes/URLs, `metric_key` stability rule and that source wording is unchanged.
- Tell change `climate-action-plan-crosswalk-and-legacy-register` that `targets.json`, `glossary.json` and `term-aliases.json` are published for its changelog groups.
- Archive after owner review and publication; merge the "Bundle layout 3.1.0" optional-file union if another change archived first.
