# Handoff: transport RACI "Funder unknown" follow-up

Date: 2026-11-29. Repo: `publicinformation-data`, branch `main`. Release `transport-raci 0.4.0`.

## State
- 613 rows: 491 assessed, 122 UNVERIFIED (not assessed). "Funder unknown" is 17 rows.
- This session ruled five rows (Dave, 2026-11-29): RT-35.S5G (A=DoT), RT-01.S15 (A=TII), RT-39.S15 (DoT Inspectorate verification variant, A=DoT), RT-36.S15 (R=TP, A=LA-CE, I=RMO), RT-25.S15 (other national roads variant, A=LA-CE).
- Added sources W8S-01..03 (DoT RLR stage-gate deck, DoT Annual Report 2025 p.29, DoT Speed Limit Guidelines ch.4). Added `W8S-` to the migration test prefix list. Pinned test counts are now 491 / 122 / 534.
- Verified: `uv run python scripts/build_transport_raci.py --check` matches; `uv run pytest tests/ -q` gives 757 passed.

## Read first
- `reference/transport-raci/coverage_open_items.md`: the open-items register, with a per-row table for the 17 funder rows and the rulings still to take.
- `reference/transport-raci/coverage_research_funder_review.md`: independent Opus review with exact proposed lines and rationale text. Its "RULE NOW" rows are done; the rest are recommendations only.
- `reference/transport-raci/coverage_research_funder.md`: original draft. Its tiering is superseded.
- `reports/Transport raci funder research.md` and `research_notes/Transport raci funder research/`: the deep-research report and notes (untracked). The report overstates ("largely resolved") and miscounts (says twelve activities and twelve S15 rows; real: 17 activities, 13 S15 rows).

## Update 2026-11-29 (0.8.0, local plans and plan-level assessment)
- Six policy rows were anchored in the county development plan and are reserved to the members (PDA 2000 s.12(7)): RT-21.S1 (MOV POL 35-36, MOV OBJ 65-66), RT-22.S1 (MOV OBJ 43, 46), RT-32.S1 (MOV OBJ 1, Local Transport Plans), RT-33.S1 (MOV OBJ 42, 48), X-02.S1 (MOV OBJ 43, 46; parking bye-laws reserved under RTA 1994 s.36(5)) and X-13.S1 (MOV OBJ 42, 48).
- X-12.S1: the Road Safety Plan 2025-2027 is prepared by the Road Safety Officer with the Working Together Group and approved by the full plenary in December 2025 (minutes: proposed by Cllr Emer Tóibín, seconded by Cllr Alan Lawes, unanimously agreed). A=LA-M.
- RT-39.S1: the winter service plan is executive. The Transportation SPC received a presentation on Winter Maintenance 2025-2026 on 18 September 2025 and noted it; no reserved-function entry applies, so s.149(4) gives A=LA-CE with C=LA-M. Do not read the Irish Independent line about "SPC approval" as adoption; the minutes record a presentation only.
- RT-32.S6, X-06.S6, X-08.S6: the SEA/AA of a plan is carried out by the council as the authority that prepares the plan. Development plans: arts 13A-13R PDR 2001 as inserted by S.I. 436/2004. Other plans (climate action plan): S.I. 435/2004 arts 2 and 9. AA: S.I. 477/2011 reg 42(1)-(2). A=LA-CE, I=LA-M, C=EPA and DHLGH.
- New sources W8S-22 to W8S-29. Provisions FR-13 to FR-16. Released as 0.8.0: 562 assessed, 51 open, 608 lines.

## Update 2026-11-29 (0.7.0, compulsory purchase, school cycle parking, air and noise)
- Compulsory purchase (5 rows, RT-03/06/09/35 and X-13 `.S8`): making the order is executive. Schedule 14 has eight items and none is a compulsory purchase order, so s.149(4) LGA 2001 applies. Evidence `default-s149-4`, not `statute`. Confirmation stays at An Coimisiún Pleanála; a reserved decision on the scheme itself does not make the order reserved.
- X-11 school cycle parking (10 rows): Green-Schools (An Taisce) delivers, the Department of Transport funds, the NTA and councils are partners, the school owns and maintains. Delivery rows use A=TP under B14, with the new `green-schools-delivery` variant recording that Part 8 is not engaged. The school is not the provider; the literal school-provides shape was offered and not taken.
- X-04 (9 rows, NO_ROLE): the congestion-charging power is the Minister's (S.I. No. 601 of 2024 reg 11); a vehicle low-emission zone has no operative power and Moving Together (Recommendation 17) proposes a legislative review. A special control area order (Air Pollution Act 1987 s.40) reaches premises and fuels, not vehicle classes. Provision FR-11.
- X-05 (5 rows): the council does have statutory air and noise functions, contrary to the earlier "no power located" note. S1 is reserved to the members (air quality management plan, s.46(5)); the rest is executive by default. Provision FR-12.
- New party EPA. New sources W8S-16 to W8S-21. Released as 0.7.0: 551 assessed, 62 open, 597 lines.

