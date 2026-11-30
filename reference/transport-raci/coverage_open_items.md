# Coverage open items: UNVERIFIED and ERROR rows

Updated 2026-11-30 after the port rulings, the funder rulings, the freight and interchange rulings, the compulsory purchase research, the school cycle parking research, the demand-management and air/noise research, the local-plan research, the sibling-line research, the bus stop furniture research, and the competing-accountable and policy-owner research. Generated from
`coverage_resolutions.csv` against the original gap list (`public/latest/transport-raci/rows.csv`
at commit 89a45a94). Nothing here is applied by this file; it is a prioritisation list for Dave.

## Verification

- All 429 original `not assessed` rows have a row-level (or variant-level) outcome in
  `coverage_resolutions.csv`. Activity-level Wave 0 keys were not counted. Missing: 0.
- Published `rows.csv` coverage equals the master: 592 assessed and 21 not assessed of 613. The
  21 not-assessed rows are exactly the 21 UNVERIFIED rows below.
- No ERROR outcome exists; every researched row ended ASSIGNED, NO_ROLE or UNVERIFIED.

## Outcomes over the original 429 rows

| Outcome | Rows |
|---|---:|
| ASSIGNED | 292 |
| NO_ROLE | 116 |
| UNVERIFIED | 21 |
| ERROR | 0 |
| Total | 429 |

RT-28.S1, S13a, S13b, S14 and S15 are each ruled through their variant keys and count once.

## Themes closed since the last review

| Theme | Rows | Closed by |
|---|---:|---|
| Council as harbour authority or pier owner not sourced | 35 | `coverage_research_ports.md`: the statutory harbour limits over the Meath coast are Drogheda Port Company's (WT-02, WT-03); the council's instrument is its Foreshore Bye-Laws (WT-05); Waterways Ireland holds the water service stage (WT-04). |
| Category party cannot be Accountable (B14) | 10 | Safe Routes to School research, 2026-11-29: school cycle parking is delivered by Green-Schools, funded by the Department of Transport with the NTA and the local authorities as partners. The school is the site owner, and the third party delivering the works is Accountable under B14. Provision FR-10. |
| CPO reserved or executive | 5 | Compulsory purchase research, 2026-11-29: s.149(4) Local Government Act 2001 makes every function that is not reserved executive, and Schedule 14 does not list the making of a compulsory purchase order. The council's executive makes the order. Provision W2R-18. |
| No operative statutory power (air quality, noise, LEZ, congestion) | 14 | Demand-management and air/noise research, 2026-11-29. Low-emission zones and congestion charging give the council no role: the congestion-charging power is the Minister's under S.I. No. 601 of 2024, and a vehicle low-emission zone needs legislation (Moving Together, Recommendation 17). Air and noise monitoring are the council's: the air quality management plan is reserved (Air Pollution Act 1987 s.46(5)), and the council is the action planning authority and noise-mapping body for major roads (S.I. No. 549 of 2018). Provisions FR-11 and FR-12. |
| Sibling line or route not evidenced | 13 | Sibling-line research, 2026-11-29. TII's greenway programme role (RT-10.S2); the NTA's integrated implementation plan (RT-13.S2, RT-17.S2); the Navan 2030 Part 8 bus gate and the s.38 route (RT-13.S7a, RT-13.S7b); Meath's loading-bay bye-laws and traffic-warden enforcement (RT-21.S13a, RT-21.S14); the local freight planning step (RT-21.S2); the council's speed-limit review and TII's national-managed bye-laws (RT-25.S2); the airport surface-access representative line (AT-02.S2); the EV charging exemption (X-07.S6); and the public lighting budget (X-09.S2). X-07.S8 stays open for the acquisition or wayleave route. Provisions FR-17 to FR-27. |
| Accountable body between competing candidates | 8 | Competing-accountable research, 2026-11-29. On a national road the body that proposes the development is the competent authority for EIA and AA screening, so TII is Accountable for TII works and the council for its own works (RT-01.S6). The NTA prepares the Cycle Design Manual but has no statutory power to set standards, so the Department owns policy and acceptance (RT-12.S5, RT-12.S5G). The council audits the infrastructure it owns (RT-34.S5). Passenger operator rules and enforcement are the NTA's, haulage rules are the Minister's and haulage enforcement the RSA's (RT-28.S13a, RT-28.S14). The Minister makes driver and vehicle rules and the RSA enforces them (X-15.S13a, X-15.S14). `coverage_research_competing.md`. Provisions FR-29 to FR-33. |
| Policy owner unknown | 3 | Competing-accountable and policy research, 2026-11-29. The Department sets walking and cycling design policy and oversees the Cycle Design Manual (RT-12.S1); the 2015 National Aviation Policy puts airport surface-access policy with the Department (AT-02.S1); the making of school warden arrangements is a reserved function, so the members set the local policy (X-03.S1). `coverage_research_competing.md`. Provisions FR-30, FR-34 and FR-35. |
| Bus stop shelter design and consent route | 6 | Bus stop research, 2026-11-29: the NTA supplies and maintains shelters through its contractor and accepts the shelter design; the council designs the site works, records the exemption basis and screens the works, and makes the s.38 traffic works determination; a single shelter below the EUR 126,000 Part 8 threshold does not need a members' resolution. `coverage_research_bus_stops.md`. Provision FR-28. |
| Local plan not cited, reserved/executive status unknown | 11 | Local plan research, 2026-11-29. The county development plan sets local freight, parking, local transport network, road asset and port-access road policy, and the members make it by resolution (PDA 2000 s.12(7)); the Road Safety Plan 2025-2027 is adopted by the plenary; the winter service plan is the executive's, with the SPC briefed. The SEA and AA of a plan are carried out by the council as the authority that prepares the plan, with the members adopting the plan. Provisions FR-13 to FR-16. |

