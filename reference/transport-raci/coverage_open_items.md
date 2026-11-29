# Coverage open items: UNVERIFIED and ERROR rows

Updated 2026-11-29 after the port rulings (`coverage_research_ports.md`) and the funder rulings (`coverage_research_funder.md`). Generated from
`coverage_resolutions.csv` against the original gap list (`public/latest/transport-raci/rows.csv`
at commit 89a45a94). Nothing here is applied by this file; it is a prioritisation list for Dave.

## Verification

- All 429 original `not assessed` rows have a row-level (or variant-level) outcome in
  `coverage_resolutions.csv`. Activity-level Wave 0 keys were not counted. Missing: 0.
- Published `rows.csv` coverage equals the master: 522 assessed and 91 not assessed of 613. The
  91 not-assessed rows are exactly the 91 UNVERIFIED rows below.
- No ERROR outcome exists; every researched row ended ASSIGNED, NO_ROLE or UNVERIFIED.

## Outcomes over the original 429 rows

| Outcome | Rows |
|---|---:|
| ASSIGNED | 197 |
| NO_ROLE | 110 |
| UNVERIFIED | 91 |
| ERROR | 0 |
| Total | 429 |

RT-28.S1, S13b and S15 are each ruled through four variant keys and count once.

## Themes closed since the last review

| Theme | Rows | Closed by |
|---|---:|---|
| Council as harbour authority or pier owner not sourced | 35 | `coverage_research_ports.md`: the statutory harbour limits over the Meath coast are Drogheda Port Company's (WT-02, WT-03); the council's instrument is its Foreshore Bye-Laws (WT-05); Waterways Ireland holds the water service stage (WT-04). |

## Open rows by missing-evidence theme (largest first)

| Theme | Rows |
|---|---:|
| Funder unknown | 17 |
| Interchange and roadside-information: sibling line only | 1 |
| Freight facilities: EIA and AA competent authority not evidenced | 1 |
| Sibling line or route not evidenced | 15 |
| No operative statutory power (air quality, noise, LEZ, congestion) | 14 |
| Accountable body between competing candidates | 14 |
| Local plan not cited, reserved/executive status unknown | 11 |
| Category party cannot be Accountable (B14) | 10 |
| CPO reserved or executive | 5 |
| Policy owner unknown | 3 |
| STAGE NOT ENGAGED | 2 |
| Total | 91 |

### Funder unknown (17 rows)

Evidence that would resolve it: The programme or grant that funds the activity (a funding circular, scheme terms, PQ or annual allocation letter) naming the funding body and approving body.

Activities: AT-02 (1), RT-03 (1), RT-17 (1), RT-26 (1), RT-33 (1), RT-34 (1), X-03 (2), X-07 (2), X-09 (1), X-12 (1), X-13 (4), X-16 (1)

Rows: RT-03.S5G, RT-17.S3, RT-26.S15, RT-33.S15, RT-34.S15, AT-02.S15, X-03.S3, X-03.S15, X-07.S5G, X-07.S15, X-09.S5G, X-12.S15, X-13.S3, X-13.S4, X-13.S5G, X-13.S15, X-16.S15

Ruled 2026-11-29 (`coverage_research_funder.md`, `coverage_research_funder_review.md`): RT-35.S5G, RT-01.S15, RT-39.S15 (DoT Inspectorate verification variant), RT-36.S15 and RT-25.S15 (other national roads variant; the national managed roads variant is not assessed).

Per-row status after the funder research (detail in `coverage_research_funder.md` and the independent review `coverage_research_funder_review.md`; Opus recommendations are not rulings):

