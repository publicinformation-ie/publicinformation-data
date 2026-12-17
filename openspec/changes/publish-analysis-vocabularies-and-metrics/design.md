# Design

## Context

For motivation, see `proposal.md` and `reports/Glossary and taxonomy for LLM analysis.md`. This change implements only Stage 1 of that report. How things work today:

- **Vocabulary generators:** each family has its own generator (`scripts/build_cofog_vocabulary.py`, `scripts/build_cofog_l4_vocabulary.py`, `scripts/build_transport_raci.py`, `pipelines/spc_pipeline/scripts/build_vocabularies.py`). Each writes its own Turtle, CSVW and resolver HTML, and none shares a helper in `src/lib`.
- **Hand-authored vocabularies:** `body-type`, `foi-scope`, `motion-status`, `action-status` and `action-relationship` are CSV with CSVW only. They have no Turtle and no `/ns/` page. Their URIs already appear in published data (for example `ns/motions#Carried`).
- **FOI code maps:** canonical decision statuses (9) and requester types (16) live in `src/lib/status_map.py` and `src/lib/requester_type_map.py`.
  - Aliases are dicts in code, and the requester map also has no-data sentinels.
  - `review_status` is only header-mapped, never canonicalised.
  - The per-body files carry `known_issues` as `{field, issue_type, raw_value}` objects, while `public/schemas/foi-disclosures.schema.json` declares a string array.
- **`status.json`:** `public/status.json` is written by `scripts/build_status.py` from `scripts/status_datasets.yml` (`schema_version: 1`, 15 datasets).
  - Error totals come from local, gitignored `errors.json` files at refresh time.
  - `verify_status()` checks only fields it can recompute from `public/`.
  - There is no schema for `status.json`.
- **Committed vs gitignored inputs:** `pipelines/minutes_pipeline/steps/export_motions/held_back.json` is committed. Active-travel withheld rows exist only in the gitignored `export_allocations/output.json`.
- **README counts:** the root README table is checked by `tests/test_readme_dataset_counts.py`. The other README counts are hand-written and unchecked.
- **Dependencies:** no new Python dependencies are allowed. PyYAML is already used (`documents.yml`).

## Goals / Non-Goals

**Goals:**
- One shared, fail-closed generator for new project-owned schemes, with a check mode.
- Publishing semantics is a pure function of committed sources and committed `public/` data, so CI can check it.
- Every published number about coverage, held counts or examples is either computed or `null` with a reason.

**Non-Goals:**
- Migrating the COFOG, RACI or SPC generators, or converting the five hand-authored CSV vocabularies to SKOS (report Stage 4).
- The active-travel `funding_stream` vocabulary and the 66-domain policy scheme (Stage 2), and the pilots (Stage 3).
- Fixing the `known_issues` schema mismatch (separate change; see Risks).
- Canonicalising FOI `review_status`.
- A SPARQL endpoint, content negotiation, an OWL ontology, or hierarchy in any new scheme.
- Changing any dataset row, field value, concept URI or `motion_id`.

## Decisions

### D1. Sources live in `reference/semantics/`, as YAML

`reference/` already holds hand-authored registers. The layout is:

- `schemes/<scheme>.yml`: scheme metadata and concepts.
- `registry.yml`: stewardship, licence and status for existing schemes this change does not generate.
- `bindings.yml`
- `metrics/<dataset>.yml`

YAML was chosen over CSV because concepts need multi-line definitions and scope notes. One generator, `scripts/build_semantics.py`, produces every published semantics file, with `--check`. Its output is deterministic, with sorted keys and no timestamps. `dct:modified` is stamped only via `stamp_if_changed`.

*Alternative considered:* one generator per scheme, as now. Rejected, because it is how the repo ended up with four copies of the SKOS/CSVW code.

### D2. A shared library, used only by new schemes

`src/lib/vocabulary_publish.py` takes a validated scheme model and writes the five distributions, the resolver page and the DCAT record.

- Output shapes follow the COFOG files, so consumers see nothing new: CSV starts `uri,notation,name,description`; the CSVW keys and DCAT layout match `dataset-cofog-1999.ttl`.
- Existing generators are not touched. Migrating them is Stage 4, and a migration would put an unrelated diff in published files.

### D3. FOI schemes take membership and aliases from code, and definitions from YAML

The scheme YAML holds notation, preferred label and definition for each canonical value. At generation time the generator imports `status_map` and `requester_type_map`. It then:

