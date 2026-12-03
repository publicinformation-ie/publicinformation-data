# Tasks

Paths are relative to `pipelines/document_pipeline/experiments/2026-11-22-pdf-to-html-bakeoff/` unless stated. Groups 0–2 and 4.1 need no GPU. Every task in group 3 and group 5 needs the GPU free and explicit approval for that run.

## 0. One home for results (no GPU)

- [x] 0.1 Record `shasum -a 256` of `rubric.json`, `versions.md` and `determinism.json` in `/Volumes/ext/opencode-worktrees/eager-walrus/pipelines/document_pipeline/experiments/2026-11-22-pdf-to-html-bakeoff/results/`. Copy `rubric.json` to `rubric.before-vlm.json` beside it as a snapshot. Move that `results/` directory into this checkout's experiment directory with `mv` (same volume). Verify that the three hashes match after the move, that `git status --short` shows no tracked change, and that `review.py` starts and serves `results/review/index1.html`.

## 1. Environment and pins (no GPU)

- [x] 1.1 Commit `requirements.in` for the row environment: `docling[vlm]==2.155.0`, `mlx-vlm>=0.8.1`, `transformers>=5.23.0`, `pymupdf`. The floors are needed because the `vlm` extra allows `mlx-vlm>=0.7.0` and `transformers>=4.42`. Build `results/envs/docling_vlm/` from a hash-locked `requirements.lock`. Verify that `python -I -c "import docling, mlx_vlm, transformers"` succeeds, and that the lock records `docling 2.155.0`, `docling-core`, `mlx-vlm >= 0.8.1` and `transformers >= 5.23.0`.
- [x] 1.2 Set `HF_HOME` to a directory on `/Volumes/ext` for these runs. Record `df -h /` and `df -h /Volumes/ext` before and after the model download. Verify that `~/.cache/huggingface` did not grow.
- [x] 1.3 Make sure that the presets resolve without downloading weights: `VlmConvertOptions.from_preset("granite_docling_v2_500m", engine_options=MlxVlmEngineOptions())` gives repo id `ibm-granite/granite-docling-v2-500m`, `response_format` DOCLANG, `scale` 2.0 and `max_new_tokens` 8192, and `granite_docling_v2_2b` gives `ibm-granite/granite-docling-v2-2b` with 16384. Record both in `results/versions.md`.
- [x] 1.4 Download the 500M weights with `docling-tools models download` for `granite_docling_v2_500m` into the `HF_HOME` of 1.2 (network, no GPU). Record the download size and the Apache-2.0 licence from the model repository metadata in `results/versions.md`.

## 2. Harness wiring (no GPU)

- [x] 2.1 Register `docling_vlm_500m`, `docling_vlm_500m_bt` and `docling_vlm_2b` in both `TOOLS1` lists (`run.py` and `review.py`, which already differ: `run.py` has no `docling_img`), in `SERVED_TOP`, in `PINS` and in the versions output. Add a `--page-set` option to `run.py` (for example `1-5` or `3,4,188`) and keep the existing `--pages N` meaning unchanged. Verify that `run.py --tool docling_vlm_500m --doc <slug> --page-set 1-5 --force` parses and builds the worker command with the page set, and that the existing rows build the same commands as before.
- [x] 2.2 Write `worker_docling_vlm.py` (runs in `results/envs/docling_vlm`). It uses `VlmPipelineOptions` with `vlm_options=VlmConvertOptions.from_preset(<preset>, engine_options=MlxVlmEngineOptions())`, `doclang.tasks=None`, `batch_size=1`, `generate_picture_images=True` and `images_scale=2.0`. A `--backend-text` flag sets `force_backend_text=True`. It converts each contiguous run of the page set with one `DocumentConverter`. It writes per-page HTML (`export_to_html(page_no=…)`), JSON and Markdown, and `run.json` with: preset, repo id, engine, device, `scale`, `max_new_tokens`, package versions, model load seconds, per-page seconds, peak memory, per-page `conv_res.errors`, and per-page `truncated` (reply without a closing `</doclang>`). Verify with a unit test on a stub converter result that every `run.json` field is present and that page numbers are 1-based PDF indexes.
- [x] 2.3 Build `headings.json` from `TitleItem` and every `SectionHeaderItem` level of the converted pages (DocLang level 1 becomes a `TitleItem`). Verify with a test document that holds a title and two section-header levels that all three levels appear in order.
- [x] 2.4 Add the invented-text signal: for each born-digital page of a VLM row, write the output words that are not in the PyMuPDF text layer of that page to `invented_words.json`. Verify on a fixture page with one inserted word that the list contains exactly that word.
- [x] 2.5 Keep the harness PyMuPDF figure crop as a fallback behind a flag, off by default. When it is on, `run.json` records `images: "cropped-from-source"`. Verify with a test that the flag off writes no crop and no such field.
- [x] 2.6 Teach `review.py` the `not converted` state for page-scoped rows, and keep the write guard and `SERVED_TOP` correct. Verify with a test that a partial row renders `not converted` cells, no blank cell and no server error, and that a POST still writes only `results/rubric.json`.
- [x] 2.7 Update the experiment README: Candidates rows, a Reproduce command (the worker command, and the equivalent `docling --pipeline vlm --vlm-model granite_docling_v2_500m --page-range …` CLI for reference), and a Log entry. Verify that the documented `run.py` command is accepted by the argument parser as written.

