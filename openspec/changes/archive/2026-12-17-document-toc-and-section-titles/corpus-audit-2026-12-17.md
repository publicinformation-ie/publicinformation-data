# Corpus audit — document-toc-and-section-titles (2026-12-17)

Read-only audit over all 51 `documents.yml` entries, using the production input (`ocr_pages/output.json`, so OCR text on curator-listed image pages is visible), `detect_document_structure_with_contents`, and the committed `steps/detect_structure/override.json`. No step output or `public/` file was written by this audit.

## Flagged artefact titles

None. After the artefact-level outline skip and printed-contents reconciliation, no node in the corpus has `artefact_title: true`. The artefact titles removed by the skip are the merged-file outline levels (`260707 Front Cover v2`, `DRAFT 1`, `CAP Q1Q2 Progress Report_for website`, `260707 Q2 Climate Action Plan Infographics v2`, `251211 CAP25 Q2 Q3 Progress Report DRAFT_cór v2`, `251211 Q2Q3 Climate Action Plan Infographics v3`, `251103 Cross Cutting Infographic Q2Q3 v1` and `251016 Front Cover`).

## Documents whose published slug set changes

Expected four; no other document changes its set of `<chapter-slug>/<section-slug>` section keys.

| Document | Old keys | New keys | Removed (sample) | Added (sample) |
|---|---:|---:|---|---|
| `climate-action-plan-2024` | 141 | 141 | `adaptation/appendix-1-sectoral-emissions-graphics`, `foreword/executive-summary`, `foreword/glossary-of-acronyms` | `appendix-1-sectoral-emissions-graphics/overview`, `executive-summary/overview`, `glossary-of-acronyms/overview` |
| `climate-action-plan-2025-q2-q3-progress-report` | 25 | 9 | `251016-front-cover/overview`, `251103-cross-cutting-infographic-q2q3-v1/overview`, `251211-cap25-q2-q3-progress-report-draft-c-r-v2-2/3-transport` … | `1-executive-summary/1-1-climate-change-news-and-activity-in-q2-and-q3-2025`, `1-executive-summary/overview`, `2-agriculture/overview` … |
| `climate-action-plan-2025-q4-progress-report` | 6 | 8 | — | `4-electricity/overview`, `7-land-use-land-use-change-and-forestry-lulucf/overview` |
| `climate-action-plan-2026-q1-q2-legacy-progress-report` | 25 | 8 | `260707-front-cover-v2/overview`, `draft-1/1-executive-summary`, `draft-1/2-agriculture` … | `1-executive-summary/overview`, `2-agriculture/overview`, `3-transport/overview` … |

## Documents whose reconciled tree fields change (no slug change)

Printed titles, numbers and levels replace the detected values where a printed entry matched, without moving any slug key. Counts are nodes whose field changed vs the previous `detect_structure/output.json`.

| Document | title | number | level | parent | order | end_page |
|---|---:|---:|---:|---:|---:|---:|
| `all-island-strategic-rail-review-final-report` | 6 | 12 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2023` | 0 | 54 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2023-q1-progress-report` | 0 | 7 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2023-q2-progress-report` | 0 | 7 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2023-q3-progress-report` | 0 | 7 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2023-q4-progress-report` | 0 | 7 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2024-q1-q2-progress-report` | 0 | 9 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2024-q3-q4-progress-report` | 0 | 9 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2025` | 22 | 22 | 0 | 0 | 0 | 0 |
| `climate-action-plan-2026-2027` | 10 | 10 | 0 | 0 | 0 | 0 |
| `code-of-practice-fishing-vessels-under-15m` | 8 | 9 | 0 | 0 | 0 | 0 |
| `code-of-practice-recreational-craft` | 0 | 8 | 2 | 4 | 39 | 2 |
| `cycle-design-manual-2026` | 11 | 7 | 92 | 28 | 0 | 11 |
| `emra-regional-spatial-and-economic-strategy` | 1 | 3 | 0 | 0 | 0 | 0 |
| `ev-infrastructure-strategy` | 15 | 6 | 0 | 0 | 0 | 0 |
| `gda-cycle-network-plan-2022` | 15 | 0 | 0 | 0 | 0 | 0 |
| `moving-together-strategy` | 0 | 12 | 80 | 1 | 96 | 1 |
| `nta-statement-of-strategy-2026-2030` | 0 | 4 | 0 | 0 | 0 | 0 |
| `permeability-best-practice-guide-2015` | 0 | 22 | 0 | 0 | 0 | 0 |
| `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report` | 1 | 0 | 0 | 0 | 0 | 0 |
| `sustainable-mobility-policy-action-plan-2026-2030` | 5 | 0 | 0 | 0 | 0 | 0 |

