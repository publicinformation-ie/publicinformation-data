# Tasks

## 1. The level 4 columns in the published views

- [x] 1.1 Add `l4_code` and `l4_label` to the `rows.csv` header immediately after `cofog_label`, read from the primary grouping's `l4_code` and `name`; verify `uv run python scripts/build_transport_raci.py` writes the header `row_id,activity,grouping_id,cofog_code,cofog_label,l4_code,l4_label,stage,coverage,assessed_lines` and that the `RT-02.S2` line reads `RT1,04.5.1,Road transport,04.5.1.1,Road network infrastructure`.
- [x] 1.2 Add the same two columns to `raci-wide.csv` immediately after `cofog_label`; verify the header order and that `RT-02.S2` carries `04.5.1.1` and `Road network infrastructure`, and that the `X-06` and `X-17` lines carry `x-none` with empty COFOG cells.
- [x] 1.3 Describe both columns in the CSVW metadata for both tables, stating the datatype, that `l4_code` is a four-segment COFOG extension notation, and that `x-none` means the grouping has no COFOG anchor rather than a missing value; verify the metadata column names equal the CSV header in order and every column has a non-empty description and a datatype.

## 2. The level 4 term in the nested JSON and its schema

- [x] 2.1 Add `l4_code` and `l4_uri` to each grouping node in `transport-raci.json`, taken from the grouping's master code and the `cofog_l4.term_uri` helper; verify the `RT1` node reads `04.5.1.1` and `https://data.publicinformation.ie/ns/cofog-1999-x-transport#04.5.1.1`, and the `X7` node reads `x-none`.
- [x] 2.2 Add `l4_code` and `l4_uri` (both required, `l4_uri` with `format: uri`) to the `grouping` definition in `public/schemas/transport-raci.schema.json`; verify the published JSON validates against it, that a copy with `l4_code` removed fails, and that a copy with an extra property still fails.

## 3. Release 0.16.0

- [x] 3.1 Bump `VERSION` to `0.16.0`, publish `public/v0.16.0/transport-raci/`, and leave `v0.15.0/` and earlier untouched; verify `scripts/build_transport_raci.py --check` is clean, `latest/` is byte-identical to `v0.16.0/`, and `git status` shows no change under any earlier `v*/` folder.
- [x] 3.2 Add the `public/CHANGELOG.md` entry for `0.16.0`: the four new columns, their position, the **BREAKING** note for positional readers, the JSON and schema fields, and the version; verify the entry names both CSV headers and both JSON fields.
- [x] 3.3 Confirm the catalogue's `owl:versionInfo` and every `dcat:downloadURL` name `0.16.0`; verify by parsing `public/catalog/dataset-transport-raci.ttl` and checking each download URL resolves in the tree.

## 4. Documentation

- [x] 4.1 Update the generated README's column list and `llms.txt` so a reader learns what `l4_code` and `l4_label` are, that the notation comes from the `cofog-1999-x-transport` vocabulary, and that `x-none` means no COFOG anchor; verify both files mention `l4_code` and `x-none`, and that every link in `llms.txt` resolves.
- [x] 4.2 Add a paragraph to `METHODOLOGY.md` explaining the four columns as a hierarchy (grouping, official class, level 4 term) and that the level 4 term is project-defined; verify the text names `04.5.1.1` and the extension vocabulary.

## 5. Verification and review

- [x] 5.1 Run `uv run pytest tests/ -q`, `uv run pytest pipelines/spc_pipeline/tests -q`, `uv run pytest pipelines/document_pipeline/tests -q`, `cd pipelines/foi_pipeline && uv run pytest tests/ -q`, `uv run pyright`, and `uv run python scripts/build_transport_raci.py --check`; verify all pass and record the counts in the change's implementation notes.
- [x] 5.2 Review the generated `public/` diff: only `latest/transport-raci/`, `v0.16.0/transport-raci/`, the schema, the catalogue, the four transport vocabularies (their `owl:versionInfo` line only, because they carry the dataset version), the CHANGELOG and the two documentation files change; verify no assignment, role, source or master-data table is touched.
- [x] 5.3 Rebase the branch onto `main` once `feat/cofog-l4-vocabulary` (PR #37) has merged, so the PR shows only this change; verify `git diff --stat main` lists no COFOG-extension files.
