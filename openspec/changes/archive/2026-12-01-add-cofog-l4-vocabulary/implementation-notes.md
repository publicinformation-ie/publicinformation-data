# Implementation notes

Recorded while applying the change on branch `feat/cofog-l4-vocabulary`.

## What was built

- `groupings.csv` gained `l4_code` (30 four-segment notations, `X7` → `x-none`)
  and `X6` moved from anchor `09` to `09.6.0`, recorded as a correction with
  source `P14` (UNSD COFOG 1999, class 09.6.0).
- The migration assigns the notations by the documented rule and refuses a
  division anchor or a second unanchored grouping.
- `src/lib/cofog_l4.py` owns the naming pattern; `scripts/build_cofog_l4_vocabulary.py`
  publishes `cofog-1999-x-transport` (JSON, CSV + CSVW, SKOS Turtle) and its
  resolver page, with `--check`.
- `transport-activity` groupings are `skos:exactMatch` their extension terms;
  transport-raci is now `0.15.0` with `public/v0.15.0/transport-raci/`.
- The extension has its own DCAT record, and the COFOG README, resolver page and
  catalogue record link to it.

## Deviation from design.md decision 3

The decision said `activity_cofog.csv` would keep its `09` entries for `X-10`,
`X-11` and `X-12`. The migration derives those rows from the grouping's anchor,
so re-anchoring `X6` moved them to `09.6.0`; keeping `09` would have stopped the
migration reproducing the master. The rows were updated and the design and
specs corrected. It is a content fix, recorded in the CHANGELOG.

## Verification (2026-12-01)

| Check | Result |
|---|---|
| `scripts/build_cofog_vocabulary.py --check` | all distributions match |
| `scripts/build_cofog_l4_vocabulary.py --check` | all distributions match |
| `scripts/build_transport_raci.py --check` | all outputs match |
| `uv run pytest tests/ -q` | 832 passed, 7 skipped |
| `uv run pytest pipelines/spc_pipeline/tests -q` | 257 passed, 1 skipped |
| `uv run pytest pipelines/document_pipeline/tests -q` | 600 passed, 4 skipped |
| `cd pipelines/foi_pipeline && uv run pytest tests/ -q` | 2023 passed |
| `uv run pyright` | 0 errors |

The root suite needs the gitignored `public/latest/foi-disclosures/foi-disclosures.csv`;
`uv run python scripts/build_foi_combined.py` generates it. It is unrelated to
this change.

## `public/` review

Only the extension files, `public/ns/cofog-1999-x-transport/`, and
`public/v0.15.0/transport-raci/` are additions. The four official COFOG
distributions and `public/schemas/spc-meetings.schema.json` are absent from the
diff. Every relative link on both resolver pages resolves on disk.