## Printed entries added as nodes

| Document | Slug | Title | Number | Level | Page |
|---|---|---|---|---|---:|
| `climate-action-plan-2025-q4-progress-report` | `4-electricity` | Electricity | 4 | 1 | 11 |
| `climate-action-plan-2025-q4-progress-report` | `7-land-use-land-use-change-and-forestry-lulucf` | Land Use, Land Use Change and Forestry (LULUCF) | 7 | 1 | 19 |

## Unmatched printed entries (reported, never invented)

491 printed contents entries matched no node and no body heading was found within the nearby page range. They are informational and are reported per document in the step `errors.json` as `PrintedContentsEntryUnmatched`.

### `climate-action-plan-2023` (8)

- Introduction — printed page 40
- Introduction — printed page 60
- Actions — printed page 66
- Introduction — printed page 68
- Actions — printed page 78
- State of Play — printed page 91
- Actions — printed page 101
- Actions — printed page 267

### `climate-action-plan-2023-annex-of-actions` (18)

- The Critical Nature of the Challenge — printed page 1
- Policy to Date and Expected Impact of Planned Policies — printed page 3
- Research — printed page 5
- Governance of the Challenge — printed page 12
- Ensuring a Just Transition to a Climate Neutral Ireland — printed page 15
- Delivering a Just Transition in the Midlands Region — printed page 17
- Citizen Engagement — printed page 19
- Public Sector Leading by Example — printed page 24
- Carbon Pricing and Cross-cutting Policies — printed page 29
- Industry — printed page 37
- Built Environment — printed page 41
- Transport — printed page 51
- Agriculture — printed page 67
- Land Use, Land Use Change, Forestry — printed page 72
- The Marine Environment — printed page 78
- The Circular Economy — printed page 82
- International Climate Action — printed page 85
- Adaptation — printed page 87

### `climate-action-plan-2024` (5)

- Principle 1: An integrated, structured, and evidence-based approach to identify and respond to just transition needs as they emerge — printed page 90
- Principle 2: People are equipped with the right skills to be able to participate in and benefit from the future net zero economy — printed page 93
- Principle 4: Social dialogue to ensure impacted citizens and communities are empowered and are core to the transition process — printed page 96
- Impacts from a National Campaign of Communication and Engagement on — printed page None
- Climate Action — printed page 120

### `climate-action-plan-2024-annex-of-actions` (19)

- RE Research and Innovation — printed page 9
- PW Choosing the Pathways — printed page 12
- JT Ensuring a Just Transition to a Climate Neutral Ireland — printed page 15
- JM Delivering a Just Transition in the Midlands Region — printed page 17
- CZ Citizen Engagement — printed page 21
- PS Public Sector Leading by Example — printed page 24
- CP Carbon Pricing and Cross-cutting Policy — printed page 27
- EL Electricity — printed page 29
- IN Industry — printed page 34
- BE Built Environment — printed page 38
- TR Transport — printed page 51
- AG Agriculture — printed page 66
- LU Land Use, Land Use Change, Forestry — printed page 73
- MA The Marine Environment — printed page 75
- LG Local Government — printed page 79
- CE The Circular Economy and Other Emissions — printed page 81
- IC International Climate Action — printed page 84
- AD Adaptation — printed page 86
- Front cover: photo by Tina Claffey. Sundew, Killaun Bog, Birr, Co. Offaly — printed page None

### `climate-action-plan-2025-annex-of-actions` (20)

