# Design

## Context

See `proposal.md` — Why. The facts that shape the approach:

- The 31 groupings live in `reference/transport-raci/groupings.csv` with `grouping_id`, `name`, `cofog_class`, `cofog_status` (`confirmed` / `candidate` / empty) and `status` (`active` / `retired`).
- They anchor on eleven COFOG codes, not one: `04.5.1` ×9, `04.5.3` ×5, `04.5.2` ×4, `04.5.4` ×4, `04.5.5` ×2, and `03.1.0`, `04.3.5`, `05.3.0`, `06.2.0`, `06.4.0` ×1 each; `X7` has no anchor.
- 26 placements are `confirmed`, 4 are `candidate` (`X1` → `03.1.0`, `X3` → `06.2.0`, `X5` → `04.3.5`, `X6` → `09`), 1 has none (`X7`).
- `X6`'s anchor `09` is a **division**, not a class: the master's `cofog_class` field holds whatever code the register gave. This change re-anchors it (decision 3).
- The grouping URIs `ns/transport-activity#RT1` have been published since v0.1.0 and the vocabularies spec freezes URI shape for the vocabulary's lifetime.
- The official COFOG vocabulary is pinned to UNSD with a sha256, validated at exactly 10 / 69 / 109 terms, and the SPC schema enum is asserted equal to its notation set.

## Goals / Non-Goals

**Goals:**
- One published home for level 4 terms, generisable for other COFOG areas later without touching this one.
- Level 4 terms discoverable from both sides (COFOG → extension, extension → RACI grouping).
- No change to the official classification, its 188 terms, its URIs, the SPC enum, or any published assignment.

**Non-Goals:**
- Level 4 for the other 98 COFOG classes. Only transport-related anchors have content.
- Hand-written definitions per term. The CSV `description` is generated from the anchor and status; writing 31 scope notes is new analysis and a separate change.
- Resolving the four remaining `candidate` placements (`X1`, `X3`, `X5`, `X6`). They are re-anchored where the evidence allows (decision 3) but keep their status.

## Decisions

### 1. Subject-keyed name: `cofog-1999-x-transport`

The extension's content spans eleven anchors, so a class-keyed name would be false for 22 of the 31 terms. `x-451` (reading 451 as `04.5.1` with dots dropped) would either hold only `RT1`–`RT9` — forcing eleven vocabularies of one to nine terms each, eleven resolvers and eleven catalogue records — or lie about its contents.

The pattern `cofog-1999-x-<subject>` keeps the lineage in the name, scales to other areas (`cofog-1999-x-climate`, etc.), and leaves class-keying available for a genuinely single-class extension later.

*Rejected:* `cofog-1999-x-451` (scope mismatch); `cofog-l4-transport` (does not encode the extension family); `transport-cofog-l4` (loses the COFOG-first lineage that consumers search for).

**This is the one decision the user asked to record as reversible-by-ruling.** If class-keying is wanted instead, the name changes here before anything is minted; no URI exists until implementation.

### 2. Dotted codes for every class-anchored term

| Anchor | Level | Terms | Notations |
|---|---|---|---|
| `03.1.0` | class | X1 | `03.1.0.1` |
| `04.3.5` | class | X5 | `04.3.5.1` |
| `04.5.1` | class | RT1–RT9 | `04.5.1.1`–`04.5.1.9` |
| `04.5.2` | class | WT1–WT4 | `04.5.2.1`–`04.5.2.4` |
| `04.5.3` | class | RL1–RL5 | `04.5.3.1`–`04.5.3.5` |
| `04.5.4` | class | AT1–AT4 | `04.5.4.1`–`04.5.4.4` |
| `04.5.5` | class | OT1–OT2 | `04.5.5.1`–`04.5.5.2` |
| `05.3.0` | class | X2 | `05.3.0.1` |
| `06.2.0` | class | X3 | `06.2.0.1` |
| `06.4.0` | class | X4 | `06.4.0.1` |
| `09.6.0` | class | X6 | `09.6.0.1` |
| none | — | X7 | `x-none` |

30 dotted, 1 not. Four segments guarantee no collision with official codes (maximum three), and because every anchor is a class, the notation is always the anchor plus one segment.

The sequence within a class is the natural order of `grouping_id` (`RT1` … `RT9`), assigned once and stored.

*Rejected:* deriving the code at build time from file order (inserting a grouping would renumber permanent URIs); giving `X6` a synthetic class anchor such as `09.0.0` (invents a COFOG code); a non-dotted `x-09` for `X6` (permanent, so it could never become dotted when the anchor was eventually ruled); omitting `X7` until it is anchored (loses a term the RACI already publishes).

### 3. `X6` is re-anchored at class `09.6.0`

`X6` was anchored at division `09`, which cannot carry a dotted child without colliding with `09.1` (group, "Pre-primary and primary education"). The UNSD explanatory note for class `09.6.0` reads:

