# Wave 1 research log — generic lifecycle stages (PARTLY RULED 2026-11-29; see coverage_research_wave1_review.md)

Status: **draft recommendations only**. No assignment line has been added to the
master. Nothing enters `public/` until the rulings are committed with ruler, date
and rationale in `coverage_resolutions.csv`.

Stages: S15 monitoring and close-out, S1 policy and strategy, S2 network and
investment planning, S9 procurement, S10 construction, S11 operation, S12
maintenance and renewal. The provision index covers all 216 gap rows in these
stages, each exactly once.

## Method and registered sources checked first

The bounded read set is `rows.csv`, `raci-wide.csv` (the generated reading view),
`coverage_gaps.csv`, `provision_index.csv` and `sources.csv`. No nested JSON or
combined export was read.

Before seeking a new source, the already-cited sources for these stages were
checked. `raci-wide.csv` holds 110 assessed lines at these seven stages: 77 with
evidence `source`, 15 `statute`, 17 `unverified` and one `default-s149-4`. Their
role patterns set the draft templates below. The Wave 0 rulings supply the 12
newly cited statute and guidance sources, now in `sources.csv`.

## Role templates from the registered reading view

| Stage | Dominant Accountable | Dominant Responsible | Draft template |
|---|---|---|---|
| S1 | Department of Transport | Department of Transport | National policy: external A and R. Council rows only where a local plan is at issue. |
| S2 | Chief Executive and executive | Chief Executive and executive | Council prepares network and investment plans. |
| S9 | Chief Executive and executive | Chief Executive and executive | Council procures; NTA where it delivers. |
| S10 | Chief Executive and executive | Council executive with delivery agents | Council delivers works. |
| S11 | Chief Executive and executive | Chief Executive and executive | Council operates its assets. |
| S12 | Chief Executive and executive | Council executive with delivery agents | Council maintains and renews. |
| S15 | NTA / Chief Executive and executive | Chief Executive and executive | Split by funder and asset owner; rule per row group. |

## Provision groups

Each row below is one provision × stage group in `provision_index.csv`. The
`row_ids` cell there is the exact set of rows the recommendation covers.

| Provision | Source IDs | Evidence level | Confidence | Groups | Rows |
|---|---|---|---|---:|---:|
| W1-01 LGA 2001 s.149(4) default rule | S17 | default-s149-4 | inferred | 2 | 2 |
| W1-02 Roads Act 1993 s.13 | S18 | statute | statute | 7 | 76 |
| W1-03 Dublin Transport Authority Act 2008 ss.44, 44A | W0-08 | statute | statute | 6 | 20 |
| W1-04 Irish Aviation Authority Act 1993 s.60 | W0-06 | statute | statute | 7 | 17 |
| W1-05 Railway Safety Act 2005 | W0-05 | statute | statute | 7 | 27 |
| W1-06 Harbours Act 1946 / Harbours Act 1996 | W0-09 | statute | statute | 7 | 28 |
| W1-07 Taxi Regulation Act 2013 ss.25 and 8 | W0-02; W0-03 | statute | statute | 5 | 7 |
| W1-08 S.I. 477/2006, Road Safety Authority Act 2006 | W0-11 | statute | statute | 2 | 2 |
| W1-09 Road Traffic and Transport Act 2006 s.2 | W0-13 | statute | statute | 2 | 2 |
| W1-10 Speed-limit review sources | S138; S143; S145 | source | guidance | 1 | 1 |
| W1-11 Climate Action and Low Carbon Development Act 2015 s.14B | W0-10 | statute | statute | 3 | 3 |
| W1-12 NTA Safe Routes to School sources | S2; S3; S5; S6 | source | guidance | 7 | 9 |
| W1-13 Road Traffic Act 1961 s.96 | W0-04 | statute | statute | 3 | 3 |
| W1-14 Moving Together / Clean Air Strategy | W0-12 | unverified | inferred | 5 | 10 |
| W1-15 No provision located | W0-11 | unverified | inferred | 7 | 7 |
| W1-16 Planning and Development Act 2024 | P11; S152; S154 | statute | statute | 1 | 2 |