- The Marine Environment — printed page 55
- CAP25 Annex of Actions Guide — printed page None
- The Climate Action Plan 2025 sets out the measures and actions that will — printed page None
- support the delivery of Ireland’s climate action ambition. It is intended to — printed page None
- be read in conjunction i.e. as an update to the CAP24 — printed page None
- Approach to 2024 Annex of Actions — printed page None
- In the 2025 Annex of Actions new, high impact actions for 2025 appear — printed page None
- Dealyed actions from both CAP24 and CAP23 are also included to — printed page None
- continue to be tracked until completion. The full set of measures and — printed page None
- actions will continue to be found in the Plan itself; providing the legally — printed page None
- required roadmap of actions to reach climate targets. The actions listed — printed page None
- in the Annex are assigned an action number and detail relating to these — printed page None
- numbers is provided overleaf — printed page None
- The unique action numbers for each action indicate what chapter the — printed page None
- action relates to — printed page None
- The Action Number includes a two-letter code, action numbers — printed page None
- provide information to indicate the chapter the action relates to and — printed page None
- the expected year of delivery. The below table lists these codes and — printed page None
- their corresponding Chapters — printed page None
- Cover Image: Photo by Tina Claffey. Emperor Moth, Birr, Co. Offaly — printed page None

### `code-of-practice-fishing-vessels-under-15m` (15)

- General — printed page 22
- Stability — printed page 23
- Part A – Pre-2004 fishing vessels — printed page 24
- Part C – all fishing vessels (Pre-2004 and Post-2004) — printed page 30
- Part A – Pre-2004 fishing vessels — printed page 32
- Part B – Post-2004 fishing vessels — printed page 32
- General — printed page 32
- Fire Prevention — printed page 32
- Part C – all fishing vessels (Pre-2004 and Post-2004) — printed page 33
- General — printed page 33
- General — printed page 36
- General — printed page 39
- General — printed page 42
- General — printed page 53
- General — printed page 56

### `code-of-practice-recreational-craft` (114)