- fails if the canonical sets differ from the YAML;
- reads the alias dicts and publishes them as `skos:hiddenLabel`, excluding the requester no-data sentinels.

Code remains the only source of aliases, so they cannot drift. The YAML is the only source of meaning.

- **Notation:** the lowercase hyphenated slug of the canonical value (`part-granted`, `handled-outside-of-foi`).
- **Preferred label:** the exact canonical string.
- **Known-issue concepts:** notation is the `issue_type` (for example `UnrecognizedRequesterType`). Membership is checked against every `issue_type` in `public/latest/foi-disclosures/bodies/*.ndjson`.

*Alternative considered:* move the maps into YAML and have the code read them. Rejected for Stage 1: it changes pipeline behaviour code paths, and the agreement test gives the same safety.

### D4. Missingness is one flat scheme with a `verified` flag

There are nine concepts (see spec). Each has a boolean `absence_verified`, published as a custom property `pi:absenceVerified` in the Turtle and as a column in the CSV after the four standard columns. `held` (an item the project holds back pending review) is added to the report's list, because motions and documents both use it and it differs from `withheld` (the source withheld it, or the value was unreadable).

### D5. Bindings cover three datasets fully, others only where vocabularies exist

**Full bindings** (every enum field and every FOI canonicalised field) are made for `motions`, `active-travel-allocations` and `foi-disclosures`. For motions:

| Field | Binding |
|---|---|
| `status` | `scheme` → `motion-status`, plus `not_recorded` → `missingness#not_recorded` (`exact`) |
| `meeting_type` | `unbound` |
| `municipal_district`, `committee` | `unbound` (vocabulary work in `minutes-committee-vocabulary`) |

For active travel:

| Field | Binding |
|---|---|
| `funding_stream` | `unbound` (Stage 2) |
| `project_code_provisional` | caveat only |
| withheld rows | `missingness#withheld` |

For FOI:

| Field | Binding |
|---|---|
| `decision_status` | `scheme` → `foi-decision-status` |
| `requester_type` | `scheme` → `foi-requester-type` |
| `known_issues[].issue_type` | `scheme` → `foi-known-issue` |
| `review_status` | `unbound` |
| blank dates | `missingness#unknown` |

**Partial, `scheme`-level bindings** are added for fields that already have a vocabulary: actions `status` and `relationship`, public-bodies `body_type` and `foi_scope`, the SPC enum fields and the RACI fields. **Missingness-only bindings** cover RACI `not_assessed`, SPC `not_stated`, staff-numbers `unmatched` and held documents. The partial bindings are what make the glossary's "same word, different meaning" section work.

A state that applies to whole rows rather than to a field value (withheld active-travel rows, held motions, held documents) uses the field `*`, and its caveat says the rows are absent from the published file. A binding on an array-of-object field uses a dotted path (`known_issues[].issue_type`). The `scheme`-binding value check reads the dataset's primary CSV or ndjson in `public/latest/`.

For an existing CSV-only vocabulary, the scheme URI comes from `registry.yml` (for example `https://data.publicinformation.ie/ns/motions`), and concept URIs come from its CSV `uri` column.

### D6. Metric formulas are declarative and evaluated in pure Python

A small evaluator (`src/lib/metric_eval.py`) reads the dataset's published CSV with the `csv` module. It supports:

- aggregates: `count`, `count_distinct`, `sum`, `ratio`;
- filter operators: `eq`, `in`, `not_in`, `gte`, `lte`, `blank`, `not_blank`;
- group-by on a field or on `year(<date field>)`.

Missingness exclusion is automatic for `ratio` denominators via bindings, unless the metric sets `include_missing: true` and gives a reason. Worked examples are computed by the generator and stamped with the dataset's `content_sha256` from `status.json`, so check mode fails whenever data and examples diverge.

*Alternatives considered:* SQL text run on DuckDB (a new dependency), or free-text formulas (cannot be tested).

Initial metrics, to be reviewed by the user before publication:

| Dataset | Metric id | Definition |
|---|---|---|
| active travel | `active-travel.total-allocation-eur` | `sum(allocation_eur)` by `year`, optionally by `public_body_id` and `funding_stream` |
| active travel | `active-travel.recipient-count` | `count_distinct(public_body_id)` by `year` |
| active travel | `active-travel.project-count` | `count_distinct(project_code)` by `year`; caveat: provisional codes |
| active travel | `active-travel.active-travel-stream-share` | `ratio(sum where funding_stream=active_travel, sum all)` by `year` |
| motions | `motions.count` | `count(motion_id)` by `public_body_id`, `year(meeting_date)` |
| motions | `motions.carried-rate` | `ratio(count status in {carried, carried_as_amended}, count status recorded)` |
| motions | `motions.outcome-recorded-rate` | `ratio(count status ≠ not_recorded, count all)`, with `include_missing: true` (it measures recording) |
| motions | `motions.authorities-with-motions` | `count_distinct(public_body_id)` |

