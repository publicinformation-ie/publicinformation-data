# Proposal

> **Status (2026-12-01): not pursued.** The maintainer judged Granite Docling V2
> (Docling 2.155.0, `granite_docling_v2_500m`, VLM pipeline) no improvement over the
> adopted configuration. No row was added to the bake-off, no environment was built,
> and no pipeline output changed. The artifacts are kept so the option, its costs and
> its licence finding stay on record; revisit as a new change if the model is
> reconsidered.

## Why

The PDF → HTML bake-off closed on 2026-12-01. Marker was adopted as the primary converter and Docling 2.151.1 as the fallback. That decision rests on evidence about the old Docling layout pipeline, which flattens the chapter level on the CAP 2025 annex and does not treat vector maps as pictures. On 2026-11-30 IBM released Granite Docling V2 (500M and 2B), a vision-language model (VLM, a model that reads the page image and writes text) that emits structure, tables and pictures in one pass. Docling 2.155.0, the same day, added the `granite_docling_v2_500m` and `granite_docling_v2_2b` presets with an MLX engine for Apple Silicon. So the experiment measured an older configuration of the fallback, not the current one.

Two facts make this urgent:

- The adopted primary (Marker) has an unresolved licence risk: modified OpenRAIL-M weights, GPL-3.0 code and a share-alike question. Granite Docling V2 weights are Apache-2.0 (both sizes, confirmed from the Hugging Face model metadata), which closes the "Docling weights licence not checked" item for the VLM path.
- The VLM pipeline works page by page, so a page costs the same wherever it sits. A whole-document structure check on the 96-page CAP 2025 annex is therefore cheap, unlike the Marker runs.

## What Changes

- Move the closed experiment's `results/` from the `eager-walrus` worktree into this checkout, so the new rows and the old verdicts live in one place.
- Add new labelled bake-off rows for Docling 2.155.0 with Granite Docling V2 on the MLX engine: `docling_vlm_500m`, a backend-text variant `docling_vlm_500m_bt` (PDF text layer under the model's boxes), and `docling_vlm_2b` only if the 500M row is promising.
- Pin a separate locked environment (`docling[vlm]==2.155.0`, `mlx-vlm>=0.8.1`, `transformers>=5.23.0`), so the existing `docling` and `docling_img` rows and their verdicts stay untouched.
- Convert a bounded set: a 5-page smoke, the seven hand-review pages, two contents pages and the whole CAP 2025 annex, about 115 page conversions in total. Full-corpus conversion stays out of scope.
- Judge the new rows with the existing frozen decision rule and hand-review rubric, through the existing review server. Add a machine list of output words absent from the PDF text layer, as evidence of invented text.
- Record the weights licence (Apache-2.0, both sizes) against the open Docling licence item in the bake-off conclusion.
- Leave the Marker decision, the pipeline converters and all published output unchanged. This change produces evidence only.

## Capabilities

### New Capabilities

- `pdf-conversion-bakeoff`: the contract for the read-only PDF → HTML comparison experiment. It covers the frozen decision rule, labelled rows that never overwrite earlier rows, provenance (version, engine, device, licence, download size, page errors), page-scoped runs, harness interventions, heading extraction at every level, and how a new converter or configuration is added and judged.

### Modified Capabilities

None. `document-conversion` and the document pipeline keep Marker as primary and Docling 2.151.1 as fallback until a separate adoption change says otherwise.

## Impact

- `pipelines/document_pipeline/experiments/2026-11-22-pdf-to-html-bakeoff/`: `results/` moved in, new row registration in `run.py` and `review.py`, a new worker, a `--page-set` option, the `not converted` review state, and Log, Results and Conclusion additions. The experiment stays read-only on pipeline artifacts. It writes only `results/` (gitignored).
- A new environment and about 1–6 GB of model weights under `results/envs/` and an `HF_HOME` on `/Volumes/ext`, off the boot volume.
- About 115 pages of local VLM inference on the M4 GPU through MLX, after the current GPU job ends. No paid API, no network service, no database, no publishing.
- No change to `documents.yml`, `pipeline.json`, `converters/`, any step output, or `public/`.