- Foreword — printed page None
- General Introduction and Safety Checklists — printed page 3
- Think and Prepare – Checklist of Basic Requirements and Advice — printed page 7
- Think and Prepare – Identify and Assess Hazards and Risks — printed page 10
- Think and Prepare – Fatigue — printed page 17
- Think and Prepare – Traffic Report Messages – Let the Coast — printed page 18
- Guard know — printed page None
- Think and Prepare – Designate a Shore-based Contact Person — printed page 20
- Part A — printed page None
- Statutory requirements for the Safe Operation of — printed page 21
- Recreational Craft — printed page None
- Legislation — printed page 22
- Statutory requirements for recreational craft 1.1.1 Marine Notices – Get on the List! — printed page 1
- Lifejacket regulations on personal watercraft — printed page None
- (PWC), e.g. Jet Skis — printed page None
- Lifejacket regulations for Waterskiing, Wake Boarding, Parasailing and other towed rides — printed page 31
- Operation of recreational craft - minimum age levels — printed page 31
- Controls on alcohol and drugs — printed page 31
- Inconsiderate, careless and dangerous operation of vessels — printed page 32
- Marine Equipment Directive — printed page 33
- Directive 2013/53/EU on recreational craft and personal watercraft — printed page 33
- Marine Casualty Investigation Board — printed page 36
- Harbours Acts - Powers of Harbour Masters — printed page 37
- Radiocommunications — printed page 37
- Emergency Position Indicating Radio Beacons and Personal Locator Beacons — printed page 38
- Legislation applicable to recreational craft greater than 12 metres in length 1.3.1 Nautical charts and publications — printed page 30
- Class XII recreational craft constructed or after July 1986 of 21.3 metres in length and greater — printed page 1
- Class XII recreational craft constructed before July 1986 — printed page 1
- Recreational craft less than 13.7 metres in length — printed page 48
- Fire-Fighting Equipment — printed page 48
- Recreational craft of 13.7 metres in length and greater — printed page 48
- Recreational craft less than 13.7 metres in length — printed page 50
- Maritime Safety Act 2005 (No. 11 of 2005), as amended — printed page 51
- Training — printed page 61
- Voyage Planning iv — printed page 46
- Designate a shore-based Contact Person — printed page 63
- Pre-departure Safety Checks and Briefing — printed page 64
- Safety Equipment Checklist — printed page 66
- Special considerations for persons with disabilities — printed page 71
- Competitive use – Yachts — printed page 71
- Recommended minimum safety equipment – Inland Waters 3.2.1 Category E 3.2.2 Category F — printed page 61
- Safety Equipment Checklist — printed page None
- Boat Angling – Inland Waters — printed page 88
- Communications — printed page 89
- Safety Recommendations — printed page 95
- Pre-Launch Checks prior to entering the water — printed page 95
- Training — printed page 101
- Recommended equipment for personal watercraft — printed page 101
- Personal equipment to be worn/carried by operator of the personal watercraft — printed page 102
- Offshore Cruising — printed page 103
- National Association — printed page 104
- Personal Watercraft Safety Checklist — printed page 104
- High Speed Power/Sports Boats – Operation and handling 5.8.1 Pre-departure Checks 5.8.2 On the water vi — printed page 84
- Windsurfing Safety 6.2.1 Prior to entering the water 6.2.2 On the water — printed page 111
- Personal Safety Equipment — printed page 123
- Sea Kayaking — printed page 123
- River Kayaking/Canoeing — printed page 124
- National Association for canoe and kayak activities — printed page 126
- Stand-Up Paddle Boards (SUPs) 7.7.1 Prior to entering the water 7.7.2 On the water — printed page 126
- National Association for stand-up paddle boarding activities — printed page 106
- Think and Prepare – Checklist of Basic Requirements and Advice — printed page 130
- Prior to going on the water — printed page 133
- Olympic style rowing boats and Safety Boats — printed page 133
- Boat construction and equipment — printed page 134
- Coastal and Traditional racing currachs and Safety Boats — printed page 135
- National Associations Chapter 9 Charter Boats/Bare Boat Hire — printed page 138
- Training — printed page 141
- Insurance — printed page 129
- Vessel Refuelling — printed page 154
- Commissioners of Irish Lights (Irish Lights) — printed page 155
- Smart Weather Buoys — printed page 155
- Emergency Procedures — printed page 157
- Procedure for making distress or urgency calls using VHF voice — printed page 158
- Making a distress transmission using VHF voice broadcasting – MAYDAY — printed page 158
- Making an urgency broadcast using VHF - PAN-PAN — printed page 158
- Types of radio distress calls — printed page 161
- Automated Calling — printed page 161
- Non-Automated Calling — printed page 161
- Use of Handheld VHF Radios — printed page 161
- Emergency Position Indicating Radio Beacons (EPIRBS) — printed page 162
- Marine VHF Communications Network — printed page 163
- Automatic Identification System (AIS) — printed page 164
- Survival at sea — printed page 165
- Cold Water Shock and Hypothermia — printed page 165
- Cold Water Shock — printed page 166
- Hypothermia — printed page 166
- Choosing a Liferaft — printed page 167
- Abandoning Ship — printed page 169
- Survival in the water — printed page 170
- Man overboard and recovery procedures — printed page 171
- Recovery of man overboard — printed page 171
- Manoeuvring boat to aid recovery of man overboard — printed page 174
- Craft without an engine — printed page 174
- Craft with an engine — printed page 174
- Emergency towing – receiving or giving a tow — printed page 176
- Helicopter rescue procedures — printed page 178
- Flares — printed page 179
- Disposal of expired pyrotechnics — printed page 180
- Mobile Devices — printed page 181
- Appendices — printed page 182
- Appendix 1 The International Regulations for Preventing Collisions at — printed page 183
- Sea (COLREGS) — printed page None
- Appendix 2 Guidance notes on Radiocommunications — printed page 196
- Appendix 3 Buoyage — printed page 202
- Appendix 4 Anchoring, Stability and Boat Handling — printed page 212
- Appendix 5 Personal Flotation Devices/Lifejackets, Jacklines and — printed page 220
- Safety Harness — printed page None
- Appendix 6 Weather, Sea States and Tides — printed page 227
- Appendix 7 Directive on Recreational Craft and Personal Watercraft – — printed page 236
- Advice on buying a Recreational Craft — printed page None
- Appendix 8 Passage Planning Template — printed page 242
- Appendix 9 List of Course Providers — printed page 244
- Appendix 10 Contact Details — printed page 245
- Appendix 11 Glossary of Terms — printed page 250

