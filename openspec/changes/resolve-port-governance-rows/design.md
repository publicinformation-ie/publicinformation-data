# Design

## Context

The matrix publishes 613 activity × stage rows for Meath County Council. After the external-bodies
wave, 451 rows were assessed and 162 were not. Of the 162, the largest single theme was harbour and
pier ownership (35 rows) and the commercial-port rows carried representative-body lines.

The previous change left an open question: "whether the stale port-company entries in the
public-bodies dataset (Drogheda Port Company was dissolved into Louth County Council in 2017) should
be corrected." That premise is wrong. The Harbours Act 2015 and S.I. No. 424/2017 transferred the
*shares* to Louth County Council on 2 October 2017; the company kept its legal identity and its
statutory objects under s.11 of the Harbours Act 1996. Nothing in the public-bodies dataset needed
correcting, and the company's URI was already there to link to.

## Goals / Non-Goals

**Goals**

- Close the harbour and pier theme with evidence, not with an absence.
- Correct the commercial-port rows so the party that actually develops the port is named.
- Keep every row answerable and keep the council's real role visible where it has one.

**Non-Goals**

- Not resolving the other 127 unverified rows.
- Not changing the analysis jurisdiction or the party vocabulary's shape.

## Decisions

### 1. The statutory harbour limits decide the harbour rows

`WT-02` and `WT-03` ask whether the council owns or operates a pier or harbour. The answer is a
no-role finding, and the evidence is the harbour itself: Part I of the Third Schedule to the
Harbours Act 1996, as substituted by s.9 of the Harbours (Amendment) Act 2009, defines the Drogheda
Port Company limits as running to the southern limit of the townland of Bettystown and along the high
water mark of Mornington. Both are in County Meath. The council's Foreshore Bye-Laws say the same
thing in their own words, preserving "the lawful operation by Drogheda Port Company of its Statutory
functions".

This is stronger than the airport precedent (`AT-01`), which rests on the absence of an airport in
Meath. Here a statute places the coast inside another body's jurisdiction. The evidence level is
therefore `statute`, not `source`, and the note names the mechanism rather than asserting a negative.

### 2. The council's instrument is the bye-laws, and it belongs in `WT-05`

The council does hold a coastal role, but it is the beach, foreshore and estuary regime, not a
harbour authority. `WT-05` ("administer local harbour and marine asset arrangements") is the only
activity that holds it, and the instrument supports each stage: the members make the bye-laws by
resolution (S13a, reserved), the executive manages and enforces them (S11, S14), and the Beach
Management Plan supplies the monitoring (S15).

This reverses the Wave 3 finding at `WT-05.S13a` that "beach and foreshore bye-laws are not harbour
arrangements". The instrument's title is *Bye-Laws Governing Beaches, Foreshore, Estuaries and
Harbours*, it defines the harbour limits, it regulates harbour works and it preserves the port
company's functions. The earlier ruling rested on a summary of the bye-laws rather than the
instrument.

### 3. `WT-01` names the developer, not a representative

The representative-body treatment was invented for activities the council cannot engage. Port
development is not one of them: a port company exists, its registered office is in the county, its
harbour limits cover the county's coast, and the proposed Bremore port is in the county.

The commercial-port rows therefore move from "Department of Transport as representative" to a
concrete allocation of stages. The Department keeps S1 (policy under National Ports Policy 2013) and
consultation elsewhere; the company holds S2-S6, S8-S12 and S15; An Coimisiún Pleanála holds S7c as
the application forum; MARA is consulted for marine licensing.

`S7c` is recorded as `source`, not `statute`, because no port application has been made. The
applicant states that applications will go to local authorities, MARA and An Bord Pleanála, and
MARA's register records only a determined site-investigation licence. Asserting the consent route as
law would be a guess.

### 4. Both bodies already exist, so both are linked, not invented

`DPC` and `MARA` are entries in `public/latest/public-bodies/public-bodies.csv` with stable URIs.
The change adds them as `body` parties with those links, as the party requirement already demands.

### 5. Minor version bump, both earlier releases frozen

Two new parties make this additive: `0.3.0`. The generator writes `latest/` and `v0.3.0/`; `v0.2.0/`
and `v0.1.0/` stay untouched.

## Risks / Trade-offs

- **A no-role finding can hide a real pier.** Mitigation: the note states the mechanism (whose
  harbour limits apply) rather than only asserting that the council owns nothing, and the council's
  own coastal role is published in `WT-05` rather than dropped.
- **Naming a company as Accountable on a council-scoped dataset.** Mitigation: the reader-facing flag
  `no_local_authority_role` records that no council organ holds a role, and the public note says so.
- **`S7c` may be decided by the council rather than An Coimisiún Pleanála.** Mitigation: recorded as
  `source` with the applicant's own statement, and the note names both the forum and the consultation
  role. A later ruling can move it when an application is made.

## Migration Plan

1. Add the parties and sources; validate.
2. Write the rulings, apply them, rebuild, restate the pinned counts.
3. Bump the version, add the changelog entry, rebuild both folders.
4. Review the published diff, then merge.

## Open Questions

None. The prior change's port open question is closed by this one.