## 3. Screening runs (GPU free and explicit approval for each run)

- [x] 3.1 Smoke: pages 1–5 of `climate-action-plan-2023-annex-of-actions` on `docling_vlm_500m`. Verify that the run succeeds on MLX, that `run.json` has no empty provenance field, that pictures carry image data (if they do not, turn on the 2.5 fallback and log it), and that the manifest re-hash passes. Record s/page, model load time and peak memory in `results/versions.md`. If MLX refuses the checkpoint, run the same pages as `docling_vlm_500m_tf` with `TransformersVlmEngineOptions(device="mps")`.
- [x] 3.2 Review pages: the seven hand-review pages and the contents pages of CAP 2023 (p. 3) and the CAP 2023 annex (p. 2) on `docling_vlm_500m`. Verify that each document directory holds exactly its declared pages and that the manifest check reports zero mismatches.
- [x] 3.3 CAP 2025 annex, all 96 pages, on `docling_vlm_500m`. Before the run, compute s/page × 96 from 3.1 and ask if it is more than 30 minutes. Verify that 96 fragments exist, that `run.json` lists any truncated pages, and that the manifest check passes.
- [x] 3.4 Backend-text variant: the born-digital review pages (cycle plan pp. 3–4, transport strategy pp. 188 and 218) on `docling_vlm_500m_bt`. Verify that it writes its own tree, records `force_backend_text: true` and `do_char_normalization`, and leaves `docling_vlm_500m` unchanged.
- [x] 3.5 Determinism: convert `gda-cycle-network-plan-2022` p. 3 twice on `docling_vlm_500m` and append the comparison to `results/determinism.json`. Verify that the entry records byte-identical output or the differing bytes.
- [x] 3.6 Record licence and provenance: Granite Docling V2 weights Apache-2.0 (both sizes) against the new rows in `results/versions.md`. Update the Conclusion's Docling licence item to say Apache-2.0 covers the VLM path only and the 2.151.1 layout, table and OCR weights stay unchecked. Verify that the Conclusion makes no claim that the licence gap is closed for the classic pipeline.

## 4. Review and verdict

- [x] 4.1 Build a structure comparison for the CAP 2025 annex: the new row's `headings.json` beside `docling`, `mineru`, `ours` and `marker1` (from the moved `results/`) and the printed contents page. Count the action rows in the new row's tables against `expected_action_count: 82`. Verify that the table and the count are written to `results/structure_cap2025_annex.md`.
- [x] 4.2 Serve the review page and have the maintainer judge rubric items 2–5 (and item 1 where the page is self-contained) for `docling_vlm_500m` and `docling_vlm_500m_bt` on their pages, with `invented_words.json` shown as evidence for item 4. Have the maintainer judge the CAP 2025 annex structure against its contents page. Verify that `rubric.json` gains entries keyed by the new rows for those pages only and that no earlier row's verdict changes.
- [x] 4.3 Write the screening verdict in the Log and Results: rules 2–3 outcome, cleanliness, invented-text findings, the backend-text comparison, the CAP 2025 annex structure verdict, truncation, s/page, and rule 1 recorded as `not judged — subset scope`. Verify that every statement about the new rows is labelled subset-scoped.
- [x] 4.4 Record the gate decision in the Log: recommend the group 5 follow-ups if the 500M row has no rule 2–3 fail and a usable CAP 2025 annex structure, otherwise close the row and say why. Verify that the decision and its basis are in the Log either way.

## 5. Conditional follow-ups (explicit approval for each)

- [x] 5.1 If 4.4 recommends it, add `docling_vlm_2b` on the 3.2 pages and the CAP 2025 annex, and record peak memory and s/page beside the 500M numbers. Verify that it writes its own tree and leaves every 500M output unchanged.
- [ ] 5.2 If the maintainer approves a full rule 1 check, convert CAP 2023 (284 pp) and the CAP 2023 annex (103 pp) with the chosen row and judge each heading tree against its printed contents. The cached Marker conversions of both documents (`.cache/document_pipeline/conversions/7942f090…` and `467e77c0…`) and `marker1/headings.json` are the comparison. Verify that rule 1 is recorded per document and as a 2-of-3 verdict.

## 6. Integration checks

- [x] 6.1 The experiment is still read-only: re-run the input manifest check over all inputs, and confirm that `git status --short` shows no change to step outputs, `documents.yml`, `pipeline.json`, `converters/` or `public/`.
- [x] 6.2 The existing rows are untouched: run the harness without `--force` for `docling` and confirm that every cell reports cached and skips conversion. Confirm that the `rubric.json` verdicts for `docling`, `docling_img`, `marker1`, `mineru`, `pymupdf4llm` and `ours` are equal, entry by entry, to those in the `rubric.before-vlm.json` snapshot of 0.1.
- [x] 6.3 The README's Candidates table, Log, Results and Conclusion cross-reference each other for the new rows (row name, pins, engine, pages, scope), with no orphan claim and no adoption language.

## Workflow follow-up

- Archive this change after the maintainer reviews the screening verdict. Archiving is not part of the run.
- If a row is promising, open a separate change for adoption (for example a `converters/docling` VLM configuration). This change never switches a converter.
- The Marker rule 1 verdict belongs to `adopt-marker-html-conversion`. The 4.1 table is a reference for it, not a verdict.
