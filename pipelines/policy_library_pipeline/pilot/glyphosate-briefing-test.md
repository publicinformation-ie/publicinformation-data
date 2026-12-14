# Specimen briefing: glyphosate and weedkiller ban motions

**Part 2 acceptance test for the policy library pilot.** Assembled only from
the `policy_library_pipeline` inventory exports (`domain_register.json`,
`policy_candidates.json`, `document_candidates.json`, `lifecycle_gaps.json`),
the documents they point to, and the two linked canonical datasets the
pipeline already consumes (public-bodies names/directory and
`minutes_pipeline` motions). Every claim below carries an inventory trace.

**Trace legend:** `D-Bn` is a row in `document_candidates.json` (full
`candidate_id` in the Appendix), except `D-B16`, which is an
`existing_document` match recorded in `steps/normalize_candidates/output.json`
and shown separately in the Appendix; `policy <id>` is a
`policy_candidates.json` row; `cluster <id>` is a motion cluster in
`domain_register.json` (`domain_id: pesticides-weed-control`). All
documents were accessed 2026-12-14.

## At a glance for the chamber

- **The national statutory spine is the two National Action Plans for the
  Sustainable Use of Pesticides:** the 2013 plan [D-B1 · policy
  national-action-plan-for-the-sustainable-use-of-pesticides-ireland] and
  the February 2019 review adopted as the current NAP [D-B2 · same policy ·
  supersedes D-B1]. No later NAP, successor, or post-2019 NAP review is
  present in the inventory; DAFM's May 2024 NPDWAG minutes record an
  intention to update the NAP with no published timetable [D-B3].
- **The 50% reduction by 2030 commitment is not in the 2019 NAP:** it is
  Action 2B6 of the 4th National Biodiversity Action Plan 2023–2030
  [D-B4 · policy national-biodiversity-action-plan-20232030], with its
  2025 Implementation Report published 13 February 2026 [D-B5 · same
  policy · reports_on D-B4].
- **No national glyphosate-specific strategy, ban, phase-out date or
  dedicated pesticide-reduction investment plan is in the inventory.**
  The only glyphosate/pesticide-specific operational policies held are
  local-authority policies: Wicklow's Glyphosate Policy (2022) [D-B28 ·
  policy wicklow-county-council-glyphosate-policy] and Westmeath's
  Rational Use of Pesticides Policy 2023 [D-B29 · policy
  westmeath-county-council-rational-use-of-pesticides-policy-2023]. The
  nearest national investment instrument is the CAP Strategic Plan
  2023–2027 [D-B12 · policy
  common-agricultural-policy-strategic-plan-20232027-ireland].
- **Councils have repeatedly debated this:** the motion-topic clusters
  link 19 `glyphosat` motions from 10 councils, 8 `herbicide` motions from
  6 councils, 3 `weedkiller` motions from 2 councils and 3 `pesticide`
  motions from 2 councils [domain_register.json · clusters
  `pesticides-weed-control:glyphosat`, `:herbicide`, `:weedkiller`,
  `:pesticide`].

## 1. National policy and legal context

### Statutory policy chain

| Record | Stage | Title / publisher | Date evidence | Inventory links |
|---|---|---|---|---|
| D-B1 | framework | National Action Plan for the Sustainable Use of Pesticides 2013 (cover); Department of Agriculture, Food and the Marine | 2013 stated on cover; day/month not stated | policy `national-action-plan-for-the-sustainable-use-of-pesticides-ireland` |
| D-B2 | review (current NAP) | Irish National Action Plan for the Sustainable Use of Pesticides (Plant Protection Products), February 2019; DAFM | February 2019 stated on cover; text says "review (2018)" | reports_on and supersedes D-B1; policy same as D-B1 |
| D-B3 | supporting record (not a stage) | NPDWAG minutes, 29 May 2024; DAFM | meeting date 29 May 2024; publication date not stated | policy `sustainable-use-of-pesticides-national-action-plan-implementation-npdwag-governance` |
| D-B13 | supporting record (not a stage) | Public consultation on the EU Commission's proposal for a Sustainable Use of Pesticides Regulation; DAFM | published 4 November 2022; submissions closed 24 February 2023 | policy `eu-sustainable-use-of-pesticides-regulation-proposal-irish-public-consultation` |
| D-B14 | supporting record (not a stage) | Joint Position Paper: Pesticides in Drinking Water, September 2019; HSE & EPA | September 2019 on cover | policy `pesticides-in-drinking-water-joint-agency-position` |
| D-B15 | supporting record (not a stage) | Glyphosate (consumer advice page); FSAI | date not stated | policy `food-safety-information-on-glyphosate-not-a-policy-or-plan` |