### `connecting-ireland-rural-mobility-plan` (9)

- NTA’s Role in Improving the Public Transport — printed page None
- Network — printed page 3
- %HQH´WV RI &RQQHFWLQJ ,UHODQG — printed page None
- 3ROLF\ )UDPHZRUN — printed page None
- 3RWHQWLDO IRU *URZWK RI 3XEOLF 7UDQVSRUW — printed page None
- ,GHQWLI\LQJ WKH *DSV LQ WKH 1HWZRUN — printed page None
- 2XU $SSURDFK WR 1HWZRUN 'HYHORSPHQW — printed page None
- 3XEOLF &RQVXOWDWLRQ — printed page None
- Appendices — printed page 21

### `cycle-design-manual-2026` (2)

- Planning for Cycling in Private Developments and Other Public — printed page None
- Infrastructure Projects — printed page 29

### `emra-regional-spatial-and-economic-strategy` (34)

- Director’s Foreward — printed page 4
- ii — printed page None
- iii — printed page None
- Eastern and Midland Regional Assembly — printed page 6
- People and Place — printed page 42
- Rural Places: Towns, Villages and the Countryside — printed page 94
- (MASP) — printed page 98
- Introduction and Context — printed page 98
- Vision — printed page 100
- Economy and Employment — printed page 120
- Introduction — printed page 120
- Capacity Building: Bidding capacity, Shared evidence base, future proof, and anticipating economic structural changes — printed page 148
- Transport Investment Priorities — printed page 160
- Collaboration with Northern Ireland in — printed page None
- Support of an All Island Approach — printed page 229
- Implementation and Monitoring — printed page 234
- Appendices EMRA RSES — printed page None
- Appendix A — printed page None
- Asset-Based Criteria — printed page None
- Appendix B — printed page None
- SPA and County Population Tables — printed page None
- Appendix C — printed page None
- Economic Chapter Appendices — printed page None
- Appendix D — printed page None
- Environmental Legislation — printed page None
- and Policy Background — printed page None
- Appendix E — printed page None
- Functional Urban Area Methodology — printed page None
- Appendix F — printed page None
- Appendix G — printed page None
- Appendix H — printed page None
- be advanced in initial phase to detailed — printed page None
- design and construction — printed page None
- Appendix I — printed page None

### `ev-infrastructure-strategy` (6)

- Principle 2: EV charging infrastructure will work for everyone, regardless of age, health, income, or other needs — printed page 20
- Principle 5: Across the EV charging network, EV charging systems will be interoperable and as simple as possible to use — printed page 23
- Case Study 6: Fingal County ‘e-Mobility Hubs’ — printed page 41
- Case Study 7: En-Route High-Power Charging and Charging Pools in Ireland — printed page 42
- Appendix A Personas & Journeys — printed page 67
- Appendix B EV Basics — printed page 82

### `gda-cycle-network-plan-2022` (7)

- Dublin Mid-West — printed page 4
- Dublin North-East — printed page 6
- Dublin North-West — printed page 7
- Dublin South-East — printed page 9
- Dublin South-West — printed page 10
- Blabriggan & Skerries — printed page 13
- Nass, Sallins & Kill — printed page 24

### `irelands-road-haulage-strategy-20222031` (3)

- Haulage and Road Freight in Numbers — printed page 16
- The Seven Policy Themes — printed page 25
- Annex 1 Road Haulage Strategy Actions — printed page 88

### `moving-together-strategy` (1)

- National Case Studies — printed page 140

### `national-cycle-network-plan` (40)

