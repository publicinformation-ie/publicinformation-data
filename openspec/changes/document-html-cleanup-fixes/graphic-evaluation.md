# Graphic-page evaluation + newly-unaccounted classification (tasks 3.3, 4.1, 4.3)

Method: per page, cached placement data (`extract_pages`), converter blocks
(bboxes/images/text), and span word counts from the PDF, inspected
2026-12-11. Rule (design D7): declare a graphic page when the figure
dominates/is the primary content and rasterising demotes little selectable
text; keep `accepted_image_loss` when the figure is secondary to complete
selectable text.

## Group 4 pages (previously accepted chart/diagram losses)

| Doc / page | Figure | Page text | Verdict |
|---|---|---|---|
| climate-action-plan-2024 p68 | Vector bar chart Figure 5.3 (no raster placement; 54 drawings) | 337 words; sector labels/values survive as published text fragments in the chart's Caption block; full body text below chart | **Keep accepted.** Mixed page: rasterising would demote ~200 words of complete body text below the chart to a `<details>` blob. |
| national-investment-framework-for-transport-in-ireland p22 | Infographic raster Figure 2 (35.6% of page, top half) | 270 words in two complete text columns below | **Keep accepted.** Figure is large but the page's two text columns are complete selectable text; rasterising demotes them. Outcomes named in §2.3 prose. |
| national-investment-framework-for-transport-in-ireland p56 | Lifecycle diagram Figure 8 (15.5% top strip) | 382 words, complete | **Keep accepted.** Secondary strip above complete text. |
| tii-sustainability-implementation-plan-2026 p9 | Policy-hierarchy diagram Figure 4 (22.8%, right column; labels in raster) | 483 words; left/middle text complete | **Keep accepted.** Diagram secondary to complete text on a mixed page (D7 default). |
| climate-action-plan-2023 p52/p56/p83 | Raster charts/map Figures 5.1/5.3/8.1 | — | **Deferred (task 4.3).** Document is held in `documents.yml`; no declaration made in this change. Re-evaluate when unheld. (p268 divider acceptance untouched.) |

## Newly unaccounted under per-image matching (task 3.3) — 24 pages

Audit list: `image-audit.md`. Verdicts:

**Declare graphic page** (figure is the page's primary content; little
selectable text demoted):
- `code-of-practice-recreational-craft` p67 — Part B divider: 11 words of
  title over a full-width background-photo placement (67.4% of page). The
  photo was previously masked by the title's small logo figure. Declare.
- `permeability-best-practice-guide-2015` p11 — twin diagrams Figures
  1.5/1.5A are the page (36 words, captions only). 1.5A extracted; 1.5
  classified as an empty Caption block. Declare (readers get both diagrams).
- `tii-sustainability-implementation-plan-2026` p13 — Figure 6 "two
  Overarching Principles" full-width band (45% of page) whose panel text is
  in the raster (converter blocks over it are empty); page carries only
  97 words of intro/outro. Declare.

**Accept with reason in `override.json`** (complete text published; image
decorative, sliced, duplicated elsewhere, or a secondary element):
- `all-island-strategic-rail-review-final-report` p83 — small (1.1%) head
  placement beside the extracted section picture; 464 words complete.
- `climate-action-plan-2023-q2-progress-report` p10 — Figure 2 chart region
  classified as an empty Text block; caption published and the WEM/WAM
  values are stated in surrounding text; page's other two figures extracted.
- `climate-action-plan-2025-q4-progress-report` p5 — footer banner strip
  (3.7%) in the furniture-classified footer region; both chart figures
  extracted, text complete.
- `cycle-design-manual-2026` p19, p20, p21, p24, p30, p34, p35, p37, p45,
  p77, p124, p130 — wide photos/diagrams tiled into narrow vertical slice
  placements; converter Picture/FigureGroup blocks publish the same imagery
  cropped to sub-regions (min-area overlap 0.12-0.48 per tile). Text complete
  on all pages. (p30 is the Figure 3.2 continuation strip.)
- `moving-together-strategy` p1 — cover collage strip between the two
  extracted cover pictures; cover text/photos published.
- `national-cycle-network-plan` p1101, p1102, p1105 — same small repeated
  top-right graphic (xref 3538, 2.5%) on appendix map pages whose main
  figure is published; pages carry 17 words.
- `rural-cycleway-design-offline-greenway-2022` p14 — one of six glossary
  illustrations (top-right, 4.1%) missed; the other five are published and
  all definitions' text is complete.
- `tii-sustainability-implementation-plan-2026` p7 — top-left photo/panel
  region classified as empty Text blocks; the page's main photo (49.6%
  placement) is extracted and text is complete.

No other pages flip under the min-area >= 0.5 rule (audit), so no doc is
left silently unaccounted: every flipped page is either declared graphic
above or accepted with a recorded reason in `override.json`.