| Row | State | What is needed |
|---|---|---|
| RT-03.S5G | Hold | Text of DoT circular RW 10/2021 naming the technical acceptance authority by structure category and cost band. Expect variants. |
| RT-17.S3 | Hold | An NTA or DoT allocation to a Meath network or service planning study. |
| RT-26.S15 | Hold, retag | Meath micromobility bye-laws or an operator reporting clause. Not a funder question. |
| RT-34.S15 | Hold, retag | Same question as RT-34.S5: does the row mean setting the accessibility standard or the council applying it? |
| RT-33.S15 | Hold, retag | Not grant verification (that is RT-02.S15). Means road-condition reporting (PSCI, MapRoad); needs the Memorandum RW01/2024. |
| AT-02.S15 | Hold, retag | AT-02 is strategic planning with no Meath airport. Who monitors an airport surface-access strategy; consider the AT-01 NO_ROLE pattern. |
| X-03.S3 | Decision needed | Funder now evidenced (Meath Budget 2026 B0801 School Wardens EUR 224,326, own resources). Needs the own-resource S3 shape (recommended A=LA-M through budget adoption; register Local Government Act 2001 s.103 first). Settles RT-02.S3 own-resources too. |
| X-03.S15 | Hold, retag | Who reviews warden provision. |
| X-09.S5G | Hold | A sourced capital lighting programme. Revenue lighting is own-resourced (Budget 2026 B05: EUR 4.59m spend, EUR 23 income). |
| X-12.S15 | Hold | The Meath road safety plan and its monitoring. Do not split a grant variant; RT-35 already covers safety works. |
| X-13.S3, S4, S5G, S15 | Hold, retag | A port-access road scheme in Meath and its funding programme. Do not copy RT-35. |
| X-07.S5G, X-07.S15 | Hold | ZEVI pilot funding terms, and whether TII took over pilot approval in March 2026. |
| X-16.S15 | Hold | A source for annual reporting of development contributions and who is Accountable. |

Rulings still to take (see `reference/transport-raci/handoff_funder_followup.md`):

- Ruled 2026-11-29 (0.5.0): STAGE NOT ENGAGED kept to statute-excluded stages (RL-02.S7a assigned; RT-01.S7a split into TII-works and Part 8 variants); X-03.S3 assigned (R=LA-CE, A=LA-M via budget adoption, LGA 2001 ss.103(7), 131(2)(c)); X-09.S3 and X-09.S15 reopened to UNVERIFIED; B7 boundary for RT-36.S15 confirmed.
- RT-02.S3 own-resources variant is not changed: its roles come from the handoff, so the A line there still needs a handoff-level correction.
- Dated note on X-07.S3 and X-07.S4 (ZEVI functions moved to TII in March 2026). Do not re-rule yet.
- Correct the W2-27 rationale text, which says no DoT gate was evidenced although S72 was registered.
- RT-25.S15 national managed roads variant and RT-39.S15 own-resource and national-road winter work are not assessed.

### Interchange and roadside-information: sibling line only (1 row)

Ruled 2026-11-29 (release 0.6.0): 15 of the 16 rows, on the evidence that the NTA funds and approves and the council delivers under Part 8 (interchanges) or s.38 (bus stop works). RT-15.S2 stays open.

Evidence that would resolve it: a published network and investment planning line for interchanges, or a source showing how the Navan interchange entered the NTA's programme.

Activities: RT-15 (1)

Rows: RT-15.S2

### Freight facilities: EIA and AA competent authority not evidenced (1 row)

Ruled 2026-11-29 (release 0.6.0): 14 of the 15 RT-20 rows, on the finding that freight facilities are privately provided. RT-20.S6 stays open.

Evidence that would resolve it: the provision naming the competent authority for EIA and AA screening of a private freight application. Planning and Development Act 2024 provisions apply from 26 Nov 2026 and were not checked.

Activities: RT-20 (1)

Rows: RT-20.S6

### Sibling line or route not evidenced (15 rows)

Evidence that would resolve it: A published sibling line, route or instrument for this activity (e.g. an S2 funding line, an LA-delivered bus-priority variant, a loading-bay instrument, an acquisition or wayleave route, a source that PDA 2000 s.4(1) covers charge points).