- Introduction — printed page 1
- NCN Scoping Study — printed page 1
- Governance Approach for NCN Plan Development — printed page 4
- Methodology — printed page 5
- Stakeholder and Public Engagement — printed page 7
- Environmental Assessment — printed page 9
- Background Research — printed page 11
- Cycling Trends in Ireland — printed page 11
- Policy Review — printed page 12
- Literature Review — printed page 13
- Existing Cycle Network Inventory — printed page 14
- Assessment of International Best Practice — printed page 14
- Market Research — printed page 16
- NCN Plan - Vision and Objectives — printed page 17
- NCN Plan Vision — printed page 17
- NCN Plan Objectives — printed page 18
- Network Development — printed page 20
- Feedback on NCN Proposals — printed page 28
- Safety — printed page 28
- Incorporating and Upgrading Existing Cycle Infrastructure — printed page 28
- Leisure and Exercise Use of the NCN — printed page 28
- Access and Segregation — printed page 28
- Greenways and Rural Settlements — printed page 28
- Local Network and Town Centre Integration — printed page 29
- Conclusion — printed page 29
- National Cycle Network — printed page 30
- Overview — printed page 30
- Benefits of the NCN — printed page 33
- NCN Infrastructure Requirements — printed page 34
- Awareness and Education — printed page 39
- Implementation of the NCN Plan — printed page 40
- Overview — printed page 40
- Implementation Cost — printed page 40
- Phased Implementation — printed page 42
- Governance of Implementation — printed page 43
- NCN Implementation Risks — printed page 44
- Environmental Assessment — printed page 44
- Monitoring, Evaluation and Learning Framework — printed page 45
- Indicators and Measurements — printed page 45
- Metrics — printed page 48

### `national-investment-framework-for-transport-in-ireland` (13)

- Section 1: Overview — printed page 10
- The Climate Action and Low Carbon Development (Amendment) Act 2021 — printed page 14
- Section 2: The Purpose of NIFTI — printed page 18
- Delivering Clean, Low-carbon and Environmentally Sustainable Mobility — printed page 21
- Facilitating Safe, Accessible, Reliable and Efficient Travel on the Network — printed page 23
- Section 3: Identifying the Challenges — printed page 26
- Section 4: Investment Priorities — printed page 42
- Section 5: Implementation — printed page 52
- Continuing to Develop the Evidence Base — printed page 56
- Section 6: Assessing Environmental Impact — printed page 60
- Findings of the SEA — printed page 63
- Strategic Flood Risk Assessment — printed page 64
- Integrating Environmental Considerations into the Implementation of NIFTI — printed page 65

### `national-roads-2040-final-report` (48)

- Introduction — printed page 1
- Purpose of National Roads 2040 — printed page 1
- Scope and Role of National Roads — printed page 2
- NR2040 Report Structure — printed page 3
- Policy Context — printed page 4
- Project Ireland 2040 — printed page 4
- Climate Action Plan 2023 — printed page 6
- National Investment Framework for Transport in Ireland — printed page 7
- National Sustainable Mobility Policy — printed page 7
- Trans-European Transport Network (TEN-T) — printed page 8
- TII Climate Adaption Strategy — printed page 9
- Redesigning Ireland’s Transport for Net Zero: Towards Systems that Work — printed page None
- for People and the Planet — printed page 10
- National Ports Policy — printed page 10
- Long Term Strategic Issues — printed page None
- for National Roads — printed page 11
- Future Demographic Growth Trends — printed page 12
- Road Transport Decarbonisation — printed page 13
- Climate Adaptation & Resilience — printed page 15
- Sustainability — printed page 15
- Air Quality — printed page 17
- Noise — printed page 17
- Road Safety — printed page 17
- Movement of People — printed page 18
- Movement of Goods and Services — printed page 19
- Urban Congestion — printed page 20
- Technological Change — printed page 21
- Asset Management and Operations — printed page 21
- Integrated Mobility — printed page 22
- Customer Experience — printed page 22
- iii — printed page None
- NR2040 Vision and Key Objectives — printed page 23
- National Roads Investment Priorities and Portfolios — printed page 25
- Decarbonisation — printed page 26
- Protection and Renewal — printed page 28
- Mobility of People & Goods in Urban Areas — printed page 31
- Enhanced Regional and Rural Connectivity — printed page 33
- Implementation — printed page 37
- NR2040 Commitments — printed page 37
- NR2040 Implementation Structure — printed page 41
- Project Development Process — printed page 42
- Environmental Assessments — printed page 44
- Collaboration — printed page 44
- Monitoring Framework — printed page 45
- Appendix A National Policy Actions for National Roads — printed page 46
- Appendix B Assessment of Alternatives Summary — printed page 50
- Appendix C Response to Public Consultation Comments for Draft NR2040 — printed page 52
- iv — printed page None

