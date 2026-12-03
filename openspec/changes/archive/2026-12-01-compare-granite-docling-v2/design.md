# Design

## Context

The harness is `pipelines/document_pipeline/experiments/2026-11-22-pdf-to-html-bakeoff/`. It runs one Python process per converter row, each in its own venv under `results/envs/<row>/`. It writes `results/<row>/<doc_slug>/` (`run.json`, `headings.json`, `error.json` on failure, and per-page fragments). `review.py` serves the fragments beside the printed page and stores rubric verdicts in `results/rubric.json`. `SERVED_TOP` is an allowlist with a write guard. The run re-hashes the inputs at the end, and the experiment does not write pipeline artifacts. Status: experiment closed 2026-12-01, Marker adopted, Docling 2.151.1 fallback.

The closed experiment's `results/` directory (rows, `rubric.json`, `versions.md`, 4.8 GB of `envs/`) exists only in the `eager-walrus` worktree (`/Volumes/ext/opencode-worktrees/eager-walrus`, branch `experiment/pdf-to-html-bake-off`). It is gitignored, so this checkout has no `results/`. The harness code was merged into this branch.

Two Marker baselines exist and need no new run:

- `eager-walrus/.../results/marker1/<doc>/headings.json` for all 8 bake-off documents, including the three held documents.
- `.cache/document_pipeline/conversions/<source_sha256>/marker-1.10.2-f545c336/` from the `convert_pdfs` step. It holds CAP 2023 (`7942f090…`, 284 pp), the CAP 2023 annex (`467e77c0…`, 103 pp) and the cycle plan (`61ed5b01…`, 30 pp). It does not hold the CAP 2025 annex (`3cbc4198…`, 96 pp), the transport strategy or CAP Q4.

Machine constraints: Mac mini M4, 24 GB unified memory, no CUDA. The boot volume has about 25 GiB free and `/Volumes/ext` about 980 GiB, so `results/envs/` and model caches live on `/Volumes/ext`. Another job holds the GPU now. Conversion runs wait for it, but the environment, pins and harness work do not.

### What Docling 2.155.0 provides (read from the 2.155.0 wheel source)

The release notes name no options, so these facts come from the package source. Docling 2.155.0 requires `docling-core>=2.108.0`.

| Feature | Identifier | Use in this change |
|---|---|---|
| Granite V2 presets | `VlmConvertOptions.from_preset("granite_docling_v2_500m" \| "granite_docling_v2_2b")` | Rows `docling_vlm_500m`, `docling_vlm_2b` |
| Preset defaults | `scale=2.0` (144 DPI), `max_new_tokens` 8192 (500M) or 16384 (2B), `response_format=DOCLANG`, `default_engine_type=AUTO_INLINE` | Record. Do not override in the first pass |
| Engine selection | `from_preset(..., engine_options=MlxVlmEngineOptions())`. Also `TransformersVlmEngineOptions(device=…)` | Force MLX. Do not use `AUTO_INLINE` |
| Engine floors | MLX `mlx-vlm>=0.8.1`. Transformers `>=5.23.0`, bf16 | Explicit floors in the requirements file |
| Page tasks | `VlmConvertOptions.doclang = DocLangOptions(tasks=[DocLangTask.…])`. Tasks: `ocr`, `layout`, `table`, `picture`, `detailed`, `formula`, `code`, `caption`. `None` means the full page | Keep `None` (D4) |
| Backend text | `VlmConvertOptions.force_backend_text` / `VlmPipelineOptions.force_backend_text` replaces each text item's text with the PDF text layer under its bbox | Labelled variant row on born-digital pages (D10) |
| Picture images | `VlmPipelineOptions.generate_picture_images`, `images_scale`. `_finalize_page_output` crops each `PictureItem` from the page image, also for DocLang | Turn on (D5) |
| Batching | `VlmConvertOptions.batch_size` (default 1), CLI `--page-batch-size` | Keep 1 for per-page timing |
| Model prefetch | `docling-tools models download` with `granite_docling_v2_500m` / `granite_docling_v2_2b` | Separate download size and time from conversion time |
| CLI | `--pipeline vlm --vlm-model granite_docling_v2_500m`, `--doclang-tasks`, `--vlm-max-new-tokens`, `--page-range` | Reproduce command |
| Page errors | `conv_res.errors`, for example "No <doclang> XML fragment found in VLM response" | Record per page |
| Crop-based layout pipeline | `docling.experimental.pipeline.layout_crop_vlm_pipeline.LayoutCropVlmPipeline` with `LayoutCropVlmPipelineOptions`. Classic layout model, then 500M on each crop | Out of scope (D11) |
| Char normalisation (2.153.0) | `PdfBackendOptions.do_char_normalization` | Record its value for the backend-text row |

DocLang headings carry a `level` attribute. In `docling-core`, level 1 becomes a `TitleItem` and level n > 1 becomes a `SectionHeaderItem` with level n − 1. The model sets the level page by page, with no view of the whole document.

