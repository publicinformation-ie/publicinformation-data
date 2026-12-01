# Proposal

## Why

The transport RACI is organised by a level 4 decomposition of COFOG, but its published views show only the grouping ID (`RT1`) and the official class (`04.5.1`). Since version 0.15.0 those terms are published as `cofog-1999-x-transport` with notations such as `04.5.1.1`, so a reader who wants to sort, filter or cite the RACI by classification has to open a second file and join on `grouping_id`. The notation should be where the data is.

## What Changes

- Add `l4_code` and `l4_label` to `rows.csv` and `raci-wide.csv`, directly after `cofog_label`. `l4_code` is the grouping's level 4 notation (`04.5.1.1`), or `x-none` for the one grouping with no COFOG anchor; `l4_label` is the grouping's name. **BREAKING**: every column after `cofog_label` shifts position.
- Add `l4_code` and `l4_uri` to each activity's groupings in `transport-raci.json`, and to the closed schema's `grouping` definition.
- Keep `grouping_id`, `cofog_code` and `cofog_label` exactly as they are: the grouping ID remains the join key to `transport-activity`, and the COFOG class remains the official anchor. The level 4 terms are an extension of that class, not a replacement.
- Go to version `0.16.0`, published at `public/v0.16.0/transport-raci/`, and correct the dataset spec's version pin, which still says `0.14.0` although `0.15.0` is published.
- Document the new columns in the CSVW metadata, the README, `METHODOLOGY.md` and `llms.txt`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport-raci-dataset`: the published version becomes `0.16.0`; `rows.csv` and the wide view carry the level 4 code and label of the primary grouping; the nested JSON's grouping nodes carry the level 4 code and term URI.

## Impact

- Changed: `scripts/build_transport_raci.py` (columns, JSON node, CSVW column docs, version), `public/latest/transport-raci/` and the new `public/v0.16.0/transport-raci/`, `public/schemas/transport-raci.schema.json`, `public/catalog/dataset-transport-raci.ttl` (version), `public/CHANGELOG.md`.
- Unchanged: `reference/transport-raci/*`, the official COFOG vocabulary, the level 4 vocabulary, every assignment and every role.
- Tests: extended `tests/test_transport_raci_dataset.py`, `tests/test_transport_raci_vocabularies.py` and the schema test.
- Depends on the `l4_code` column introduced by `feat/cofog-l4-vocabulary` (PR #37): this change is stacked on that branch.
- No network, LLM, Apify or database use. Publishing happens only when the generated `public/` diff is reviewed and merged.
