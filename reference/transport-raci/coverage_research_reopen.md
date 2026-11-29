# Coverage research: reopened X-07 / RL-02 rows (funder or policy owner)

Status: RULED (2026-11-29). Applied to the master and `public/`; see the ruling section at the end.
Originally prepared 2026-11-29 for Dave as a draft.

Rules used: Wave 1 review rules (one concrete line per row, consistent with published siblings,
departures explained). One A per line. B14: among category parties (TP, SCH, DA, PP, OPS) only TP may be A.
No line below puts a category party in A.

## Scope

Every X-07.* and RL-02.* row currently UNVERIFIED in `coverage_resolutions.csv`:

| Row | Missing evidence as ruled | In scope (funder / policy owner)? |
|---|---|---|
| X-07.S1 | DoT ZEVI policy and funding source | Yes |
| X-07.S15 | DoT ZEVI policy and funding source | Yes |
| RL-02.S1 | Body that sets rail/metro policy and funder | Yes |
| RL-02.S15 | Body that sets rail/metro policy and funder | Yes |
| X-07.S5G | Funder gateway or prior consent for regional/local works | Yes (funder gateway); see below |
| X-07.S6 | Source that PDA 2000 s.4(1) exemption covers EV charge points | No: planning law, not the funder |
| X-07.S8 | Acquisition / wayleave route (council land, ESB Networks, operator) | No: not the funder |
| RL-02.S7a | Stage not engaged (Roads Act 1993 s.19(6); 2001 Act s.38(1)(a)) | No |

Not reopened: X-07.S6, X-07.S8, RL-02.S7a. Their gaps are unrelated to W3S-04 and W3S-06 and nothing
found here changes them.

## Sources checked

