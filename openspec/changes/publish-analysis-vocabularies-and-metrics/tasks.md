# Tasks

## 1. Shared vocabulary publication library

- [x] 1.1 Add the scheme YAML loader and validator in `src/lib/vocabulary_publish.py`. It enforces required scheme metadata, required concept fields, verified Irish labels, case-folded label uniqueness and valid status values (design D1–D2). Verify with `uv run pytest tests/test_vocabulary_publish.py -q`, using fixture sources for each failure case in the `local-vocabulary-publication` spec.
- [x] 1.2 Add writers for Turtle, JSON, CSV (`uri,notation,name,description` first), CSVW metadata, the Markdown page, the resolver `index.html` (one element `id` per notation) and the DCAT record, matching the COFOG output layout. Verify with tests that all distributions list the same URIs, notations and labels, and that each resolver page has an `id` per concept.
- [x] 1.3 Add deprecate-not-delete and idempotence checks: fail when a concept URI in the committed `.ttl` is missing from the source, and make a second unchanged run leave every file, including `dct:modified`, untouched. Verify with tests covering a removed concept and a double run.
- [x] 1.4 Add `scripts/build_semantics.py` with `--check`, so far wired only to schemes. Verify `uv run python scripts/build_semantics.py --check` exits 0 with no sources, and exits non-zero after a hand edit to a generated fixture file. Run `uv run pyright` and confirm 0 errors.

## 2. Missingness vocabulary

- [x] 2.1 Write `reference/semantics/schemes/missingness.yml` with the nine concepts. Each needs a definition, an `absence_verified` flag and a scope note saying the values must not be counted as zero, false or a negative outcome (design D4). Verify the generator accepts it.
- [ ] 2.2 Have the user review the missingness definitions and record `reviewed_by`/`reviewed_on` in the YAML. Verify that the generator refuses to publish a scheme with no review record.
- [x] 2.3 Generate `public/vocabularies/missingness.*`, `public/ns/missingness/index.html` and `public/catalog/dataset-missingness.ttl`. Add `tests/test_missingness_vocabulary.py` covering exactly nine notations, `unmatched` marked unverified, and the `not_recorded` scope note. Verify that the test passes.

## 3. FOI vocabularies

- [x] 3.1 Write `reference/semantics/schemes/foi-decision-status.yml` and `foi-requester-type.yml`: notation slug, exact canonical preferred label and definition. Add scope notes for overlapping requester categories (for example Journalist/Media and Individual/Member of the Public) (design D3). Verify the generator accepts both.
- [x] 3.2 Make the generator import `src/lib/status_map.py` and `src/lib/requester_type_map.py`. It fails on any difference between the canonical sets, and publishes the aliases as `skos:hiddenLabel` with no-data sentinels excluded. Verify with `tests/test_foi_vocabularies.py`, which covers agreement, an injected extra canonical value, alias lookup to Part-Granted, and the sentinel exclusion.
- [x] 3.3 Write `reference/semantics/schemes/foi-known-issue.yml` with one concept per `issue_type`, and scope notes listing the affected fields. Add a check that every `issue_type` in `public/latest/foi-disclosures/bodies/*.ndjson` is a concept. Verify with a test that passes on the published data and fails on a fixture with an unknown issue type.
- [ ] 3.4 Have the user review all FOI definitions and scope notes, and record the reviews in the YAML. Verify that the generator's review gate passes.
- [x] 3.5 Generate the three FOI schemes' vocabulary files, resolver pages and DCAT records. Verify with `uv run pytest tests/test_foi_vocabularies.py -q` and `uv run python scripts/build_semantics.py --check`.

## 4. Data-to-concept bindings

- [x] 4.1 Write `reference/semantics/registry.yml` with the scheme URI, steward, licence and status for every existing vocabulary in `public/vocabularies/` that this change does not generate. Verify with a test that every file family in `public/vocabularies/` is covered by `registry.yml` or by a scheme source.
- [x] 4.2 Add the bindings model, its validation and the generator output `public/semantics/bindings.json`. The model covers match levels, required evidence for `exact`/`close`, target existence, `*` row-state bindings and dotted array paths. Verify with `tests/test_semantic_bindings.py` fixture cases for an invalid match level, a dangling target and missing evidence.
- [x] 4.3 Write full bindings for motions, active-travel allocations and FOI disclosures, as tabled in design D5. Include `unbound` entries with caveats for `funding_stream`, `meeting_type`, `municipal_district`, `committee` and `review_status`, and a caveat on `known_issues` documenting the schema mismatch. Verify with a test that every schema `enum` field in the three datasets has a binding, and that every distinct published value of a `scheme`-bound field resolves to a concept or a missingness binding.
- [x] 4.4 Write partial `scheme` bindings for the existing vocabularised fields (actions `status`/`relationship`, public-bodies `body_type`/`foi_scope`, SPC enums, RACI fields). Also write missingness bindings for RACI `not_assessed`, SPC `not_stated`, staff-numbers `unmatched`, held motions and held documents. Verify with a test that every schema enum value equal to a missingness notation has a missingness binding.
- [ ] 4.5 Have the user review the bindings source. Verify `uv run python scripts/build_semantics.py --check` exits 0.

## 5. Metric definitions

