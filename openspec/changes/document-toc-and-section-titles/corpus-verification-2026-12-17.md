# Corpus verification — document-toc-and-section-titles (2026-12-17)

Run against a temporary copy of `public/documents` (not the working tree) with the new `detect_structure` output (from `ocr_pages` input), republished `assemble_html` bundles for the four re-cut documents, and `publish_bundles` without then with `--allow-slug-changes`.

## 5.1 Full corpus publish without the slug opt-in

- `index.json` version: `3.3.0`
- First pass on the committed step outputs: 45 published, 6 failed — the four expected `slug_changed` (`climate-action-plan-2024`, `climate-action-plan-2025-q2-q3-progress-report`, `climate-action-plan-2025-q4-progress-report`, `climate-action-plan-2026-q1-q2-legacy-progress-report`) and two `held` (`climate-action-plan-2023`, `climate-action-plan-2023-annex-of-actions`).
- The final republish required regenerating the stale local `assemble_html` and graphic-page step outputs. With the fresh outputs, all 51 documents are publishable; the full no-opt-in pass publishes 48 and marks the two held plus `cycle-design-manual-2026` (`slug_changed`, 9 added section keys and **no removed paths**, caused by a pre-existing stale published bundle vs the fresh tree). `cycle-design-manual-2026` was republished with the opt-in; no redirect entries are needed because no old path disappeared.
- Final actual `public/documents/index.json`: **49 documents, 2 held**, version `3.3.0`.

## 5.2–5.3 Republished four documents with their opt-ins

- `climate-action-plan-2026-q1-q2-legacy-progress-report`: 9 chapters; printed contents entries 8.
- `climate-action-plan-2025-q2-q3-progress-report`: 9 chapters; printed contents entries 9.
- `climate-action-plan-2025-q4-progress-report`: 9 chapters; printed contents entries 8.
- `climate-action-plan-2024`: 28 chapters; printed contents entries 145.

Redirect path lists (old paths that no longer exist): `redirects-2026-12-17.json`. The legacy report has 26 entries (2 removed artefact chapter pages + 24 sections), CAP25 Q2–Q3 has 40 (16 + 24), CAP25 Q4 has none (existing section slugs unchanged; two chapters added), CAP24 has 3 (the three promoted top-level entries).

## 5.4 Per-document titles and word counts

| Document | Derived titles | Low-confidence titles | Old words | New words | Δ words |
|---|---:|---:|---:|---:|---:|
| `all-island-strategic-rail-review-final-report` | 2 | 0 | 39137 | 41714 | +2577 |
| `climate-action-plan-2023-q1-progress-report` | 2 | 0 | 4820 | 4983 | +163 |
| `climate-action-plan-2023-q2-progress-report` | 2 | 0 | 5941 | 6207 | +266 |
| `climate-action-plan-2023-q3-progress-report` | 2 | 0 | 6642 | 6912 | +270 |
| `climate-action-plan-2023-q4-progress-report` | 2 | 0 | 7188 | 7543 | +355 |
| `climate-action-plan-2024` | 2 | 0 | 112620 | 117640 | +5020 |
| `climate-action-plan-2024-annex-of-actions` | 2 | 0 | 6632 | 9735 | +3103 |
| `climate-action-plan-2024-q1-q2-progress-report` | 2 | 0 | 8860 | 9115 | +255 |
| `climate-action-plan-2024-q3-q4-progress-report` | 2 | 0 | 10064 | 10445 | +381 |
| `climate-action-plan-2025` | 2 | 0 | 45492 | 46930 | +1438 |
| `climate-action-plan-2025-annex-of-actions` | 2 | 0 | 7859 | 11471 | +3612 |
| `climate-action-plan-2025-q1-progress-report` | 2 | 0 | 4183 | 4274 | +91 |
| `climate-action-plan-2025-q2-q3-progress-report` | 2 | 0 | 5215 | 5344 | +129 |
| `climate-action-plan-2025-q4-progress-report` | 2 | 0 | 4436 | 4563 | +127 |
| `climate-action-plan-2026-2027` | 2 | 0 | 30938 | 31765 | +827 |
| `climate-action-plan-2026-q1-q2-legacy-progress-report` | 2 | 0 | 4508 | 4659 | +151 |
| `code-of-practice-fishing-vessels-under-15m` | 2 | 0 | 22373 | 23426 | +1053 |
| `code-of-practice-recreational-craft` | 2 | 0 | 58988 | 61850 | +2862 |
| `connecting-ireland-rural-mobility-plan` | 2 | 0 | 23090 | 26609 | +3519 |
| `cycle-design-manual-2026` | 2 | 0 | 67654 | 70278 | +2624 |
| `cycleconnects-summary-report` | 2 | 0 | 3602 | 3845 | +243 |
| `emra-regional-spatial-and-economic-strategy` | 2 | 0 | 95260 | 96368 | +1108 |
| `ev-infrastructure-strategy` | 2 | 0 | 25343 | 27064 | +1721 |
| `gda-cycle-network-plan-2022` | 2 | 2 | 56 | 106 | +50 |
| `gda-transport-strategy-2022-2042` | 2 | 0 | 57745 | 58664 | +919 |
| `growing-the-tfi-network-expanding-services-in-2027` | 2 | 0 | 4755 | 4820 | +65 |
| `guidance-on-bus-stop-locations-in-rural-areas-2016` | 2 | 0 | 4891 | 4948 | +57 |
| `irelands-road-haulage-strategy-20222031` | 2 | 0 | 37571 | 38275 | +704 |
| `moving-together-strategy` | 2 | 0 | 71330 | 73588 | +2258 |
| `national-cycle-network-plan` | 2 | 0 | 283772 | 317819 | +34047 |
| `national-investment-framework-for-transport-in-ireland` | 2 | 0 | 24472 | 24825 | +353 |
| `national-policy-framework-for-unmanned-aircraft-systems-implementation-action-plan-2026` | 0 | 0 | 1937 | 2435 | +498 |
| `national-ports-policy` | 2 | 0 | 13765 | 14417 | +652 |
| `national-roads-2040-final-report` | 2 | 0 | 24870 | 26516 | +1646 |
| `national-safety-camera-strategy-2026` | 2 | 0 | 9326 | 9833 | +507 |
| `ndp-sectoral-investment-plan-for-transport` | 2 | 0 | 11535 | 12776 | +1241 |
| `nta-statement-of-strategy-2026-2030` | 2 | 0 | 7100 | 7293 | +193 |
| `permeability-best-practice-guide-2015` | 2 | 0 | 17730 | 18682 | +952 |
| `rapid-build-active-travel-facilities-2023` | 2 | 0 | 4862 | 4948 | +86 |
| `road-safety-strategy-phase-2-action-plan-2025-2027` | 2 | 0 | 6007 | 7194 | +1187 |
| `rural-cycleway-design-offline-greenway-2022` | 2 | 0 | 22436 | 23830 | +1394 |
| `sustainable-mobility-policy` | 2 | 0 | 20485 | 20727 | +242 |
| `sustainable-mobility-policy-action-plan-2022-2025` | 2 | 0 | 2719 | 3835 | +1116 |
| `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report` | 2 | 0 | 11088 | 13812 | +2724 |
| `sustainable-mobility-policy-action-plan-2026-2030` | 2 | 0 | 4330 | 6906 | +2576 |
| `sustainable-mobility-policy-year-one-progress-report` | 2 | 0 | 8777 | 10737 | +1960 |
| `sustainable-mobility-policy-year-three-progress-report` | 2 | 0 | 15315 | 17979 | +2664 |
| `sustainable-mobility-policy-year-two-progress-report` | 2 | 0 | 12137 | 14644 | +2507 |
| `tii-sustainability-implementation-plan-2026` | 2 | 0 | 15557 | 15965 | +408 |

