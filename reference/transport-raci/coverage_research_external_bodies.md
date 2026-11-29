# External bodies: rulings for the 83 rows that were missing a party

Status: **RULED, 29 November 2026**. The rulings are in `coverage_resolutions.csv` and are applied to the master and the published tables.

## Why these rows were unassessed

Each of these rows is currently ruled `unverified` with one reason: the body that owns the
activity is not in the party vocabulary. Wave 0 put nine activities in this position: heavy
railway infrastructure, railway passenger and freight services, railway freight interchanges,
railway safety regulation, airport and airfield infrastructure, regional air services, local
aerodrome administration, commercial port infrastructure and local water services.

## What changed

The bodies already exist in the published public-bodies dataset. This change adds them as
parties with their public-bodies URI: `IE` (Iarnród Éireann), `CRR` (Commission for Railway
Regulation), `IAA` (Irish Aviation Authority) and `DAA` (daa plc).

The ruler's decision of 29 November 2026 is that every row keeps a named Accountable party,
because that is the point of a RACI. Where the activity is conditional on the council owning an
airport, port or water service it does not have - or the owner is a class of operators - the row
is a no-role finding whose Accountable party is a **representative body**, and the public note
says so and says why. Representative lines: airport infrastructure and regional air services
(Department of Transport, daa), commercial ports (Department of Transport), local water
services (Waterways Ireland).

## Sources

| Source | Citation | Note |
|---|---|---|
| W6S-01 | Air Navigation and Transport (Amendment) Act 1998 (No. 24 of 1998) | daa's airport functions |
| W6S-02 | Department of Transport, Funding for Irish airports; Regional Airports Programme 2021-2025 | funding and monitoring of airport infrastructure |
| W6S-03 | British-Irish Agreement Act 1999 (No. 1 of 1999) Part II s.10 | Waterways Ireland functions |
| W6S-05 | Department of Transport, National Ports Policy 2013 | ports policy and governance |

W6S-01: https://www.irishstatutebook.ie/eli/1998/act/24/enacted/en/html  
W6S-02: https://www.gov.ie/en/department-of-transport/publications/funding-for-irish-airports  
W6S-03: https://www.irishstatutebook.ie/eli/1999/act/1/enacted/en/html  
W6S-05: https://www.gov.ie/en/publication/276d66-national-port-policy-2013

Reused sources: `W0-05` Railway Safety Act 2005 (CRR and railway undertakings), `W0-06` IAA Act
1993 s.60, `W0-09` Harbours Act 1946/1996, `W2S-02` PDA 2000 and ACP guidance, `W2S-05`
Transport (Railway Infrastructure) Act 2001 ss.37-45, `S56` DTA Act 2008 s.12, `S133` DoT public
transport policy page.

## Stages used

S1 policy and strategy, S2 network and investment planning, S3 allocation to project, S4 sponsorship and funding application, S5 appraisal and design, S5G gateway and acceptance decision, S6 environmental assessment, S7a local-authority development consent, S7c application or appeal to An Coimisiún Pleanála, S8 land and rights acquisition, S9 procurement and contract award, S10 construction, S11 operation, S12 maintenance, S13a rules and bye-laws, S13b licences and permits, S14 enforcement, S15 monitoring and reporting.

## Groups