> Provision of subsidiary services to education; administration, inspection, operation or support of **transportation**, food, lodging, medical and dental care and related subsidiary services chiefly for students regardless of level.
> — [UNSD, COFOG 1999, code 09.6.0](https://unstats.un.org/unsd/classifications/Econ/Structure/Detail/EN/4/09_6_0)

`09.6.0 Subsidiary services to education` is therefore the evidenced class for a grouping whose members are student-facing facilities and services. `X6` moves from `09` to `09.6.0` and **keeps `candidate` status**: the note supports the anchor, but `X-10` delivers education about travel rather than transportation itself, so the grouping is not uniform enough for `confirmed`. Publishing it as `candidate` keeps today's `skos:related` link and only makes its target precise.

`activity_cofog.csv` follows the anchor: its `09` entries for `X-10`, `X-11` and `X-12` become `09.6.0`. The migration derives those rows from the grouping, so keeping the division-level code would stop the rerun reproducing the master, and a division code is not a second, coarser statement of the same placement — it is the same statement at less precision. The placement stays `candidate` in both tables.

*Rejected:* keeping `09` with a non-dotted code (decision 2); splitting `X6` into an education grouping and a facilities grouping, each with its own anchor (the correct eventual model, but it changes the RACI master and belongs in its own change); zero-padding a synthetic `09.0.0` (fabricates a class).

### 4. Store the code on the grouping, not in the vocabulary

`groupings.csv` gains `l4_code`. A build-time derivation would be re-derivable but not pinned, and the failure mode — a later grouping inserted mid-sequence — silently repoints published URIs. Storing also lets the validator check the code against the anchor before either vocabulary is written.

*Rejected:* a separate hand-authored `reference/cofog-l4/terms.csv` (a second copy of labels and anchors that can drift); deriving from `grouping_id` alone (breaks the anchor-prefix invariant that makes the code checkable).

### 5. A separate generator, sharing one pattern module

`scripts/build_cofog_l4_vocabulary.py`, following `build_cofog_vocabulary.py`: own `--check`, own DCAT record, own version, `stamp_if_changed` writes.

The extension namespace and term URI are a pure function of subject and notation, so `src/lib/cofog_l4.py` owns `extension_namespace(subject)` and `term_uri(code)`; both generators import it and cannot drift.

`build_transport_raci.py` gains only the `skos:exactMatch` triples, computed from the master — it does not read the extension's files, so the build order does not matter.

*Rejected:* a fifth vocabulary inside `build_transport_raci.py` (couples the extension's version to RACI releases and muddies the "four transport vocabularies" contract); a generator that reads the extension's published JSON as its source (circular).

### 6. Mutating `transport-activity` rides a RACI release

Adding `skos:exactMatch` to 31 published grouping terms changes a published vocabulary, so it ships with the next RACI version (`0.15.0`), a new `public/v0.15.0/transport-raci/` folder and a CHANGELOG entry. Older version folders stay frozen. The extension itself versions independently, starting `0.1.0`.

*Rejected:* publishing the exactMatch links only from the extension side (leaves users of the older vocabulary unable to find level 4).

### 7. Its own catalogue record, related from COFOG's

`public/catalog/dataset-cofog-1999-x-transport.ttl`, stating in plain words that the terms are project-defined analysis, not official COFOG, with provenance `dct:source` pointing at the RACI master. `dataset-cofog-1999.ttl` gains `dct:relation` to it.

*Rejected:* a distribution of `dataset-cofog-1999.ttl` (mixes UNSD-pinned official provenance with project-defined terms in one record); leaving it uncatalogued like the four transport vocabularies (it is a classification, not a transport axis, and needs to be findable).

### 8. Descriptions are generated, not written

The CSV `description` reads `Level 4 extension of COFOG 1999 class <code> (<label>), defined by PublicInformation.ie.` and, for a candidate placement, adds `Placement is a candidate.` For `X7` the anchor wording becomes `No COFOG anchor.` No scope note is invented per term.

## Risks / Trade-offs

- **Two URIs for one concept** (`transport-activity#RT1` and the extension's `04.5.1.1`) → mutual `skos:exactMatch` and a sentence in both READMEs saying which is authoritative for what: activity vocabulary for activities, extension for classification.
- **`X6`'s anchor is only as good as its weakest member.** `09.6.0` fits the student-facility activities and its note names transportation, but `X-10` is education *about* travel, not transportation itself → the placement stays `candidate`, the term is `skos:related`, and the per-activity overrides keep the division-level `09`. Splitting the grouping is the eventual fix (decision 3).
- **`candidate` placements publish four terms with no hierarchy parent** → they are `skos:related` and carry `candidate` in their description, matching how `transport-activity` already behaves.
- **Retired groupings become live terms** (`RL5`, `AT4`) → published with status `retired` and described as retired; nothing is hidden.
- **Re-anchoring changes published data.** `X6`'s link target moves from `cofog#09` to `cofog#09.6.0`, so `raci-wide.csv` and `rows.csv` show `09.6.0` for `X-10` and `X-11`, whose primary grouping is `X6`, and the activity-level COFOG links for `X-10`, `X-11` and `X-12` follow it. This rides the `0.15.0` release and is listed in the CHANGELOG as a content change.
- **A RACI release is coupled to the extension appearing** → the exactMatch change and the extension build can land in either order as long as both are in the same merge; a test asserts each side's link resolves.

## Migration Plan

Single branch, built in dependency order: re-anchor `X6` and record the ruling → `l4_code` column → validator → migration rerun (byte-identical) → RACI `0.15.0` with exactMatch → extension generator and first publication → documentation and catalogue → tests. Rollback is `git revert` of one commit group; nothing is deployed until the `public/` diff is reviewed and merged, and merged `public/` changes are what publish.

## Open Questions

- Whether to add a hand-written scope note per term later (deferred; does not change the shape).
- Which COFOG area gets the second extension (deferred; the pattern is fixed here).
