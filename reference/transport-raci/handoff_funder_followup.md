# Handoff: transport RACI coverage research

Last updated 2026-11-29. Repo `publicinformation-data`, branch `main`. Published
release `transport-raci 0.8.0`, committed as `3d6aa381` (not pushed).

## Start here

- 613 activity x stage rows for Meath County Council: **562 assessed, 51 not
  assessed**. Published lines: **608**. Over the original 429 gap rows:
  262 ASSIGNED, 116 NO_ROLE, 51 UNVERIFIED.
- `coverage_open_items.md` is the open register and is exact: the 51 UNVERIFIED
  rows in `coverage_resolutions.csv` are the 51 rows it lists.
- Build and verify:
  ```bash
  uv run python scripts/build_transport_raci.py
  uv run python scripts/build_transport_raci.py --check
  uv run pytest tests/ -q          # 757 pass
  ```
- Rulings are hand edits to the CSVs in this directory. A release bumps
  `VERSION`, `VERSION_DIR` and the README version link in
  `scripts/build_transport_raci.py`, and the pinned counts in
  `tests/test_transport_raci_master.py`, `test_transport_raci_dataset.py` and
  `test_transport_raci_vocabularies.py`.

## What is left (51 rows)

| Theme | Rows | Rows |
|---|---:|---|
| Funder unknown | 18 | RT-03.S5G, RT-17.S3, RT-26.S15, RT-33.S15, RT-34.S15, AT-02.S15, X-03.S15, X-07.S5G, X-07.S15, X-09.S3, X-09.S5G, X-09.S15, X-12.S15, X-13.S3, X-13.S4, X-13.S5G, X-13.S15, X-16.S15 |
| Sibling line or route not evidenced | 14 | RT-10.S2, RT-11.S2, RT-13.S2, RT-13.S7a, RT-13.S7b, RT-17.S2, RT-21.S2, RT-21.S13a, RT-21.S14, RT-25.S2, AT-02.S2, X-07.S6, X-07.S8, X-09.S2 |
| Accountable body between competing candidates | 14 | RT-01.S6, RT-12.S5, RT-12.S5G, RT-14b.S5, RT-14b.S5G, RT-14b.S6, RT-14b.S7a, RT-14b.S7b, RT-14b.S7c, RT-28.S13a, RT-28.S14, RT-34.S5, X-15.S13a, X-15.S14 |
| Policy owner unknown | 3 | RT-12.S1, AT-02.S1, X-03.S1 |
| Interchange and roadside information: sibling line only | 1 | RT-15.S2 |
| Freight facilities: EIA and AA competent authority | 1 | RT-20.S6 |

Suggested order for the next session:

1. **Sibling line or route (14).** Settle from documents already reachable where
   possible: RT-21.S13a/S14 (loading and kerbside instruments), RT-13.S7a/S7b
   (bus-route consents), RT-10/11/17/25 `.S2` network-planning siblings, X-07.S6/S8
   and X-09.S2. Leave a row open rather than infer a sibling from a neighbouring
   activity.
2. **RT-14b (6 of the competing-accountable rows).** One block: the NTA shelter
   contract decides S5 to S7c together.
3. **Remaining competing-accountable rows (8)** and the **3 policy-owner rows**.
4. **Singles:** RT-15.S2 and RT-20.S6.

Six funder rows are blocked on documents that could not be reached on
2026-11-29 (Memorandum RW 01/2024 and letter RW 03/2026 on monaghan.ie, which
returns 403; Circular RW 10/2021; ZEVI pilot terms and the TII notice of the
March 2026 transition). The rest of the funder theme is retagging, not funding.

## Known stale items

- RT-02.S3 own-resources: the note has a typo ("local territary roads") and its
  A line comes from the handoff, so the migration test ties it to the handoff
  tokens. Fix both together or not at all.
- The W2-27 rationale says no DoT gate was evidenced although S72 is registered.
- `public/v0.4.0` to `public/v0.7.0` are published snapshots: never edit them.

## Working rules that bite

- Evidence levels: `statute` set by law; `source` guidance or observed practice;
  `default-s149-4` executive because no reserved-function entry applies;
  `unverified` open. A reserved function never goes to LA-CE under s.149(4).
- A category party cannot be Accountable (B14); use a third party or the organ.
- `public_note` must equal `note` when the note cites no internal reference.
  Never put F-numbers, Decision/Scenario numbers or version markers in a note.
- The migration test compares only rows the coverage research does not own, and
  it admits source prefixes W0-, W1S-, W2S-, W3S-, W6S-, W7S-, W8S- and REO-.
  Adding a variant to its allow-list pulls legacy rows in: only add a variant
  that never existed in legacy data.
- `docs/handoff-l4-raci/` is gitignored; no test may depend on it.
- Do not push unless asked. Leave the two untracked docling paths
  (`pipelines/foi_pipeline/experiments/gating/populate_docling_cache.py` and
  `pipelines/foi_pipeline/steps/transform_disclosure_files/docling_cache/`) out
  of RACI commits.
- `public/` changes publish on merge to `main`, so review the generated diff
  before merging.

## Files

- `coverage_open_items.md`: the open register (read first).
- `coverage_resolutions.csv`: every ruling; key is the row id, or
  `row|variant|role|party` for splits.
- `assignments.csv`, `assignment_roles.csv`, `assignment_sources.csv`: the
  master tables a ruling writes to.
- `sources.csv`, `provision_index.csv`, `variants.csv`, `parties.csv`: research
  registers. `assignments.csv` notes are the published prose.
- `coverage_research_wave*.md`, `coverage_research_*.md`: research logs per
  theme; the redrafts are recommendations, not rulings.
- `scripts/build_transport_raci.py`: single generator for every published file.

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
