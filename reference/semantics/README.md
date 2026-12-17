# Semantics sources

This folder holds the reviewed sources for the semantics layer. The generator `scripts/build_semantics.py` turns them into files under `public/`. Do not edit the generated files by hand.

| Source | Generates |
|---|---|
| `schemes/<id>.yml` | `public/vocabularies/<id>.{ttl,json,csv,csv-metadata.json,md}`, `public/ns/<id>/index.html`, `public/catalog/dataset-<id>.ttl` |
| `registry.yml` | Stewardship, licence and status of the vocabularies that other scripts publish. Feeds `public/vocabularies/registry.json` |
| `bindings.yml` | `public/semantics/bindings.json` |
| `metrics/<dataset>.yml` | `public/semantics/metrics.json` |
| all of the above | `public/vocabularies/registry.json`, `public/vocabularies/glossary.md` |
| all of the above, and `public/status.json` | `public/llms.txt`, the index for LLM agents (the four analysis rules are fixed text in `src/lib/llms_index.py`) |

## Rules

- Every scheme, the bindings and each metrics file need a `review:` block with `reviewed_by` and `reviewed_on`. Without it the generator refuses to publish. Use `--allow-unreviewed` only for a draft preview.
- Definitions are written for people. The generator refuses empty definitions.
- Concept URIs never change. Deprecate a concept with `status: deprecated` and `replaced_by`. Never delete one.
- The FOI code maps (`src/lib/status_map.py`, `src/lib/requester_type_map.py`) own which values exist and which spellings map to them. The YAML owns the meaning. The generator fails if they disagree.
- A binding that says `exact` or `close` must cite evidence. An `unbound` binding must say why in its caveat.
- A metric formula is data (see `src/lib/metric_eval.py`). A worked example is computed by the generator and stamped with the dataset `content_sha256` from `public/status.json`.

## When to run it

Run `uv run python scripts/build_semantics.py` after:

1. any `transform_*` refresh of a dataset that has bindings or metrics (the worked examples change with the data);
2. any edit to a scheme, the registry, the bindings or a metrics file.

Then run `uv run python scripts/build_semantics.py --check`. CI runs the same check, and a forgotten regeneration fails it.

If a refresh also regenerates `public/status.json` (`uv run python scripts/build_status.py`), run `build_status.py` first. The metric stamps read `content_sha256` from it.