Activities: AT-02 (1), RT-10 (1), RT-11 (1), RT-13 (3), RT-15 (1), RT-17 (1), RT-21 (3), RT-25 (1), X-07 (2), X-09 (1)

Rows: RT-10.S2, RT-11.S2, RT-13.S2, RT-13.S7a, RT-13.S7b, RT-15.S2, RT-17.S2, RT-21.S2, RT-21.S13a, RT-21.S14, RT-25.S2, AT-02.S2, X-07.S6, X-07.S8, X-09.S2

### No operative statutory power (air quality, noise, LEZ, congestion) (14 rows)

Evidence that would resolve it: An operative statutory power giving the council a role in low-emission zones, congestion charging, noise or air-quality transport measures. Moving Together action 18 is policy only; a commenced Act or regulation is needed.

Activities: X-04 (9), X-05 (5)

Rows: X-04.S1, X-04.S2, X-04.S5, X-04.S6, X-04.S10, X-04.S11, X-04.S13a, X-04.S14, X-04.S15, X-05.S1, X-05.S2, X-05.S10, X-05.S11, X-05.S15

### Accountable body between competing candidates (14 rows)

Evidence that would resolve it: A single provision or published sibling naming which one body (TII or council, NTA or DoT, Gardaí or RSA, NTA or council) is Accountable for the stage.

Activities: RT-01 (1), RT-12 (2), RT-14b (6), RT-28 (2), RT-34 (1), X-15 (2)

Rows: RT-01.S6, RT-12.S5, RT-12.S5G, RT-14b.S5, RT-14b.S5G, RT-14b.S6, RT-14b.S7a, RT-14b.S7b, RT-14b.S7c, RT-28.S13a, RT-28.S14, RT-34.S5, X-15.S13a, X-15.S14

### Local plan not cited, reserved/executive status unknown (11 rows)

Evidence that would resolve it: The cited Meath plan or policy (e.g. Road Safety Plan, Local Transport Plan, Development Plan chapter) and a ruling on whether its adoption is a reserved (members) or executive function.

Activities: RT-21 (1), RT-22 (1), RT-32 (2), RT-33 (1), RT-39 (1), X-02 (1), X-06 (1), X-08 (1), X-12 (1), X-13 (1)

Rows: RT-21.S1, RT-22.S1, RT-32.S1, RT-32.S6, RT-33.S1, RT-39.S1, X-02.S1, X-06.S6, X-08.S6, X-12.S1, X-13.S1

### Category party cannot be Accountable (B14) (10 rows)

Evidence that would resolve it: A model decision: either a rule allowing a category party (school/campus) to be A, or a named single body accountable for school bicycle parking (e.g. NTA programme terms or a DoE circular).

Activities: X-11 (10)

Rows: X-11.S2, X-11.S4, X-11.S5, X-11.S5G, X-11.S6, X-11.S7a, X-11.S7c, X-11.S9, X-11.S10, X-11.S12

### CPO reserved or executive (5 rows)

Evidence that would resolve it: A cited Meath instrument or delegation order showing whether making a compulsory purchase order is an executive (Chief Executive's Order) or members' function; the statute is silent.

Activities: RT-03 (1), RT-06 (1), RT-09 (1), RT-35 (1), X-13 (1)

Rows: RT-03.S8, RT-06.S8, RT-09.S8, RT-35.S8, X-13.S8

### Policy owner unknown (3 rows)

Evidence that would resolve it: A source naming the body that sets policy for the activity (strategy, Act or Departmental statement).

Activities: AT-02 (1), RT-12 (1), X-03 (1)

Rows: RT-12.S1, AT-02.S1, X-03.S1

### STAGE NOT ENGAGED (2 rows)

Evidence that would resolve it: A ruling on how to record a stage the statute makes inapplicable (a "not engaged" finding rather than a role line). Needs a policy decision from Dave, not new research.

Activities: RL-02 (1), RT-01 (1)

Rows: RT-01.S7a, RL-02.S7a
