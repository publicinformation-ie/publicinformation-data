# Coverage research: "Funder unknown" (22 rows)

Status: **Funder retags ruled 2026-11-30.** The ten retag rows in the original 22 are ruled in release 0.13.0; eight rows remain open (RT-03.S5G, RT-17.S3, RT-33.S15, X-09.S5G and the four X-13 rows). `coverage_open_items.md` is the current register. The tiering below is the original draft.

Earlier status: **Partly ruled 2026-11-29.** The tiering below was superseded by `coverage_research_funder_review.md`; RT-35.S5G, RT-01.S15, RT-39.S15, RT-36.S15 and RT-25.S15 (other national roads) were ruled and applied in release 0.4.0. RT-33.S15 was NOT ruled (the draft's Tier 1 line double-counts RT-02.S15). The rest of this file is the original draft and is not current. A row leaves UNVERIFIED only when Dave rules it (ruler, date, rationale), then
`scripts/build_transport_raci.py`, the RACI tests and `--check` are run.

Inputs: `reports/Transport raci funder research.md`, the three notes under
`research_notes/Transport raci funder research/`, `coverage_resolutions.csv`,
`public/latest/transport-raci/raci-wide.csv`, and the primary documents re-read for this draft.

## Result in one paragraph

The deep-research report says the 22 rows are "largely resolved in substance". Its own notes do not
support that, and the evidence supports a smaller move: **3 rows are ready to rule (RT-35.S5G,
RT-01.S15, RT-33.S15), 11 need a rule decision from Dave, and 8 stay UNVERIFIED** with no new
evidence. The biggest new finding is a DoT primary source for the regional and local road gateway,
which the notes said did not exist. Two published lines also look weaker than their rationale
(see "Challenges to existing lines").

## What I verified against the primary document

Read in full or by search of the extracted text. Downloads were kept in a scratch directory.

| Ref (proposed ID) | Source | What it says (checked) |
|---|---|---|
| W3S-03 (registered) | DoT, appendix 9 to the Joint Committee submission, 16 Jul 2025 | "The Department acts as the Approving Authority for all regional & locals roads projects." Day-to-day Approving Authorities: NTA (active travel, public transport), TII (national roads, rural greenways). Under €200m, the day-to-day body takes the Department's oversight role; above €200m the Department keeps the Government and Ministerial role at AG1 to AG3. Exemptions apply below €20m. |
| W8S-01 (new) | Kevin Threadgold (DoT Strategic Research and Analysis Division) and Richard Dowling (DoT Regional and Local Roads Division), "The Transport Appraisal Framework and Implications on RLR Projects", LASNTG, 2025. `https://lasntg.ie/wp-content/uploads/2025/05/The-Transport-Appraisal-Framework-and-Implications-on-RLR-Projects.pdf` | DoT is the Approving Authority and the local authority the Sponsoring Agency. "Regional and Local Roads Division have a specific set of Stage Gates which must be adhered to alongside the TAF Approval Gates." Stage Gate 0 is a preliminary appraisal form; the number of gates depends on cost. AG1, AG2 and AG3 carry the preliminary, detailed and final business cases. Structures follow a technical-approval process in circular RW10/2021. The Sponsoring Agency delivers a Project Completion Report and an Ex-Post Evaluation Report (a 5% sample below €20m). |
| W3S-02 (registered) | TII, Project Management Guidelines PE-PMG-02041, May 2025, ss.2.1 and 2.2, Phase 7 | For national road projects TII normally fulfils the Approving Authority role and the local authority "generally fulfils the role of Sponsoring Agency". The Sponsoring Agency submits a Project Completion Report and an Ex-Post Evaluation Report to the Approving Authority. Phase 7 is "Close out and Review". |
| W8S-02 (new) | DoT IGEES, "Protection and Renewal of Ireland's Regional and Local Road Network" (2023). `https://assets.gov.ie/277869/4cca1140-e646-4930-8d46-2e0d5094f435.pdf` | The paper carries a disclaimer: it is not the official view of the Department. It says: the Memorandum on Grants sets the grant conditions and the claim process; MapRoad (run by the Roads Management Office) is "used to monitor Department of Transport funding"; the RMO also runs the national Road Opening Licensing system; and "general maintenance activities – such as general cleaning, replacing lighting, road marking, or fence repair – are not funded under the Department of Transport grants and therefore come from own resources". |

## What I could not verify

- **Memorandum on Grants for Regional and Local Roads (RW01/2024) and the 2026 allocation letter
  RW 03/2026.** The council host returned HTTP 403 on both fetches. Only a search snippet of RW 03/2026
  was seen (works must meet completion dates in its Appendix 3). The register already holds RW 02 of
  2024 as S73. Someone should download these by hand.
- **Circular RW10/2021 (technical approval of structures).** Not found. Without it, the body that
  approves structures is unnamed.
- **ZEVI to TII transition (30 March 2026) and TII as Approving Authority for council EV schemes.**
  The slide deck URL returned HTML, not a PDF. The only corroboration is the DoT/EIB press release
  line "Core functions of ZEVI's infrastructure delivery role transitioned to Transport
  Infrastructure Ireland in March 2026". That does not name an Approving Authority.
- The PQs cited in the notes (24 Sep 2026 PQ 170, 28 Jul 2026 PQ 540 and others) were not re-read.
  I used none of them for a proposed ruling.

## Corrections to the report

1. **"Twelve activities" and "twelve S15 rows" are wrong.** The 22 rows are 13 S15, 5 S5G, 3 S3 and
   1 S4, over 17 activities.
2. **"Largely resolved" overstates it.** The report's conclusion contradicts the Gaps sections of its
   own notes, which keep S5G unevidenced for lighting, port access and EV, and S3/S15 unevidenced for
   school crossing patrols, port access and airport roads.
3. **The Approval Gates are not a gateway for all DoT grants.** Gates apply to capital projects; the
   Restoration Improvement and Maintenance grants are allocated by road length, with no per-project
   gate. The report's "DoT Approval Gates evidence S5G for DoT-grant works" holds only for
   improvement schemes under the Specific and Strategic grants.
4. **The notes cite a TII news page for Infrastructure Guidelines content.** I did not rely on it.
   Appendix 9 and W8S-01 carry the same points from the DoT itself.
5. **RT-39 does have a published sibling.** The wave rationale says "no activity-specific source or
   published sibling" for RT-39.S15. RT-39.S3 is published (R=A=LA-CE, C=DoT, source S66).

## Proposals by row

Lines use the register's party codes (LA-CE = the Chief Executive and executive of Meath County
Council; LA-M = the elected members). "Follows" means the same shape as the named published sibling.

