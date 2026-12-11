# Design

## Context

See `proposal.md` for motivation and counts. Relevant current architecture (all in `pipelines/document_pipeline/`):

- `convert_pdfs` emits page-addressed blocks (`html`, `images[]`, bbox, furniture flags) via Marker (default) or Docling; cached under `.cache/document_pipeline/conversions/`.
- `assemble_html` cuts blocks along the `detect_structure` tree (`cut.py`), then `sanitise.py:render_section` runs an nh3 allowlist, stamps `data-page`/`data-ocr`, and joins blocks with `"\n"`. Empty *headings* and image-less figures are dropped; empty paragraphs/tables are not. Coverage and text-recall gates already block publication and log to the step's `errors.json`.
- `publish_bundles` owns the bundle contract (`CONTRACT_VERSION = "2.0.0"`, closed member list), concatenates `full.html` from section fragments, derives `full.md` from it via markdownify, and generates the library `index.html` — the only shipped CSS today.
- Downstream, publicinformation-web seeds section fragments and assets from the bundle and supplies all presentation CSS itself. Volume note: images are **not** lost downstream of the converter (verified for this proposal: converter files 3,684/3,684 exist; bundle refs = assets = 3,341; web seed matches). The unguarded seam is PDF → converter.

Constraints: the core data principle (never guess a reconstruction; log and hold for human review), bundle reproducibility (same inputs → same `bundle_sha256`), and the spec requirement for a read-only corpus comparison report before publishing a contract/assembly change.

## Goals / Non-Goals

**Goals:** readable documents on the web and standalone; no published empty artefacts or visible escaped markup; tables carry their captions; image loss becomes detectable and reviewable.

**Non-Goals:** re-attaching floating fragments; merging split tables or demoting 1-row tables (the legacy 1.x behaviour); converter replacement; changing slugs, structure tree, or heading-shift rules; fixing loose `full.html` image paths (pre-existing, bundle-relative srcs).

## Decisions

### D1. No new pipeline step — cleanup lives where its inputs live
Semantic cleanup goes in `assemble_html`'s render path (it already owns the allowlist, tree serialisation and idempotence guarantees); the image guard goes beside the existing coverage/recall checks in `assemble_html`; presentation goes in `publish_bundles` (it already owns `full.html` and the index stylesheet).
*Alternative rejected:* a new `clean_html` step between `assemble_html` and `publish_bundles`. It would re-parse written fragments, add `pipeline.json` input/staleness wiring, and split accountability for rules that must compose with sanitisation (e.g. caption binding across blocks). If cleanup later needs independent per-document skipping, it can be extracted then.

### D2. Contract 3.0.0 (major), adopted by the web repo in the same release
Adding `style.css` breaks the closed bundle layout ("and nothing else"), and `caption` changes section semantics — both are breaking for consumers that enumerate members or validate the subset, so this is a major bump, not additive-minor. The web repo must accept 3.0.0, link the shipped stylesheet, and re-seed; sequencing is in the migration plan.

### D3. One stylesheet source, two delivery forms
A single CSS text (generalising the existing index-page rules in `publish_bundles/process.py:292-303` to the full element subset: body measure, heading scale, paragraph/list spacing, table margins/borders/cell padding, figure/img max-width, `details`) is written byte-identically as bundle `style.css` **and** embedded in `full.html`. Element selectors only — fragments carry no classes, and none are added. `index.html` reuses the same constant.

### D4. Conservative, deterministic semantic rules (no reconstruction)
In `render_section`'s node pipeline, before serialisation:
- **Empty artefacts:** drop top-level paragraphs with no text and tables with no cell text; record each removal (doc, section, page) through the step's error log. Empty cells/rows inside otherwise non-empty tables are kept untouched — restructuring a table would be guessing.
- **Escaped markup:** for allowed inline tags only (`sup`, `sub`, `em`, `strong`), turn paired `&lt;tag&gt;…&lt;/tag&gt;` sequences in text into real elements before/inside sanitisation. Requires a closing pair and tag-free content, so legitimate literal text survives; idempotent by construction.
- **Caption binding:** only when a paragraph immediately precedes a table in the same rendered section, on the same page, and its text unambiguously starts with that table's label (e.g. `Table 23.1`). The paragraph's inline content moves into `<caption>` as the table's first child. Anything ambiguous is left as-is and counted in the corpus report for sampling.
- Split tables and 1-row title tables are **not** merged or demoted; they are visible in report counts only.

### D5. Image guard staged as audit → metric → gate
1. *Audit (read-only, first task):* over a sample of documents spanning the suspected classes (vector-heavy charts, photo plates, graphic pages), compare per page: embedded raster placements (deduplicated by xref, tiny/decorative filtered), converter image blocks, and declared graphic pages. Pick the metric and tolerance from evidence, not ahead of it.
2. *Guard:* implement the chosen check in `assemble_html` next to text recall, converter-agnostic (works for Docling too), logging `ImageLoss` per page and publishing accepted pages under `meta.json` `coverage.accepted_image_loss`, mirroring `accepted_text_loss` in the assembly override.
Evidence from the proposal investigation means the audit may legitimately conclude "no systematic loss class beyond declared graphic pages and decorative repeats" — in that case the guard still ships (it is the detection mechanism) but no converter fix is invented.

