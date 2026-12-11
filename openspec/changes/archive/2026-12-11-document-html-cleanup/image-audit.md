# Image-coverage audit (task 1.1)

Read-only. Per page: embedded placements deduplicated by xref, non-furniture converter image blocks, declared graphic pages.

## gda-transport-strategy-2022-2042
- pages 244, declared graphic [146] (or none), embedded placements 127 (123 distinct xrefs), converter image files 173, drawings 22528 on 192 pages
- unaccounted at >=0.001: 9 pages [4, 5, 17, 65, 105, 121, 181, 197, 203]
- unaccounted at >=0.005: 4 pages [4, 5, 17, 105]
- unaccounted at >=0.01: 4 pages [4, 5, 17, 105]
- unaccounted at >=0.02: 4 pages [4, 5, 17, 105]
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 2 pages [131, 157]
- most repeated xrefs: xref 3346 on 2p, xref 3436 on 2p, xref 3478 on 2p

## national-roads-2040-final-report
- pages 87, declared graphic [3] (or none), embedded placements 121 (53 distinct xrefs), converter image files 70, drawings 5515 on 87 pages
- unaccounted at >=0.001: 3 pages [15, 26, 28]
- unaccounted at >=0.005: 2 pages [15, 28]
- unaccounted at >=0.01: 2 pages [15, 28]
- unaccounted at >=0.02: 2 pages [15, 28]
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 2 pages [2, 85]
- most repeated xrefs: xref 493 on 21p, xref 4124 on 1p, xref 25 on 1p

## climate-action-plan-2024
- pages 416, declared graphic [] (or none), embedded placements 51 (46 distinct xrefs), converter image files 89, drawings 1622 on 230 pages
- unaccounted at >=0.001: 1 pages [60]
- unaccounted at >=0.005: 0 pages
- unaccounted at >=0.01: 0 pages
- unaccounted at >=0.02: 0 pages
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 1 pages [68]
- most repeated xrefs: xref 1855 on 6p, xref 17974 on 1p, xref 17976 on 1p

## all-island-strategic-rail-review-final-report
- pages 162, declared graphic [] (or none), embedded placements 429 (116 distinct xrefs), converter image files 155, drawings 14384 on 162 pages
- unaccounted at >=0.001: 1 pages [41]
- unaccounted at >=0.005: 1 pages [41]
- unaccounted at >=0.01: 1 pages [41]
- unaccounted at >=0.02: 1 pages [41]
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 0 pages
- most repeated xrefs: xref 10 on 161p, xref 150 on 8p, xref 328 on 4p

## nta-statement-of-strategy-2026-2030
- pages 28, declared graphic [] (or none), embedded placements 37 (37 distinct xrefs), converter image files 13, drawings 835 on 28 pages
- unaccounted at >=0.001: 3 pages [5, 6, 7]
- unaccounted at >=0.005: 3 pages [5, 6, 7]
- unaccounted at >=0.01: 1 pages [6]
- unaccounted at >=0.02: 1 pages [6]
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 0 pages
- most repeated xrefs: xref 7 on 1p, xref 11 on 1p, xref 18 on 1p

## moving-together-strategy
- pages 176, declared graphic [172] (or none), embedded placements 64 (64 distinct xrefs), converter image files 83, drawings 482 on 81 pages
- unaccounted at >=0.001: 1 pages [29]
- unaccounted at >=0.005: 1 pages [29]
- unaccounted at >=0.01: 1 pages [29]
- unaccounted at >=0.02: 1 pages [29]
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 0 pages
- most repeated xrefs: xref 10220 on 1p, xref 10221 on 1p, xref 10222 on 1p

## ev-infrastructure-strategy
- pages 92, declared graphic [79] (or none), embedded placements 76 (73 distinct xrefs), converter image files 131, drawings 2960 on 70 pages
- unaccounted at >=0.001: 3 pages [17, 26, 68]
- unaccounted at >=0.005: 0 pages
- unaccounted at >=0.01: 0 pages
- unaccounted at >=0.02: 0 pages
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 1 pages [73]
- most repeated xrefs: xref 2415 on 2p, xref 2416 on 2p, xref 1265 on 2p