### Tier 1: evidence is enough to rule (3 rows)

| Row | Proposed ruling | Basis | Confidence |
|---|---|---|---|
| RT-35.S5G | ASSIGNED. R=LA-CE, A=DoT. | DoT is Approving Authority for all regional and local road projects and the council is Sponsoring Agency (W3S-03). DoT reviews the business cases and Stage Gates before progression (W8S-01). Follows RT-01.S5G (R=LA-CE, A=TII). Scope note: improvement schemes under the Specific and Strategic grants. The s.38(5) RTA 1994 TII consent stays national-road only. Departure: none. | High |
| RT-01.S15 | ASSIGNED. R=LA-CE, A=TII. | TII PMG s.2.1, 2.2 and Phase 7 (W3S-02): the council as Sponsoring Agency submits the completion and ex-post reports to TII as Approving Authority. Follows RT-01.S5G and RT-01.S4 (A=TII). Closes the stated gap "no published national-road S15 line". | High |
| RT-33.S15 | ASSIGNED. R=LA-CE, A=DoT, C=Roads Management Office, I=LA-M. Variant "DoT Inspectorate verification". | Follows RT-02.S15, RT-03.S15, RT-35.S15 and X-09.S15 (S72). S72 and W8S-02 tie DoT monitoring of grant-funded works to MapRoad asset data held by the RMO. Departure: scope is road assets generally, and the evidence is pavement-centred. | Medium |

### Tier 2: evidence exists, but Dave must choose the rule (11 rows)

