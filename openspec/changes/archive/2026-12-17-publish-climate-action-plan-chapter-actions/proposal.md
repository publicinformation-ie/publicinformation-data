# Proposal

## Why

Analysts could not query CAP action IDs. The IDs sit in broken pipe tables. The bold "(Actions in bold appear in the Annex)" marker is lost. Printed forms vary (`IN/26/ 1`, `TR/24/17 TF`, `EL/23/10A`), and one ID can mean different actions in different editions (review #8, #9, #15; analysts 01–06, 11–18). They also asked to "re-extract missing Annex rows" for CAP25 and CAP24 (#7).

We measured each claim against the source PDFs (design.md, "Review claims checked"). In short:
- The CAP25 and CAP24 annexes are complete. Every reference their PDFs print is published (82 and 126). The "missing" rows (CAP25 AG/25/6–21 etc.; CAP24 TR/24/8, 10, 23, 26) are printed only in the **Plan's chapter tables**. Those chapter actions are in no dataset: 85 for CAP25, 109 for CAP24, and all 107 for CAP26/27.
- The round-2 note that EL/24/5 and IN/24/3 are "in chapters, not the Annex" is the other way round. Both are annex-only.
- The CAP25 annex's closing "image placeholders" are a blank page and the back cover.
- AD/25/1 does collide across editions. Worse, 6 of the 7 published automatic `carried_forward_to` edges join unrelated actions that share a reference (AD/25/1, AD/25/2, RE/24/1–3, RE/25/1).
- Deadlines: "Q 4 2024" is parsed as the whole year 2024. "Q1 and Q3" and "Q2 and Q4 Annually" are not parsed, and nothing marks them as recurring.
- EL/24/3 is due "Q3 2024" in the CAP24 annex but "Q2 2024" in the CAP25 annex reprint. Today that reprint is dropped, so the disagreement is invisible.

## What Changes

- Publish Plan chapter actions without duplicating annex actions. Each Plan names its annex as `action_anchor`, and only references the anchor does not declare publish under the Plan slug: CAP24 109, CAP25 85, CAP26/27 107 (the owner's WIP `cap-further-actions` parser, commit a76a55c2, extended).
- Keep plan rows that the annex already publishes, and legacy reprints, as **joined rows** that point to the existing identity. They carry the printing document's own text and timeline.
- `in_annex` comes from anchor membership, or else from a curated `annex_marker_font` (CAP26/27 bold: 103 true, 4 false). CAP25's marker is a cross-check that must give 0 disagreements. CAP24 has no marker.
- **ID grammar (#15):** the canonical `id` is the published identity. `(TF)`, bare `TF`, `(NR)`, `*` and `**` are flags. Spaces are removed. Attached and slashed sub-action letters are variants of each other only when the declaring edition publishes one form. Each lettered action stays distinct (CP/23/4, CP/23/4/A and CP/23/4/B are three actions).
- **Collisions (#15):** the same reference in two editions no longer creates lineage automatically. It creates a reference-family `shares_reference_with` edge, so every collision is listed (10 references). Lineage comes only from curation. LU/25/1 is curated now, with evidence.
- **Sector taxonomy (#15):** a curated `cap-sectors` vocabulary maps every edition's prefixes (22, including CAP23 `EN`, `CN`, `PD`) and section headings (for example the CAP24 "TR │Transport" box-drawing headings) to stable sector codes.
- **Deadlines (#9):** normalise spaced quarter codes. Add `recurring` for multi-quarter and annual schedules. Surface cross-edition due disagreements.
- **`actions.json` (#8)** in the bundle and loose, with the shared fields: `status`, `status_as_of`, `status_source_doc`, `original_due`, `stated_due`, `due_raw`, `recurring`, `sector`, `id_variants`, `in_annex`, `chapter_slug`, `replaces`, and others. `toc.json` gets `action_count` and `action_count_by_theme`.
- Actions dataset 3.4.0 (MINOR): new columns `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector`, `recurring`. Three new action sources. The corrected relationships and one corrected deadline are listed in the changelog.
- We never rewrite source wording. Term aliases are change `publish-plan-targets-and-glossary`.

## Capabilities

### New Capabilities

- `bundle-action-files`: per-bundle `actions.json`: its shape, joined rows, placement, due and status fields, `id_variants`, and `toc.json` counts.
- `cap-sector-taxonomy`: the curated `cap-sectors` vocabulary and how actions and headings resolve to a sector.

### Modified Capabilities

- `climate-action-plan-corpus`: Plans become action sources anchored on their annex. Annex marker declaration.
- `public-body-actions-dataset`: anchored identity, flags (`TF`, `NR`), same-reference handling, quarter normalisation and `recurring`, new columns, legacy reprints kept as joined rows.
- `document-bundles`: the bundle layout gains the optional `actions.json`.

## Impact

- Code: `cap_further_actions.py` (fonts, three-column header); `documents.py` and `extract_actions/process.py` (the `primary`-Plan source gate, `action_anchor`, `annex_marker_font`); `action_references.py` (slug years, flags, variants); `resolve_action_identity` (anchor, joined rows, `in_annex`, quarter codes); `extract_relationships` (`shares_reference_with`); new `cap_sectors.yml`; new step `build_action_files`; `publish_bundles`; `transform_public_body_actions.py`; vocabularies; `document-bundle-contract.md`.
- Data: dataset 3.4.0; `public/vocabularies/cap-sectors.csv`; `action-relationship.csv` gains a term; `actions.json` in 8 CAP bundles (it is not written for the held CAP23 Plan and annex).
- Consumers: web changes 6 and 7. Change `climate-action-plan-crosswalk-and-legacy-register` depends on this one. The web `action-deadlines` spec should accept the normalised quarter labels.
- Depends on the owner's WIP branch `feat/climate-action-plan-2026-2027` merging first.
