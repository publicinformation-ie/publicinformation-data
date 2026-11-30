# Handoff: transport RACI coverage research

Last updated 2026-11-30. Repo `publicinformation-data`. Release
`transport-raci 0.14.0` (reader feedback: COFOG columns, `row_id` first,
labels without "the" and capitalised, plain-English notes) is built and
committed as `f7012134` on branch `raci-reader-feedback` (change archived in
`c2a39edd`), not yet merged or pushed. The last
published release is `0.13.1` on `main`.

## Start here

- 613 activity x stage rows for Meath County Council: **605 assessed, 8 not
  assessed**. Published lines: **655**. Over the original 429 gap rows:
  305 ASSIGNED, 116 NO_ROLE, 8 UNVERIFIED.
- `coverage_open_items.md` is the open register and is exact: the 8 UNVERIFIED
  rows in `coverage_resolutions.csv` are the 8 rows it lists.
- Build and verify:
  ```bash
  uv run python scripts/build_transport_raci.py
  uv run python scripts/build_transport_raci.py --check
  uv run pytest tests/ -q          # 786 pass
  uv run python scripts/check_transport_raci_public_notes.py   # 0 problems
  ```
- Notes are plain English since 0.14.0. A note the migration owns is
  rewritten through `plain_notes.csv` (`assignment_id,original,note`), not by
  editing `assignments.csv`; a note added by coverage research is edited in
  place. Keep `note` and `public_note` equal unless `public_text.csv` covers it.
- Rulings are hand edits to the CSVs in this directory. A release bumps
  `VERSION`, `VERSION_DIR` and the README version link in
  `scripts/build_transport_raci.py`, and the pinned counts in
  `tests/test_transport_raci_master.py`, `test_transport_raci_dataset.py` and
  `test_transport_raci_vocabularies.py`.
- Release state: `0.14.0` is built, `--check` is clean and the full suite passes
  (786). `public/latest/` and `public/v0.14.0/` match the committed master. A
  new session does not need to rebuild unless it changes the master.

## What is left (8 rows)

| Theme | Rows | Row IDs |
|---|---:|---|
| Port access scheme and funding not sourced | 4 | X-13.S3, X-13.S4, X-13.S5G, X-13.S15 |
| Gateway or allocation source not evidenced | 3 | RT-03.S5G, RT-17.S3, X-09.S5G |
| Road-condition reporting source not obtained | 1 | RT-33.S15 |

Suggested order for the next session:

1. **Obtain documents by hand (4 rows).**
   - Circular RW 10/2021 (structures technical acceptance) decides `RT-03.S5G`.
   - Memorandum RW01/2024 (PSCI road-condition reporting) decides `RT-33.S15`.
   - The Public Lighting Energy Efficiency Project approval route decides
     `X-09.S5G`; the programme itself is now sourced (W12S-09), but no
     Meath-specific gateway is evidenced.
   - An NTA or DoT allocation to a Meath network or service planning study
     decides `RT-17.S3`; the Navan Local Transport Plan is a council plan under
     the NTA's Area Based Transport Assessment process, not a funded NTA
     project on the evidence found.
2. **Port access (4 rows):** `X-13.S3`, `S4`, `S5G` and `S15` need a port-access
   road scheme in Meath and its funding programme. The Drogheda Port Access
   Northern Cross Route is Louth's; do not copy RT-35 into X-13 without a Meath
   scheme.
3. Release as `0.14.0` when the theme is done: bump `VERSION`, `VERSION_DIR`, the
   README version link, the pinned counts, the changelog and this handoff.

## Known stale items

- RT-02.S3 own-resources: the note has a typo ("local territary roads") and its
  A line comes from the handoff, so the migration test ties it to the handoff
  tokens. Fix both together or not at all.
- The W2-27 rationale says no DoT gate was evidenced although S72 is registered.
- Every `public/v0.x.0` folder is a published snapshot: never edit one. The
  build writes `public/latest/` and the current `VERSION_DIR` only.

## Working rules that bite

- Evidence levels: `statute` set by law; `source` guidance or observed practice;
  `default-s149-4` executive because no reserved-function entry applies;
  `unverified` open. A reserved function never goes to LA-CE under s.149(4).
- A category party cannot be Accountable (B14); use a third party or the organ.
- `public_note` must equal `note` when the note cites no internal reference.
  Never put F-numbers, Decision/Scenario numbers or version markers in a note.
- The migration test compares only rows the coverage research does not own, and
  it admits source prefixes W0-, W1S-, W2S-, W3S-, W6S-, W7S-, W8S-, W9S-,
  W10S-, W11S-, W12S- and REO-.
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

## Update 2026-11-30 (0.13.0, funder retags and the ZEVI transition)

- Ten rows ruled; the open register falls from 18 to 8.
- `RT-26.S15`: the Department's shared micromobility advice note requires
  operator performance monitoring and data reporting to the council. R=LA-CE;
  A=LA-CE; C=TP; I=LA-M.
- `RT-34.S15`: the NTA Infrastructure Equality Guidance provides for an audit
  report and post-implementation monitoring. R=LA-CE; A=LA-CE; C=NTA; I=LA-M.
