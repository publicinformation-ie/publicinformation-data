# Implementation notes

## What was built

- `rows.csv` and `raci-wide.csv` carry `l4_code` and `l4_label` directly after
  `cofog_label`; the values come from the master's `l4_code` and the grouping
  name, through one `classification_cells` helper.
- `transport-raci.json` grouping nodes carry `l4_code` and `l4_uri`; the closed
  schema's `grouping` definition declares both as required, `l4_uri` as a URI
  with a prefix pattern.
- Release `0.16.0` at `public/v0.16.0/transport-raci/`.
- README, `llms.txt` and `METHODOLOGY.md` explain the three-way classification
  (grouping, official class, level 4 term) and the `x-none` value.

## Corrections made during implementation

- **Frozen release overwritten.** Before the version bump, a build at `0.15.0`
  rewrote `public/v0.15.0/transport-raci/` with the new columns. It was restored
  with `git checkout HEAD -- public/v0.15.0`, and the final build writes only
  `latest/` and `v0.16.0/`. A release build must follow the version bump, not
  precede it.
- **Task 5.2's exclusion was wrong.** The four transport vocabularies carry
  `owl:versionInfo "{VERSION}"`, so a release necessarily changes one line in
  each. The task text now says so; the JSON and Turtle files are otherwise
  unchanged.

## Verification (2026-12-01)

| Check | Result |
|---|---|
| `scripts/build_transport_raci.py --check` | all outputs match |
| `scripts/build_cofog_l4_vocabulary.py --check` | all distributions match |
| `scripts/build_cofog_vocabulary.py --check` | all distributions match |
| `uv run pytest tests/ -q` | 834 passed, 9 skipped |
| `uv run pytest pipelines/spc_pipeline/tests -q` | 257 passed, 1 skipped |
| `uv run pytest pipelines/document_pipeline/tests -q` | 600 passed, 4 skipped |
| `cd pipelines/foi_pipeline && uv run pytest tests/ -q` | 2023 passed |
| `uv run pyright` | 0 errors |

The root suite needs the gitignored `public/latest/foi-disclosures/foi-disclosures.csv`;
`uv run python scripts/build_foi_combined.py` generates it.

## `public/` review

`latest/transport-raci/` and `v0.16.0/transport-raci/` are byte-identical. No
assignment, role, source or master-data table changed. The only other changes
are the schema, the catalogue version, the four transport vocabularies'
version line, the CHANGELOG and the two documentation files. Every earlier
`v*/transport-raci/` folder is unchanged.