## Open rows by missing-evidence theme (largest first)

| Theme | Rows |
|---|---:|
| Funder unknown | 18 |
| EV charging land and rights route not evidenced | 1 |
| Interchange and roadside-information: sibling line only | 1 |
| Freight facilities: EIA and AA competent authority not evidenced | 1 |
| Total | 21 |

### Funder unknown (18 rows)

Evidence that would resolve it: The programme or grant that funds the activity (a funding circular, scheme terms, PQ or annual allocation letter) naming the funding body and approving body.

Activities: AT-02 (1), RT-03 (1), RT-17 (1), RT-26 (1), RT-33 (1), RT-34 (1), X-03 (1), X-07 (2), X-09 (3), X-12 (1), X-13 (4), X-16 (1)

Rows: RT-03.S5G, RT-17.S3, RT-26.S15, RT-33.S15, RT-34.S15, AT-02.S15, X-03.S15, X-07.S5G, X-07.S15, X-09.S3, X-09.S5G, X-09.S15, X-12.S15, X-13.S3, X-13.S4, X-13.S5G, X-13.S15, X-16.S15

Ruled 2026-11-29 (`coverage_research_funder.md`, `coverage_research_funder_review.md`): RT-35.S5G, RT-01.S15, RT-39.S15 (DoT Inspectorate verification variant), RT-36.S15 and RT-25.S15 (other national roads variant; the national managed roads variant is not assessed).

Per-row status after the funder research (detail in `coverage_research_funder.md` and the independent review `coverage_research_funder_review.md`; Opus recommendations are not rulings):

| Row | State | What is needed |
|---|---|---|
| RT-03.S5G | Hold | Text of DoT circular RW 10/2021 naming the technical acceptance authority by structure category and cost band. Expect variants. |
| RT-17.S3 | Hold | An NTA or DoT allocation to a Meath network or service planning study. |
| RT-26.S15 | Hold, retag | Meath micromobility bye-laws or an operator reporting clause. Not a funder question. |
| RT-34.S15 | Hold, retag | Now that S5 is ruled (the council audits its own infrastructure), the row means who reviews and reports the audit findings. Not a funder question. |
| RT-33.S15 | Hold, retag | Not grant verification (that is RT-02.S15). Means road-condition reporting (PSCI, MapRoad); needs the Memorandum RW01/2024. |
| AT-02.S15 | Hold, retag | AT-02 is strategic planning with no Meath airport. Who monitors an airport surface-access strategy; consider the AT-01 NO_ROLE pattern. |
| X-03.S15 | Hold, retag | Who reviews warden provision. |
| X-09.S3, X-09.S15 | Hold | A funder for public lighting; revenue lighting is own-resourced, so consider the own-resource shape used for X-03.S3. |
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

### EV charging land and rights route not evidenced (1 row)

Ruled 2026-11-29 (release 0.9.0): 13 of the 14 sibling-line rows, on the evidence listed in `coverage_research_siblings.md`. X-07.S8 stays open.

Evidence that would resolve it: whether the council acquires land or rights for a charging hub (its own land, a lease or a wayleave) or the charge point operator obtains the site interest. The Regional and Local EV Charging Network Plan treats the council as a site owner and the operator as the asset owner, but no instrument allocates the acquisition stage.

Activities: X-07 (1)

Rows: X-07.S8
