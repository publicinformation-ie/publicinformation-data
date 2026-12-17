# Join guard evidence (from repair-document-text-and-tables, 2026-12-17)

Seven table starts that a guard against "new table with blank top-left all-th header" un-joined. PDF text layer read with PyMuPDF. In every case the page repeats the header and shows no new table title, so each is a real continuation. The pre-guard rule (commit e8d15695) joined all seven correctly.

| Document | Pages | PDF evidence |
|---|---|---|
| national-cycle-network-plan | 423-424 | p.423 starts "Table 77. Appraisal Relating to Corridor 77 Swords to Dublin / Option / SEA Theme"; p.424 has no title, repeats "Option / SEA Theme / Summary of the Potential Effects ... Corridor 77". Header text equal, spans differ (5 cells vs colspan=3). |
| national-cycle-network-plan | 909-910 | Both pages start with the AA screening header "Corridor Number / and Name / European Sites wholly or / partially within...". HTML: prev row 1 has colspan=2 "Corridor Number", new has blank first cell; row 2 "and Name" is split across two cells; row 4 is a data row promoted to th and differs. |
| national-cycle-network-plan | 1012-1013 | Same repeated header, no title. The p.1012 part is a 2-row table whose second th row is long data text. |
| national-cycle-network-plan | 1065-1066 | Same repeated header, no title. |
| national-cycle-network-plan | 1069-1070 | Same repeated header, no title. |
| national-cycle-network-plan | 1087-1088 | Same repeated header, no title. |
| road-safety-strategy-phase-2-action-plan-2025-2027 | 14-15 | p.14, p.15 and p.16 each start "No. / Action / Lead / Support Partner(s)" then the next numbered action; no title. |

Why header matching is fragile: the converter splits cells differently per page (moved spans, "and Name" split in two cells) and promotes data rows to th, so row-by-row text comparison of leading header rows fails on real continuations. A variant that compares only the leading rows and ignores promoted data rows was not built.

Effect of guards tried: pre-guard 0 un-joins; first guard 7 un-joins; text-only header key still shifted 13 NCNP table starts and joined new tables in national-roads-2040 pp.64-70 and sustainable-mobility-policy-action-plan-2022-2025 p.14.