### `national-safety-camera-strategy-2026` (31)

- Executive Summary — printed page 2
- Decision of the Road Safety Leadership Group — printed page 3
- Policy Context — printed page 5
- National Safety Camera Strategy Working Group — printed page 6
- Working Group on Camera-Based Enforcement of Certain Traffic Offences — printed page 7
- Defining the Challenge — printed page 7
- Effectiveness of Speed Cameras in Changing Behaviour — printed page 8
- Management versus Enforcement — printed page 9
- Downstream Impacts — printed page 10
- Types of Offences — printed page 10
- Strategy Principles — printed page 12
- Strategy Requirements — printed page 13
- Strategic Camera Operations — printed page 14
- Increasing FCN Payment Compliance — printed page 15
- Diverting of Traffic Management Offences — printed page 15
- Modelling and Scale — printed page 16
- Option 1: No Change (Fragmented Approach Across Multiple Organisations) — printed page 17
- Option 2: One Central Public Body for Both Management and Enforcement — printed page 19
- Option 3: Existing Public Body in Partnership with An Garda Síochána — printed page 20
- Option 4: New Public Body in Partnership with An Garda Síochána — printed page 22
- Option 5: Two Public Bodies and An Garda Síochána — printed page 23
- Further Considerations on Management and Enforcement Activities — printed page 25
- Working Group’s Assessment Conclusion — printed page 27
- Funding — printed page 28
- Speed Cameras — printed page 30
- Red Light Cameras — printed page 31
- Bus Cameras — printed page 31
- Legislative Considerations — printed page 32
- The Role of Local Authorities — printed page 32
- Privacy, Data Protection and General Data Protection Regulation (GDPR) — printed page 33
- Page 4 of — printed page 34

### `nta-statement-of-strategy-2026-2030` (2)

- Stakeholder Engagement — printed page 22
- Delivery Challenges — printed page 25

### `permeability-best-practice-guide-2015` (11)

- Part I – The Concept of Permeability — printed page None
- Local Economic Wellbeing 1.2.2 Benefits for Public Transport 1.2.3 Health 1.2.4 Community Development and Social Capital — printed page 7
- Key Points 2. Issues and Challenges – The Legacy of Development Patterns to Date — printed page 12
- Key Points 3. Best Practice Principles for Maintaining and Providing Permeability — printed page 20
- Quality of Service Scoring 4. Alternatives to Right-of-Way Extinguishments — printed page 25
- Creating Outline Designs — printed page 5
- The Assessment Process 8. Scheme Prioritisation — printed page 38
- Deciding on the Priority List 9. Consultation — printed page 39
- Consultation techniques 9.4.1 Quantitative and Qualitative Surveys 9.4.2 Face to Face Meetings 9.4.3 Public Meetings — printed page 40
- Review and evaluate consultation 10. Scheme Design — printed page 44
- Updating the best practice guidelines — printed page 3

### `rapid-build-active-travel-facilities-2023` (1)

- Removal of Ghost Islands/Hatching — printed page 15

### `road-safety-strategy-phase-2-action-plan-2025-2027` (1)

- Appendix: Abbreviations — printed page 34

### `rural-cycleway-design-offline-greenway-2022` (8)

- Introduction — printed page 1
- Planning for Rural Cycleways (Offline & Greenway) — printed page 9
- Nature and Form of Rural Cycleways (Offline & Greenway) — printed page 14
- Design Considerations — printed page 19
- Road / Cycleway Junctions & Crossings — printed page 44
- Greenways Ancillary Infrastructure — printed page 51
- Pavement and Foundation Construction Details — printed page 55
- Rural Cycleway Monitoring & Evaluation — printed page 60

### `sustainable-mobility-policy` (6)

- Introduction — printed page 18
- Introduction — printed page 25
- Targets — printed page 26
- Introduction — printed page 29
- Introduction — printed page 43
- Introduction — printed page 57