- `AT-02.S15`: the 2015 National Aviation Policy commits the Department to
  review airport surface access; there is no airport in Meath. R=DAA; A=DoT;
  C=LA-CE; I=IAA.
- `X-03.S15`: the executive reviews warden provision; a change to the
  arrangements is reserved under s.96 RTA 1961. R=LA-CE; A=LA-CE; C=AGS;
  I=LA-M.
- `X-09.S3` and `X-09.S15`: public lighting is own-resourced. S3 is A=LA-M
  through budget adoption; S15 is R=A=LA-CE, C=RMO, I=LA-M. PLEEP is a separate
  regional capital programme.
- `X-12.S15`: the Road Safety Plan 2025-2027 provides for an annual review by the
  Road Safety Working Together Group and a report to the Transportation SPC.
  R=LA-CE; A=LA-CE; C=RSA; AGS; I=LA-M.
- `X-16.S15`: the annual report under s.50 LGA 1991 must report development
  contributions paid or owing and how they were spent (PDA 2024 s.584(12)(b));
  the report is prepared by the executive and adopted by the members, a reserved
  function. R=LA-CE; A=LA-M; I=TP.
- `X-07.S5G` and `X-07.S15`: on 30 March 2026 the infrastructure functions of
  ZEVI moved to TII, and the Department allocates funding to TII as the
  Approving Authority for local-authority EV schemes. R=LA-CE; A=TII; I=DoT.
  The notes on X-07.S1, S3 and S4 are updated for the transition; S3 stays
  A=DoT because the Department retains the budget.
- New sources W12S-05 to W12S-09; provisions FR-39 to FR-46; no new variant.
- Counts: 605 assessed, 8 open, 655 lines.

## Update 2026-11-30 (0.12.0, the three remaining singles)

- `X-07.S8`: the council does not acquire land for a public charging hub. Under
  the lease model in the Regional and Local EV Charging Network Plan it leases
  its own site to the charge point operator, which takes the site interest. A
  lease over one year is a disposal of local-authority land under section 183
  of the Local Government Act 2001: the members are notified and may resolve
  that it not proceed or proceed on specified terms (Schedule 14), so A=LA-M.
  R=LA-CE and TP (charge point operator); I=DoT. Sources W12S-01 and W12S-02.
- `RT-15.S2`: the NTA's Greater Dublin Area Transport Strategy 2022-2042 is the
  network and investment planning line for interchanges (measures INT5 and
  INT6). The Navan town centre interchange was funded by the NTA through
  Project 2040 and aligned with the strategy. R=A=NTA; C=LA-CE and DoT; I=TP.
  Sources W12S-04, S129 and REO-01.
- `RT-20.S6`: for a private freight application the planning authority is the
  competent authority for EIA and AA at first instance (PDA 2024 ss.208, 212,
  217, 223, 229 and 236). The Commission is the competent authority on appeal
  or for Chapter 4 of Part 4 development. R=FOP and LA-CE; A=LA-CE; I=ACP. The
  provisions commenced on 26 November 2026 (S.I. 589/2026). Sources W12S-03 and
  W8S-28.
- New sources W12S-01 to W12S-04; provisions FR-36 to FR-38; no new variant.
- Counts: 595 assessed, 18 open, 645 lines.

## Update 2026-11-29 (0.11.0, competing-accountable and policy rows)

- All 11 remaining competing-accountable and policy-owner rows are ruled.
  Detail in `coverage_research_competing.md`; new sources W11S-01 to W11S-06 and
  provisions FR-29 to FR-35. No new variant.
- RT-01.S6 splits by proposer under Roads Act 1993 s.50(1)(c) and regulation 42
  of the Habitats Regulations: `tii-works` A=TII, `part-8-route` A=LA-CE.
- RT-12: the Department owns the policy and accepts the Cycle Design Manual
  (S1 and S5G, A=DoT); the NTA prepares it (S5, A=NTA). The NTA states it has no
  statutory power to set standards.
- RT-34.S5: the council audits the infrastructure it owns; A=LA-CE, C=NTA.
- RT-28.S13a/S14 split by operator type: passenger rules and prosecutions are
  the NTA's (PTRA 2009 ss.7, 23, 24); haulage rules are the Minister's (RTTA
  2006 s.2(6)) and haulage enforcement the RSA's (S.I. 477/2006 art. 4).
- X-15.S13a: the Minister makes driver and vehicle regulations (RTA 1961 ss.11,
  42), with the RSA developing the standards. X-15.S14: the RSA enforces them.
- AT-02.S1: the 2015 National Aviation Policy puts airport surface-access
  policy with the Department; A=DoT.
- X-03.S1: the school warden arrangements are a reserved function, so the
  members set the local policy; A=LA-M, C=AGS.
- Counts: 592 assessed, 21 open, 642 lines.

## Update 2026-11-29 (0.10.0, bus stop furniture)

- The six RT-14b rows are ruled. Detail in `coverage_research_bus_stops.md`;
  new source W10S-01 and provision FR-28, no new variant.
