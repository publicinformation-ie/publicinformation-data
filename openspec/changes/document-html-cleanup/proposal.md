# Proposal

## Why

Documents viewed on publicinformation-web render badly: tables sit stuck together with no vertical space, sections run together, and stray text fragments float between blocks. Two causes, both measured over the 47 published bundles (section HTML):

- **No presentation ships with the documents.** Section fragments and `full.html` carry no stylesheet, no classes, and no spacing — blocks are joined with a single newline (`assemble_html/sanitise.py:274`) and all vertical rhythm is left to the consumer. The only CSS in the published tree styles the library index page, not documents (`publish_bundles/process.py:292-303`). `full.html` is not even a complete document (no doctype/head).
- **Converter artefacts pass the publication gate.** 676 of 1,682 tables are immediately followed by another table; 735 empty `<p>` elements and 15 fully-empty tables are published; table captions are orphan paragraphs with no `<caption>` binding; 156 double-escaped `&lt;sup&gt;`/`&lt;sub&gt;` sequences render as visible text; cell text is hard-wrapped with `<br>` (36,969 occurrences). The sanitiser is a structural allowlist only — it never drops empty paragraphs/tables or repairs escaped markup.

Separately, images were suspected to be systematically lost. Investigation for this proposal found **no loss downstream of the converter**: every converter-listed image file exists (3,684/3,684), published bundles contain exactly the referenced assets (3,341 refs = 3,341 files, 0 missing), and the web seed matches (0 missing). The one converter→published gap is a declared graphic page replaced by a single raster, by design. However, there is **no image-coverage guard** analogous to the text-recall guard, so losses at the PDF→converter seam (e.g. vector charts that emerge only as floating label fragments) are currently undetectable. That gap should be closed as part of this change, fixing only loss classes the audit confirms.

## What Changes

- **BREAKING** Bundle contract bump (from 2.0.0), coordinated with publicinformation-web: ship a standard stylesheet for document HTML in the bundle and make loose `full.html` a complete, standalone document using it. Section fragments remain fragments; the web repo links/adopts the shipped CSS (element selectors, since fragments carry no classes).
- **Semantic cleanup in `assemble_html` rendering**: fully-empty paragraphs/tables are no longer published (each removal logged to the step's `errors.json` for human review, per the repo's fail-closed principle); double-escaped inline markup (`&lt;sup&gt;` etc.) is deterministically unescaped; table-caption paragraphs may bind to their table as `<caption>` under the new contract where adjacency is unambiguous. No heuristic re-attachment of floating chart-label fragments, and no merging of tables across intervening body text — those are logged, not guessed.
- **Image-coverage audit and guard**: a per-page image-coverage check comparing PDF page image content against converter blocks, analogous to the existing text-recall guard, with a named error type and inclusion in the corpus comparison report. Confirmed loss classes are fixed (e.g. via graphic-page declarations or converter normalisation fixes); unconfirmed suspicions are not "fixed" by assumption.
- **Tests**: add rendering-level assertions (complete-document `full.html` with stylesheet; no empty paragraph/table survives; escaped-markup repair; image-coverage error fixtures) — today no test renders HTML or checks these conditions. Add `html-validate` (pinned, test-only) as an independent structural check on wrapped `full.html`; it complements rather than replaces the semantic rules above, since the measured defects are valid HTML that standard linters do not flag (HTMLHint and system `tidy` were trialled and rejected — see design D7).
- **Republication**: run the spec-required read-only corpus comparison report over all curated documents, review it, then republish. Every `bundle_sha256` will change; the web seed must be refreshed in step.

Non-goals: re-attaching floating text fragments to charts/figures; changing converter choice; changing section structure/slugs.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `document-bundles`: bundle layout and contract version (stylesheet added, `full.html` standalone); section-HTML subset additions (e.g. `caption`); empty-artefact and escaped-markup requirements; image-coverage guarantee alongside the existing page-coverage and text-recall guarantees.

## Impact

- `pipelines/document_pipeline/steps/assemble_html/` — `sanitise.py` (cleanup rules), `coverage.py`/`recall.py`-adjacent image-coverage check, `process.py` (error logging), tests.
- `pipelines/document_pipeline/steps/publish_bundles/` — `CONTRACT_VERSION` bump, bundle layout, `full.html` wrapping, shared stylesheet (generalising the existing index-page CSS).
- `public/documents/**` — full corpus republication; all bundle hashes change.
- `publicinformation-web` (separate repo) — must adopt the new contract version and stylesheet, and re-seed document sections/assets.
- Downstream consumers of loose `full.html`/`full.md`: `full.md` is derived from `full.html`, so cleanup improves it automatically; heading-shift behaviour must be preserved.
