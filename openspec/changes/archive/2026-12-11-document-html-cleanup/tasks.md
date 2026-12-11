# Tasks

## 1. Image-coverage audit (read-only, decides D5 metric)

- [x] 1.1 Over a sample spanning vector-chart, photo-plate and graphic-page documents, compare per page: deduplicated embedded raster placements (with sizes), converter image blocks, and declared graphic pages; verify by a committed audit script + written findings in this change folder (no pipeline outputs modified)
- [x] 1.2 Choose the image-coverage metric, tolerance and decorative/repeat exclusions from the audit evidence, and record the choice in design.md D5; verify the recorded metric classifies the sample pages consistently with visual inspection against the source PDFs

## 2. Semantic cleanup in assemble_html rendering

- [x] 2.1 Drop empty top-level paragraphs and text-less tables in `render_section`, logging each removal (doc, section, page) to the step error log; verify with sanitise unit tests (positive drop + log record, non-empty content untouched, idempotence)
- [x] 2.2 Repair double-escaped paired inline markup (`sup`/`sub`/`em`/`strong`) conservatively per design D4; verify with unit tests including a legitimate-literal negative case and an idempotence case
- [x] 2.3 Bind an immediately preceding same-page `Table <number>` paragraph into its table as `<caption>` (first child), leaving ambiguous cases unbound; verify with unit tests for bind, no-bind (different page / nonmatching text / intervening block), and `caption` in the allowlist with `data-page` stamping intact
- [x] 2.4 Update `steps/assemble_html/README.md` cleanup rules if behaviour differs from documented; verify the README matches the tests' cases

## 3. Image-coverage guard

- [x] 3.1 Implement the audit-chosen coverage check in `assemble_html` beside text recall, logging `ImageLoss` per unaccounted page; verify with fixture tests (unaccounted chart page logs, declared graphic page does not, decorative repeat does not)
- [x] 3.2 Support `accepted_image_loss` pages in the assembly override and publish them under `meta.json` `coverage.accepted_image_loss`; verify with a process test mirroring the accepted-text-loss fixtures

## 4. Stylesheet, contract 3.0.0 and standalone full.html

- [x] 4.1 Define the single standard stylesheet (generalising the index-page CSS to the full element subset) and reuse it for `index.html`; verify existing publish tests pass with the shared constant
- [x] 4.2 Bump `CONTRACT_VERSION` to `3.0.0`, add `style.css` to the bundle member list, and write it byte-identically to the CSS embedded in `full.html`; verify with publish tests (bundle membership exact, reproducibility hash unchanged on rebuild)
- [x] 4.3 Wrap written `full.html` (in-bundle and loose) as a complete document (doctype/head/embedded stylesheet) at publish time only, keeping fragment-based `full.md` derivation and heading shifting unchanged; verify with publish tests (complete-document markers, `full.md` output unchanged for a fixture, heading levels preserved)
- [x] 4.4 Update `publish_bundles` contract/README docs and the stale `document_pipeline/README.md` step table; verify docs name version 3.0.0, `style.css`, and the current 16-step sequence from `pipeline.json`
- [x] 4.5 Add pinned `html-validate` as a test-only check over wrapped `full.html` (never a runtime transformer, per design D7; HTMLHint/tidy rejected on trial evidence); verify it passes the fixture documents, fails deliberately broken markup (implicit close, stray end tag, missing `lang`), and is pinned so CI results are reproducible

## 5. Corpus report, review and republication

- [x] 5.1 Extend the corpus comparison report with image-coverage, empty-removal, escaped-repair and caption-binding counts per document; verify the report is read-only (no step output, bundle or `public/` file mtime/content change)
- [x] 5.2 Run the report over every curated document and review counts; spot-check caption bindings, repairs and `ImageLoss` pages against source PDFs; verify by recorded review notes in this change folder and overrides only where justified
- [x] 5.3 Republish `public/documents/**` at contract 3.0.0 and verify bundle membership, loose `full.html` rendering, asset resolution (0 missing img srcs), and the full document-pipeline test suite passing

## 6. Web adoption (publicinformation-web, separate repo)

- [x] 6.1 Accept contract 3.0.0 in the web seed/validation and link the shipped `style.css` for document sections (site CSS layered after it); verify by web build/typecheck passing and a seeded document page rendering separated tables with spacing
- [x] 6.2 Re-seed document sections and assets at 3.0.0 and verify 0 missing image files and representative pages (a table-heavy section, a graphic page) against the source PDFs; deploy only after the data republication in 5.3 is merged

## Workflow follow-up

- Archive the change after the corpus review (5.2) and web verification (6.2) are satisfied.
- Verify the archived result against `openspec/specs/document-bundles/spec.md`.