**What the records state (not independently verified EU law).**

- The 2013 NAP was made under Directive 2009/128/EC ("the Sustainable Use
  Directive"), transposed by S.I. No. 155 of 2012, and cites the EU
  "Pesticide Package" (Regulation (EC) No 1107/2009, Regulation (EC) No
  1185/2009, Directive 2009/128/EC) and the Water Framework Directive
  [D-B1 `eu_linkage_as_stated`].
- The 2019 NAP cites the same Sustainable Use Directive package plus
  Directive 2009/127/EC, Regulation (EC) No 396/2005 and the Birds and
  Habitats Directives; it contains no reference to the European Green
  Deal, Farm to Fork, Biodiversity Strategy 2030 or a 50% reduction target
  [D-B2 `eu_linkage_as_stated`].
- The 2019 NAP is still the only NAP listed on DAFM's SUD page in the 15
  September 2026 Wayback capture [D-B2 origin note; D-B3 origin note].
- DAFM's May 2024 NPDWAG minutes record: "The EU Commission withdrew its
  proposal for a Sustainable Use Regulation for pesticides on 6 February
  2024. DAFM will continue to implement the measures of the existing
  Sustainable Use Directive (SUD) and will update Ireland's National
  Action Plan in this area." [D-B3 `eu_linkage_as_stated`].
- The 2022 DAFM public consultation page sets out the proposed EU SUR and
  its targets (50% use/risk and 50% more hazardous pesticides by 2030,
  three-yearly NAP updates and annual progress reporting)
  [D-B13 `eu_linkage_as_stated`].
- The EPA/HSE drinking-water position paper states no EU linkage
  [D-B14 `eu_linkage_as_stated`].
- The FSAI consumer page states that EU assessments in 2019–2023 found "no
  scientific or legal justification for a ban on glyphosate" and reports
  EU approval renewal until 15 December 2033; this is an EU-level
  statement reported by an Irish agency, not an Irish policy commitment
  [D-B15 `eu_linkage_as_stated`].

## 2. National plans, strategies, targets and progress

| Record | Stage | Policy / document | Publisher | Date | Trace |
|---|---|---|---|---|---|
| D-B4 | strategy | National Biodiversity Action Plan 2023–2030 (Ireland's 4th NBAP) | Department of Housing, Local Government and Heritage (NPWS) | 2024-01-25 | policy `national-biodiversity-action-plan-20232030` |
| D-B5 | progress-report | NBAP 2023–2030 Implementation Report 2025 | Department of Housing, Local Government and Heritage (NPWS) | 2026-02-13 | same policy; reports_on D-B4 |
| D-B6 | strategy | Food Vision 2030 – A World Leader in Sustainable Food Systems | Department of Agriculture, Food and the Marine | 2021-08-03 | policy `agri-food-strategy-to-2030` |
| D-B7 | action-plan | Report of the Food Vision 2030 Tillage Group | Department of Agriculture, Food and the Marine | 2024-05-14 (cover dated April 2024) | policy `food-vision-2030-tillage-sector-implementation`; reports_on D-B6 |
| D-B8 | strategy | National Irish Organic Strategy 2024 to 2030 | Department of Agriculture, Food and the Marine | 2024-09-18 | policy `organic-farming-and-food-strategy-20242030` |
| D-B9 | strategy | National Strategy for Horticulture 2023–2027 | Department of Agriculture, Food and the Marine | 2023-06-02 | policy `horticulture-sector-strategy-20232027`; reports_on D-B6 |
| D-B12 | investment-plan | CAP Strategic Plan 2023–2027 (Summary and full plan) | Department of Agriculture, Food and the Marine | 2022-10-04 (summary cover dated November 2022; Sixth Amendment decision 2026-02-24) | policy `common-agricultural-policy-strategic-plan-20232027-ireland` |

**Stated commitments and progress (as recorded in the inventory).**

- **NBAP Action 2B6:** "By 2030, in line with the EU Biodiversity
  Strategy, the use and risk of pesticides is reduced by 50%" — with
  implementation by DAFM, local authorities and other stakeholders
  [D-B4 `eu_linkage_as_stated`].
- **Food Vision 2030 Action 4:** Ireland to play an active role in
  realising the EU Biodiversity Strategy 2030 and Farm to Fork objective
  of reducing pesticide use by 50% by 2030; Action 5 refers to continued
  compliance with the EU Sustainable Use Directive [D-B6
  `eu_linkage_as_stated`].
- **Food Vision 2030 Tillage Group Report:** repeats the Farm to Fork 50%
  reduction targets, records the 22 June 2022 SUR proposal as rejected by
  the European Parliament and withdrawn by the Commission, and lists
  Regulation (EC) No 1107/2009, Directive 2009/128/EC and Regulation (EC)
  396/2005 as the three EU plant-protection-product frameworks [D-B7
  `eu_linkage_as_stated`].
- **National Irish Organic Strategy 2024–2030:** frames organic production
  as absence of synthetic chemicals and pesticides and cites the European
  Green Deal, Farm to Fork 25% EU organic land ambition and EU Organic
  Action Plan [D-B8 `eu_linkage_as_stated`].
- **CAP Strategic Plan 2023–2027:** result indicator R.24 "Sustainable and
  reduced use of pesticides" total target value **7.45%**; GAEC 4
  prohibits chemical fertilisers and pesticides within 3 metres of a
  watercourse; general AECM and Organic Farming Scheme interventions
  contribute [D-B12 `eu_linkage_as_stated`].
- **NBAP 2025 Implementation Report:** reports Target 1 at **55%** from
  the 2015–2017 baseline (reaching the 50% target) and Target 2
  "currently calculated at **24% of the 50% target** from the baseline
  period of 2015-2017", status "On track"; also states local authorities
  are reducing pesticide use where possible and exploring non-toxic
  treatments such as hot water and starch-based foam [D-B5
  `eu_linkage_as_stated`]. The "24% of the 50% target" wording is
  ambiguous and is quoted as recorded [D-B5 origin note].
- **No periodic progress report for the 2019 NAP or the Organic Strategy
  is present in the inventory**; the only progress-report records for
  domain 0 are the NBAP report [D-B5] and the two local climate-plan
  progress reports [D-B30, D-B31].

## 3. Who owns what

The domain register records the following canonical public-body owners for
`pesticides-weed-control` (resolved against the public-bodies dataset;
[domain_register.json]):

- **Department of Agriculture, Food and the Marine** — NAP 2013/2019,
  sectoral agri-food/organic/tillage/horticulture strategies and CAP
  Strategic Plan [D-B1, D-B2, D-B6, D-B7, D-B8, D-B9, D-B12, D-B13].
- **Department of Housing, Local Government and Heritage** — 4th NBAP and
  its 2025 Implementation Report (NPWS) [D-B4, D-B5].
- **Department of Climate, Energy and the Environment** and
  **Environmental Protection Agency** — environmental/water role; EPA
  co-author of the drinking-water position paper [D-B12, D-B14].
- **Department of Health** and **Health Service Executive** — chemical
  safety/public-health role; HSE co-author of the drinking-water position
  paper [D-B14].
- **Food Safety Authority of Ireland** — glyphosate consumer information
  [D-B15].
- **Teagasc** — listed as a domain owner in the domain register.
- Two names from the research report remain unresolved in the 883-body
  dataset and are logged as `UnresolvedDomainOwner` in
  `steps/map_domains/errors.json`: National Parks and Wildlife Service
  (within the Department of Housing, Local Government and Heritage) and
  the National Pesticides and Drinking Water Action Group (NPDWAG).

## 4. Regional and local instruments

The domain holds 16 regional/local seed records: 15 are in
`document_candidates.json` and the EMRA RSES (`D-B16`) is matched as an
existing document and therefore not duplicated in the new-candidate
queue. They are a purposive archetype sample, not a census of all 31
authorities.

### Regional spatial and economic strategies

- **Northern and Western Regional Assembly RSES 2020–2032** (made 24
  January 2020) cites the European Green Deal, EU Birds and Habitats
  Directives and Water Framework Directive; no direct pesticide/SUD
  citation recorded [D-B17 · policy
  regional-spatial-and-economic-strategy-for-the-northern-and-western-region].
- **Southern Regional Assembly RSES 2020–2032** (published January 2020)
  cites the European Green Deal including Farm to Fork, EU Biodiversity
  Strategy and Water Framework Directive [D-B18 · policy
  regional-spatial-and-economic-strategy-for-the-southern-region].
- *EMRA RSES 2019–2031* is matched as an **existing document** in the
  curatorial inventory (`documents.yml` doc_slug
  `emra-regional-spatial-and-economic-strategy`, `match_status:
  existing_document`), so it is not repeated in `document_candidates.json`;
  it is the existing-document match behind the framework stage's
  `present_verified` status [steps/normalize_candidates/output.json;
  steps/audit_lifecycle/output.json].

### County/city development plans and local area plans

- **Dún Laoghaire-Rathdown County Development Plan 2022–2028 Written
  Statement** (adopted 10 March 2022; effective 21 April 2022) [D-B19 ·
  policy `dún-laoghaire-rathdown-county-development-plan-20222028`].
- **Naas Local Area Plan 2021–2027** (adopted 21 October 2021; effective
  1 December 2021) [D-B20 · policy `naas-local-area-plan-20212027`].

### Local authority climate action plans 2024–2029

- **Kildare** (published 18 January 2024) [D-B21 · policy
  `kildare-county-council-climate-action-plan-20242029`].
- **Louth** (adopted 19 February 2024) [D-B22 · policy
  `louth-county-council-climate-action-plan-20242029`].
- **Leitrim** (adopted 19 February 2024) [D-B23 · policy
  `leitrim-county-council-climate-action-plan-20242029`].
- **Galway City** (adopted 12 February 2024) — Action 45 expressly cites
  the EU Sustainable Use of Pesticides Directive 2009/128/EC [D-B24 ·
  policy `galway-city-council-local-authority-climate-action-plan-20242029`].

### Local biodiversity action plans

- **Galway City Biodiversity Action Plan 2025–2030** — Action 1.4
  expressly cites the Habitats Directive, Sustainable Use of Pesticides
  and Water Framework Directive [D-B25 · policy
  `galway-city-biodiversity-action-plan-20252030`].
- **Kilkenny Biodiversity Action Plan 2025–2030** — reports_on the
  national NBAP [D-B26 · policy `kilkenny-biodiversity-action-plan-20252030`].
- **Monaghan County Council Biodiversity Action Plan 2026–2031** —
  reports_on the national NBAP [D-B27 · policy
  `monaghan-county-council-biodiversity-action-plan-20262031`].

### Stand-alone local pesticide/glyphosate policies

- **Wicklow County Council Glyphosate Policy** (July 2022; adopted 4 July
  2022) [D-B28 · policy `wicklow-county-council-glyphosate-policy`].
- **Westmeath County Council Rational Use of Pesticides Policy 2023**
  (dated 18 July 2023; adopted 24 July 2023) — cites Directive
  2009/128/EC, DAFM guidance of 8 June 2023 and the EU Biodiversity
  Strategy 2030 [D-B29 · policy
  `westmeath-county-council-rational-use-of-pesticides-policy-2023`].

### Local progress reports

- **Kildare 2025 CAP Implementation Progress Report** — reports_on the
  Kildare LACAP [D-B30 · policy
  `kildare-county-council-climate-action-plan-20242029`].
- **Louth 2025 LACAP implementation report** — reports_on the Louth LACAP
  [D-B31 · policy `louth-county-council-climate-action-plan-20242029`].

## 5. Council motions on the topic

Keyword matching against the canonicalised motions export produced four
clusters on domain `pesticides-weed-control` [domain_register.json]:

| Cluster ID | Keyword | Motions | Councils | Example linked motion |
|---|---|---:|---:|---|
| `pesticides-weed-control:glyphosat` | glyphosat | 19 | 10 | `limerick/2026-01-26/m011` (Limerick City and County Council, 26 Jan 2026, carried): "That the Council will research and prepare a draft policy regarding the use of glyphosate and other herbicides and alternatives." |
| `pesticides-weed-control:herbicide` | herbicide | 8 | 6 | shares `cork-city/2017-07-10/m015` with glyphosate cluster |
| `pesticides-weed-control:weedkiller` | weedkiller | 3 | 2 | `wexford/2019-07-08/m017` (Wexford County Council, 8 Jul 2019, deferred) calls to cease/prohibit glyphosate-based weedkillers and other toxic herbicides in public places |
| `pesticides-weed-control:pesticide` | pesticide | 3 | 2 | `kildare/2021-06-28/m012` (Kildare County Council, 28 Jun 2021, carried) calls for a Biodiversity Training Module encouraging a move away from pesticides/herbicides in open areas |

The 10 councils linked to `glyphosat` are Cork City, Kildare, Limerick City
and County, Meath, Sligo, South Dublin, Tipperary, Waterford City and
County, Wexford and Wicklow [domain_register.json cluster
`pesticides-weed-control:glyphosat` · body names via public-bodies
dataset]. A carried motion is not an adopted policy: the inventory records
Kildare's 2025 progress report reporting its pesticide policy actions as
"Started" [D-B30 origin note]. Motions coverage is uneven across
authorities (absence of a matched motion can reflect missing minutes, not
absence of debate).

## 6. Lifecycle audit for domain 0

From `steps/audit_lifecycle/output.json` (run/audit date 2026-12-14),
`pesticides-weed-control` has a status for all six stages and no
`requires_verification` stage:

| Stage | Status | Candidates | Successfully searched sources |
|---|---|---:|---|
| framework | present_verified | 8 | 8 owner listing sources |
| strategy | present_listing | 4 | 8 |
| action-plan | present_listing | 8 | 8 |
| investment-plan | present_listing | 1 | 8 |
| progress-report | present_listing | 3 | 8 |
| review | present_listing | 1 | 8 |

## 7. What is not in the inventory

- No national glyphosate-specific ban, phase-out timetable, strategy or
  circular is catalogued [inventory search of D-B1–D-B31 policy titles
  and stages].
- No local-authority bye-law specifically regulating pesticide/glyphosate
  use is catalogued; the research report records the official pages
  searched.
- EU law itself (current glyphosate approval status, EU SUR status, EU
  target legal effect) is not verified here; the briefing repeats only
  what Irish documents state [out-of-scope EU].
- Dates shown as blank/not stated in the inventory remain unstated; see
  each D-Bn origin note for the evidence wording and verification caveats.

## Appendix — inventory trace identifiers

`D-Bn` labels in this briefing map to `document_candidates.json` rows as follows:

| Label | Report row | `candidate_id` in `document_candidates.json` |
|---|---|---|
| D-B1 | Table B B1 | `4dc3b0b43ea66fdd1b9dc9dd451c4fbe9bebd3d230a1aefc992f2790c7829758` |
| D-B2 | Table B B2 | `eea0b6da2062f369cafc2f4bf586c24eae1bd2f2871cfc4ec6aeb01b7b616c1a` |
| D-B3 | Table B B3 | `c781a23c325bd4eae5b41bd476dba7a695deddd31b5bc0055c02c58dac8d213d` |
| D-B4 | Table B B4 | `a55179005896644d96768b8a519d2ac3db944ae9609db7babc70dc52b24c7a66` |
| D-B5 | Table B B5 | `9ea53d777d6df5bc33a46e26eb3f71ddc03f4eb6720888e729f134c0cec0f08c` |
| D-B6 | Table B B6 | `dbac1aaadcbf7e2f8bec2b2e85a25db06246f0b35a4d044f4dfe88e4222d4247` |
| D-B7 | Table B B7 | `b2e5714e5ce25e55e41b5b3bf6e21b407efc84da275862a34000a25178b2fdf2` |
| D-B8 | Table B B8 | `540777c24d2c2f0fdd23fe66b2357435b59d4e2cb12de12d2b7afe0fcce8fdd7` |
| D-B9 | Table B B9 | `0c3956e1710537c6214d8dad80cbae9fbcf962f39113126b4e9e87afb901c05a` |
| D-B12 | Table B B12 | `994f3ac6d1ffd38d4cc829ef72a7c0c43ff56b65fe184abd325daa2c691f39f7` |
| D-B13 | Table B B13 | `96fcd29b4855e3deab5fc3953b703f95975e432cb535f3abef26641d815971c9` |
| D-B14 | Table B B14 | `83b49a37dd788e8c92ace34898a94fe654ea1a23305d70bb332bc48d588f4071` |
| D-B15 | Table B B15 | `3efc3430c93b8f664e7eba792711648fa72a300306cf59c3c7d9eef606fe23ee` |
| D-B17 | Table B B17 | `309f535678761d8dfb7f2abf0b329726575b895ea12d1a7babbc56118e30a7f9` |
| D-B18 | Table B B18 | `78efc47fcc6ab0f61f9a65c6dc45089cfe8c994a307ea59dad934d9686a3a740` |
| D-B19 | Table B B19 | `28b2cedae6bbfdcc11a7fd7dec3856f61c2dfd56ccd6254d123255469876e090` |
| D-B20 | Table B B20 | `22878d75a476d5a8b5fc17fa560c2c36761e51d4568394f3ef9c98b13a594a7d` |
| D-B21 | Table B B21 | `8b674ad01eb627db101e919702114ce29eb91045e34fc1f749b8df79ea0849f6` |
| D-B22 | Table B B22 | `093dc592fc2ecfcf8591a1a0395ff1d66a42622d27623c8ef1b7e9995dd09d28` |
| D-B23 | Table B B23 | `9c8c91df54b1a1f77689ffd570e2026e0ed2ac4c5c6e8ccfd5df6a9f5cde1ddf` |
| D-B24 | Table B B24 | `fd289752c11b7766b61b2d4acc606afb447e54c2859905d4e636cf5067823a89` |
| D-B25 | Table B B25 | `668d001d61398aabe05149aeac5f333045ddae317b3b98d53899b2b2e4e2cbf1` |
| D-B26 | Table B B26 | `4cd4fd9eb175a57af7a2328d4be03ee2a72a0fb431ec77a3abe12e818b1f19db` |
| D-B27 | Table B B27 | `ca553c738ef6ffabd13107331a32bbfe9f7ece793233f68c9dbbc760a55d3692` |
| D-B28 | Table B B28 | `848e80054096441db324b779ef561d0abe80324fd1bf319386b08557c97862a9` |
| D-B29 | Table B B29 | `2cb04c75d27939bc71b88183897df1bd61afb86f4cdfe5b4ca5b1a5405f0c016` |
| D-B30 | Table B B30 | `5e08555927da076f47ea834dd0bd83f9187d8c6aaaf21a90963325c13a0e91c3` |
| D-B31 | Table B B31 | `4cadb9461be6b16db2cbae4c6b5ff5b22ed52fb0bbd4c61e8cbb15f333abdc0e` |
| D-B16 (existing_document match) | Table B B16 | `b5b8ef91c0c306e4465581b255dc5373f0d3e6f6209afd5b47eb5e6bc971b7fb` (matched_doc_slug `emra-regional-spatial-and-economic-strategy`) |

Domain record: `pesticides-weed-control` in `domain_register.json`. Policy records are the `policy_id` values in `policy_candidates.json`. Motion clusters are listed inside that domain record as `motion_clusters` and referenced by `motion_cluster_ids`; motion texts and council names are resolved from the linked `minutes_pipeline` motions export and the public-bodies dataset.
