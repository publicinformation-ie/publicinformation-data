# Wave 1 review — partial ruling and rework brief (2026-11-29, Dave)

73 of the 216 Wave 1 rows are ruled in `coverage_resolutions.csv` (keys are `row_id`s;
63 UNVERIFIED, 6 NO_ROLE, 4 ASSIGNED). Apply those. The other 143 rows are **returned
for rework**: do not apply, write or publish them. Redraft them under the rules below
and resubmit for a ruling.

## Rules for the redraft

1. **One concrete line per row group.** Every group must state R, A, C and I with party
   IDs from `parties.csv`, the evidence level and the source IDs. Do not write "follow the
   template" or "rule per row group". If the provision does not settle a role, the group is
   `UNVERIFIED` and names the missing evidence.
2. **Stay consistent with published lines.** Check `raci-wide.csv` for the same stage on a
   comparable activity before you draft. If you depart from it, say why. In particular:
   - S2 for road works: `RT-02.S2` has LA-M accountable (schedule of Municipal District
     works, LGA 2001 s.103A, reserved). Draft road-activity S2 rows to match, or cite why not.
   - S15: most existing lines have the funder (NTA or DoT) accountable. Name the funder per
     activity, with a source.
   - S1: existing lines are national policy (DoT or NTA accountable). A council-owned S1 line
     needs a cited local plan and the reserved or executive status of that plan.
3. **Reserved functions.** Check whether each plan or decision is reserved to the elected
   members before giving A to LA-CE. That includes development plans (X-08 S2) and local
   authority climate action plans (X-06, Climate Act 2015 s.14B). The s.149(4) executive
   default does not apply where a function is reserved.
4. **Honour the Wave 0 MIXED rulings.** AT-01, WT-01, RL-01, RL-02, RL-04, X-04, RT-20
   and WT-04 are MIXED, not no-council-role.

## Returned groups and the specific fix

| Group | Rows | Fix |
|---|---:|---|
| W1-02 Roads Act s.13 | 76 | Split RT-01 (national roads, TII-led per Wave 0) from the regional and local road activities. Give concrete lines per stage under rule 2. X-12: include the RSA role. X-07: verify that Roads Act s.13(8)(e)(i) exists and says what is claimed, and note the X5 grouping ruling (a charge point is an electricity supply asset). RT-16: separate roadside information (council) from public-transport information (NTA). X-13: the road side only. |
| W1-03 DTA Act 2008 ss.44, 44A | 20 | Concrete line per row. State which asset the council owns at each row. |
| W1-04 aviation | 3 | AT-02 (airport surface access) was triaged as a council road function. Move it under the Roads Act and draft council lines. |
| W1-05 rail | 7 | RL-02: light rail and metro is a TII function, and TII **is** in the vocabulary, so the no-party exception does not apply. Draft lines with TII (and NTA where it applies). |
| W1-06 harbours | 16 | WT-02, WT-03, WT-05: establish whether the council owns or is harbour authority for any pier or harbour in its area. If yes, draft council lines; if no source is found, mark UNVERIFIED and name what is missing. |
| W1-07 taxi | 2 | RT-28 covers bus and haulage operators too. Split NTA (passenger licensing) from DoT (haulage licensing, W0-13). |
| W1-08 RSA | 1 | X-15.S1: national policy on driver and vehicle standards. DoT or RSA? Cite the source. |
| W1-01 s.149(4) default | 2 | X-08: apply rule 3. |
| W1-11 Climate Act s.14B | 3 | X-06: apply rule 3 (adoption by the elected members). |
| W1-12 Safe Routes to School | 9 | X-11 is on school or campus property; consider SCH as R or A. X-10: show the An Taisce and NTA roles, matching the existing SRTS lines. |
| W1-13 RTA 1961 s.96 | 2 | X-03.S1 and S15: concrete lines, or UNVERIFIED. |
| W1-16 PDA 2024 | 2 | X-16.S15 and X-18.S15: concrete lines. |

The exact row IDs of each returned group are those in `provision_index.csv` that have no
row-level key in `coverage_resolutions.csv`.