The Granite Docling V2 500M model card documents Transformers and vLLM only. The 2B card documents MLX. The 500M preset lists MLX as a supported engine, so the smoke test confirms MLX for 500M.

## Goals / Non-Goals

**Goals:**

- Give a screening verdict for the Granite Docling V2 VLM path on the pages the closed experiment judged.
- Give a structure verdict on the CAP 2025 annex, the held document that the 2.151.1 layout pipeline flattens.
- Keep the closed experiment's rows, verdicts and conclusion intact. Add rows and record new licence facts only.
- Make each new row reproducible from recorded pins, configuration and commands.

**Non-Goals:**

- No adoption, and no change to `documents.yml`, `convert_pdfs`, `converters/docling` or any pipeline output.
- No full rule 1 verdict (2 of 3 held documents). CAP 2023 (284 pp) and the CAP 2023 annex (103 pp) are a gated follow-up.
- No Marker rule 1 verdict. The `marker1` headings are shown as a reference only. That verdict belongs to `adopt-marker-html-conversion`.
- No full-corpus conversion, no vLLM (NVIDIA only), no crop-based layout pipeline, no MLX page batching.

## Decisions

### D0. One home for `results/`

The new rows are compared with verdicts that exist only in `eager-walrus`. Before any run, move `eager-walrus/.../results/` into this checkout's experiment directory. Both are on `/Volumes/ext`, so this is a rename. Record the sha256 of `rubric.json` and `versions.md` before and after the move. A copy would leave two `rubric.json` files that drift apart, and a symlink can trip the `review.py` path guard when it resolves paths.

### D1. Add new rows; never touch the 2.151.1 rows

The new rows are `docling_vlm_500m`, `docling_vlm_500m_bt` (D10) and `docling_vlm_2b` (conditional). The `docling` and `docling_img` rows stay byte for byte as the record of the 2.151.1 layout pipeline.

*Alternatives rejected:* bumping the `docling` row in place destroys the evidence for the fallback decision. Replacing both rows has the same problem.

### D2. One separate environment, locked, off the boot volume

`results/envs/docling_vlm/` is built from a committed `requirements.in`: `docling[vlm]==2.155.0`, `mlx-vlm>=0.8.1`, `transformers>=5.23.0`, and the `pymupdf` the harness needs. The `vlm` extra alone allows `mlx-vlm>=0.7.0` and `transformers>=4.42`, which are older than the preset floors, so the explicit floors are necessary. A hash-locked `requirements.lock` records exact versions, including `docling-core`. The repo environment never imports `docling`.

*Alternatives rejected:* upgrading `results/envs/docling` destroys the 2.151.1 row's reproducibility. The 2.151.1 tree has no Granite V2 presets.

### D3. MLX engine, set explicitly

The preset default is `AUTO_INLINE`, which picks an engine at run time. The worker passes `engine_options=MlxVlmEngineOptions()` so the engine is a recorded choice. `run.json` records the engine, the device, the package versions, the preset id, `scale`, `max_new_tokens` and the resolved repo id.

*Risk note:* if MLX refuses the 500M checkpoint, run the same pages with `TransformersVlmEngineOptions(device="mps")` as a second labelled row, `docling_vlm_500m_tf`. Do not overwrite the first row.

### D4. Full-page `<doclang>` prompt, no task restriction

`doclang.tasks` stays `None`, so the model emits headings, paragraphs, lists, tables, formulas, pictures and page furniture, which is everything the rubric scores. Task prompts such as `[<table>]` drop content and make the row incomparable. `detailed` adds generated picture descriptions, which would mix invented text into rubric item 4.

### D5. Figures come from Docling's own picture crop

The worker sets `generate_picture_images=True` and `images_scale=2.0`, the settings that fixed figures in `docling_img`. Docling 2.155.0 crops each `PictureItem` from the page image in the VLM pipeline too. The smoke test checks that the pictures carry image data.

The harness crops the bbox from the source PDF with PyMuPDF only if the smoke test shows pictures with no image data. In that case `run.json` records `images: "cropped-from-source"` and the verdict notes it as a harness intervention.

### D6. Page-scoped runs through a new `--page-set` option

`run.py` already passes `--pages N` to workers with the meaning "the first N pages" (`worker_docling.py`). The new option is `--page-set`, a list such as `3,4,188` or `1-5`, so the two meanings never collide.

Docling's `page_range` takes one contiguous range. The worker therefore converts each contiguous run of the page set with one `DocumentConverter` instance, so the model loads once per process. Page numbers are 1-based PDF page indexes, the same base as the existing `pNNN.html` fragments. The worker exports each page with `export_to_html(page_no=…)`.

`run.json` records the pages converted, per-page seconds, model load time, peak memory, per-page `conv_res.errors`, and whether each reply closed with `</doclang>` (a missing close means the reply hit `max_new_tokens`). `headings.json` comes from the converted pages and includes `TitleItem` and every `SectionHeaderItem` level, so a level-1 DocLang heading is never lost.

Rows are skipped by `run.json` presence unless `--force`, as for the existing rows. `review.py` assumes every row has every page, so it renders `not converted` for pages outside a row's scope.

