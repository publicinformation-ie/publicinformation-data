# Coverage open items: UNVERIFIED and ERROR rows

Updated 2026-11-30 after the port rulings, the funder rulings, the freight and interchange rulings, the compulsory purchase research, the school cycle parking research, the demand-management and air/noise research, the local-plan research, the sibling-line research, the bus stop furniture research, the competing-accountable and policy-owner research, the three remaining singles, and the funder retags. Generated from
`coverage_resolutions.csv` against the original gap list (`public/latest/transport-raci/rows.csv`
at commit 89a45a94). Nothing here is applied by this file; it is a prioritisation list for Dave.

## Verification

- All 429 original `not assessed` rows have a row-level (or variant-level) outcome in
  `coverage_resolutions.csv`. Activity-level Wave 0 keys were not counted. Missing: 0.
- Published `rows.csv` coverage equals the master: 605 assessed and 8 not assessed of 613. The
  8 not-assessed rows are exactly the 8 UNVERIFIED rows below.
- No ERROR outcome exists; every researched row ended ASSIGNED, NO_ROLE or UNVERIFIED.

## Outcomes over the original 429 rows

| Outcome | Rows |
|---|---:|
| ASSIGNED | 305 |
| NO_ROLE | 116 |
| UNVERIFIED | 8 |
| ERROR | 0 |
| Total | 429 |

RT-28.S1, S13a, S13b, S14 and S15 are each ruled through their variant keys and count once.

## Classification anchors closed

