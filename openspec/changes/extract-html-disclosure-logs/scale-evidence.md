# Scale evidence (2026-12-28)

Measured before the design was settled. Method: plain GETs with `lib.http_utils.fetch`, no paid calls, nothing written to the repository.

- Offline: the 197 pages in `steps/find_foi_email_pages/eval/fixtures/`.
- Live: all 227 pages in `find_disclosure_pages/output.json` and the year pages they link. For the 66 bodies with no files, also links up to two clicks out (18 pages per body at most).
- A table counts as a log when its header maps to a request description and at least two other canonical fields.

## Bodies with an HTML log

| Body | Id | Requests | Pages | Reference numbers | Linked files today |
|---|---:|---:|---:|---|---|
| Dublin City University | 1238 | 248 | 1 (6 tables) | yes, 3 used twice | none |
| Competition and Consumer Protection Commission | 1156 | 183 | 11, one per year | none | none |
| Gas Networks Ireland | 1349 | 143 | 1 (34 tables) | yes, unique | none |
| Data Protection Commission | 1782 | 100 | 9, one per year | none | none |
| Laois and Offaly ETB | 1469 | 62 | 1 | yes, unique | none |
| Fiosrú | 1298 | 49 | 1 (2024) | yes, unique | 8, all rejected (not logs) |
| Commission for Railway Regulation | 1152 | 45 | 1 | yes, 1 used twice | none |
| PHECC | 1643 | 19 | 1 (1 of 12 tables) | none | 1, rejected (pay scales) |
| **Eight bodies** | | **849** | **26** | | |
| Longford County Council | 1497 | 321 | 6, one per year | yes | 7 PDFs, 379 published rows |

All 321 Longford references are already published from its PDFs. It gains nothing from HTML.

The fixtures alone show only PHECC. The other logs are not on the saved FOI pages.

**This is a minimum.** These bodies' pages could not be read: Cork County Council, Bord Bia, ComReg, Tax Appeals Commission, State Examinations Commission, Wicklow County Council, Health and Safety Authority, Aquaculture Licences Appeals Board (all blocked), Camphill Communities and Adoption Authority (404). Three of them have no files today: Camphill Communities, the Adoption Authority and the State Examinations Commission. For bodies that have files, only the start page and its year pages were checked.

## Shapes found

| Shape | Where |
|---|---|
| Different headers between tables on one page | GNI (5 variants), DCU (3) |
| Two columns that both look like the decision | GNI: Status and Request Outcome |
| Header the mapper does not know | LOETB "Granted / Refused"; GNI "Target Completion Date", "Clock Started", "FOI Type" |
| No `<th>` | PHECC, DPC, most CCPC pages |
| Other tables on the page | PHECC (11), DPC (a one-cell notice) |
| Empty spacer columns, blank rows | DPC 2022, 2023 |
| A table nested inside a log cell | DPC 2023 |
| Accordion links whose text is a year (`#fragment`) | DCU (6), GNI (11): the same page again |
| Same site as http, https, with and without `www` | DPC |
| Merged cells, server pagination, JavaScript-only tables | none |

## How the pages change over time

Wayback Machine snapshots, compared row by row with the rule in design decision 3:

| Page | Change | Existing rows kept | Of those, moved position | Rows removed | References changed |
|---|---|---:|---:|---:|---:|
| GNI | 2025-07-15 to 2026-07-14 | 103 | 103 | 0 | 0 |
| GNI | 2026-07-14 to 2026-12-28 | 126 | 121 | 0 | 0 |
| DCU | 2026-05-11 to 2026-07-20 | 211 | 211 | 0 | 0 |
| CRR | 15 changes, 2020 to 2026 | all | all | 0 | 0 |
| LOETB | 2026-02-04 to 2026-07-26 | 59 | 0 | 0 | 7, by zero-width spaces only |

So a position-based `row_id` would change for almost every published row at almost every update. CRR also edited other fields: two statuses, one requester type, two descriptions, and the format of all 32 decision dates in one update.

There is no comparable history for logs without references: the PHECC, CCPC and DPC snapshots show no row changes.

## What today's code would do with these tables

Run in memory through the existing steps:

- 126 of GNI's 143 rows share a `row_id` with another row, because every table restarts at row 1. DCU: 178 of 248.
- 87 GNI dates headed only "Date" become `decision_date`, because the column follows "Status".
- GNI's Request Outcome wins over Status in every table, but only because "Completed" is not a known status.
- LOETB gets no decision at all.

## Related gap, not in this change

At least 15 of the 66 bodies with no files do have ordinary PDF or spreadsheet logs one or two clicks from the page we use. Examples: Uisce Éireann, UCC, University of Limerick, Food Safety Authority, Pobal, MTU, Legal Aid Board, Citizens Information Board. A few others publish only DOCX, ODS or CSV (SOLAS, National Disability Authority, Research Ireland). Fixing discovery for these would probably add more requests than HTML extraction.
