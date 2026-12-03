# Corpus conversion run — 2026-12-02

Task 7.4 of `adopt-marker-html-conversion`. Full-corpus Marker conversion with the pilot
configuration (`converters/marker/config.json` defaults, `workers: 1`), bounded
`--from convert_pdfs --to assemble_html --force --stop-on-error`.

## Result

- Documents converted: **40 of 40**; conversion errors: **0**.
- Pages: **4,692**.
- Conversion compute: **324 min** (avg 4.14 s/page).
- Peak RSS across documents: **9.92 GiB** (limit set by the pilot: 16 GB).
- Uncached documents after the run: none.
- `assemble_html` then produced 40 records, 0 publishable, 1482 review errors:
  `TextLoss` 621, `UndeclaredOcrPage` 442, `BoundaryUnmatched` 362, `EmptySection` 44,
  `CoverageGap` 13. These are the inputs to tasks 8.2–8.3, not failures.

The run resumed the 13 documents cached earlier (91.9 min) and converted the remaining 27
in 232 min of compute (2026-12-01 21:51 to 2026-12-02 01:44 wall clock).

**Resource observation:** swap grew from 0.84 GB before the run to 2.30 GB after it, so the
machine did swap during the corpus run even at `workers: 1`. Peak RSS (9.92 GiB) stayed
under the pilot's 16 GB ceiling and `convert_pdfs`' `min_free_gib: 20` guard never failed,
but the "no swap growth" condition the pilot chose `workers: 1` for was not fully held over
a 4-hour run alongside the desktop session. Worth a fresh look before any future corpus
re-run; the conversion cache itself is only 223 MB, so re-running is cheap in disk terms.

## Determinism check (task 7.5)

`climate-action-plan-2025-q4-progress-report` was converted twice with the cache bypassed,
into two empty scratch stores (`DOCUMENT_PIPELINE_STORE=.cache/determinism/{a,b}`, with
`envs/` and `models/` symlinked to the real store so nothing was re-downloaded).

| | Run A | Run B |
|---|---|---|
| Pages | 24 | 24 |
| Worker time | 511.8 s | 505.5 s |
| Peak RSS | 2.96 GiB | 3.71 GiB |
| `blocks.json.gz` sha256 | `208256c9…0cf82` | `208256c9…0cf82` |

Byte-identical gzip output, 222 equal blocks, 44 equal images, and identical `meta.json`
apart from the measured `seconds` and `peak_rss_bytes`. The two runs match the corpus run's
record for the same document (519.7 s), so the conversion is deterministic and the earlier
timing is reproducible.

## Per document

| Document | Pages | s/page | Peak RSS (GiB) |
|---|---:|---:|---:|
| `all-island-strategic-rail-review-final-report` | 162 | 2.79 | 7.55 |
| `climate-action-plan-2023` | 284 | 3.05 | 9.92 |
| `climate-action-plan-2023-annex-of-actions` | 103 | 12.21 | 7.07 |
| `climate-action-plan-2023-q1-progress-report` | 26 | 5.45 | 4.30 |
| `climate-action-plan-2023-q2-progress-report` | 28 | 5.10 | 4.20 |
| `climate-action-plan-2023-q3-progress-report` | 28 | 5.08 | 4.26 |
| `climate-action-plan-2023-q4-progress-report` | 32 | 3.88 | 4.20 |
| `climate-action-plan-2024` | 416 | 2.77 | 9.77 |
| `climate-action-plan-2024-annex-of-actions` | 92 | 3.90 | 5.96 |
| `climate-action-plan-2024-q1-q2-progress-report` | 36 | 4.69 | 4.40 |
| `climate-action-plan-2024-q3-q4-progress-report` | 37 | 4.71 | 4.45 |
| `climate-action-plan-2025` | 188 | 2.26 | 6.03 |
| `climate-action-plan-2025-annex-of-actions` | 96 | 5.30 | 5.33 |
| `climate-action-plan-2025-q1-progress-report` | 25 | 5.82 | 3.32 |
| `climate-action-plan-2025-q2-q3-progress-report` | 29 | 2.99 | 3.43 |
| `climate-action-plan-2025-q4-progress-report` | 24 | 21.65 | 2.73 |
| `climate-action-plan-2026-q1-q2-legacy-progress-report` | 27 | 2.86 | 3.37 |
| `code-of-practice-fishing-vessels-under-15m` | 72 | 6.72 | 4.65 |
| `code-of-practice-recreational-craft` | 268 | 1.37 | 5.76 |
| `connecting-ireland-rural-mobility-plan` | 128 | 10.10 | 5.37 |
| `cycleconnects-summary-report` | 14 | 4.60 | 2.95 |
| `emra-regional-spatial-and-economic-strategy` | 244 | 2.58 | 7.57 |
| `ev-infrastructure-strategy` | 92 | 4.06 | 5.84 |
| `gda-cycle-network-plan-2022` | 30 | 3.68 | 4.31 |
| `gda-transport-strategy-2022-2042` | 244 | 2.46 | 7.97 |
| `moving-together-strategy` | 176 | 3.11 | 7.39 |
| `national-cycle-network-plan` | 1,107 | 3.51 | 8.91 |
| `national-investment-framework-for-transport-in-ireland` | 72 | 3.53 | 5.14 |
| `national-ports-policy` | 60 | 2.53 | 5.01 |
| `national-roads-2040-final-report` | 87 | 10.97 | 5.27 |
| `ndp-sectoral-investment-plan-for-transport` | 40 | 6.22 | 4.80 |
| `nta-statement-of-strategy-2026-2030` | 28 | 6.02 | 2.49 |
| `sustainable-mobility-policy` | 72 | 5.39 | 5.20 |
| `sustainable-mobility-policy-action-plan-2022-2025` | 24 | 3.09 | 4.58 |
| `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report` | 50 | 4.80 | 5.25 |
| `sustainable-mobility-policy-action-plan-2026-2030` | 42 | 4.51 | 5.11 |
| `sustainable-mobility-policy-year-one-progress-report` | 40 | 13.84 | 5.12 |
| `sustainable-mobility-policy-year-three-progress-report` | 62 | 4.00 | 5.52 |
| `sustainable-mobility-policy-year-two-progress-report` | 57 | 6.29 | 5.54 |
| `tii-sustainability-implementation-plan-2026` | 50 | 9.90 | 5.11 |
