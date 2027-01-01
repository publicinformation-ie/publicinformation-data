Refer to AGENTS.md for all context and instructions

This repo holds published data. Do not add new interpretive reports or research here; ask the owner.

Research material: `reports/` holds deep-research syntheses and `research_notes/` the per-topic notes behind them. They are agent-written drafts and inputs to human rulings, not evidence: check any claim against the primary source before relying on it.

## Cost rule: `extract_motions` needs explicit permission

The `extract_motions` step (minutes_pipeline) makes a paid model call per file, so it incurs a real cost. **Never run it without explicit permission from the user, given for that run.** This covers every way of triggering it:

- running the step directly (`steps/extract_motions/process.py`);
- running the full pipeline, or any run that includes it (`process.py` with no `--to`, or `--to` at or past `extract_motions`);
- running from an upstream step with `--from` (e.g. `--from transform_minutes_files`) when the window reaches `extract_motions`.

Before any such run, stop and ask. Otherwise bound the run so it ends before the step, e.g. `--to ocr_minutes_files`. Permission for one run does not carry over to later runs, and "run the pipeline" or "go through to export" does not by itself count as permission.

## Cost rule: `extract_spc_items` needs explicit permission

The `extract_spc_items` step (spc_pipeline) makes a paid model call per meeting, so it incurs a real cost. **Never run it without explicit permission from the user, given for that run.** This covers every way of triggering it:

- running the step directly (`steps/extract_spc_items/process.py`);
- running the full pipeline, or any run that includes it (`process.py` with no `--to`, or `--to` at or past `extract_spc_items`);
- running from an upstream step with `--from` when the window reaches `extract_spc_items`.

Before any such run, stop and ask. Otherwise bound the run so it ends before the step, e.g. `--from find_spc_minutes_files --to render_spc_minutes` (starting there also leaves out `find_spc_pages_search`, a paid Apify step). Permission for one run does not carry over to later runs, and "run the pipeline" or "go through to export" does not by itself count as permission. The step caches results by source sha256, model and prompt version, so a re-run with unchanged inputs makes no model call.

## Compute rule: `convert_pdfs` needs explicit permission

The `convert_pdfs` step (document_pipeline) runs a local layout-model converter (Marker, or Docling where a document selects it) over every uncached document. It costs no money, but a first run over the corpus takes hours of local compute, and it may download several GB of models. **Never run it over uncached documents without explicit permission from the user, given for that run.** This covers every way of triggering it:

- running the step directly (`steps/convert_pdfs/process.py`);
- running the full pipeline, or any run that includes it (`process.py` with no `--to`, or `--to` at or past `convert_pdfs`);
- running from an upstream step with `--from` (e.g. `--from extract_pages`) when the window reaches `convert_pdfs`.

Before any such run, stop and ask. Otherwise bound the run so it ends before the step, e.g. `--to extract_annex_status`. Permission for one run does not carry over to later runs, and "run the pipeline" or "go through to export" does not by itself count as permission. The step caches results by source sha256, converter, converter version and config hash, so a re-run where every selected document is already cached converts nothing and needs no permission; if you cannot confirm that every document is cached, ask.
