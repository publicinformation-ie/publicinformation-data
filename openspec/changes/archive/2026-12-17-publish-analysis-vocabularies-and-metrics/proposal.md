# Proposal

## Why

The report `reports/Glossary and taxonomy for LLM analysis.md` found that what most often blocks accurate LLM analysis of this data is meaning that is not written down, not the lack of an ontology:
- The canonical FOI outcomes and requester types exist only in Python.
- Absence is written eight different ways (`not_recorded`, `not_assessed`, `not_stated`, `unmatched`, withheld, held, blank, failed), and each means something different.
- `status.json` has error totals but no coverage denominators.
- Three hand-written READMEs give counts that contradict the data.

The strongest controlled evidence favours metric definitions and explicit data-to-concept bindings. This change carries out the report's **Stage 1** ("publish the implicit and define metrics"), which writes down what the repository already knows and checks it. Stages 2–4 are out of scope, as is any taxonomy beyond what is already published.

## What Changes

- **Shared generator for project-owned vocabularies.** It reads one reviewed source per scheme and emits SKOS Turtle, JSON, CSV with CSVW, a Markdown page and an `/ns/<scheme>/` resolver page.
  - It fails closed on a missing definition, a duplicate label, a broken reference or a deleted concept.
  - It has a `--check` mode, as the COFOG generator does.
- **Three FOI vocabularies, generated from the code maps they must agree with:**
  - decision status: the 9 values in `src/lib/status_map.py`;
  - requester type: the 16 values in `src/lib/requester_type_map.py`;
  - known-issue type: the six `field`/`issue_type` pairs in published rows.

  The known raw-string aliases are published as hidden labels. Review handling is **not** published, because there is no canonical map for it; making one would be new canonicalisation work.
- **A missingness and coverage vocabulary:** `not_recorded`, `not_assessed`, `not_stated`, `unknown`, `unmatched`, `withheld`, `held`, `failed`, `not_applicable`. Each term has a definition that says whether the absence is verified.
- **Data-to-concept bindings** for motions, active-travel allocations and FOI disclosures. Each binding links a field (and, where needed, a raw value) to a concept or vocabulary, with a match level, the vocabulary version and a caveat. Every enumerated field in those datasets' JSON Schemas must be bound, or be listed as a known gap.
- **Metric definitions** for active-travel allocations and motions: a plain-language definition plus a declarative formula, with numerator/denominator, unit, filters, time grain, source columns, coverage caveat and a worked example. A test recomputes each worked example from the published data.
- **A vocabulary registry and glossary view:** `registry.json` plus a generated glossary page covering every published scheme, existing and new. The glossary includes generated "same word, different meaning" entries for overloaded field names (`status`, `type`, `role`, `kind`, `topic`).
- **`public/status.json` schema version 2:**
  - New per-dataset fields: a `coverage` block (a declared denominator or an explicit `null` with a reason; covered, held and withheld counts) and `known_limitations` links.
  - A link to a sanitised, published error summary (counts by step and error type, no raw values).
  - A JSON Schema for `status.json`.

  **BREAKING** for any consumer that rejects unknown `schema_version` values. Recorded in `public/CHANGELOG.md`.
- **A generated root `public/llms.txt`** linking the datasets, schemas, catalogue, registry, glossary, bindings, metrics and status.
- **README count fixes, with tests:**
  - The root README says "thirteen datasets" but 15 exist, and its table is missing `spc-meetings` and `transport-raci`.
  - The `public-bodies` README says 229.
  - The `public-body-actions` README says 998 observations.

  Tests stop these claims drifting from the data again.

## Capabilities

### New Capabilities

- `local-vocabulary-publication`: the source format, generated distributions, resolver pages, catalogue records, fail-closed validation and deprecation rules for project-owned SKOS schemes.
- `foi-vocabularies`: the FOI decision-status, requester-type and known-issue-type schemes, and their agreement with the pipeline's code maps.
- `missingness-vocabulary`: the shared scheme of absence and coverage states, and how each dataset's absence values map to it.
- `dataset-semantic-bindings`: the machine-readable links from dataset fields and values to concepts, and the completeness rule for enumerated fields.
- `dataset-metric-definitions`: governed metric definitions with executable, tested worked examples.
- `vocabulary-registry`: the generated registry of all published schemes and the glossary view over them.
- `dataset-status-report`: the `public/status.json` contract, including coverage, held counts, limitations and error-summary links.
- `agent-index`: the generated root `llms.txt`.
- `dataset-readme-accuracy`: tests that published README counts agree with the data.

### Modified Capabilities

(none). The existing dataset and vocabulary specs keep their requirements. The `motion-status`, `funding_stream` and FOI fields gain bindings, but no field values, URIs or schemas change.

## Impact

- **New sources:** `reference/semantics/` (scheme sources, bindings, metric definitions, scheme stewardship metadata).
- **New code:** `src/lib/vocabulary_publish.py` (shared generator), `scripts/build_semantics.py` (schemes, registry, glossary, bindings, metrics, `llms.txt`, with `--check`).
- **Changed code:** `scripts/build_status.py`, `scripts/status_datasets.yml`.
- **New published files:**
  - `public/vocabularies/foi-*.{ttl,json,csv,csv-metadata.json,md}` and `public/vocabularies/missingness.*`;
  - `public/ns/foi-*/` and `public/ns/missingness/`;
  - `public/vocabularies/registry.json` and `glossary.md`;
  - `public/semantics/bindings.json` and `public/semantics/metrics.json`;
  - `public/status-errors/<dataset>.json`;
  - `public/schemas/status.schema.json`;
  - `public/llms.txt`;
  - DCAT records in `public/catalog/`.
- **Changed published files:** `public/status.json` (v2), `README.md`, `public/latest/public-bodies/README.md`, `public/latest/public-body-actions/README.md`, `public/CHANGELOG.md`.
- **Tests:** new tests under `tests/`, plus updates to `tests/test_status_json.py`, `tests/test_build_status.py` and `tests/test_readme_dataset_counts.py`.
- **No** pipeline re-runs, no paid steps, no new Python dependencies, and no changes to dataset rows, field values or concept URIs.
- **Human review is required for:** every concept definition, the denominator chosen for each dataset, and the generated `public/` diff before merge. Merging to `main` publishes.
- **Known contract mismatch, recorded but not fixed here:** `foi-disclosures.schema.json` declares `known_issues` as a string array, but the per-body files hold `{field, issue_type, raw_value}` objects.