## code-of-practice-recreational-craft
- pages 268, declared graphic [168] (or none), embedded placements 157 (146 distinct xrefs), converter image files 205, drawings 9840 on 266 pages
- unaccounted at >=0.001: 9 pages [35, 87, 102, 107, 139, 161, 188, 195, 242]
- unaccounted at >=0.005: 2 pages [87, 139]
- unaccounted at >=0.01: 2 pages [87, 139]
- unaccounted at >=0.02: 2 pages [87, 139]
- vector candidates (>=50 drawings, no embedded/converter image, not graphic): 1 pages [204]
- most repeated xrefs: xref 17986 on 1p, xref 34 on 1p, xref 41 on 1p

## Findings (visual inspection against source PDFs)

Rendered and inspected: gda p4/p131/p146, national-roads p15/p85, rail-review p41,
nta p6, moving-together p29, recreational-craft p87/p139/p168, CAP2024 p60/p68,
ev-infrastructure p73/p79.

- **Genuine raster loss (converter emitted no image for a real photo/figure):**
  gda p4 (full-page divider photo; text preserved), nta p6 (portrait photo, no
  converter block covers it), recreational-craft p87/p139 (boat photos; p87's
  photo bbox is swallowed by a furniture-classified PageFooter block),
  national-roads p15 (Figure 2.2 infographic icons/text not in HTML).
- **Genuine vector loss (the suspected class is real):** gda p131 (Figure 12.2
  vector map) and CAP2024 p68 (Figure 5.3 bar chart) survive only as floating
  label/value text fragments — no figure at all. Both pages carry a
  "Figure <number>" caption in the text layer, have >=50 drawings, no embedded
  raster and no converter image.
- **False positives at low thresholds / for table pages:** CAP2024 p60 at
  >=0.001 is table shading at the page edge (gone at >=0.005). moving-together
  p29 and rail-review p41 have one large embedded xref covering a table that
  the converter *did* emit as an HTML table — the image is accounted for by
  the table block's bbox/text. national-roads p85 (>=50 drawings) is a table
  page (gridlines), with no figure caption — a drawings-only metric would
  false-positive unless gated on a figure caption.
- **Decorative repeats work as designed:** rail-review xref 10 (ARUP logo) is
  on 161/162 pages at small fraction; national-roads xref 493 on 21 pages.

## Chosen metric (design D5, task 1.2)

Raster guard (primary): per page, deduplicate embedded placements by xref.
An xref is *significant* when its largest placement covers >=1% of the page
area, excluding (a) repeats — same xref on >=10 pages with max fraction <2% —
and (b) full-page scans (>=75% of page area, the existing OCR-page precedent;
OCR/force-OCR and declared graphic pages are exempt entirely). A significant
xref is *accounted* when the converter emitted any image file on the page, or
when >=80% of its bbox is overlapped by a non-furniture converter block
carrying text/table HTML (the moving-together/rail-review table case).
Unaccounted significant xrefs log `ImageLoss` for the page.

Vector guard (secondary): a non-exempt page with no converter image, no
accounted raster, >=50 drawings and a "Figure <number>" caption in the text
layer logs `ImageLoss` (vector kind). This catches gda p131 / CAP2024 p68
without flagging table gridlines (national-roads p85).

`ImageLoss` is blocking like `TextLoss`, with the same curator escape hatch:
`accepted_image_loss: [{page, reason}]` in the assembly override, published
as `meta.json` `coverage.accepted_image_loss`. Stale acceptances log
`StaleAcceptedImageLoss`. No converter fix is invented for the genuine-loss
pages; they are accepted transparently (with reason) or left blocking for
curator decision at corpus-review time (task 5.2).

## Corpus-review refinement (task 5.2, first corpus run)

First full-corpus run flagged 24 `ImageLoss` pages in 9 documents at the
audit metric. Visual inspection of the new classes found two false-positive
classes, and the metric was refined (tests added):

- **Prose figure references on table pages** (national-roads p71/72/75/76/80,
  cycle-network p277): consultation/list tables whose cell prose mentions
  "Figure 5.1"; the drawings are table gridlines. Vector rule now requires a
  caption starting a text-layer span *and* no converter Table/TableGroup
  block on the page. Genuine vector pages (CAP2024 p68, gda p131) have neither.
- **Page-edge design spines** (CAP2024-annex p13/25/35/39/87): a full-height
  colour strip ~14pt wide (~1.7% of page area, <2% of page width). Placements
  thinner than `image_min_side_fraction` (0.02) of the page in either
  dimension are now excluded.

Remaining genuine classes after refinement: raster charts/photos/info-
graphics the converter missed (CAP2023, recreational-craft, NIFTI, TII, nta,
cycle-network p101) and vector figures surviving as text fragments
(CAP2024 p68).