*Audit outcome (task 1.1/1.2, see `image-audit.md`):* the audit found both genuine classes — raster photos/figures the converter missed (e.g. recreational-craft p87/p139, nta p6 portrait, gda divider photos) and vector figures surviving only as floating labels (gda p131 map, CAP2024 p68 chart) — plus two false-positive classes the metric must exclude: table pages whose embedded image is duplicated by an HTML table (moving-together p29, rail-review p41), and table gridlines inflating drawing counts (national-roads p85). **Chosen metric:** raster guard — dedupe by xref, significant at >=1% of page area, excluding decorative repeats (same xref on >=10 pages, max <2%) and full-page scans (>=75%, OCR precedent; OCR/force-OCR/graphic pages exempt); accounted if the converter emitted an image on the page or >=80% of the xref bbox overlaps a non-furniture text/table block. Vector guard — >=50 drawings + "Figure <number>" caption in the text layer + no converter image/accounted raster. `ImageLoss` is blocking like `TextLoss`, discharged only by `accepted_image_loss` overrides (published in `coverage.accepted_image_loss`); no converter fix is invented for genuine-loss pages — they are accepted transparently with reasons or left blocking for corpus review (task 5.2). Thresholds live in `assemble_html/config.json` (`image_min_fraction`, `image_repeat_pages`, `image_repeat_max_fraction`, `image_full_page_fraction`, `image_min_side_fraction`, `vector_min_drawings`). *Corpus-review refinement (task 5.2):* the vector rule additionally requires a caption starting a text span and no converter table block on the page (prose "Figure" mentions in consultation tables false-positived), and placements thinner than 2% of the page in either dimension are excluded as design spines — see `image-audit.md`.

### D6. `full.html` wrapping at publish time only
`build_full_html` stays a fragment internally: `full.md` derivation, heading shifting and section concatenation are unchanged. A thin wrapper adds doctype/head/embedded stylesheet when writing both the in-bundle and loose `full.html`. This keeps markdownify away from `<style>` content and preserves every downstream behaviour except presentation.

### D7. Standard validator as independent check; no linter as transformer
Trialled on representative defect samples: HTMLHint catches none of the measured defect classes (they are valid HTML); the system `tidy` is a 2006 build that discards `<figure>` and flags contract attributes, and its version varies by host — unusable. `html-validate` does catch structural regressions (implicit closes, stray end tags, missing `lang`/`alt` attribute) on a complete document. Decision: pin `html-validate` as a **test/CI-only** check over the wrapped `full.html` (D6), never as a runtime transformer/fixer (auto-fix would rewrite beyond the allowlist and break reproducibility). It complements — never replaces — the D4 semantic rules, which remain in the Python sanitiser: expressing house rules as JS custom rules would split the toolchain (Python pipeline, Node tests) for no gain, and nh3 already provides spec-compliant parsing upstream of the deterministic reserialiser, so the custom tree walker is not reinventing the parser.
*Alternative rejected:* W3C Nu validator (vnu) — gold-standard but a heavy Java jar, hostile to fragments, and its document-level structural checks overlap html-validate's for our purposes.

### D8. Verification is rendering-level, not just structural
New tests: sanitiser fixtures for each D4 rule (positive and negative cases, idempotence, error-log records); publish tests asserting `style.css` membership, complete-document `full.html`, unchanged `full.md` derivation, and index rendering; image-guard fixtures from the audit; updated end-to-end bundle unpack expectations for 3.0.0. The corpus comparison report gains image-coverage, empty-removal and caption-binding counts, and its output is reviewed (with spot-checks against source PDFs) before republication.

## Risks / Trade-offs

- [Every `bundle_sha256` changes → web skip-cache invalidates corpus-wide] → Expected and accepted; sequence the web re-seed with republication (migration plan) and warn in the release note.
- [Caption pattern misbinds in an unusual layout] → Start with the narrow `Table <number>` pattern; report binding counts per document and sample-check before publishing.
- [Escaped-markup repair converts a legitimate literal] → Require paired allowed inline tags with plain content; negative fixture tests; corpus report counts repairs.
- [Image metric false-positives on decorative/repeated imagery block publication] → Dedup by xref and size-filter in the audit; accepted-override escape hatch mirroring text loss; guard logs for review rather than silently fixing.
- [Web repo rejects or mishandles 3.0.0] → Coordinate: web adoption lands before or with data republication; data-side rollback is republication from the prior commit (bundles are reproducible).

## Migration Plan

1. Image audit (read-only) → choose metric/tolerance; record findings in the change.
2. Implement D3–D6 with tests; bump contract to 3.0.0.
3. Run the corpus comparison report over all curated documents; review counts (empty removals, escaped repairs, caption bindings, `ImageLoss` pages) and spot-check samples against source PDFs. Resolve or accept `ImageLoss` pages via overrides where justified.
4. Republish `public/documents/**`; verify bundle membership and loose `full.html` rendering.
5. publicinformation-web: accept 3.0.0, link shipped `style.css` (keeping site chrome CSS on top), re-seed sections/assets, deploy.
6. Rollback if needed: revert the data commit and republish (prior bundles reproduce byte-identically), revert the web seed/adoption commit.

## Open Questions

- Exact typography values in the stylesheet (measure, heading scale) — deferrable to implementation against the web site's existing document styles; the spec requires consistency and spacing, not specific values.
- Whether the caption pattern should extend beyond `Table <number>` (e.g. unnumbered captions) — start narrow; widen only with corpus-report evidence.
