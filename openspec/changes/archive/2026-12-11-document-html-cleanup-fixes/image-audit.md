# Per-image matching audit (task 3.1)

Read-only audit over the main checkout's cached data
(`steps/extract_pages/output.json` placements + converter cache
`blocks.json.gz`), applying the existing metric's significance/exclusion
rules (largest placement >= 1% of page area, < 75%, no < 2%-side sliver, no
decorative repeat) and the existing exemptions (graphic/OCR/furniture pages;
>= 80% text/table-block overlap).

## Multi-image pages (>= 2 significant xrefs, >= 1 converter image)

954 significant entries on non-exempt pages; 14 of them are accounted by the
>= 80% text/table exemption under both rules. For the rest, best overlap with
any converter image block on the page:

| Metric | >= 0.8 | 0.5-0.8 | 0.2-0.5 | 0-0.2 | 0 |
|---|---:|---:|---:|---:|---:|
| share of placement area | 732 | 125 | 61 | 17 | 5 |
| share of smaller area (min) | 766 | 107 | 54 | 8 | 5 |

Case inspection (climate-action-plan-2025-q1 p7/p10): the converter Picture
bbox is often a tight crop inside a larger placement (e.g. a wide footer
banner placement [4,781,329,860] whose extracted logo picture
[23,777,120,834] lies wholly inside it: placement-share 0.20, min-share 1.0).
Placement-share therefore misclassifies tight crops as losses; min-share
accounts them correctly.

## Decision (design D6)

A significant placement is accounted by a converter image block when the
intersection covers >= 50% of the smaller of the two bbox areas
(`image_match_fraction`, default 0.5). At that threshold, 21 of the
multi-image pages flip to unaccounted; including single-significant pages
where a converter image exists but overlaps nothing, 24 pages flip in total
(full list in task 3.3 notes). Those pages are classified individually
(accept with reason vs graphic declaration); none is silently absorbed.

Pages genuinely benefiting: e.g. code-of-practice-recreational-craft p67
(67%-of-page placement, best overlap 0.0 — previously masked by an unrelated
converter picture on the page) now correctly logs `ImageLoss`.
