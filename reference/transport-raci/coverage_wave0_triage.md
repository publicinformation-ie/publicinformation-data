# Wave 0 triage — activity scope (RULED 2026-11-29)

Status: **ruled by Dave, 29 November 2026.** The rulings are recorded in
`coverage_resolutions.csv` with ruler, date and rationale. Wave 0 adds no
assignment lines: it is activity-level triage, and rows without a matching
vocabulary party stay unassessed.

Researched against the bounded read set in `coverage_research_README.md`. The gap
register is the 429-row register generated from the published `rows.csv` on
28 November 2026; it lists 66 gap-bearing activities, 37 wholly unassessed (317 rows)
and 29 partly assessed (112 rows).

Decision taken 28 November 2026 and confirmed in the ruling of 29 November 2026:
where a `no-council-role` family has no matching party in the
vocabulary — aviation, rail, ports and water services, and road freight
facilities — its rows stay **unassessed**. Do not apply a no-role finding by
naming a party the vocabulary does not support. Those rows remain gaps for
row-level research in a later wave.

## Classes

- `in-scope` — a council function is established by a cited provision, or the
  activity already has assessed lines showing a council role. Research its gap rows.
- `no-council-role` — the function is assigned to another body by a cited provision
  and no council road/planning interface is located. Rows are candidates for a
  no-role finding, subject to the ruling.
- `mixed` — the council has a role at some stages or cases but not all. Research
  rows individually; do not infer a finding from the class.

Every `no-council-role` class carries a source ID. `W0-xx` IDs are **new sources**
with citation and URL below; they were added to `sources.csv` when the ruling was
applied. `Sxx`/`Pxx` IDs were already in `sources.csv`.

## New sources added to `sources.csv` on ruling

| ID | Citation | URL |
|---|---|---|
| W0-02 | Taxi Regulation Act 2013 s.25 (appointed stands for taxis). | https://irishstatutebook.ie/eli/2013/act/37/section/25/enacted/en/html |
| W0-03 | Taxi Regulation Act 2013 (function of the NTA to regulate the taxi industry). | https://www.irishstatutebook.ie/eli/2013/act/37/enacted/en/html |
| W0-04 | Road Traffic Act 1961 s.96 (patrol of places where school-children cross public roads). | https://revisedacts.lawreform.ie/eli/1961/act/24/section/96/revised/en/html |
| W0-05 | Railway Safety Act 2005 (functions of the Commission for Railway Regulation). | https://www.crr.ie/about/legislation1/ |
| W0-06 | Irish Aviation Authority Act 1993 s.60 and IAA overview of statutory functions. | https://www.iaa.ie/about-us/about-the-irish-aviation-authority |
| W0-07 | Transport (Railway Infrastructure) Act 2001 s.11 (light rail and metro infrastructure). | https://revisedacts.lawreform.ie/eli/2001/act/55/section/11/revised/en/html |
| W0-08 | Dublin Transport Authority Act 2008 s.44 and s.44A (NTA public transport infrastructure, bus and cycle facilities). | https://revisedacts.lawreform.ie/eli/2008/act/15/revised/en/html |
| W0-09 | Harbours Act 1946 Sch.1 and Harbours Act 1996 (port companies). | https://irishstatutebook.ie/eli/1946/act/9/schedule/1/enacted/en/html |
| W0-10 | Climate Action and Low Carbon Development Act 2015 s.14B (local authority climate action plans). | https://revisedacts.lawreform.ie/eli/2015/act/46/section/14B/revised/en/html |
| W0-11 | S.I. 477/2006, Road Safety Authority Act 2006 (Conferral of Functions) Order. | https://irishstatutebook.ie/eli/2006/si/477/made/en/print |
| W0-12 | Department of Transport, Moving Together (national sustainable mobility policy), action 18. | https://assets.gov.ie/static/documents/9687eb59/Moving_Together_Accessible_Version.docx |
| W0-13 | Road Traffic and Transport Act 2006 s.2 (road haulage operator licences issued by the Minister for Transport; DoT Road Transport Operator Licensing Unit). | https://www.irishstatutebook.ie/eli/2006/act/28/section/2/enacted/en/html |

