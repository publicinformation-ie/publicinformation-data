# Proposal

## Why

The document-html-cleanup change shipped (contract 3.0.0, both repos live), but a post-implementation review against the synced spec found defects and drift worth fixing while the area is fresh:

- **Visible escaped-superscript junk is live.** ~25 lines across 5 published documents render literal `&lt;sup&gt;9&lt;/sup&gt;` text (e.g. national-cycle-network-plan). Cause: the converter split the escaped marker across an element boundary (`<sup>&amp;</sup>lt;sup&gt;9…`), and the repair only matches inside a single text node. This breaks the spec scenario "Escaped superscript in body text".
- **Image guard is looser than the spec, undocumented.** The spec accounts image content only via figure assets, graphic pages or accepted overrides; the code also lets *any* converter image on a page account for *every* significant image on it, and ≥80% text/table-block overlap count as accounted. The design recorded both choices; the spec (source of truth) does not.
- **Stylesheet is index-page CSS, not section CSS.** `style.css` still carries `body`, `body > p`, `a`, `code` rules (outside the section subset), forcing the web seed to rewrite it with a fragile regex (breaks on `@media`, `:is()` commas, braces in comments) that its tests don't exercise against the real file.
- **Smaller correctness gaps:** caption binding accepts any `Table <number>…` prefix (prose sentences qualify); empty-artefact removal stops at the top level (90 empty `<li>` published; zero-width-space paragraphs survive; caption-only tables pass the "no cell text" test); `html-validate` never checks real published output; nothing guards slug sets against stale-structure regression (the Dec-2026 false-slug-change episode was caught only by a human reading the comparison report — slugs are permanent public identifiers).

## What Changes

- **Split escaped-markup repair:** repair runs over inline runs, not single text nodes, so the split `<sup>&amp;</sup>lt;sup&gt;9&lt;/sup&gt;` pattern becomes a real `<sup>9</sup>`. A corpus regression test scans every published bundle and fails on any remaining escaped allowlist inline markup.
- **Recursive empty-artefact removal:** empty `p`/`li`/`ul`/`ol`/`figure` are dropped at any depth (counted/logged like top-level ones); zero-width/BOM-only text counts as empty; table emptiness is judged on cell text only (caption text doesn't save a cell-less table).
- **Caption separator guard:** binding requires a separator (`-`, `.`, `:`, en/em dash) or end-of-text immediately after the table number, so prose ("Table 3 below sets out…") never binds.
- **Sections-only stylesheet (MINOR contract bump to 3.1.0):** bundle `style.css` contains only rules for elements in the section subset (no `body`, `a`, `code`, combinators); the standalone `full.html` keeps its page-frame `body` rule as a separate embedded block; the library index page gets its own index stylesheet. The web seed's regex rewrite then needs no special cases (still supported for old bundles during transition).
- **Per-image converter matching (spec-first):** a significant embedded image is accounted by a converter image only when a converter image block's bbox actually overlaps it (threshold from a multi-image-page audit); the ≥80% text/table-overlap exemption stays but is now written into the spec. Spec and code are brought back into agreement either way.
- **Graphic-page evaluation for accepted chart/diagram losses:** the 7 accepted pages that lose real charts/maps/diagrams (CAP2024 p68; NIFTI p22/p56; TII p9; CAP2023 p52/p56/p83) are evaluated per page against the PDF; chart-dominated pages become declared graphic pages (rasterise + re-assemble), truly decorative/duplicate losses stay accepted. CAP2023 is held, so its declarations are deferred until unheld (noted, not done).
- **Slug-set guard in `publish_bundles`:** publishing a document whose candidate slug set differs from its currently published `meta.json` fails that document (existing published directory left untouched) unless `--allow-slug-changes` is passed deliberately.
- **Corpus validation gate:** pinned `html-validate` runs over every published `full.html` in CI (timed first; sampling only if full-corpus validation is too slow, with the sample recorded).
- **Republication:** full corpus comparison report + review, then republish all bundles at 3.1.0 (stylesheet change touches every bundle) and verify (membership, 0 escaped-markup scan hits, 0 missing image refs).

Non-goals: surfacing accepted losses on web pages (web follow-up, noted); changing the image metric's thresholds/repeat/sliver/vector rules beyond per-image matching; converter changes; the P3 items from the review (log-volume aggregation, `page_data=None` tightening, escaped `<u>` unwrapping) — listed in design.md as accepted follow-ups unless folded in cheaply during implementation.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `document-bundles`: stylesheet contents and contract version (3.1.0), escaped-markup repair across inline runs, recursive empty-artefact rule, caption-binding separator condition, image-coverage accounting (per-image matching + documented overlap exemption), slug-set stability guard, corpus-validation gate.

## Impact

- `pipelines/document_pipeline/steps/assemble_html/`: `sanitise.py` (run-based repair, recursive empties, caption guard), `image_coverage.py` (per-image matching), `process.py` (event plumbing for recursive removals), `override.json` (prune acceptances replaced by graphic declarations), tests + corpus scan test.
- `pipelines/document_pipeline/steps/publish_bundles/`: stylesheet split (document/index/frame constants), `CONTRACT_VERSION` 3.1.0, slug-set guard + `--allow-slug-changes`, tests.
- `pipelines/document_pipeline/documents.yml`: possible `graphic_pages` additions from the evaluation task.
- `pipelines/document_pipeline/document-bundle-contract.md` + step READMEs: 3.1.0 notes, stylesheet form, slug-guard behaviour.
- `public/documents/**`: full republication at 3.1.0; every `bundle_sha256` changes again (web re-seed required; web accepts any 3.x, and its current CSS transform handles the new stylesheet unchanged — verify, don't assume).
- CI (`.github/workflows/ci.yml`): html-validate corpus step.
- publicinformation-web (separate repo): no code change strictly required; verify seed+build against 3.1.0 bundles and re-seed after merge.