## Draft recommendations by provision

### W1-01 — LGA 2001 s.149(4) default rule

- Citation: An executive function not reserved to elected members.
- Source IDs: S17
- Evidence level: default-s149-4; confidence: inferred
- Stages: S15, S2; rows: 2
- Note: Generic lifecycle stage where no specific provision settles the role; per-stage acceptance is a reviewer decision.

- Recommendation: council R with LA-CE A at S2, S9, S10, S11 and S12 using the cited provision; S1 and S15 follow the template above.

### W1-02 — Roads Act 1993 s.13

- Citation: Maintenance and construction of national, regional and local roads; road-authority powers.
- Source IDs: S18
- Evidence level: statute; confidence: statute
- Stages: S1, S10, S11, S12, S15, S2, S9; rows: 76
- Note: Council is the road authority for roads in its area.

- Recommendation: council R with LA-CE A at S2, S9, S10, S11 and S12 using the cited provision; S1 and S15 follow the template above.

### W1-03 — Dublin Transport Authority Act 2008 ss.44, 44A

- Citation: NTA functions for public transport infrastructure, bus and cycle facilities.
- Source IDs: W0-08
- Evidence level: statute; confidence: statute
- Stages: S1, S11, S12, S15, S2, S9; rows: 20
- Note: Council role at these stages is the road/land interface only.

- Recommendation: external A and R at S1 and S9; council R at S2, S10, S11, S12 and S15 where it owns the asset. Rule per row group.

### W1-04 — Irish Aviation Authority Act 1993 s.60

- Citation: Aerodrome licensing and civil aviation safety regulation.
- Source IDs: W0-06
- Evidence level: statute; confidence: statute
- Stages: S1, S10, S11, S12, S15, S2, S9; rows: 17
- Note: No council function in aviation infrastructure or services.

- Recommendation: no council role in the activity function. Rows stay unassessed where no vocabulary party exists; otherwise rule a NO_ROLE line with the external body as A.

### W1-05 — Railway Safety Act 2005

- Citation: CRR safety regulation; railway undertakings provide infrastructure and services.
- Source IDs: W0-05
- Evidence level: statute; confidence: statute
- Stages: S1, S10, S11, S12, S15, S2, S9; rows: 27
- Note: Railway structures excluded from the road-authority duty by Roads Act 1993 s.13(9)(b).

- Recommendation: no council role in the activity function. Rows stay unassessed where no vocabulary party exists; otherwise rule a NO_ROLE line with the external body as A.

### W1-06 — Harbours Act 1946 / Harbours Act 1996

- Citation: Harbour authorities and commercial port companies.
- Source IDs: W0-09
- Evidence level: statute; confidence: statute
- Stages: S1, S10, S11, S12, S15, S2, S9; rows: 28
- Note: Council role only where it is the harbour authority or at the road interface.

- Recommendation: no council role in the activity function. Rows stay unassessed where no vocabulary party exists; otherwise rule a NO_ROLE line with the external body as A.

### W1-07 — Taxi Regulation Act 2013 ss.25 and 8

- Citation: Local bye-laws for appointed stands; NTA regulation of the taxi industry.
- Source IDs: W0-02; W0-03
- Evidence level: statute; confidence: statute
- Stages: S1, S10, S12, S15, S2; rows: 7
- Note: Taxi ranks are a council function; licensing and regulation are NTA functions.

- Recommendation: council R/A for appointing taxi stands; NTA A/R for licensing and regulation. Rule by stage.

### W1-08 — S.I. 477/2006, Road Safety Authority Act 2006

- Citation: RSA driver licensing and vehicle standards.
- Source IDs: W0-11
- Evidence level: statute; confidence: statute
- Stages: S1, S15; rows: 2
- Note: No council function in driver or vehicle standards.

- Recommendation: no council role in the activity function. Rows stay unassessed where no vocabulary party exists; otherwise rule a NO_ROLE line with the external body as A.

### W1-09 — Road Traffic and Transport Act 2006 s.2

