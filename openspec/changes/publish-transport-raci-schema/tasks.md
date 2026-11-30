# Tasks

Bump the version first. `VERSION_DIR` currently points at `v0.13.0`, so a regenerate after any metadata change but before the bump would rewrite the frozen 0.13.0 folder. Do not run the generator in write mode until group 1 is done.

## 1. Version 0.13.1 and the released-version list

- [x] 1.1 Set `VERSION = "0.13.1"` in `scripts/build_transport_raci.py` and derive `VERSION_DIR` from `VERSION`. Verify: `git grep -n '0\.13\.0' scripts/build_transport_raci.py` returns only the generated-list code path, if any, with no hard-coded folder.
- [x] 1.2 Replace the hand-kept `- [Version x]` lines in `build_llms()` with a list built from the `public/v*/transport-raci/` folders plus `VERSION`, sorted by numeric version, newest first. Add a test asserting that `llms.txt` links every `v*/transport-raci/README.md` on disk. Verify: the new test passes, and `llms.txt` now lists 0.11.0 and 0.12.0.
- [x] 1.3 Run the generator, then `git status --porcelain public/v0.13.0`. Verify: `public/v0.13.1/transport-raci/` exists, `v0.13.0/` shows no changes, and `pytest tests/test_transport_raci_dataset.py` passes. Update any test that pins `0.13.0` as the current version.

## 2. CSVW metadata

- [x] 2.1 Add `TABLE_DOCS` and `COLUMN_DOCS` (description, datatype, required, separator) covering every column of all 8 published tables. Move the existing `no_local_authority_role` boolean/`null`/description and the role `evidence` description into them unchanged. Reuse the catalogue's per-table descriptions for `TABLE_DOCS`. Verify: `build_catalogue()` reads its descriptions from `TABLE_DOCS`.
- [x] 2.2 Rewrite `metadata_bytes()` to emit:
  - a table `dc:description`;
  - a `dc:description` and datatype on every column, with `assessed_lines` as `integer`;
  - `required` on key and never-empty columns;
  - `separator: ";"` on `sources.urls` and `raci-wide.sources`;
  - `foreignKeys` (roles, sources and wide → assignments; assignment-sources → sources; assignments.variant → variants; raci-wide.row_id → rows).

  It must raise if a published column has no `COLUMN_DOCS` entry. Verify: a unit test that calls it with an undocumented column expects the error.
- [x] 2.3 Add tests over `latest/transport-raci/*-metadata.json`:
  - every table and column described and typed;
  - column names equal the CSV header, in order;
  - `assessed_lines` is an integer and `no_local_authority_role` is a boolean with `null` `unknown`;
  - the separators are declared;
  - every declared foreign key resolves against the published CSVs, skipping empty cells and trimming split values;
  - `required` columns have no empty cells.

  Verify: the tests pass after regenerating, and they fail if one foreign-key target ID is removed from a temporary copy.
- [x] 2.4 Proofread every new description for governance claims and internal references. Verify: `python scripts/build_transport_raci.py --check` passes after regeneration, including its leak check.

## 3. JSON Schema

- [x] 3.1 Add `json_schema(master)`, which returns a draft 2020-12 schema with `$id` `https://data.publicinformation.ie/schemas/transport-raci.schema.json`. It covers the envelope, activity, grouping, COFOG, coverage, stage, assignment and role objects, each with `additionalProperties: false`, a `required` list and a `description` on every property.
  - Enums: `role` R/A/C/I; `coverage`; activity `status`; COFOG `status`; and the evidence IDs taken from the master evidence levels.
  - Regex patterns for the open ID sets.
  - `no_local_authority_role` as `["boolean", "null"]`.
  - `roles` allows an empty array.

  Write it from `build_all()` to `public/schemas/transport-raci.schema.json`. Verify: the generator writes the file, and `--check` covers it.
- [x] 3.2 Add tests:
  - the schema passes `Draft202012Validator.check_schema`;
  - the published JSON validates;
  - an extra property on one assignment fails;
  - an empty `roles` array passes;
  - the role, coverage and status enums match the spec.

  Verify: `pytest tests/test_transport_raci_dataset.py` passes.
- [x] 3.3 Add `dct:conformsTo <…/schemas/transport-raci.schema.json>` to the JSON distribution in `build_catalogue()`. Link the schema from the README contents list (as `../../schemas/transport-raci.schema.json`, the sibling README form) and from `llms.txt` (as an absolute URL). Verify: a test parses the catalogue with rdflib and finds the triple, and the existing `llms.txt` link-resolution test still passes.

## 4. Release and integration

- [x] 4.1 Regenerate. Then compare `public/v0.13.0/transport-raci/` with `public/v0.13.1/transport-raci/`. Verify: only `*-metadata.json`, `README.md` and `llms.txt` differ, and every `.csv` and `transport-raci.json` is byte-identical.
- [x] 4.2 Add a `## [transport-raci 0.13.1]` entry to `public/CHANGELOG.md` in the 0.13.0 entry's form. It states: schema published, CSVW enriched, `assessed_lines` now typed integer for CSVW readers, version list fixed, no data change, and earlier folders unchanged. Mention the schema in `public/README.md` only if its `schemas/` line needs it. Verify: the entry exists and the CHANGELOG renders.
- [x] 4.3 Run integration checks:
  - `python scripts/build_transport_raci.py --check`;
  - `pytest tests/test_transport_raci_*.py tests/test_transport_policies_dataset.py`;
  - `pyright scripts/build_transport_raci.py`.

  Verify: everything is clean, and `git status` shows no change under `public/v0.13.0/` or earlier version folders.

## Workflow follow-up

- Commit, then push to publish through the existing release path (the user's call).
- Update `reference/transport-raci/handoff_funder_followup.md` with the 0.13.1 release commit, following the earlier handoff entries.
- Archive the change after review. That syncs the delta into `openspec/specs/transport-raci-dataset/spec.md`.
