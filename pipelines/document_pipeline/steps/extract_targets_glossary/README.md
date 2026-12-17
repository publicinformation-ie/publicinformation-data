# extract_targets_glossary

Publishes the machine-readable target/KPI and terminology files for the
published Climate Action Plan editions, before `publish_bundles` packs them:

- `<doc_slug>/targets.json` — rows from curated target/KPI tables in
  `pipelines/document_pipeline/plan_targets.yml`.
- `<doc_slug>/glossary.json` — terms from each edition's glossary section.
- `<doc_slug>/term-aliases.json` — the curated cross-edition term and metric
  wording index, on the newest published edition only.

`publish_bundles` copies each present file inside the bundle and loose at
`/documents/<doc_slug>/<file>` with identical bytes. A document with no target
table or glossary section publishes no corresponding file.

## Inputs

- `assemble_html/output.json` and `assemble_html/bundles/<doc_slug>/sections/`
  — the published section HTML.
- `fetch_pdfs/output.json` — `hold` and `published_date` for the editions.
- `extract_pages/output.json` and `extract_pages/pages/<doc_slug>/*.json` —
  the PDF text layer, used to confirm a target cell has one unambiguous reading
  and to resolve glossary table line splits.
- `plan_targets.yml` and `term_aliases.yml` next to `documents.yml` — strict
  curated inputs; a malformed entry or an override naming a missing cell is
  process-fatal.
- `cap_sectors.yml` (through `actions_pipeline/cap_sectors.py`) — sector codes
  from the section heading. A missing vocabulary yields `sector: null` and an
  audit note, never a guessed sector.

## Extraction rules

Target tables are the curated `target_tables` declarations; without a
declaration for a document the step auto-detects obvious target/KPI captions
and headings. Rows are in source page, table and row order. A value is emitted
only from a clean single-number reading that also matches the PDF text layer;
a split, garbled, range or qualifier cell publishes `value: null` and
`confidence: low`. `target_overrides` fix a cited cell with evidence and
`confidence: high`. `metric_key` is matched by `metric_aliases` (with optional
sector and document context) or falls back to a deterministic kebab identifier;
every fallback key is listed in `audit.json`.

Glossary terms come from each glossary/defined-terms section in source order,
keeping the edition's wording. The PDF table on the page resolves a malformed
HTML table, split cells and wrapped definitions. `glossary_overrides` add or
fix terms with evidence.

`term-aliases.json` is built from `term_aliases.yml` in curated alias order;
each alias's terms are ordered oldest first by edition `published_date`.
`metric` aliases carry a `metric_key` that must exist in an edition's
`targets.json` (or a curated `metric_aliases` key); `term` aliases carry null.

## Options

- `--doc SLUG` limits writes to one document; the newest edition's alias file
  is left untouched when another slug is selected.
- `--dry-run` prints counts and writes nothing.
- `--force` is accepted for the runner; the step always rebuilds.

## Outputs

- `<doc_slug>/targets.json`, `<doc_slug>/glossary.json`,
  `<doc_slug>/term-aliases.json` — packed by `publish_bundles`.
- `audit.json` — fallback `metric_key`s and informational notes (unknown sector,
  cell not found in the text layer).
- `output.json` — one result per Plan edition with counts and presence flags.