## Update 2026-11-29 (0.6.0, interchange and roadside information)
RT-15 and RT-16 ruled by Dave: 16 rows assessed, 1 left open (RT-15.S2). Interchanges: NTA funds and approves, council delivers under Part 8 (P8/17004 Navan town centre). Passenger information: NTA allocates BSEP and sets standards, council approves stop locations (s.16 RTA 2002) and builds under s.38 RTA 1994. RT-16.S7a recorded as not engaged in the `s38-route` variant (bus poles exempt under Class 30A, shelters are s.38 works). RSA consultation on RT-20 S11 and S15 was considered and rejected: no evidence, enforcement sits in RT-28.

## Update 2026-11-29 (0.6.0, freight)
RT-20 ruled by Dave: 14 of 15 rows assessed (S1 and S2 with `national-freight-policy` and `development-plan` variants, S5G discharge of conditions, S7c, ten NO_ROLE rows). New category party `FOP` (Responsible or Consulted only; Accountable is TP under B14, as the validator forbids other category parties being A). RT-20.S6 stays open. Released as 0.6.0: 506 assessed, 107 open, 552 lines. Enfield M4 service area is in Kildare per motorwayservices.ie (the Applegreen listing says Meath): not treated as a Meath TII facility.

## Update 2026-11-29 (0.5.0)
Dave ruled decisions 1-4 below: done and released as 0.5.0 (492 assessed, 121 open, 536 lines). Added sources W8S-04, W8S-05 and variant `tii-works` (allow-listed in the migration test). RT-02.S3 own-resources was not changed because the migration test ties its roles to the handoff tokens. Decision 5 treated as agreed. Remaining: sources to obtain by hand, below.

## Decisions (now ruled; kept for the record)
1. STAGE NOT ENGAGED: recommended to keep it to statute-excluded stages and use the S7a pattern. Rule RL-02.S7a like RL-01.S7a; split RT-01.S7a into a TII-works variant (not engaged, s.19(6)) and a council Part 8 variant. RT-25/26/34/36 S15 are monitoring rows, not "not engaged".
2. Own-resource S3 shape: recommended A=LA-M through budget adoption. Register Local Government Act 2001 s.103 first and check it makes the function reserved. Unlocks X-03.S3 and RT-02.S3 own-resources, and an own-resources lighting line.
3. Reopen X-09.S3 and X-09.S15 to UNVERIFIED: Meath Budget 2026 shows lighting spend EUR 4.59m against EUR 23 income, and the DoT IGEES paper (unofficial, 2023) says replacing lighting is not DoT-grant funded.
4. Confirm the B7 boundary for RT-36.S15 (licence close-out acceptance vs S14 T5 acceptance). Applied on Dave's instruction.
5. Do not copy RT-35 into X-13; reject the X-12.S15 grant-variant split; do not rule RT-33.S15 as drafted. Opus and I agree.

## Sources still to obtain (by hand)
- Memorandum on Grants for Regional and Local Roads (RW01/2024) and the RW 03/2026 allocation letter. The monaghan.ie host returns 403. Try other council hosts, gov.ie, lasntg.ie, roadguidelines.ie, rmo.ie. Moves RT-33.S15, X-12.S15, X-09.S5G.
- Circular RW 10/2021 (technical approval of structures). Moves RT-03.S5G.
- ZEVI Local Authority EV Charging Pilot funding terms, and the TII notice of the March 2026 ZEVI transition. Moves X-07.S5G, X-07.S15 and a dated note on X-07.S3 and S4.
- Meath budget lines for school wardens (B0801, EUR 224,326) and public lighting are in the Meath County Council Annual Budget 2026 (not yet registered as sources).

## Mechanics learned (how to apply a ruling)
- No script applies rulings. Edit by hand: `assignments.csv`, `assignment_roles.csv`, `assignment_sources.csv`, replace the UNVERIFIED row in `coverage_resolutions.csv` (key is the row id; keep the old rationale after "| Previously UNVERIFIED:"), add `provision_index.csv` rows, register sources in `reference/transport-raci/sources.csv` (not `added_sources.csv`).
- `public_note` must equal `note` when the note cites no internal reference, or the build fails validation.
- Variant ruling: assignment id `ROW~variant-id`; variants exist in `variants.csv` (reuse, do not add). A row with one ruled variant counts as assessed; say in the rationale which variant is not assessed.
- New `reference/transport-raci/*.md` files must be added to `NOT_WRITTEN` in `tests/test_transport_raci_migration.py`; new source prefixes to the tuple at line 312.
- A release means: bump `VERSION` and the `v0.x.0` paths in `scripts/build_transport_raci.py`, the tests (`test_transport_raci_dataset.py`, `_vocabularies.py`), pinned counts, and add a `public/CHANGELOG.md` entry. Older version folders stay frozen.
- Run: `uv run python scripts/build_transport_raci.py`, then `--check`, then `uv run pytest tests/ -q`.

## Uncommitted and untracked, not part of this work
`pipelines/foi_pipeline/experiments/gating/populate_docling_cache.py`, `pipelines/foi_pipeline/steps/transform_disclosure_files/docling_cache/`. `reports/` and `research_notes/` are the funder research inputs; they were left untracked.