- [x] 5.1 Add the declarative evaluator `src/lib/metric_eval.py`, covering `count`, `count_distinct`, `sum` and `ratio`; the operators `eq`, `in`, `not_in`, `gte`, `lte`, `blank` and `not_blank`; group-by including `year()`; and automatic missingness exclusion from denominators with an `include_missing` override (design D6). Verify with `tests/test_metric_eval.py` hand-computed fixtures for each aggregate, operator, group-by and the exclusion.
- [x] 5.2 Write `reference/semantics/metrics/active-travel-allocations.yml` and `motions.yml` with the eight metrics in design D6. Each has a definition, unit, time grain, source columns, a coverage caveat, a link to the dataset's `status.json` entry, and example parameters. Verify the generator rejects a formula that refers to a field missing from the dataset schema.
- [x] 5.3 Generate `public/semantics/metrics.json`, with worked-example values computed from the published CSVs and stamped with each dataset's `content_sha256`. Verify with a test that the committed example values recompute exactly, and that check mode fails after a fixture data change.
- [ ] 5.4 Have the user review the metric list, definitions and caveats. Verify the reviewed sources regenerate with no diff.

## 6. Vocabulary registry and glossary

- [x] 6.1 Generate `public/vocabularies/registry.json`. Distribution links, resolver link, concept count, definition presence, bound fields and computed gaps are derived from files and bindings; stewardship, licence and status come from the sources. Verify with `tests/test_vocabulary_registry.py`: `motion-status` has a `null` resolver and the two expected gaps, and an unregistered fixture vocabulary fails the check.
- [x] 6.2 Generate `public/vocabularies/glossary.md`: each term's definition, scheme and URI, plus generated "same word, different meaning" sections for field names bound to different targets in two or more datasets. Verify with a test that `status` lists motions and actions with a warning, and that a changed fixture definition appears after regeneration.
- [x] 6.3 Document the sources and regeneration in `reference/semantics/README.md`, and add `build_semantics.py` to `scripts/AGENTS.md`, including when to run it (after any `transform_*` refresh and after any scheme, bindings or metrics edit). Verify that the documented command runs as written.

## 7. `status.json` version 2

- [x] 7.1 Extend `scripts/status_datasets.yml` with the `coverage` and `known_limitations` blocks for all 15 datasets, using the denominators, counters and `null_reason` values in design D7. Verify that `load_specs` rejects a dataset with neither a denominator nor a `null_reason`.
- [x] 7.2 Implement the named coverage counters in `scripts/build_status.py`, reading committed files only. Use `held_back.json` for held motions, the public-bodies records for the local-authority and FOI-in-scope denominators, and the documents index for held documents. A counter that cannot compute returns `null` with a reason. Verify with `tests/test_build_status.py` cases for the motions coverage values and a missing hold list producing `null`.
- [x] 7.3 Write the sanitised `public/status-errors/<dataset>.json` summaries (`{step, error_type, count}` only) and the `errors.summary_url` links. Extend `verify_status()` to check that the summaries are consistent with `errors.total`. Verify with a test that a fixture error record holding a raw value produces a summary with no raw value, message, path or URL.
- [x] 7.4 Add `public/schemas/status.schema.json`, set `schema_version: 2`, and keep every v1 field. Verify with `tests/test_status_json.py`: the file validates against the schema, every v1 field is present with the same type, and every `known_limitations` URL under the data host maps to a file in `public/`.
- [ ] 7.5 Have the user review the coverage denominators and `null_reason` texts. Then regenerate `public/status.json` and confirm `uv run python scripts/build_status.py --check` exits 0.

## 8. Root agent index

- [x] 8.1 Generate `public/llms.txt` from `status.json`, the catalogue, schemas, READMEs, registry, glossary, bindings and metrics, with the four analysis rules in the summary (design D8). Verify with `tests/test_llms_index.py`: every dataset in `status.json` is listed, every data-host or relative link maps to a file in `public/`, the four rules are present, and a removed fixture file fails the check.

## 9. README count accuracy

- [ ] 9.1 Fix the root `README.md` dataset count and add the missing `spc-meetings` and `transport-raci` rows. Extend `tests/test_readme_dataset_counts.py` to check the stated count and the table rows against `status.json`. Verify that the test passes and fails on a fixture with a missing row.
- [ ] 9.2 Add `<!-- count:<name> -->` markers and correct values for the public-bodies crawled-body count and the public-body-actions observation count. Add the marker checker, which fails on unknown names and on mismatches (design D9). Verify with `uv run pytest tests/test_readme_dataset_counts.py -q`, plus a fixture with a stale value and one with an unknown marker.

## 10. Publication record and integration

- [ ] 10.1 Add `public/CHANGELOG.md` entries for the four new vocabularies, `bindings.json`, `metrics.json`, `registry.json`, `glossary.md`, `llms.txt` and the `status.json` v2 bump, stating that v2 is additive. Verify the existing CHANGELOG tests pass.
- [ ] 10.2 Run the full verification and confirm every command passes:
  - `uv run python scripts/build_semantics.py --check`
  - `uv run python scripts/build_status.py --check`
  - `uv run pytest tests/ -q`
  - `cd pipelines/foi_pipeline && uv run pytest tests/ -q`
  - `uv run pyright`
- [ ] 10.3 Review the generated `public/` diff with the user before merge, confirming no existing dataset row, field value or concept URI changed. Verify with `git diff --stat main -- public/`, and check that the only existing files touched under `public/` are `status.json`, the two dataset READMEs and the CHANGELOG.

## Workflow follow-up

- Follow-up changes:
  - fix the `known_issues` schema mismatch in `foi-disclosures.schema.json`;
  - write active-travel withheld counts to a committed file, so `coverage.withheld` can be computed;
  - canonicalise FOI `review_status`.
- Stage 2 of the report (the `funding_stream` vocabulary and the draft 66-domain policy scheme) and the Stage 3 pilots are separate changes.
- Archive this change once it is merged and published.