Total derived titles: 96; low-confidence titles: 2. Every section `md_file` exists loose; every chapter/section has `title_source` and `title_confidence`, every chapter has `number`; `action_count` and `action_count_by_theme` are null everywhere; every loose `toc.json` (compact JSON) is smaller than its `meta.json`; word counts are the stated tokenisation (tag boundaries separate words, tables included).

## 5.5 Web seed

The web seed main stage (web `origin/main` `scripts/seed/documents/`) ran against the temporary published directory over local HTTP: `validateIndex` / `validateDocumentEntry` accepted contract `3.3.0` (any 3.x), all 49 published bundles passed the sha256 check and extracted, exit 0 ("Documents seed complete: 49 documents, 2 failed upstream"). `toc.json` in the tar was ignored, loose `md_file` paths were not read, and the new `meta.json` fields are extra fields the non-strict content schema drops at build.

## Notes

- No `DominantUnstructuredNode` errors were written for the legacy report (all 9 chapters have `title_confidence: high`; no title matches `260707`, `DRAFT`, `_for website` or ` v2`). The only low-confidence titles in the corpus are in `gda-cycle-network-plan-2022`.
- Full publish of all 49 documents under contract 3.3.0 rebuilds bundles from the current local `assemble_html` outputs; this includes the previously pending content differences on 24 other documents (transparent-image fix) and must be reviewed before merging to `main`.

## Applied to `public/documents`

After owner approval (2026-12-17), the full publish was run against `public/documents` after regenerating the stale local `assemble_html` output, `detect_graphic_pages` and `rasterise_graphic_pages` outputs (the graphic-page refresh fixed three pre-existing `ImageLoss` pages on `code-of-practice-recreational-craft` 67, `permeability-best-practice-guide-2015` 11 and `tii-sustainability-implementation-plan-2026` 13; `climate-action-plan-2026-q1-q2-legacy-progress-report`, `climate-action-plan-2025-q2-q3-progress-report`, `climate-action-plan-2025-q4-progress-report`, `climate-action-plan-2024` and `cycle-design-manual-2026` were republished with `--allow-slug-changes`). Final state: 49 published, 2 held, `index.json` version 3.3.0; the published-cleanup scan passes on the whole corpus.

The working-tree diff is 179 modified files and 1,788 new files under `public/documents` (loose `toc.json` and per-section Markdown, plus rebuilt bundles, `meta.json`, `full.md`, `full.html` and `llms.txt`), plus `cycle-design-manual-2026`'s 9 added section paths.