| Item | Ruling | Source |
|---|---|---|
| `X6 Education and school-facility functions` anchored at COFOG division `09` | Re-anchored at class `09.6.0 Subsidiary services to education`, placement stays `candidate`. Recorded as a correction (`groupings`, `X6`, `cofog_class`). | [UNSD COFOG 1999, 09.6.0](https://unstats.un.org/unsd/classifications/Econ/Structure/Detail/EN/4/09_6_0) (`P14`): the class covers the operation or support of transportation chiefly for students. |

## Themes closed since the last review

| Theme | Rows | Closed by |
|---|---:|---|
| Council as harbour authority or pier owner not sourced | 35 | `coverage_research_ports.md`: the statutory harbour limits over the Meath coast are Drogheda Port Company's (WT-02, WT-03); the council's instrument is its Foreshore Bye-Laws (WT-05); Waterways Ireland holds the water service stage (WT-04). |
| Category party cannot be Accountable (B14) | 10 | Safe Routes to School research, 2026-11-29: school cycle parking is delivered by Green-Schools, funded by the Department of Transport with the NTA and the local authorities as partners. The school is the site owner, and the third party delivering the works is Accountable under B14. Provision FR-10. |
| CPO reserved or executive | 5 | Compulsory purchase research, 2026-11-29: s.149(4) Local Government Act 2001 makes every function that is not reserved executive, and Schedule 14 does not list the making of a compulsory purchase order. The council's executive makes the order. Provision W2R-18. |
| No operative statutory power (air quality, noise, LEZ, congestion) | 14 | Demand-management and air/noise research, 2026-11-29. Low-emission zones and congestion charging give the council no role: the congestion-charging power is the Minister's under S.I. No. 601 of 2024, and a vehicle low-emission zone needs legislation (Moving Together, Recommendation 17). Air and noise monitoring are the council's: the air quality management plan is reserved (Air Pollution Act 1987 s.46(5)), and the council is the action planning authority and noise-mapping body for major roads (S.I. No. 549 of 2018). Provisions FR-11 and FR-12. |
| Sibling line or route not evidenced | 13 | Sibling-line research, 2026-11-29. TII's greenway programme role (RT-10.S2); the NTA's integrated implementation plan (RT-13.S2, RT-17.S2); the Navan 2030 Part 8 bus gate and the s.38 route (RT-13.S7a, RT-13.S7b); Meath's loading-bay bye-laws and traffic-warden enforcement (RT-21.S13a, RT-21.S14); the local freight planning step (RT-21.S2); the council's speed-limit review and TII's national-managed bye-laws (RT-25.S2); the airport surface-access representative line (AT-02.S2); the EV charging exemption (X-07.S6); and the public lighting budget (X-09.S2). X-07.S8, the EV charging land route, was ruled on 2026-11-30 (see the closed-theme table). Provisions FR-17 to FR-27. |
| Accountable body between competing candidates | 8 | Competing-accountable research, 2026-11-29. On a national road the body that proposes the development is the competent authority for EIA and AA screening, so TII is Accountable for TII works and the council for its own works (RT-01.S6). The NTA prepares the Cycle Design Manual but has no statutory power to set standards, so the Department owns policy and acceptance (RT-12.S5, RT-12.S5G). The council audits the infrastructure it owns (RT-34.S5). Passenger operator rules and enforcement are the NTA's, haulage rules are the Minister's and haulage enforcement the RSA's (RT-28.S13a, RT-28.S14). The Minister makes driver and vehicle rules and the RSA enforces them (X-15.S13a, X-15.S14). `coverage_research_competing.md`. Provisions FR-29 to FR-33. |
| Policy owner unknown | 3 | Competing-accountable and policy research, 2026-11-29. The Department sets walking and cycling design policy and oversees the Cycle Design Manual (RT-12.S1); the 2015 National Aviation Policy puts airport surface-access policy with the Department (AT-02.S1); the making of school warden arrangements is a reserved function, so the members set the local policy (X-03.S1). `coverage_research_competing.md`. Provisions FR-30, FR-34 and FR-35. |
| Bus stop shelter design and consent route | 6 | Bus stop research, 2026-11-29: the NTA supplies and maintains shelters through its contractor and accepts the shelter design; the council designs the site works, records the exemption basis and screens the works, and makes the s.38 traffic works determination; a single shelter below the EUR 126,000 Part 8 threshold does not need a members' resolution. `coverage_research_bus_stops.md`. Provision FR-28. |
| Three remaining singles: EV charging land, interchange planning, freight environmental assessment | 3 | Gap-filling research, 2026-11-30. A public charging hub on council land is delivered under the ZEVI lease model, so the council leases its site to the charge point operator; a lease over one year is a section 183 disposal and the members may resolve on it (`X-07.S8`, `W12S-01`, `W12S-02`). The NTA's GDA Transport Strategy measures INT5 and INT6 are the interchange network and investment planning line, and the Navan interchange was funded by the NTA through Project 2040 (`RT-15.S2`, `W12S-04`). For a private freight application the planning authority is the competent authority for EIA and AA at first instance, with the Commission on appeal (`RT-20.S6`, `W12S-03`). Provisions FR-36 to FR-38. |
| Funder retags and the ZEVI transition | 10 | Funder follow-up, 2026-11-30. Micromobility monitoring (`RT-26.S15`), accessibility audit reporting (`RT-34.S15`), airport surface-access review (`AT-02.S15`), school warden review (`X-03.S15`), development-contribution annual reporting (`X-16.S15`) and road safety plan review (`X-12.S15`) are monitoring or reporting questions, not funder questions. Public lighting is own-resourced (`X-09.S3`, `X-09.S15`), with the Public Lighting Energy Efficiency Project as a separate capital programme. After 30 March 2026 TII is the Approving Authority for local-authority EV schemes and the Department retains the budget (`X-07.S5G`, `X-07.S15`). Provisions FR-39 to FR-46. |
| Local plan not cited, reserved/executive status unknown | 11 | Local plan research, 2026-11-29. The county development plan sets local freight, parking, local transport network, road asset and port-access road policy, and the members make it by resolution (PDA 2000 s.12(7)); the Road Safety Plan 2025-2027 is adopted by the plenary; the winter service plan is the executive's, with the SPC briefed. The SEA and AA of a plan are carried out by the council as the authority that prepares the plan, with the members adopting the plan. Provisions FR-13 to FR-16. |

## Open rows by missing-evidence theme

| Theme | Rows |
|---|---:|
| Port access scheme and funding not sourced | 4 |
| Gateway or allocation source not evidenced | 3 |
| Road-condition reporting source not obtained | 1 |
| Total | 8 |

### Port access scheme and funding not sourced (4 rows)

Evidence that would resolve it: a port-access road scheme in County Meath and its funding programme. The Drogheda Port Access Northern Cross Route is in Louth and is Louth County Council's scheme; do not copy the RT-35 regional-road grant lines into X-13 without a Meath scheme.

Rows: X-13.S3, X-13.S4, X-13.S5G, X-13.S15

### Gateway or allocation source not evidenced (3 rows)

| Row | State | What is needed |
|---|---|---|
| RT-03.S5G | Hold | Text of DoT circular RW 10/2021 naming the technical acceptance authority by structure category and cost band. The TII Rural Cycleway Design lists the circular, and the DoT regional and local roads deck confirms that the approval route varies by cost, category and design-and-build, but neither names the accepting body. |
| RT-17.S3 | Hold | An NTA or DoT allocation to a Meath network or service planning study. The Navan Local Transport Plan is being prepared under the NTA's Area Based Transport Assessment process, but no source shows who funds the plan itself. |
| X-09.S5G | Hold | The approval route for a capital lighting programme. The Public Lighting Energy Efficiency Project is now sourced: Climate Action Fund support, TII and local-authority borrowing, the Eastern Region led by Kilkenny County Council, and Road Management Office reporting support (W12S-09). No Meath-specific gateway decision or approval authority is evidenced. |

### Road-condition reporting source not obtained (1 row)

| Row | State | What is needed |
|---|---|---|
| RT-33.S15 | Hold | The Memorandum on Grants for Regional and Local Roads (RW01/2024) for the PSCI road-condition reporting requirement. DoT verification through MapRoad and the 5% compliance examination is otherwise sourced (S72; W8S-03). |

Rulings taken (see `reference/transport-raci/handoff_funder_followup.md`):

- Ruled 2026-11-30 (0.13.0): the ten funder retags. `RT-26.S15` (operator monitoring and data reporting), `RT-34.S15` (accessibility audit report), `AT-02.S15` (airport surface-access review), `X-03.S15` (warden review), `X-12.S15` (road safety plan review) and `X-16.S15` (development-contribution annual report) are monitoring or reporting lines. `X-09.S3` and `X-09.S15` are own-resource lighting lines. `X-07.S5G` and `X-07.S15` follow the March 2026 transfer of ZEVI infrastructure functions to TII.
- Ruled 2026-11-29 (0.5.0): STAGE NOT ENGAGED kept to statute-excluded stages (RL-02.S7a assigned; RT-01.S7a split into TII-works and Part 8 variants); X-03.S3 assigned (R=LA-CE, A=LA-M via budget adoption, LGA 2001 ss.103(7), 131(2)(c)); B7 boundary for RT-36.S15 confirmed.
- RT-02.S3 own-resources variant is not changed: its roles come from the handoff, so the A line there still needs a handoff-level correction.
- Correct the W2-27 rationale text, which says no DoT gate was evidenced although S72 was registered.
- RT-25.S15 national managed roads variant and RT-39.S15 own-resource and national-road winter work are not assessed.