| Group | Activity | Stages | Rows | R | A | C | I | Evidence | Sources |
|---|---|---|---:|---|---|---|---|---|---|
| W6-01 | RL-01 | S1 | 1 | NTA; DoT | NTA | LA-CE | IE | source | S56; S133 |
| W6-02 | RL-01 | S2, S4 | 2 | IE | IE | NTA | DoT | statute | W0-05 |
| W6-03 | RL-01 | S3 | 1 | NTA | NTA | DoT | IE | source | S56; S133 |
| W6-04 | RL-01 | S5, S11 | 2 | IE | IE | NTA | CRR | statute | W0-05 |
| W6-05 | RL-01 | S5G | 1 | IE | NTA | CRR | DoT | source | S56; S133 |
| W6-06 | RL-01 | S6 | 1 | IE | IE | LA-CE | CRR | statute | W0-05 |
| W6-07 | RL-01 | S7a | 1 | — | IE | — | — | statute | W0-05 |
| W6-08 | RL-01 | S7c | 1 | IE | ACP | LA-CE; prescribed-bodies | CRR | statute | W2S-05 |
| W6-09 | RL-01 | S8 | 1 | IE | IE | TP | — | statute | W2S-05 |
| W6-10 | RL-01 | S9 | 1 | IE | IE | NTA | — | statute | W0-05 |
| W6-11 | RL-01 | S10 | 1 | IE; DA | IE | CRR | — | statute | W0-05 |
| W6-12 | RL-01 | S12 | 1 | IE | IE | CRR | — | statute | W0-05 |
| W6-13 | RL-01 | S15 | 1 | IE | NTA | CRR | DoT | source | S56 |
| W6-14 | RL-03 | S1, S2 | 2 | — | NTA | DoT | IE | source | S56 |
| W6-15 | RL-03 | S3, S9 | 2 | — | NTA | — | IE | source | S56 |
| W6-16 | RL-03 | S11 | 1 | — | IE | NTA | — | statute | W0-05 |
| W6-17 | RL-03 | S15 | 1 | — | NTA | IE | — | source | S56 |
| W6-18 | RL-04 | S1, S3 | 2 | DoT | DoT | LA-CE | IE | source | S133 |
| W6-19 | RL-04 | S2 | 1 | IE | IE | DoT | NTA | statute | W0-05 |
| W6-20 | RL-04 | S4 | 1 | IE | IE | — | DoT | statute | W0-05 |
| W6-21 | RL-04 | S5 | 1 | IE | IE | CRR | — | statute | W0-05 |
| W6-22 | RL-04 | S5G, S15 | 2 | IE | DoT | CRR | — | source | S133 |
| W6-23 | RL-04 | S6 | 1 | IE | IE | LA-CE | CRR | statute | W0-05 |
| W6-24 | RL-04 | S7a | 1 | — | IE | — | — | statute | W0-05 |
| W6-25 | RL-04 | S7c | 1 | IE | ACP | LA-CE; prescribed-bodies | CRR | statute | W2S-05 |
| W6-26 | RL-04 | S8 | 1 | IE | IE | TP | — | statute | W2S-05 |
| W6-27 | RL-04 | S9, S11 | 2 | IE | IE | DoT | — | statute | W0-05 |
| W6-28 | RL-04 | S10 | 1 | IE; DA | IE | — | — | statute | W0-05 |
| W6-29 | RL-04 | S12 | 1 | IE | IE | — | — | statute | W0-05 |
| W6-30 | RL-05 | S13b | 1 | — | CRR | IE | — | statute | W0-05 |
| W6-31 | RL-05 | S14 | 1 | — | CRR | — | — | statute | W0-05 |
| W6-32 | RL-05 | S15 | 1 | — | CRR | DoT | — | statute | W0-05 |
| W6-33 | AT-01 | S1 | 1 | DoT | DoT | LA-CE | DAA; IAA | source | W6S-01; W6S-02 |
| W6-34 | AT-01 | S2 | 1 | DAA | DAA | DoT; LA-CE | IAA | statute | W6S-01 |
| W6-35 | AT-01 | S3 | 1 | DAA | DoT | — | — | source | W6S-02 |
| W6-36 | AT-01 | S4 | 1 | DAA | DAA | — | DoT | statute | W6S-01 |
| W6-37 | AT-01 | S5, S10 | 2 | DAA; DA | DAA | IAA | — | statute | W6S-01 |
| W6-38 | AT-01 | S5G, S15 | 2 | DAA | DoT | IAA | — | source | W6S-02 |
| W6-39 | AT-01 | S6 | 1 | DAA | DAA | LA-CE | IAA | statute | W6S-01 |
| W6-40 | AT-01 | S7a | 1 | — | DAA | — | — | source | W6S-01 |
| W6-41 | AT-01 | S7c | 1 | DAA | ACP | LA-CE; prescribed-bodies | IAA | statute | W2S-02 |
| W6-42 | AT-01 | S8 | 1 | DAA | DAA | TP | — | statute | W6S-01 |
| W6-43 | AT-01 | S9 | 1 | DAA | DAA | — | — | statute | W6S-01 |
| W6-44 | AT-01 | S11, S12 | 2 | DAA | DAA | IAA | — | statute | W6S-01 |
| W6-45 | AT-03 | S1, S2 | 2 | — | DoT | LA-CE | IAA | source | W6S-02 |
| W6-46 | AT-03 | S3 | 1 | — | DoT | — | IAA | source | W6S-02 |
| W6-47 | AT-03 | S9 | 1 | — | DoT | OPS | — | source | W6S-02 |
| W6-48 | AT-03 | S11 | 1 | OPS | DoT | IAA | — | source | W6S-02 |
| W6-49 | AT-03 | S15 | 1 | — | DoT | IAA | — | source | W6S-02 |
| W6-50 | AT-04 | S11, S15 | 2 | IAA | IAA | DoT | — | statute | W0-06 |
| W6-51 | AT-04 | S13a | 1 | IAA | IAA | — | — | statute | W0-06 |
| W6-52 | WT-01 | S1 | 1 | DoT | DoT | LA-CE | prescribed-bodies | source | W6S-05; W0-09 |
| W6-53 | WT-01 | S2, S3, S4, S5, S5G, S6, S8, S9, S10, S11, S12, S15 | 12 | — | DoT | — | — | source | W6S-05 |
| W6-54 | WT-01 | S7a | 1 | — | DoT | — | — | source | W6S-05 |
| W6-55 | WT-01 | S7c | 1 | — | ACP | prescribed-bodies | — | statute | W2S-02 |
| W6-56 | WT-04 | S1 | 1 | WI | WI | LA-CE | DoT | statute | W6S-03 |
| W6-57 | WT-04 | S2 | 1 | WI | WI | LA-CE | — | statute | W6S-03 |
| W6-58 | WT-04 | S9 | 1 | WI | WI | — | — | statute | W6S-03 |
| W6-59 | WT-04 | S11, S15 | 2 | WI | WI | DoT | — | statute | W6S-03 |