## All 66 gap-bearing activities

| Activity | Name | Gap rows | Class | Provision cited | Source IDs | Confidence | Note |
|---|---|---:|---|---|---|---|---|
| X-14 | Administer commercial road transport licensing | 5 | no-council-role | Road Safety Authority Act 2006 (operator licensing) | W0-11 | statute | Commercial road transport licensing is national. |
| X-15 | Administer driver and vehicle standards | 5 | no-council-role | S.I. 477/2006 (RSA driver licensing and vehicle standards) | W0-11 | statute | Driver and vehicle standards are RSA functions. |
| RT-18 | Administer fares and passenger service arrangements | 2 | mixed | Dublin Transport Authority Act 2008 s.44 (NTA) | W0-08 | statute | Council assessed at S13a only; fares and services are NTA-led. |
| AT-04 | Administer local airport and airfield arrangements | 3 | no-council-role | IAA Act 1993 s.60 (aerodrome licensing) | W0-06 | statute | Aerodrome licensing is the IAA function. |
| WT-05 | Administer local harbour and marine asset arrangements | 4 | mixed | Harbours Act 1946 (harbour and marine assets) | W0-09 | statute | Depends on whether the council is the harbour authority for the asset. |
| RT-34 | Audit accessibility of transport infrastructure | 2 | mixed | NTA accessibility guidance alongside Roads Act 1993 s.13(8)(a) | W0-08; S18 | guidance | Council audits its own infrastructure; wider standards are NTA-led. |
| RT-35 | Construct and improve regional and local roads | 14 | in-scope | Roads Act 1993 s.13(2) | S18 | statute | Regional and local road construction is the council function. |
| RT-06 | Construct and maintain footpaths and pedestrian routes | 2 | in-scope | Roads Act 1993 s.13(7A), s.13(8)(a) | S18 | statute | Already assessed at 12 stages. |
| RT-01 | Construct, improve and renew national roads | 15 | mixed | Roads Act 1993 s.13(1) (council road authority, subject to Part III); TII national-road function | S18; S36 | statute | Council is a road authority for national roads but TII leads on national schemes. |
| RT-36 | Control works on public roads by others | 1 | in-scope | Roads Act 1993 s.13(10); road-opening licence sources | P2; S92; S93 | statute | Council licenses works on roads. |
| RT-23 | Designate and provide taxi ranks | 4 | in-scope | Taxi Regulation Act 2013 s.25 (appointed stands by bye-laws) | W0-02 | statute | Local authorities may make bye-laws for taxi stands. |
| RT-12 | Develop and apply walking and cycling design standards | 4 | mixed | NTA/TII design standards against Roads Act 1993 s.13(8)(a) application | S18; S7; W0-08 | guidance | Council applies standards but standard-setting sits with NTA/TII. |
| X-12 | Develop and implement road safety plans and campaigns | 4 | in-scope | Roads Act 1993 s.13(1); RSA road-safety role | S18; W0-11 | source | Council has a local road-safety function alongside the RSA. |
| RT-10 | Develop and maintain greenways | 2 | in-scope | Roads Act 1993 s.13(8)(a); registered greenway sources | S18; S40; S83 | source | Already assessed at 15 stages. |
| X-02 | Enforce road traffic and parking regulations | 3 | in-scope | Roads Act 1993 s.13(10) and local bye-laws | S18 | statute | Council enforces parking and road-traffic bye-laws. |
| X-04 | Implement low-emission zones and congestion charging | 9 | no-council-role | No operative LEZ/congestion-charging power; Moving Together action 18 | W0-12 | guidance | UNVERIFIED: policy states Ireland does not operate LEZs; check for commenced powers. |
| X-08 | Integrate transport and land-use planning | 3 | in-scope | Planning and Development Act 2024 (development plans) | S18; W0-08 | statute | The council is the planning authority for its area. |
| X-18 | License outdoor events (transport interface) | 2 | in-scope | Planning and Development Act 2024 s.479; event licence sources | P11; S152; S154 | statute | Council licenses events on public roads. |
| RT-21 | Manage local freight access and delivery arrangements | 5 | in-scope | Roads Act 1993 s.13(1)-(2), s.13(7A) | S18 | statute | Local freight access is a road-authority function. |
| RT-03 | Manage road bridges, structures and drainage | 14 | in-scope | Roads Act 1993 s.13(1)-(2) and s.13(9)(b) | S18 | statute | Council duty for roads in the county; railway structures expressly excluded. |
| RT-29 | Manage road traffic calming and physical public-realm reallocation | 1 | in-scope | Roads Act 1993 s.13(7A) | S18 | statute | Traffic calming is a road-authority power. |
| RT-33 | Manage road transport infrastructure assets | 2 | in-scope | Roads Act 1993 s.13(1)-(2) | S18 | statute | Asset management is a road-authority function. |
| X-05 | Monitor and mitigate transport-related air pollution and noise | 5 | mixed | Clean Air Strategy; no transport-specific statutory power located | W0-12 | unverified | UNVERIFIED: missing evidence is the statutory basis for a council transport-air/noise role. |
| X-01 | Operate and control traffic signals | 2 | in-scope | Roads Act 1993 s.13(8)(a) | S18 | statute | Traffic signals are infrastructure on a road. |
| WT-02 | Own, operate and maintain local authority piers and harbours | 15 | mixed | Harbours Act 1946 Sch.1 (county councils can be harbour authorities) | W0-09 | statute | UNVERIFIED: no Meath harbour authority identified in Schedule 1; class held as mixed. |
| AT-02 | Plan and coordinate airport surface access | 3 | mixed | Roads Act 1993 s.13(1) (county roads) alongside IAA airport functions | S18; W0-06 | statute | Surface-access roads are a council function; airport-side operations are not. |
| WT-01 | Plan and develop commercial port infrastructure | 15 | no-council-role | Harbours Act 1946 / Harbours Act 1996 (commercial port companies) | W0-09 | statute | Commercial ports are port-company assets. |
| RT-32 | Plan and integrate local transport networks | 3 | in-scope | Roads Act 1993 s.13(1)-(2) | S18 | statute | Local network integration is a council function. |
| RT-05 | Plan and manage pedestrian networks | 1 | in-scope | Roads Act 1993 s.13(1)-(2) | S18 | statute | Already assessed at S1 and S2. |
| RT-22 | Plan and manage public parking and kerbside space | 4 | in-scope | Roads Act 1993 s.13(7A), s.13(8)(a) | S18 | statute | Kerbside and parking are road-authority matters. |
| X-07 | Plan and provide public EV charging infrastructure | 15 | in-scope | Roads Act 1993 s.13(8)(e)(i) (EV charging infrastructure) | S18 | statute | Road authorities may provide EV charging infrastructure on roads. |
| RL-03 | Plan and provide railway passenger and freight services | 6 | no-council-role | Railway Safety Act 2005; transport undertakings operate services | W0-05 | statute | Rail passenger and freight services are operator functions. |
| RT-20 | Plan and provide road freight and logistics facilities | 15 | no-council-role | Road Safety Authority Act 2006 (operator licensing); facilities are operator assets | W0-11 | inferred | UNVERIFIED: no provision located that assigns freight facilities to a council. |
| WT-04 | Plan or support local water passenger and freight services | 6 | no-council-role | Harbours Act 1946 (services are operator/port functions) | W0-09 | inferred | UNVERIFIED: no council function located for water passenger/freight services. |
| AT-03 | Plan or support regional air passenger and freight services | 6 | no-council-role | IAA Act 1993 (air carrier and travel-trade licensing) | W0-06 | statute | No local authority function in air services. |
| RT-17 | Plan road passenger transport networks and services | 3 | mixed | Dublin Transport Authority Act 2008 s.44 (NTA) | W0-08 | statute | Council assessed at S1 only; network planning is NTA-led. |
| RL-01 | Plan, construct and maintain heavy railway infrastructure | 15 | no-council-role | Roads Act 1993 s.13(9)(b); Railway Safety Act 2005 (CRR) | S18; W0-05 | statute | s.13(9)(b) expressly excludes railway structures from the road authority duty. |
| RL-02 | Plan, construct and maintain urban rapid transit infrastructure | 15 | no-council-role | Transport (Railway Infrastructure) Act 2001 s.11 (RPA light rail/metro) | W0-07 | statute | No Meath council function in rapid transit delivery; planning interface noted. |
| AT-01 | Plan, develop and maintain airport and airfield infrastructure | 15 | no-council-role | IAA Act 1993 s.60; IAA statutory safety regulation of civil aviation | W0-06 | statute | Planning interface remains with the council but no airport-infrastructure function is located. |
| RT-08 | Provide accessible pedestrian infrastructure | 13 | in-scope | Roads Act 1993 s.13(8)(a) (amenities and structures on roads) | S18 | statute | Pedestrian infrastructure falls within the road authority function. |
| X-11 | Provide and maintain bicycle parking on school or campus property | 12 | mixed | Roads Act 1993 s.13(8)(a); NTA bike-parking programme | S18; S6 | source | School/campus property is not necessarily a council road. |
| RT-14a | Provide and maintain bus stop civil works | 1 | in-scope | Road Traffic Act 2002 s.16 and S.I. 12/2013 | S60 | statute | Road authority approves bus-stop points since 1 Feb 2013. |
| RT-14b | Provide and maintain bus stop furniture and shelters | 12 | in-scope | Road Traffic Act 2002 s.16; registered bus-stop sources | S60; S57 | statute | Shelter/furniture works sit with the road authority. |
| RT-11 | Provide and maintain cycle parking in the public realm | 12 | in-scope | Roads Act 1993 s.13(8)(a); NTA cycle-facility function | S18; W0-08 | statute | Public-realm parking is a road-authority amenity. |
| WT-03 | Provide and maintain local water transport facilities | 15 | mixed | Harbours Act 1946 and Roads Act 1993 s.13 (land interface) | W0-09; S18 | inferred | Council role possible at the land/road interface only. |
| X-13 | Provide and maintain port access roads | 15 | mixed | Roads Act 1993 s.13(1); Harbours Act 1946 (port side) | S18; W0-09 | statute | Council owns the road; the port authority owns the port side. |
| RT-04 | Provide and maintain road signs and markings | 1 | in-scope | Road Traffic Act 1961 s.95; Roads Act 1993 s.13(8)(a) | P1; S18 | statute | Already assessed at 12 stages. |
| X-09 | Provide and maintain street lighting | 12 | in-scope | Roads Act 1993 s.13(8)(a) | S18 | statute | Street lighting is a road-authority amenity. |
| RT-42 | Provide and maintain traffic signal and ITS assets | 2 | in-scope | Roads Act 1993 s.13(8)(a) | S18 | statute | Signals and ITS are road-authority assets. |
| RL-04 | Provide and manage railway freight interchange facilities | 15 | no-council-role | Railway Safety Act 2005; Iarnród Éireann infrastructure function | W0-05 | statute | Freight interchange is a railway undertaking function. |
| RT-13 | Provide bus priority infrastructure | 5 | in-scope | Roads Act 1993 s.13(7A), s.13(8)(a) | S18 | statute | Bus-priority works are road works. |
| RT-16 | Provide passenger information infrastructure for road transport | 14 | mixed | Roads Act 1993 s.13(8)(e)(ii) (information to road users); NTA passenger information | S18; W0-08 | statute | Council has a roadside information power; public-transport information is NTA-led. |
| RT-07 | Provide pedestrian crossings and crossing infrastructure | 1 | in-scope | Roads Act 1993 s.13(8)(a) | S18 | statute | Already assessed at 12 stages. |
| RT-15 | Provide road-based public transport interchange facilities | 14 | mixed | NTA public-transport infrastructure function; council road function | W0-08; S18; S129 | guidance | NTA leads interchanges; the council has a road/land interface. |
| X-03 | Provide school crossing patrols | 4 | in-scope | Road Traffic Act 1961 s.96 (school wardens) | W0-04 | statute | Councils may make patrolling arrangements with Garda consent. |
| X-10 | Provide school travel education and behaviour-change programmes | 5 | in-scope | NTA Safe Routes to School programme sources | S2; S3; S5 | source | Council delivery is evidenced in the registered sources. |
| RT-39 | Provide winter and emergency road maintenance | 2 | in-scope | Roads Act 1993 s.13(1)-(2); winter service sources | S18; S86 | source | Winter maintenance is a council road function. |
| RT-09 | Provide, maintain and renew local and regional cycle networks | 2 | in-scope | Roads Act 1993 s.13(8)(a) | S18 | statute | Already assessed at 12 stages. |
| RL-05 | Regulate railway safety and certify railway operations | 3 | no-council-role | Railway Safety Act 2005 s.10A (CRR functions) | W0-05 | statute | Safety regulation and certification are the CRR function. |
| RT-28 | Regulate road passenger and freight operators | 5 | no-council-role | Taxi Regulation Act 2013; Road Safety Authority Act 2006 (operator licensing) | W0-03; W0-11 | statute | Operator regulation is national, not a council function. |
| RT-26 | Regulate shared micromobility services | 1 | in-scope | Local Government Act 2001 s.199 (bye-laws) | S170 | statute | Council can make bye-laws for shared micromobility. |
| RT-27 | Regulate taxi and small public service vehicle services | 5 | no-council-role | Taxi Regulation Act 2013 (NTA regulates the taxi industry) | W0-03 | statute | Licensing and regulation are NTA functions. |
| X-16 | Secure transport infrastructure through development management | 1 | in-scope | Planning and Development Act 2024 (development management) | S18 | statute | The council secures infrastructure through planning conditions. |
| X-06 | Set and monitor transport-related climate objectives | 4 | in-scope | Climate Action and Low Carbon Development Act 2015 s.14B | W0-10 | statute | Local authorities must make climate action plans. |
| RT-40 | Set national default speed limits | 1 | no-council-role | Ministerial direction on default speed limits | S138 | source | National default limits are set by the Minister, not the council. |
| RT-25 | Set or amend speed limits on national roads | 2 | mixed | Roads Act 1993 s.13; NRA/TII consent on national roads | S18; S145; S143 | source | Council bye-laws apply to local roads; national roads need TII consent. |

