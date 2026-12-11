# Design

## Context

Follow-up to the archived `document-html-cleanup` change (contract 3.0.0, live on both repos). An Opus review against the synced spec found no P0s but two P1 spec gaps (split escaped `<sup>` still visible live; image-accounting looser than spec) and several P2s. Evidence is in the review summary recorded in tasks 1.1 (re-verify during implementation); the shipped code is on `main`: `steps/assemble_html/{sanitise,image_coverage,process}.py`, `steps/publish_bundles/process.py` (`STYLESHEET`, `wrap_full_html`, slug handling in `_write_document`/`process`), `compare_bundles.py`, CI html-validate wiring from the previous change.

Constraints carried over: deterministic rebuilds (same inputs ⇒ same `bundle_sha256` modulo this change's intended content changes), fail-closed/log-don't-guess, corpus comparison report before publishing, slugs are permanent public identifiers.

## Goals / Non-Goals

**Goals:** no visible escaped allowlist markup anywhere in the corpus; empty artefacts gone at any depth; caption binding unambiguous by construction; stylesheet that consumers can use without rewriting; image guard accounting that matches the spec word-for-word; slug stability enforced by the publisher, not by vigilance.

**Non-Goals:** new converter or converter-config changes; re-litigating the audit-chosen image thresholds (fractions/repeats/sliver/vector rules stay); web-repo feature work (loss surfacing on pages); fixing the P3 minors from the review (log aggregation, `page_data=None` default, escaped `<u>` at 14 corpus hits — spec-compliant as literal text today; revisit only if nearly free during implementation, and then only with tests).

## Decisions

### D1. Repair over inline runs, not text nodes
In `_walk`, process maximal runs of consecutive inline/text siblings: join their text (inline elements contribute their text, markers preserved in a side channel), apply the paired-tag repair to the joined stream where the split pattern `<sup>&amp;</sup>lt;sup&gt;…&lt;/sup&gt;` (and sub/em/strong analogues) appears, and rebuild the run. Simpler narrow alternative — a pre-parse regex for the exact split shape — is acceptable if fixtures from the real converter cache (national-cycle-network-plan footnote pages) show it covers every corpus case; the corpus scan test (D2) is the arbiter either way. Idempotence and the legitimate-literal negatives from the previous change must still hold.

### D2. Corpus scan as a regression test, not a one-off check
Add a test that scans every committed bundle under `public/documents/**` (sections + `full.html`) and fails on: escaped allowlist inline markup (`&lt;/?(sup|sub|em|strong)&gt;` outside legitimate contexts — the scan defines the exception list explicitly, initially expected empty), empty `<p>`/`<li>` at any depth, and `<caption>` not first child of `<table>`. LFS pointer files (unmaterialised checkout) skip with a clear reason, mirroring existing LFS handling. This makes D1/D3/D4 regressions detectable in CI forever, and doubles as the P2-7 "validate real output" gate for these classes; html-validate corpus coverage is handled in D6.

### D3. Recursive emptiness in the tree walk, counted like repairs
Extend the `_walk`/`_clean_tree` pass (same counter-list plumbing as escaped repairs): drop `p`/`li` with no text and no `<img>`, `ul`/`ol` left with no items, `figure` with no children, at any depth; text emptiness ignores `\u200b`/`\ufeff` and whitespace. Table emptiness at render time judges **cell** (`th`/`td`) text only — a caption alone does not save a cell-less table (the caption moves with a dropped empty paragraph only when binding to a non-empty table; check ordering: bind first, then drop empties, or drop caption-only tables before binding — pick the order that keeps a bound caption attached to a live table, and test it). Events flow through the existing `on_cleanup` kinds (extend `empty_paragraph` with `empty_list_item`/`empty_list`/`empty_figure` counter keys) so `html_cleanup` counters and the comparison report stay the single accounting source. Log-volume aggregation (review P3-10) is deliberately not bundled here: per-block records remain, counters are authoritative.

### D4. Caption separator requirement
Binding regex becomes `Table <number>` followed by one of `-`, `.`, `:`, `–`, `—`, or end of text. "Table 3 below sets out…" no longer binds; "Table 3.1 – …", "Table 4.1 - Actions", "Table 2:" still do. No length cap (review probe's prose case is excluded by the separator alone); corpus scan (D2) watches for new misbindings via the existing caption spot-check in the corpus review.

**Amendment (implementation evidence, task 8.1):** a corpus audit of all 296 published captions found 52 genuine space-separated short titles ("Table 1 Delivery by Department on Q1 2025 actions", mostly CAP progress reports) that a separator-only rule wrongly unbinds (296 -> 244). Rule amended: after the number, a separator/end binds as before; otherwise whitespace + a short title binds when the paragraph is <= 25 words and the first word after the number is not a prose opener (`below`, `above`, `shows`, `lists`, `sets`, `describes`, `outlines`, `presents`, `summarises`, `gives`, `contains`, `provides`, `refers`, `indicates`, `illustrates`, and verb forms). This is strictly tighter than the 3.0.0 rule (which bound every `Table <number>…` prefix and contained zero corpus misbindings per the review) while keeping every genuine corpus caption.

### D5. Stylesheet split; contract MINOR 3.1.0
Three constants in `publish_bundles/process.py`: `STYLESHEET` (now document-only: selectors are elements of the section subset incl. h1–h6 for `full.html`, no `body`/`a`/`code`/combinators), `FULL_PAGE_CSS` (the `body` page-frame rule, embedded in `full.html` *after* `STYLESHEET`, not shipped as a file), `INDEX_CSS` (library index page only, incl. restoring a lead-paragraph rule there). Bundle `style.css` bytes change; layout/members/subset unchanged ⇒ MINOR bump to 3.1.0 (consumers on MAJOR 3 unaffected; web accepts any 3.x). The web seed's current transform (prefix `.document-body`, `body`→`.document-body`, drop `body …`) handles the new file unchanged — verified by running web seed tests against a bundle built with the new stylesheet (task in group 5), not assumed. Spec delta amends the stylesheet requirement to the sections-only form and the `full.html` requirement to name the separate frame rule.

### D6. Image accounting: per-image matching, overlap rule documented
Replace "any converter image on the page accounts for all" with per-image matching: a significant embedded xref placement counts as accounted when a non-furniture converter block with `images[]` overlaps it by ≥50% of the smaller of the placement/converter-bbox areas. Audit outcome (task 3.1, `image-audit.md` in this change folder): converter bboxes are often tight crops inside larger placements (placement-share misclassifies them; min-share accounts them), so the min-area form was chosen over placement-area; 0.5 keeps the majority-overlap principle. 24 pages flip to unaccounted under this rule and are classified in task 3.3. The ≥80% text/table-block overlap exemption stays (moving-together/rail-review table class) and is written into the spec requirement text — code and spec then agree. All other metric rules unchanged. `accepted_image_loss` pages from the previous change are re-evaluated under the tightened rule during the corpus run: any newly-unaccounted pages surface in the report for review before republication (expected: few; the 16 known pages are already accepted).

### D7. Graphic-page evaluation before more acceptances
For each accepted page that loses a chart/map/diagram (CAP2024 p68; NIFTI p22/p56; TII p9; CAP2023 p52/p56/p83): render/inspect against the PDF (mostly already done in the previous corpus review), then decide per page: declare `graphic_pages` (rasterise + re-assemble that document; page text survives as the graphic's long description) when the figure dominates the page or is the page's primary content; keep `accepted_image_loss` when the figure is secondary to complete selectable text (mixed text+chart pages where rasterising would demote good text to a `<details>` blob). CAP2023 is held in `documents.yml`; its three pages are recorded as unevaluated-for-declaration until unheld — no `documents.yml` change for held docs in this change. Prune `accepted_image_loss` entries replaced by declarations; staggered stale-entry logging will flag mistakes.

### D8. Slug-set guard at publish time
In `publish_bundles`, before writing a document, compare its candidate slug set (from its `meta.json`) with the currently published loose `meta.json` at the target root when one exists. On any difference: fail that document with a named error (`PublishBundlesSlugChanged`-class), leave the existing published directory untouched, and continue with other documents (existing per-doc isolation). Escape hatch: `--allow-slug-changes` CLI flag (deliberate, logged in output) for the rare intentional restructure. First-ever publication (no existing meta) is exempt. This makes the corpus report advisory rather than load-bearing for slug safety.

### D9. Corpus html-validate gate, measured
Time the pinned `html-validate` over all 47 `public/documents/*/full.html` on CI-sized hardware during implementation. If it fits comfortably in the existing verify job budget, add it as a CI step over every file; if not, validate a fixed sample (largest 5 + 5 random-by-slug) and record the sampling in the contract doc. Either way the D2 python scan covers the specific defect classes on every run.

## Risks / Trade-offs

- [Run-based repair misrepairs a legitimate split literal] → Narrow patterns only (split shape + paired allowlist tags with tag-free content); corpus scan before/after counts; corpus review spot-checks diffs on affected docs.
- [Recursive empty removal drops a meaningful empty list item (e.g. checklist placeholder)] → Fail-closed logging per removal with counters; corpus report shows per-doc deltas vs previous counts for review before republication.
- [Per-image matching threshold misclassifies converter Picture crops vs embedded placements] → Audit-first task (D6) on cached conversions; borderline pages land in the corpus report as new `ImageLoss` for review, not silently accepted.
- [Graphic declarations demote selectable text on mixed pages] → Per-page evaluation (D7) with explicit default: when in doubt, keep accepted loss and complete text.
- [Slug guard blocks a legitimate first republication where published meta is stale for unrelated reasons] → `--allow-slug-changes` escape hatch; guard compares only against an existing loose meta at the target root.
- [Stylesheet MINOR bump surprises consumers pinning `style.css` bytes] → That is precisely what MINOR signals; web verified compatible before republication.

## Migration Plan

1. Fixtures + D1/D3/D4 sanitiser changes with unit tests; D2 corpus scan test (red on current corpus for the split-sup and empty-li classes, green after fixes + republication).
2. D6 audit → per-image matching; D5 stylesheet split + 3.1.0 bump; D8 slug guard; D9 timing measurement.
3. D7 graphic-page evaluation; `documents.yml` declarations + rasterise/re-assemble affected docs; prune superseded acceptances.
4. Full corpus comparison report vs current published 3.0.0; review counts (new `ImageLoss` from D6, empty-removal deltas, caption deltas, repairs delta); spot-check against PDFs.
5. Republish all bundles at 3.1.0; verify membership, embedded-vs-file CSS, corpus scan clean, 0 missing image refs, full test suite.
6. Web (separate repo, after data merge): seed from live 3.1.0, run web tests/build, verify a caption page and a graphic page live; simplify `scopeDocumentCss` only if desired (not required — current transform handles the new file).
7. Rollback: revert the data commit and republish (prior bundles reproduce), revert web seed if needed.

## Open Questions

- Per-image overlap threshold — decided by audit (task 3.1): ≥50% of the smaller bbox area; see D6 and `image-audit.md`.
- html-validate full-corpus vs sample (D9) — timing decides.
- Whether the MINOR bump should instead be no bump (stylesheet aligned to existing spec text): proposal takes MINOR 3.1.0 because `style.css` bytes consumers may pin will change; maintainer may overrule at review.
