# Corpus review — document-html-cleanup (task 5.2)

Date: 2026-12-11. Method (all read-only w.r.t. `public/`):

1. `assemble_html` over the corpus from cached conversions
   (`process.py --from assemble_html --to assemble_html --force`), after
   refreshing two stale `detect_structure` outputs (below).
2. Candidate bundles to a scratch dir:
   `publish_bundles --public-root <scratch>` (38 written, 2 held).
3. `compare_bundles.py` candidate vs `public/documents`:
   `comparison-2026-12-11.md` / `.json` in this folder.

## Corpus totals (40 locally converted documents)

- HTML cleanup: 659 empty paragraphs removed, 18 empty tables removed,
  154 escaped-markup repairs, 292 caption bindings.
- ImageLoss after refinement: 13 pages in 7 documents (all listed below);
  every other gate (coverage, recall) unchanged vs published.
- Publishability: candidate 38 publishable + 2 held, identical doc set to
  published for the 40 locally converted documents; **no slug-set changes**
  (after the stale-structure fix below).
- 9 curated documents have no local fetch/conversion in this checkout
  (cycle-design-manual-2026, permeability-best-practice-guide-2015,
  guidance-on-bus-stop-locations-in-rural-areas-2016,
  rural-cycleway-design-offline-greenway-2022,
  rapid-build-active-travel-facilities-2023, national-safety-camera-strategy-2026,
  irelands-road-haulage-strategy-20222031,
  road-safety-strategy-phase-2-action-plan-2025-2027,
  national-policy-framework-for-unmanned-aircraft-systems-implementation-action-plan-2026).
  They are publishable in `public/documents` (2.0.0) but `missing` as
  candidates. Republication (task 5.3) cannot include them without running
  `fetch_pdfs` + `convert_pdfs` for them — `convert_pdfs` is local compute
  over uncached documents and needs explicit permission for that run
  (repo compute rule). Publishing the 40 alone via `publish_bundles` would
  rewrite `index.json` without the 9 and prune their published directories,
  so 5.3 is blocked on that decision.

## Slug-set investigation (resolved, not caused by this change)

First candidate run showed slug changes for `ev-infrastructure-strategy`
(62→35 sections) and `code-of-practice-fishing-vessels-under-15m`
(141→136). Root cause: this checkout's `detect_structure/output.json`
(2026-12-02) predates the published build's structure (index generated
2026-12-05); the local trees were stale. Re-running `detect_structure`
for the two documents reproduced the published trees (62 and 141 sections);
the regenerated report shows **no slug changes**. This change touches no
structure/cut code. Lesson recorded: refresh `detect_structure` for a
document before trusting a candidate comparison for it.

## ImageLoss pages: classification and overrides

All 13 pages were rendered from the source PDFs and inspected.
`accepted_image_loss` entries with per-page reasons were added to
`steps/assemble_html/override.json` (the only override changes):

| Doc | Pages | Class (verified against PDF) |
|---|---|---|
| climate-action-plan-2023 (held) | 52, 56, 83, 268 | Raster charts/map (Fig 5.1, 5.3, 8.1) + SDG divider graphic not extracted; surrounding text complete |
| climate-action-plan-2024 | 68 | Vector bar chart (Fig 5.3): labels/values survive as text fragments |
| code-of-practice-recreational-craft | 87, 139 | Boat photos missed by converter (p87 region classified PageFooter) |
| national-cycle-network-plan | 101 | Criteria table also published as HTML (cell text present) |
| national-investment-framework… | 22, 56 | Infographic/lifecycle diagram rasters not extracted; prose complete |
| nta-statement-of-strategy-2026-2030 | 6 | Portrait photo missed (no converter block covers it) |
| tii-sustainability-implementation-plan-2026 | 6, 9 | Vision panel / hierarchy diagram rasters; panel text survives in HTML |

No page was accepted as "decorative repeat" — the repeat/sliver/table
exclusions in the metric already handle those classes (see
`image-audit.md`, corpus-review refinement). Maintainer may veto any
acceptance; removing an entry makes that document unpublishable again
until the figure is recovered (converter fix or graphic-page declaration).

## Spot-checks

- **Caption binding:** CAP2023 p216 — PDF shows "Table 16.1 – Agriculture
  GHG Emissions 2021" paragraph directly above its table; candidate binds
  it as `<caption>`. 292 bindings corpus-wide, all same-page
  `Table <number>` paragraphs (pattern-limited).
- **Escaped repair:** CAP2024 p35 — PDF footnote marker "4" after
  "(residential)"; candidate publishes `<sup>4</sup>`. 154 repairs.
- **Empty artefacts:** counts above; spot-checked sections contain no
  `<p data-page="…"></p>` (unit tests + corpus grep).
- **Asset resolution:** candidate bundle member check (existing tests) +
  report figure counts old/new identical for every compared document.

## Verdict

Candidate is safe to republish for the 40 locally converted documents.
Tasks 5.3/6 are blocked only on the 9 unconverted documents (compute
permission) and the usual release sequencing (data merge → web re-seed).

## Addendum: 9 missing documents converted (task 5.3 prerequisite)

With explicit permission, the 9 documents were fetched, converted,
structured and assembled (mostly conversion-cache hits; cycle-design-manual
took ~6 min). Three further `ImageLoss` pages appeared, all verified
against the PDFs with content present as HTML text, and accepted with
reasons in `override.json`:

- rural-cycleway-design-offline-greenway-2022 p8/p29: blue Figure 1.1/4.1
  panel background rasters; panel list text published as HTML.
- irelands-road-haulage-strategy-20222031 p26: Revenue trade-statistics
  table also published as HTML table.

Final candidate (regenerated `comparison-2026-12-11.md/.json`): 47
publishable + 2 held, identical status set to published, **no slug-set
changes, no status changes** for any of the 49 documents. Final cleanup
totals over 49 docs: 758 empty paragraphs, 18 empty tables, 154 escaped
repairs, 349 captions bound. 16 `ImageLoss` pages total, all accepted
with reasons (13 earlier + these 3).

## Addendum: web verification (task 6.2, 2026-12-11)

Data PR #59 merged (`3707fe6a`); Pages deploy served contract 3.0.0
(`index.json` version verified live). Web PR #31 merged
(publicinformation-web); Bunny deploy run seeded documents from the live
3.0.0 bundles, built and deployed successfully.

Live spot-checks on publicinformation.ie:

- `GET /documents/<doc>/style.css` serves the scoped stylesheet
  (`.document-body …` selectors, no bare `body` rule).
- Section pages link it in `<head>` (before the site CSS bundle).
- Caption rendering: CAP2024 §3.3 shows `<caption>Table 3.1 – Ireland's
  Carbon Budgets</caption>`.
- Graphic page: recreational-craft §10.9.1 serves `p168-g01.webp` (200).
- Image sweep: 109 `<img>` refs across 15 sampled section pages in 5
  documents — 0 missing.