### D7. `status.json` v2: coverage is declared per dataset and computed from committed files

`scripts/status_datasets.yml` gains a `coverage` block per dataset. It contains:

- `unit`;
- `denominator`: a named, coded source, or `null` plus `null_reason`;
- `covered` (a named counter);
- `held` and `withheld` counters;
- `known_limitations` (`{title, url}`).

Counters are small named functions in `build_status.py` that read only committed files, so `verify_status()` can recompute them in CI. Proposed denominators, which the user must review before publication:

| Dataset | Unit | Denominator | Covered | Held / withheld |
|---|---|---|---|---|
| motions | local authority | 31, from the `public-bodies` records of local-authority type | distinct `public_body_id` in motions | held from the committed `held_back.json` |
| FOI disclosures | public body subject to FOI | `public-bodies` records whose `foi_scope` is in scope | bodies with at least one disclosure row | none |
| active travel | source document | — | — | withheld: `null` with reason "withheld rows are recorded only in a pipeline output that is not committed" |
| curated reference datasets (COFOG, RACI, vocabularies) | — | `null`, reason "curated reference dataset; no external population" | — | — |
| everything else | — | `null` with a specific reason, until a denominator is agreed | — | — |

Active travel stays `null` until the export also writes its withheld count to a committed file. That is a follow-up rather than this change, because it touches a pipeline.

Sanitised error summaries come from the same local `errors.json` files that already feed `errors.total`, and are written at refresh time as `public/status-errors/<dataset>.json`. They contain only `{step, error_type, count}`. `verify_status()` checks that they are consistent with `errors.total`, as it already does for totals.

`public/schemas/status.schema.json` describes v2. `schema_version` goes from 1 to 2, with a `public/CHANGELOG.md` entry.

### D8. `llms.txt` is generated last

`build_semantics.py` writes `public/llms.txt` after the registry, bindings and metrics. It reads `status.json` for the dataset list, and `public/catalog/`, `public/schemas/` and `public/latest/*/README.md` for links. Its summary paragraph is fixed text in the generator, covering the four analysis rules.

### D9. README count markers

Count claims are written as `<!-- count:<name> -->229<!-- /count -->`, which renders invisibly. The README test keeps a dictionary from name to a function over the committed `public/` data, and fails on an unknown name or a mismatch. The root README's dataset count and table rows are checked against `status.json`.

## Risks / Trade-offs

- **[Definitions are the expensive, error-prone part]** → The generator refuses empty definitions. Drafts may be machine-assisted, but each scheme YAML records `reviewed_by` and `reviewed_on`, and tasks gate publication on the user's review. No placeholder text is published.
- **[Worked examples change every data refresh]** → They are generated, not typed. Any `transform_*` refresh must be followed by `build_semantics.py`. The check in CI makes a forgotten regeneration fail loudly rather than publish stale examples.
- **[Error totals and summaries depend on gitignored local files]** → This keeps the existing behaviour for totals. Summaries are checked for consistency with totals, not recomputed in CI.
- **[`schema_version: 2` may break a strict consumer]** → The change is additive. The CHANGELOG entry says so, and the v1 fields are unchanged (tested).
- **[Overlapping FOI requester categories invite wrong sums]** → Scope notes warn against summing them, and the glossary repeats the warning. No hierarchy or merging is added in Stage 1.
- **[`known_issues` mismatch stays]** → The binding's caveat documents both forms. A follow-up change fixes the schema, which is a dataset version decision.
- **[Maintenance load]** → Stage 1 adds four actively maintained schemes. Each has a steward in its YAML, and the registry shows any scheme without one as a gap.

## Migration Plan

1. Land the sources, generators and tests, then generate `public/` files on a feature branch.
2. The user reviews the definitions, denominators, metric list and generated `public/` diff.
3. Merge to `main` (this publishes). Rollback is a revert: no URIs are removed or renamed, and v1 `status.json` fields are retained.

## Open Questions

- Whether to add Irish labels for the FOI and missingness concepts. They are optional under the spec, and can be added later once a verified translation source is available.