### `sustainable-mobility-policy-action-plan-2022-2025-final-progress-report` (5)

- Measuring SMP Outcomes: Targets and Key Performance Indicator Delivery to Date — printed page 11
- Moving Together: A Collaborative Approach to Systems Change in Transport 2026–2030 — printed page 14
- Complete — printed page 16
- Modified — printed page 33
- Delayed — printed page 35

### `sustainable-mobility-policy-action-plan-2026-2030` (6)

- Goal 6: Take a whole of journey approach to mobility, promoting inclusive access — printed page 23
- for all — printed page None
- Goal 7: Design infrastructure according to Universal Design Principles and — printed page 28
- Hierarchy of Road Users Model — printed page None
- Goal 10: Promote smart and integrated mobility through innovative technologies — printed page 35
- and development of appropriate regulation — printed page None

### `sustainable-mobility-policy-year-three-progress-report` (5)

- On Schedule — printed page 40
- Delayed — printed page 43
- Delay Anticipated — printed page 50
- Modified — printed page 56
- Ongoing — printed page 58

### `sustainable-mobility-policy-year-two-progress-report` (6)

- Case Study: CycleRight – The National Cycle Training Standard — printed page 13
- Moving Together: A Strategic Approach to the Improved Efficiency of the Transport — printed page 17
- System in Ireland Case Study: Dún Laoghaire-Rathdown Public Realm and Coastal Mobility Route — printed page 18
- Case Study: Sligo Shared E-Bike Scheme — printed page 23
- On Schedule — printed page 35
- At Risk of Delay — printed page 50

### `tii-sustainability-implementation-plan-2026` (47)

- Our plan is to continue to — printed page None
- Foreword — printed page None
- embed sustainability into — printed page None
- Executive Summary — printed page None
- Our Sustainability Implementation Plan — printed page None
- everything we do, with a focus — printed page None
- Introduction — printed page None
- on delivering key outcomes — printed page None
- Background on Sustainability — printed page None
- TII’s Sustainability Principles — printed page None
- TII’s Overarching Principles — printed page None
- TII is committed to leading the delivery and — printed page None
- Sustainability Ambition — printed page None
- operation of sustainable transport infrastructure — printed page None
- Working Together — printed page None
- across Ireland. The Sustainability Implementation — printed page None
- Roles and Responsibilities — printed page None
- Plan (SIP) was first published in 2021 and updated — printed page None
- Embedding Sustainability — printed page None
- in 2024. Initial development was driven by TII’s — printed page None
- commitment to becoming a leader in delivering — printed page None
- Sustainability Outcomes — printed page None
- and operating sustainable transport infrastructure — printed page None
- Delivery — printed page None
- in line with Project Ireland 2040, the Programme — printed page None
- Social Impact — printed page None
- for Government, the UN Sustainable Development — printed page None
- Sample of TII’s Sustainability Activities — printed page None
- Goals and the European Green Deal. This third — printed page None
- Measuring Progress — printed page None
- iteration of the SIP focuses on progress to date — printed page None
- Governance and Engagement — printed page None
- and looks ahead to 2050, while also strengthening — printed page None
- TII’s delivery of sustainability as business-as-usual — printed page None
- Our Future — printed page None
- across our Divisions, in line with the evolving policy — printed page None
- Appendix — printed page None
- landscape — printed page None
- A. Policy Review — printed page None
- Guided by our vision to support a connected — printed page None
- B. Sustainability Outcomes — printed page None
- and sustainable future, we aim to provide a safe, — printed page None
- C. Five Year Scenario Progress to Date — printed page None
- efficient and integrated transport network that — printed page None
- serves the needs of all users — printed page None
- D. SIP Plan Timeline Progress to Date — printed page None
- E. Governance — printed page None

## Accuracy evaluation (`steps/detect_structure/eval/score.py`)

Before this change vs after: only `climate-action-plan-2024` changed in the gold set — exact boundary F1 0.941 → 1.000, page accuracy 0.933 → 1.000, predicted chapters 24 → 27 (full match); no gold document regressed, and the raw summary moves 6 → 7 fully correct of 20.