- W3S-06 (PQ 4 Nov 2025; ZEVI Local Authority EV Charging Pilot Programme). I re-read the ZEVI page
  (https://www.zevi.ie/supports-schemes/local-authority-ev-charging-pilot-programme). It says: ZEVI
  "supported 26 Local Authority EV Charging Pilot Projects"; Meath is a listed pilot location; the
  programme "forms part of the implementation of the Regional and Local EV Charging Network Plan" and
  supports councils developing EV charging strategies; pilots "will be monitored and evaluated as they
  are delivered". The page names no body that does the monitoring. It lists a "National EV Charging
  Infrastructure Strategy 2026-2028" and the "Regional and Local EV Charging Network Plan" as related
  articles. Neither document is registered in `sources.csv`. The PQ content is as recorded in
  `sources.csv` (ZEVI is an office of DoT and funds council strategies and pilots).
- W3S-04 (TII Publication Scheme): Luas and MetroLink funded by DoT through the NTA, TII the Sponsoring
  Agency. It says nothing about policy.
- W3S-03 (DoT appendix 9): NTA is the day-to-day Approving Authority for public transport; TII is the
  Sponsoring Agency; local authorities are Sponsoring Agencies for their own schemes.
- S56 (DTA Act 2008, s.12 transport strategy). Meath is in the Greater Dublin Area. It supports the
  existing published line RT-17.S1~nta-delivered-busconnects-gda (R=A=NTA). Registered as the arrangement
  of sections only; the section text was not re-read in this draft.

## Proposed lines

| Row | Previous ruling | Supplied? | Proposed R | A | C | I | Evidence | Sources | Published sibling |
|---|---|---|---|---|---|---|---|---|---|
| X-07.S1 | UNVERIFIED | Yes, funder and policy owner: ZEVI is an office of DoT | DoT | DoT | — | LA-CE | source | W3S-06 | X-17.S1 (R=A=DoT, I=LA-CE) |
| X-07.S15 | UNVERIFIED | Partly: funder yes; who monitors is not stated | LA-CE | DoT | — | — | source | W3S-06 | RT-02.S15~dot-inspectorate-verification (R=LA-CE, A=DoT) |
| RL-02.S1 | UNVERIFIED | Partly: funder yes (W3S-04); policy owner is the NTA strategy, not stated in W3S-04 | NTA | NTA | LA-CE; DoT | TII | source | S56; W3S-04; W3S-03 | RT-17.S1~nta-delivered-busconnects-gda (R=A=NTA, C=LA-CE; DoT) |
| RL-02.S15 | UNVERIFIED | Yes for funder and sponsor | TII | NTA | — | DoT | source | W3S-04; W3S-03 | RT-17.S15 (A=NTA, I=DoT); RL-02.S3 ruled (A=NTA) |

Reasoning per line:

- **X-07.S1.** ZEVI (DoT) owns EV charging policy and the funding, so DoT is R and A as in X-17.S1,
  with the council informed. Departure from X-17.S1: none. Caveat: the policy documents themselves
  (the national strategy and the Regional and Local Plan) are not registered. Recommend registering them
  as W4 sources; the line stands on W3S-06 alone but at source level.
- **X-07.S15.** Mirrors RT-02.S15: the council reports (R), DoT as funder is A. Weakest of the four:
  the ZEVI page says pilots are monitored and evaluated but not by whom, and no grant-conditions document
  is registered. If Dave wants A evidenced, it stays UNVERIFIED until a ZEVI funding agreement or PQ
  states who verifies pilots. Confidence low to moderate.
- **RL-02.S1.** Rapid transit in Meath sits in the NTA's GDA transport strategy (DTA Act s.12), so
  R=A=NTA as RT-17.S1, with DoT consulted on national policy and TII informed as sponsor. Council is C
  as in the sibling. Departure from RL-02.S4 (TII-led): S1 is strategy, not sponsorship. If the NTA
  strategy is judged not to cover light rail and metro, the row stays UNVERIFIED; the strategy text was
  not checked for MetroLink or Luas mentions.
- **RL-02.S15.** Funding runs DoT to NTA (W3S-04), NTA is the Approving Authority (W3S-03), TII is the
  Sponsoring Agency and delivers, so TII reports (R) and NTA approves close-out (A). Consistent with
  ruled RL-02.S3 (A=NTA) and S4. No council party, consistent with the other TII-led RL-02 lines.

## Stays UNVERIFIED

- **X-07.S5G.** Missing evidence: a funder gateway or prior consent that applies before works. W3S-06
  evidences DoT business-case approval for pilots (see X-07.S4) but at the funding-application stage,
  not as a gate before design or procurement. A ZEVI pilot funding agreement or conditions document
  showing a stage-gate approval is needed. B14 note: if a gate exists it is DoT/ZEVI as A, not a
  category party.
- **X-07.S6.** Missing: a source that PDA 2000 s.4(1) exempts charge points. Not a funder gap.
- **X-07.S8.** Missing: acquisition or wayleave route. Not a funder gap. See the X5 treatment below.
- **RL-02.S7a.** Not engaged (exempt development). Unchanged.

## X-07 conflict: Roads Act s.13(8)(e)(i) vs the X5 grouping ruling

Wave 2 recorded both: S2, S5, S9, S10, S11, S12 lines give LA-CE as road authority for charge points on
roads (Roads Act 1993 s.13(8)(e)(i)), while X-07.S3, S4 and S8 note that a charge point is an
electricity supply asset first and is owned and operated by charge point operators (CPOs).

Proposed consistent treatment: read both as true of different things.

1. The council role in X-07 is the road-authority function of enabling charge points on roads
   (siting, road works, permission, programme leadership and pilot applications). That is what the
   s.13(8)(e)(i) lines and the S3/S4 lines show (DoT funds, LA-CE applies and leads). It does not make the
   council the owner or operator of the charge-point asset.
2. Ownership and operation by a CPO is not a council line. A CPO is a third party (TP). Under B14 a TP
   could be A only for a TP-delivered variant under a permission or licence. No source for such a
   variant is registered, so none is proposed.
3. The reopened X-07.S1 and S15 lines are national and funder lines (DoT, as X-17), so they do not
   depend on who owns the asset and do not conflict with either reading.
4. Suggested wording for public_note on the X-07 lines: "Council role is as road authority and
   programme lead; the charge point asset is owned and operated by a charge point operator." Needs
   a ruling, since it adds a note to ruled rows.
5. X-07.S8 stays UNVERIFIED because it is exactly where the two readings diverge (acquisition for a
   road-authority asset vs a CPO supply connection).

## Questions for Dave

1. X-07.S1: accept DoT R=A on W3S-06 alone, or first register the National EV Charging Infrastructure
   Strategy 2026-2028 and the Regional and Local EV Charging Network Plan?
2. X-07.S15: accept A=DoT without a source naming the verifier, or keep UNVERIFIED?
3. RL-02.S1: accept the NTA GDA strategy (S56, s.12) as the policy owner, or hold until the strategy
   is read for rapid transit content?
4. Approve the X-07 treatment and note wording above?

## Confidence

Moderate on RL-02.S15 and X-07.S1; low to moderate on X-07.S15 and RL-02.S1; high that X-07.S5G, S6, S8
and RL-02.S7a stay UNVERIFIED.

## Ruling (Dave, 2026-11-29)

- ASSIGNED with the lines proposed above: X-07.S1, RL-02.S1, RL-02.S15. Evidence level `source`.
  RL-02.S1 cites DTA Act 2008 s.12, registered as REO-01
  (https://revisedacts.lawreform.ie/eli/2008/act/15/section/12/revised/en/html), plus S56, W3S-04, W3S-03.
- Stay UNVERIFIED, unchanged: X-07.S15 (missing: no source says who monitors the EV charging pilots),
  X-07.S5G, X-07.S6, X-07.S8, RL-02.S7a.
- `coverage_resolutions.csv`: the three assigned rows replaced their UNVERIFIED rows; the old rationale is kept as
  "Previously UNVERIFIED (Wave 1)". The X-07 public_note wording (question 4) was not ruled and is not applied.
- Assessed rows 365 -> 368 of 613; assessed lines 408 -> 411; not assessed 248 -> 245.