### Note by activity

- **RL-01**: Heavy rail is a national network. Iarnród Éireann is the infrastructure manager and operator, the National Transport Authority plans services in the Greater Dublin Area, and the Commission for Railway Regulation regulates safety. Meath County Council is not a rail authority.
- **RL-03**: Rail services are provided by Iarnród Éireann and funded through the National Transport Authority; the council has no role.
- **RL-04**: Rail freight interchange facilities are provided by Iarnród Éireann; the council has no role.
- **RL-05**: Railway safety regulation and certification are the Commission for Railway Regulation's functions; the council has no role.
- **AT-01**: Representative body: there is no airport or airfield in Meath. daa operates the State airports and the Irish Aviation Authority licenses aerodromes; the council's only function is planning consent.
- **AT-03**: Representative body: there is no regional air service in Meath. The Department of Transport funds regional airport services and the Irish Aviation Authority licenses carriers.
- **AT-04**: Aerodrome licensing is the Irish Aviation Authority's function; Meath County Council operates no aerodrome.
- **WT-01**: Representative body: Meath has no commercial port and no port company. The Department of Transport sets ports policy; the harbour authority of the port concerned develops it.
- **WT-04**: Representative body: Meath has no local water passenger or freight service. Waterways Ireland is the navigation authority for the Royal Canal in the county.

### Group-specific notes

- **W6-07** (RL-01): No local-authority role: heavy rail works are carried out by Iarnród Éireann, so local-authority development consent does not arise.
- **W6-24** (RL-04): No local-authority role: rail freight interchange works are carried out by Iarnród Éireann or a private operator, so local-authority development consent does not arise.
- **W6-40** (AT-01): No local-authority role: airport works are carried out by the airport operator, so local-authority development consent does not arise.
- **W6-54** (WT-01): No local-authority role: port development is carried out by the harbour authority, so local-authority development consent does not arise.

## Questions for Dave

1. **Representative bodies.** The four representative lines name the Department of Transport for
   airport infrastructure, regional air services and commercial ports, and Waterways Ireland for
   local water services. Accept, or name a different body? *Recommendation: accept; each note says
   it is representative.*
2. **Airport infrastructure.** `daa` is used for airport infrastructure because it operates the
   State airports. The alternative is the Irish Aviation Authority, which regulates but does not
   build. *Recommendation: keep daa.*
3. **Railway development consent.** For heavy rail and freight works the council is not the
   developer, so the "local-authority development" stage is recorded as a no-role finding. New
   lines and works run through a railway order to An Coimisiún Pleanála, with the council as a
   prescribed body. *Recommendation: accept.*
4. **Local aerodrome administration** keeps the Irish Aviation Authority as Accountable, following
   the Wave 0 ruling that aerodrome licensing is the IAA's function. *Recommendation: accept.*

## Verification

- Scope: 83 rows across 9 activities, each appearing exactly once in the groups above.
- Every party id exists in `parties.csv` (including the four added bodies).
- Every source id exists in `sources.csv` or is listed above as W6S-*.
- Every line has exactly one Accountable party, and none is a category party (B14).
- No row in scope is already ruled ASSIGNED or NO_ROLE.

## Ruling, 29 November 2026 (Dave)

Ruled as drafted, without changes.

- The four bodies are added to the party vocabulary from the public-bodies dataset: `IE`, `CRR`, `IAA`, `DAA`.
- 16 rows are `ASSIGNED` (the council holds a role: consulted at strategy, planning or consent); 67 are `NO_ROLE` findings naming the accountable body.
- The representative-body treatment is accepted for airport infrastructure (`DAA`), regional air services (`DoT`), commercial ports (`DoT`) and local water services (`WI`), with the public note stating that the body is representative and why.
- Coverage after the wave: 451 of 613 rows assessed (up from 368), 162 not assessed, 494 published lines (up from 411).