## Verification

- Each of the 66 activities appears exactly once with exactly one class.
- Each `no-council-role` class carries at least one source ID.
- Every cited `Sxx`/`Pxx` ID exists in `sources.csv`; every `W0-xx` ID has a
  citation and URL above and will be added to `sources.csv` on ruling.
- Gap counts and wholly/partly status come from `coverage_gaps.csv`, not a hand-written list.

## Items needing a specific ruling

- `WT-02`, `WT-05` — the council can be a harbour authority under the Harbours Act
  1946 Sch.1, but no Meath harbour authority was located. Rule whether the finding
  is no-role or whether rows need research.
- `RT-20`, `WT-04` — no provision was located assigning freight facilities or water
  services to the council; the class is provisional and the evidence is inferred.
- `X-04`, `X-05` — the cited evidence is policy, not an operative statutory power.
  Rule whether these stay no-role/mixed or become UNVERIFIED row by row.
- `RT-01`, `RT-25` — the split between council and TII functions needs the ruling
  to settle which stages are in scope before Wave 1 starts.


## Ruling, 29 November 2026 (Dave)

Recorded in `coverage_resolutions.csv`. All IN_SCOPE and MIXED classes accepted as
drafted. Changes to the draft:

- `X-04`, `RT-20`, `WT-04` → MIXED: the NO_ROLE evidence was policy or inferred, not a
  provision that assigns the function elsewhere.
- `AT-01`, `WT-01`, `RL-01`, `RL-02`, `RL-04` → MIXED: the council takes part at the
  policy/planning (S1, S2) and consultation (S7c) stages. Rows with no matching vocabulary
  party stay unassessed, per the 28 November session decision.
- `X-14` stays NO_ROLE; citation corrected from W0-11 to W0-13 (operator licensing is a
  DoT function, not an RSA one).

Final count: 34 IN_SCOPE, 23 MIXED, 9 NO_ROLE.
