# plan-targets Specification

## Purpose

Publishes each Plan edition's targets as machine-readable rows with their source cell/page and a confidence value, so readers can compare values and units across editions without parsing or guessing KPI cells.

## Requirements

### Requirement: targets.json is published for each Plan edition that contains targets

Each published Plan edition with target/KPI tables SHALL include `targets.json` at its `bundle.tar.gz` root and publish the same bytes loose at `/documents/{doc_slug}/targets.json`. Shape: `{doc_slug, contract_version, targets:[{metric, metric_key, sector, year, value, unit, baseline_year, baseline_value, source_cell, source_table, source_page, confidence}]}`. Documents with no target tables SHALL publish no `targets.json`. Building twice from the same inputs SHALL give identical bytes.

#### Scenario: CAP edition with targets

- **WHEN** `climate-action-plan-2026-2027` is published and its target tables are present
- **THEN** its bundle contains `targets.json` loose and in the tar with identical bytes, and each row cites `source_table`, `source_cell` and `source_page`

### Requirement: Target cells are emitted only from an unambiguous reading

Extraction SHALL read published target/KPI tables with the PDF text layer. A row SHALL emit a parsed `value` and `unit` only when the text-layer geometry gives one unambiguous reading. A split, garbled or ambiguous cell (for example "280,0006") SHALL emit `value: null`, `confidence: low`, or use a curated `target_overrides` entry with evidence and then `confidence: high`. Values SHALL NOT be guessed from layout alone.

#### Scenario: Clean KPI cell

- **WHEN** a target cell's text layer prints one number and unit in one cell
- **THEN** the row carries the number, unit and `confidence: high`

#### Scenario: Garbled or split cell

- **WHEN** a KPI cell is garbled such that two readings are possible
- **THEN** the row has `value: null`, `confidence: low`, and its source table/cell/page are still published; a curator may add a `target_overrides` entry with evidence to correct it

### Requirement: metric_key is stable across editions

`metric_key` SHALL be a lowercase kebab identifier derived from metric wording and canonicalised by curated `metric_aliases` in `plan_targets.yml`. The same metric with different wording across editions SHALL share one `metric_key`, while `metric` keeps the edition's wording. Rows SHALL carry `sector` (from `cap-sector-taxonomy` or null), `year`, `baseline_year` and `baseline_value` (integers or null).

#### Scenario: Wording drift shares a key

- **WHEN** CAP 2025 and CAP 2026/2027 state the same target with different wording that `metric_aliases` maps to one key
- **THEN** both `targets.json` rows have the same `metric_key`, each with its own `metric` text

#### Scenario: Unknown metric wording

- **WHEN** a metric wording is absent from `metric_aliases`
- **THEN** a deterministic fallback key is derived from the wording, and an audit lists it for curator review; no alias is invented

### Requirement: Curated overrides are validated and cited

`plan_targets.yml` SHALL be validated strictly. Each `target_overrides` entry SHALL give the document slug, `source_table`, `source_cell`, `source_page`, corrected `value`/`unit`/`metric` as needed, non-empty `evidence` and `reviewed_on`; an override naming a missing document or cell fails validation. `metric_aliases` entries give raw wording, optional sector/doc context, `metric_key` and a non-empty `reason`. Any malformed or unknown key stops the run naming the entry.

#### Scenario: Override fixes one cell

- **WHEN** a curator adds a `target_overrides` entry for a garbled CAP24 Table 14.5/14.6 cell with evidence
- **THEN** the published row has the corrected value, `confidence: high`, and the source cell/page; the override is listed in the change record

#### Scenario: Unknown override target

- **WHEN** an override names a table/cell not present in the document
- **THEN** validation fails, naming the document and cell

### Requirement: targets.json is an additive optional bundle file

`targets.json` SHALL be published as an additive optional file under the next minor contract version (3.6.0 in this landing). A missing file SHALL mean the document publishes no targets, not an error. Extraction SHALL NOT modify section HTML or slugs and SHALL be deterministic.

#### Scenario: Contract version

- **WHEN** `index.json` is written after `targets.json` is added
- **THEN** its `version` has major 3 and a higher minor than before, and the contract lists `targets.json` at §2 and §4