| Row | Question for Dave | My recommendation |
|---|---|---|
| RT-03.S5G | Rule A=DoT as for RT-35 now, or wait for RW10/2021? Appendix 9 says DoT is Approving Authority for all regional and local road projects. The gateway that matters for structures is the technical approval, whose owner I cannot name. The Drainage and Bridge grants are not all project-gated. | Hold until RW10/2021 is read. |
| X-13.S3, X-13.S4, X-13.S15 | X-13 is ruled MIXED: the council owns the road side (Roads Act 1993 s.13). DoT PQs say regional and local road works are funded from council own resources supplemented by State grants. Should the road-side line follow RT-35.S3, S4 and RT-35.S15 (DoT allocates; council sponsors and reports; DoT Inspectorate verification) for a "council public road" variant, with the port-company-funded and national-road cases left unassessed? | Yes for S3, S4, S15, limited to that variant. No source shows any grant ever paid for a port access road, so say so in the public note. |
| X-13.S5G | As RT-35.S5G, same variant limit. | Rule after RT-35.S5G, same variant limit. |
| X-12.S15 | Evidence is programme-level: Safety Improvement Works and Network Safety Analysis are DoT grants. "Road safety plans and campaigns" is broader than that grant. Split into a grant-funded variant (follows RT-35.S15) and leave plans and campaigns unassessed? | Split by variant. |
| RT-39.S15 | Follow RT-39.S3 (R=A=LA-CE, C=DoT)? Nothing reads on winter close-out. | Follow RT-39.S3 with a variant, or hold. Low confidence. |
| RT-25.S15, RT-26.S15, RT-34.S15, RT-36.S15 | These are regulatory or audit activities with no grant that I could find. "Funder unknown" is the wrong question. The real question is what S15 means when no funder exists, and it is the same decision as the open "STAGE NOT ENGAGED" item (RT-01.S7a, RL-02.S7a). | Decide the STAGE NOT ENGAGED rule first, then rule these four together. Nothing here evidences "own resources"; it only fails to evidence a funder. |

### Tier 3: stay UNVERIFIED, no new evidence (8 rows)

| Row | Why |
|---|---|
| RT-17.S3 | NTA Capital Investment Programme shows allocation to delivery programmes. No source allocates funding to a planning project. |
| X-03.S3, X-03.S15 | RTA 1961 s.96 settles operation. Citizens Information says wardens are paid employees of a local authority, which is employment, not a funding source. The DoT to NTA Safe Routes to School line funds infrastructure, not patrols. |
| AT-02.S15 | Regional Airports Programme funds airport capital. No source says which line funds surface-access roads. The likely answer (DoT road grants) is an inference. |
| X-16.S15 | A planning-fee and development-contribution chain exists (PDA 2024 s.583, PDA 2000 ss.48 and 49, reserved function). It does not say who monitors or closes out securing transport infrastructure. A different question from "funder". |
| X-07.S5G, X-07.S15 | Needs the ZEVI pilot funding agreement or conditions. The TII Approving Authority claim is unverified. |
| X-09.S5G | See the challenge below: lighting may be council own-resource, so no DoT gate applies. |

## Challenges to existing lines (for Dave, not changed here)

1. **X-09.S3 and X-09.S15 may rest on a wrong premise.** Both are published with A=DoT, copied from the
   RT-02 grant line. W8S-02 says replacing lighting is not DoT-grant funded. The paper is not an
   official statement and dates from 2023, and X-09 may also cover new provision. Review whether the
   published lines need a variant or a lower evidence level.
2. **W1R-25 rationale for RT-39.S15** says "no published sibling". RT-39.S3 exists. Correct the
   rationale text when the row is next ruled.

## Next source-directed fetches (in order of value)

1. Memorandum on Grants for Regional and Local Roads (RW01/2024) and RW 03/2026. Download by hand
   from the DoT or a council host. They should settle grant conditions, claim and completion
   duties, and whether lighting, winter and severe-weather spend is chargeable. That would move
   RT-39.S15, X-09.S5G and X-12.S15.
2. Circular RW10/2021, structures technical approval. Moves RT-03.S5G.
3. ZEVI pilot funding terms and the TII ZEVI transition notice. Moves X-07.S5G and X-07.S15.
4. Any council or DoT document naming the funder of a port or airport access road scheme. Moves
   X-13 and AT-02.
5. Dave's decision on STAGE NOT ENGAGED. Moves RT-25, RT-26, RT-34, RT-36 S15 and the two open
   not-engaged rows.

## If Dave accepts Tier 1

Register W8S-01 (and W8S-02 if used) in `added_sources.csv`, add the three rulings to
`coverage_resolutions.csv` (ruled_by, date, rationale, source_ids), run
`scripts/build_transport_raci.py`, the RACI tests and `--check`, then refresh
`coverage_open_items.md` (127 would become 124 UNVERIFIED; the "Funder unknown" theme 19).
