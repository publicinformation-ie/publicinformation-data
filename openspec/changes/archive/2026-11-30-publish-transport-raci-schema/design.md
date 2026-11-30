# Design

## Context

`scripts/build_transport_raci.py` is the single generator for the dataset. It loads the master CSVs, validates them, and builds every output in memory (`build_all()`). It writes them with `stamp_if_changed`, and `--check` fails CI when committed files drift. Every CSVW file comes from one helper, `metadata_bytes(name, fields, primary_key, uri_fields, descriptions)`. That helper types columns `string` or `uri`, except the one hard-coded `no_local_authority_role` boolean. The nested JSON comes from `nested_json()`. The catalogue comes from `build_catalogue()`, which already gives each CSV distribution a `dct:conformsTo` for its CSVW file, but not the JSON distribution.

Sibling datasets keep a hand-written schema at `public/schemas/<name>.schema.json`, unversioned, with a pytest that validates the published file against it (`tests/test_transport_policies_dataset.py`).

Published CSVs and metadata are Git LFS objects.

## Goals / Non-Goals

**Goals:**
- The schema and CSVW metadata cannot drift from what the generator emits. `--check` catches drift, and missing documentation fails the build.
- 0.13.1 carries the same CSV and JSON bytes as 0.13.0. Only metadata, README, `llms.txt` and the catalogue differ.

**Non-Goals:**
- A CSVW table-group file joining all tables, and RDF conversion of the CSVs (csv2rdf).
- Back-filling schemas into earlier version folders.
- Writing real descriptions for the 47 variants. That is master-data work, flagged in the proposal.
- Changing the vocabulary datasets' CSVW under `public/vocabularies/`.

## Decisions

### 1. The generator emits the schema, rather than a hand-written file

A `json_schema(master)` function builds the schema dict. `build_all()` adds it to the outputs at `public/schemas/transport-raci.schema.json`.

- **Why:** `nested_json()` is about 130 lines of hand-assembled dicts. A hand-written schema would drift silently the next time a field is added. Generating it means `--check` flags any change. Closed sets that come from the master stay correct without manual edits: evidence IDs from the evidence-levels table, and activity statuses.
- **Alternative:** a hand-written schema, as the siblings do. It is simpler to read, but `additionalProperties: false` would turn every new JSON field into a test failure, which is a second, delayed signal. The generated file is still a plain committed JSON file that reviewers can read.
- **Not enumerated:** the open sets (party IDs, stage IDs, activity IDs, source IDs, variant IDs) get regex patterns instead. Otherwise every new party or source would be a schema change. The JSON already carries the matching vocabulary URIs, which reusers can resolve.

### 2. The schema is unversioned, at `public/schemas/`, describing the current release

This follows the repo convention, and the `$id` is the stable URL. The schema does not pin `version` with `const`, so older version folders that keep the same shape still validate.

- **Alternative:** a copy inside each `v*/transport-raci/`. It is more precise, but it breaks with the cross-dataset convention and with `README.md`'s single `schemas/` link. If a future release changes the JSON shape, we revisit this and record it in that release's changelog.

### 3. Column documentation lives in one table-keyed dict, and the build fails closed

`COLUMN_DOCS[table][column]` holds a description, an optional datatype override, `required`, and `separator`. `TABLE_DOCS[table]` holds the table descriptions, reusing the catalogue's per-table descriptions so the two cannot diverge. `metadata_bytes()` reads these dicts. Any published column without an entry raises during the build, the same fail-closed pattern as the leak check. This replaces the ad hoc `descriptions` argument and the `no_local_authority_role` special case. The existing boolean, `null` and description text move into the dict unchanged, as the "derived flag is typed" requirement needs.

### 4. Foreign keys are declared in the per-file CSVW, and the tests resolve them

Each child table's metadata gets `tableSchema.foreignKeys` with `reference: {resource: "<parent>.csv", columnReference: "<col>"}`.

- **Why per-file:** the existing per-file metadata URLs are already in the catalogue as `dct:conformsTo` targets and must keep working. Strict CSVW validators only resolve cross-file references inside a table group. So our pytest does the referential check itself, reading the published CSVs.
- **Alternative:** add a `transport-raci-csv-metadata.json` table group. It is better for CSVW tooling, but it is another artifact to maintain. Deferred as a non-goal.

Empty cells (`assignments.variant` is empty on 471 lines) are CSVW null, and null values are exempt from the foreign-key check.

### 5. Separators and trimming

`sources.urls` and `raci-wide.sources` declare `separator: ";"`. CSVW's default `trim: true` strips the space in `"S67; S68"`. The test splits on the declared separator, trims, and checks each source ID exists.

### 6. The version list comes from the disk

`build_llms()` replaces its hand-kept `- [Version x]` lines with the `public/v*/transport-raci/` folders found on disk plus the version being built, sorted by numeric version, newest first. That fixes the missing 0.11.0 and 0.12.0. `VERSION_DIR` is derived from `VERSION`, so a release is a one-constant change.

### 7. Release mechanics

Bump `VERSION` to `0.13.1` and run the generator, which writes `latest/`, `v0.13.1/`, the schema and the catalogue. Add the CHANGELOG entry by hand, following the 0.13.0 entry's form.

## Risks / Trade-offs

- **[Strict schema rejects a future legitimate field]** → The schema is generated next to `nested_json()`, so adding a field means touching both in one place. The test that validates the published JSON fails immediately if they diverge.
- **[CSVW-aware readers now parse `assessed_lines` as an integer]** → This is intended and noted in the changelog. The CSV bytes do not change.
- **[LFS quota]** → The CSVs and JSON in `v0.13.1/` are byte-identical to `v0.13.0/`, so LFS stores no new objects for them. Only about 8 small metadata files are new objects.
- **[Description wording is a public text claim]** → Column descriptions explain structure, not who does what. They avoid governance assertions, and the leak check covers them because they are `.json` outputs.

## Migration Plan

1. Implement and run `python scripts/build_transport_raci.py`. Then run `--check` and pytest.
2. Compare `v0.13.0/` and `v0.13.1/`. Only `*-metadata.json`, `README.md` and `llms.txt` may differ.
3. Commit, then push to publish through the existing release path. Rollback: `latest/` can be regenerated at 0.13.0 by reverting the commit, because `v0.13.0/` was never touched.