- Citation:  Road haulage operator licences issued by the Minister for Transport.
- Source IDs: W0-13
- Evidence level: statute; confidence: statute
- Stages: S1, S15; rows: 2
- Note: DoT licensing unit; no council function.

- Recommendation: no council role in the activity function. Rows stay unassessed where no vocabulary party exists; otherwise rule a NO_ROLE line with the external body as A.

### W1-10 — Speed-limit review sources

- Citation: Ministerial direction and council bye-laws on speed limits.
- Source IDs: S138; S143; S145
- Evidence level: source; confidence: guidance
- Stages: S15; rows: 1
- Note: National default limits are ministerial; council bye-laws apply to local roads.

- Recommendation: no council role for national default limits; council bye-laws for local roads.

### W1-11 — Climate Action and Low Carbon Development Act 2015 s.14B

- Citation: Local authority climate action plans.
- Source IDs: W0-10
- Evidence level: statute; confidence: statute
- Stages: S1, S15, S2; rows: 3
- Note: Council must make a climate action plan.

- Recommendation: council R with LA-CE A at S2, S9, S10, S11 and S12 using the cited provision; S1 and S15 follow the template above.

### W1-12 — NTA Safe Routes to School sources

- Citation: SRTS programme and school bike-parking provision.
- Source IDs: S2; S3; S5; S6
- Evidence level: source; confidence: guidance
- Stages: S1, S10, S11, S12, S15, S2, S9; rows: 9
- Note: Council delivery is evidenced in the registered sources.

- Recommendation: council R with LA-CE A at S2, S9, S10, S11 and S12 using the cited provision; S1 and S15 follow the template above.

### W1-13 — Road Traffic Act 1961 s.96

- Citation: School wardens at places where children cross public roads.
- Source IDs: W0-04
- Evidence level: statute; confidence: statute
- Stages: S1, S11, S15; rows: 3
- Note: Councils may make patrolling arrangements with Garda consent.

- Recommendation: council R with LA-CE A at S2, S9, S10, S11 and S12 using the cited provision; S1 and S15 follow the template above.

### W1-14 — Moving Together / Clean Air Strategy

- Citation: No operative LEZ or congestion-charging function located.
- Source IDs: W0-12
- Evidence level: unverified; confidence: inferred
- Stages: S1, S10, S11, S15, S2; rows: 10
- Note: UNVERIFIED: missing evidence is an operative statutory power for a council transport-air role.

- Recommendation: **UNVERIFIED**. UNVERIFIED: missing evidence is an operative statutory power for a council transport-air role.

### W1-15 — No provision located

- Citation: Road freight facilities: no provision assigns the function to a council.
- Source IDs: W0-11
- Evidence level: unverified; confidence: inferred
- Stages: S1, S10, S11, S12, S15, S2, S9; rows: 7
- Note: UNVERIFIED: missing evidence is a provision assigning freight facilities to a council; only operator-licensing evidence was found.

- Recommendation: **UNVERIFIED**. UNVERIFIED: missing evidence is a provision assigning freight facilities to a council; only operator-licensing evidence was found.

### W1-16 — Planning and Development Act 2024

- Citation: Development management and event licensing; council as planning authority.
- Source IDs: P11; S152; S154
- Evidence level: statute; confidence: statute
- Stages: S15; rows: 2
- Note: Council secures infrastructure through planning conditions.

- Recommendation: council R with LA-CE A at S2, S9, S10, S11 and S12 using the cited provision; S1 and S15 follow the template above.

## Rows needing human review

- `W1-15` (RT-20, road freight facilities) and `W1-14` (X-04, X-05) carry the
  `unverified` evidence level. The missing evidence is an operative provision that
  assigns the function to a council, not merely policy or an inferred analogy.
- Aviation, rail and port rows stay unassessed where the vocabulary has no party
  for the responsible body, per the 28 November session decision.
- S15 is split between NTA and the council in the existing lines; the ruling must
  settle which side applies to each row group before any line is written.

## Verification

- All 216 gap rows at the seven stages appear exactly once in `provision_index.csv`.
- Every row group has a source ID; the `unverified` groups also name the missing evidence.
- No master table or published file was changed while drafting this log.