### D7. Screening set: review pages plus the whole CAP 2025 annex

The screening set is:

1. A 5-page smoke: pages 1–5 of `climate-action-plan-2023-annex-of-actions`, as in the earlier smoke.
2. The seven hand-review pages and the contents pages of CAP 2023 (p. 3) and the CAP 2023 annex (p. 2).
3. The whole CAP 2025 annex (96 pp), which includes its contents page.

The CAP 2025 annex is the document where Docling 2.151.1 and MinerU flatten chapters to h2 and only the in-house chain passes. Structure is the main claim of a document VLM, so it is the most informative document to run. A per-page VLM costs the same per page wherever the page sits, so the whole document is about 96 page-conversions. The smoke timing decides the go: if s/page × 96 is more than 30 minutes, ask before the run.

The whole-annex run gives:

- a structure verdict for that one document, judged against its printed contents page, beside the `docling`, `mineru`, `ours` and `marker1` headings;
- the 82-action invariant (`expected_action_count: 82`) as a machine check on the action tables.

Rule 1 (2 of 3 held documents) stays `not judged — subset scope` until the gated CAP 2023 and CAP 2023 annex runs.

### D8. Licence and provenance land in the existing record

`results/versions.md` gets each row's versions, engine, device, download size and licence. The Candidates table and the Conclusion gain: Granite Docling V2 weights Apache-2.0, both sizes, confirmed from the Hugging Face model metadata on 2026-12-01. This closes the Docling licence item for the VLM path only. The classic pipeline's layout, table and OCR weights at 2.151.1 stay unchecked, and the Conclusion says so.

### D9. Determinism is checked on one page

The worker converts cycle plan p. 3 twice with the same row, and the harness compares the fragment bytes and appends the result to `results/determinism.json`. MLX greedy decoding is expected to be deterministic. The check confirms it.

### D10. A backend-text variant row on born-digital pages

`docling_vlm_500m_bt` sets `force_backend_text=True`, so the PDF text layer under each predicted bbox replaces the model's text. Structure and layout come from the VLM, and text comes from the PDF. This can remove invented text without the text loss of a full VLM read. The row runs on the born-digital review pages only (cycle pp. 3–4, transport strategy pp. 188 and 218). Scanned pages have no text layer and are `n/a`. It records `PdfBackendOptions.do_char_normalization`. The row is cheap and tests the configuration a later adoption change would most likely use.

### D11. Invented-text signal on born-digital pages

A VLM can invent text, which the layout pipeline cannot. For each born-digital page and VLM row, the harness lists the output words that are not in the PyMuPDF text layer of that page and writes them to `results/<row>/<doc>/invented_words.json`. The list is evidence for rubric item 4, not a verdict, because ligatures and hyphenation also differ. It matters most on the maps and infographics (cycle pp. 3–4, CAP Q4 pp. 12 and 20).

### D12. The crop-based layout pipeline stays out

`LayoutCropVlmPipeline` takes structure from the classic layout model and uses the VLM only to read each crop. Structure is the open question, and this pipeline answers it the same way the 2.151.1 rows do. It is a candidate only if the full-page row reads text well but fails structure, and then only as a separate change.

## Risks / Trade-offs

- **GPU busy** → do the move, environment, harness and review work first. Every conversion task waits for the GPU and needs explicit approval.
- **MLX not supported for the 500M checkpoint** (its model card documents no MLX) → the smoke test finds out, and D3 gives the Transformers row.
- **Inconsistent heading levels across pages** → the model sets levels page by page. The CAP 2025 annex structure verdict measures this. It is a finding, not a bug.
- **Reply truncation on dense pages** (500M preset cap 8192 tokens, model card example 16384) → `run.json` records each page without a closing `</doclang>`. A rerun with a higher cap is a new labelled row, not an overwrite.
- **Invented text on infographics and maps** → D11 lists candidate words, the reviewer classifies them, and the D10 row tests the fix.
- **24 GB memory pressure with the 2B model** (about 6 GB bf16 on MLX per its card) → the 2B row waits for the 500M result. Record peak memory, and never run two rows at once.
- **Boot-volume pressure** → venv and weights live on `/Volumes/ext`, with `HF_HOME` set there for these runs.
- **Review page regressions from a partial row** → `not converted` is a tested case, not a silent blank.
- **The `results/` move** → hashes before and after, and the move is a rename on one volume, so it can be undone.

## Migration Plan

None: experiment only. Rollback is deleting the new row directories and venv and reverting the harness edits. Pipeline behaviour and published output are untouched. New verdicts are keyed by row name in `rubric.json`, so removing a row cannot affect earlier verdicts.

## Open Questions

- MLX or Transformers if MLX works but is slow. The smoke timings answer it, and the answer does not change the specs.
- Whether the CAP 2023 and CAP 2023 annex runs (387 pp, full rule 1) happen in this change or a follow-up. Deferred until the CAP 2025 annex verdict exists.
- Whether `eager-walrus` is removed after D0. It is a merged branch, but removing a worktree is the maintainer's call.