- S5: the council designs the site works to NTA standards; A=LA-CE, C=NTA.
- S5G: the NTA accepts the stop into the programme and specifies the shelter it
  supplies; the shelters are NTA-managed assets. A=NTA, R=LA-CE.
- S6: the council records the exemption basis and screens the works for EIA and
  AA; A=LA-CE.
- S7a (`s38-route`): not engaged. Local authority development is exempt, and a
  single shelter below the EUR 126,000 threshold in article 80(1)(k) of the 2001
  Regulations is not Part 8 development. Above the threshold it would be Part 8
  with A=LA-M.
- S7b: shelters are section 38 traffic calming measures, so the works decision
  is the council's executive function; A=LA-CE, C=AGS and TP.
- S7c: where EIA or AA is required the council applies to An Coimisiún Pleanála;
  A=ACP.
- Counts: 581 assessed, 32 open, 628 lines.

## Update 2026-11-29 (0.9.0, sibling lines)

- The 14 sibling-line rows are ruled except X-07.S8. Detail in
  `coverage_research_siblings.md`; new sources W9S-01 to W9S-05 and variant
  `la-delivered-bus-priority`.
- RT-10.S2: TII manages the greenway programme as Approving Authority and
  allocates funding; councils propose, design and deliver as Sponsoring
  Agencies. A=TII.
- RT-11.S2: the council's Active Travel Office plans cycle parking under the
  NTA's 2026 active travel allocation. A=LA-CE, I=NTA.
- RT-13.S2, RT-17.S2: the NTA's integrated implementation plan (DTA Act 2008
  s.13) is the S2 line; A=NTA, C=LA-CE and DoT.
- RT-13.S7a/S7b: the Navan 2030 Part 8 application (P817004) included a bus
  gate, giving the LA-delivered variant. S7a A=LA-M; S7b A=LA-CE on the s.38
  traffic works route.
- RT-21.S2/S13a/S14: the council plans local freight access (executive); loading
  bays are parking bye-laws, reserved under RTA 1994 s.36(5); traffic wardens
  enforce them under the 1975 Act. HGV weight restrictions under S.I. 182/1997
  art. 17 are a separate executive instrument and are not this line.
- RT-25.S2: two variants. National managed roads: TII bye-laws under s.9A RTA
  2004. Other national roads: the council reviews and makes bye-laws with TII
  consent.
- AT-02.S2: representative-body line copying AT-01.S2 (daa plans surface access;
  no airport in Meath).
- X-07.S6: EV charging points and small hubs are exempted development under
  Classes 29A/29B (S.I. 115/2021); the planning authority screens the exemption.
- X-09.S2: public lighting is own-resource revenue; the annual budget is adopted
  by resolution, so A=LA-M (same shape as X-03.S3).
- X-07.S8 stays open: no instrument says whether the council or the charge point
  operator acquires the land or rights.
- Counts: 575 assessed, 38 open, 622 lines. Provisions FR-17 to FR-27.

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
- Memorandum on Grants for Regional and Local Roads (RW01/2024). RW 03/2026 is indexed but the monaghan.ie host returns 403; try other council hosts, gov.ie, lasntg.ie, roadguidelines.ie, rmo.ie. Moves RT-33.S15.
- Circular RW 10/2021 (technical approval of structures). Moves RT-03.S5G.
- ZEVI Local Authority EV Charging Pilot funding terms. The TII notice of the March 2026 transition is now W12S-05, and X-07.S5G and S15 are ruled; the pilot terms would only refine the close-out line.
- The Meath Annual Budget 2026 lines for school wardens (B0801) and public lighting (B05) are now W8S-04.

## Mechanics learned (how to apply a ruling)
- No script applies rulings. Edit by hand: `assignments.csv`, `assignment_roles.csv`, `assignment_sources.csv`, replace the UNVERIFIED row in `coverage_resolutions.csv` (key is the row id; keep the old rationale after "| Previously UNVERIFIED:"), add `provision_index.csv` rows, register sources in `reference/transport-raci/sources.csv` (not `added_sources.csv`).
- `public_note` must equal `note` when the note cites no internal reference, or the build fails validation.
- Variant ruling: assignment id `ROW~variant-id`; variants exist in `variants.csv` (reuse, do not add). A row with one ruled variant counts as assessed; say in the rationale which variant is not assessed.
- New `reference/transport-raci/*.md` files must be added to `NOT_WRITTEN` in `tests/test_transport_raci_migration.py`; new source prefixes to the tuple at line 312.
- A release means: bump `VERSION` and the `v0.x.0` paths in `scripts/build_transport_raci.py`, the tests (`test_transport_raci_dataset.py`, `_vocabularies.py`), pinned counts, and add a `public/CHANGELOG.md` entry. Older version folders stay frozen.
- Run: `uv run python scripts/build_transport_raci.py`, then `--check`, then `uv run pytest tests/ -q`.

## Uncommitted and untracked, not part of this work
`pipelines/foi_pipeline/experiments/gating/populate_docling_cache.py`, `pipelines/foi_pipeline/steps/transform_disclosure_files/docling_cache/`. `reports/` and `research_notes/` are the funder research inputs; they were left untracked.
