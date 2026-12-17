# Design

## Context

See proposal.md for motivation. Current state, checked on 2026-12-17:

- `latest/public-body-actions` is 3.3.0: 82 CAP25 annex actions, 126 CAP24, 445 CAP23 and 0 CAP26/27.
- The owner's WIP branch `feat/climate-action-plan-2026-2027` (commit a76a55c2) adds `table_format: cap-further-actions`, which reads the two-column `Action Number | Action` tables from PyMuPDF word geometry, carries tables across headerless pages, heals hyphenation and allows `IN/26/ 1`. It extracts 107 CAP26/27 rows and sets `policy_role: action-plan`. It does not record fonts, so the bold marker is lost. The owner has decided CAP26/27 returns to `policy_role: primary`; this change decouples action extraction from `policy_role` so that works.
- The CAP25 Plan prints the same `Action Number | Action` layout (22 header rows in `full.md`) under "Actions for 2025 (actions in bold appear in the Annex)".
- Bundles are built by `document_pipeline/publish_bundles` before the actions pipeline runs. The dataset is written by `scripts/transform_public_body_actions.py`, which runs last and already checks release invariants.

### Review claims checked against the source PDFs

A font probe of `steps/fetch_pdfs/pdfs/*.pdf` (PyMuPDF `get_text("dict")`) and a publication check found:

| Claim | Result |
|---|---|
| CAP25 annex "truncated" | **Complete.** 96 pages, 82 distinct `/25/` references matching the published 82. The "missing" AG/25/6–21 etc. are printed only in the Plan's chapter tables. |
| CAP24 annex "truncated" | **Complete.** Its PDF prints 126 references, all published. TR/24/8, 10, 23, 26 are printed only in the CAP24 Plan's chapter tables; the plan's 14 of 60 sector actions in the annex are joined rows. |
| Loss counts by source | CAP24 Plan 109 plan-only references, CAP25 Plan 85, CAP26/27 Plan 107. |
| EL/24/5 and IN/24/3 "in chapters, not Annex" | The other way round: both are annex-only. |
| CAP25 annex ends in "image placeholders" | A blank page and the back cover, not lost actions. |
| CAP24/25 printed IDs | CAP25 Plan 167 references: 82 `Lato-Heavy` = the 82 annex references, 85 `Lato-Semibold`. CAP26/27 107 references: 103 `Arial-BoldMT`, 4 `ArialMT` (`LU/26/1`, `TR/26/4`, `TR/26/5`, `TR/26/6`); `BE/26/12` is not printed. |
| Same-reference lineage | `AD/25/1` collides across editions; 6 of the 7 automatic `carried_forward_to` edges join unrelated actions sharing a reference (`AD/25/1`, `AD/25/2`, `RE/24/1–3`, `RE/25/1`). |
| Quarter deadlines | "Q 4 2024" is parsed as the whole year 2024; "Q1 and Q3" and "Q2 and Q4 Annually" are unparsed and unmarked as recurring. |
| Cross-edition due conflict | `EL/24/3` is due "Q3 2024" in the CAP24 annex and "Q2 2024" in the CAP25 annex reprint; the reprint is currently dropped. |

The review's claim that the CAP24 annex lost TR/24/8, 10, 23, 26 is therefore the same misreading as CAP25: those rows are Plan chapter actions, never annex rows. Task 1 records the PDF evidence before closing review #7.

## Goals / Non-Goals

**Goals:**
- One identity per action per edition; no duplicate of an annex action; Plan chapter actions published (CAP24 109, CAP25 85, CAP26/27 107).
- An explicit, tested `in_annex` value for every action, from anchor membership or the curated marker font.
- A canonical ID grammar, a stable sector taxonomy, normalised quarter deadlines, recurring flags and flags recorded apart from the ID.
- `actions.json` with queryable identity, dates, status, sector and geography.
- Respect existing data already corrected and eyeballed by the owner: no wrong automatic lineage edges.

**Non-Goals:**
- Lead body, support and timeline for CAP26/27 (not printed in the Plan).
- Merging a future CAP26/27 annex's columns into the Plan's actions. Its identity rule is fixed here.
- Curating chapter crosswalks, changelog or the legacy register (change `climate-action-plan-crosswalk-and-legacy-register`).
- Rewriting source wording: terminology drift is handled as data in change `publish-plan-targets-and-glossary`; ID spacing in prose is fixed by `repair-document-text-and-tables`.

## Decisions

### D1. Anchor identity: plan-only rows publish under the Plan slug

A Plan declares `action_anchor: <annex slug>`. `resolve_action_identity` loads the anchor's references first. A Plan row whose reference the anchor declares is not minted; it becomes a *joined row*, kept only for `actions.json`. The other rows publish as `climate-action-plan-<year>#<ref>`.

Alternatives rejected: publishing all 167 under the Plan with a `same_as` link (gives 82 actions two identities); publishing plan-only rows under the annex slug (the URI would point to a document that does not contain them); republishing under the Plan and retiring the annex identities (`Published identity is permanent`).

The same rule works in the other order: when the CAP26/27 annex is curated it declares `action_anchor: climate-action-plan-2026-2027`, so none of its rows mint new identities. `edition_year()` accepts `climate-action-plan-<year>` as well as `<start>-<end>` and three-digit/annex slugs.

### D2. `in_annex` source of truth

Order of precedence per action in `resolve_action_identity`:
1. The action's own document is an annex: `true`, `annex-document`.
2. A Plan with a published anchor: membership in the anchor, `annex-document`. If a marker is declared it is cross-checked; every mismatch is logged as `AnnexMembershipDisagreement`. CAP25 is expected to have 0.
3. A Plan without an anchor: the marker, `bold-marker`.
4. Anything else: null, `not-applicable`.

The marker is a curated font name (`annex_marker_font`), not a "bold" heuristic: CAP25 unmarked rows are semibold, so bold vs not-bold would mark all 167. The exact font name matches both PDFs. When the CAP26/27 annex lands, step 3 switches to step 2 automatically and disagreements are logged. No code change is needed.

### D3. Extending the WIP parser

In `cap_further_actions.py`, keep the line grouping and classification and add: record the font of the reference cell's spans as `columns["Reference Font"]` beside `columns["Action Number"]`. Fonts are compared in `resolve_action_identity` against `annex_marker_font`. The parser stays generic; the declaration lives in `documents.yml`.

Curation:
- CAP25 Plan: `table_format: cap-further-actions`, `action_anchor: climate-action-plan-2025-annex-of-actions`, `annex_marker_font: Lato-Heavy`, `expected_action_count: 85`.
- CAP24 Plan: `table_format: cap-further-actions`, `action_anchor: climate-action-plan-2024-annex-of-actions`, `expected_action_count: 109`. Verify its layout against the parser first; add a lane/row fixture for any differing header.
- CAP26/27: `policy_role: primary` (owner decision), `table_format: cap-further-actions`, `annex_marker_font: Arial-BoldMT`, `expected_action_count: 107`. It has no anchor until the annex is curated.

`extract_actions` (`process.py:576`) and `documents.py` today allow only `policy_role: action-plan` documents as sources. This change separates the ideas: a `primary` Plan is a source only when it declares `table_format` (explicit curated opt-in; nothing auto-detected). `policy_role` keeps one meaning: the document's place in the policy. Learning that CAP24 Plan probably uses the same layout? Next task checks; if it uses another format, a dedicated `action_table_layout` entry is added in the same change.

### D3b. ID grammar, flags and variants (`action_references.py`)

- Canonical `id`: `<SECTOR>/<YY>/<N>` with no internal spaces.
- Flags `(TF)`, bare `TF`, `(NR)`, `*`, `**` are stripped from the ID and recorded in `action_flags`; `action_reference_printed` keeps the printed form.
- Slashed/attached sub-action letters: `CP/23/4`, `CP/23/4/A` and `CP/23/4/B` stay three distinct actions; a printed single form makes attached and slashed spellings variants (`id_variants`).
- Duplicate references across editions keep plan-scoped `action_id`s, with every collision listed; no overwriting.

### D4. Sector taxonomy (`cap-sectors`)

A curated `cap_sectors.yml` vocabulary maps every edition's prefixes (22, including CAP23 `EN`, `CN`, `PD`) and section headings (for example the CAP24 "TR │Transport" box-drawing headings) to stable sector codes. Published as `public/vocabularies/cap-sectors.csv` and used by `actions.json` `sector`, `toc.json` `action_count_by_theme` and the web comparison. Unmapped prefixes/headings are logged; `sector` is null until mapped. The vocabulary is owned by change 4; nothing in the web hard-codes sector names.

### D5. Deadlines: quarter codes, recurring, disagreements

`stated_deadlines.py` and `resolve_action_identity` normalise spaced quarter codes (`Q 4 2024` → Q4 2024), parse multiple quarters (`Q1 and Q3`) into start/end, and set `recurring: true` for multi-quarter and annual schedules (`Q2 and Q4 Annually`). `original_due`/`stated_due`/`due_raw` expose the parsed and printed forms. When a reprint states a different due date for an existing action (for example CAP24 annex "Q3 2024" vs CAP25 annex reprint "Q2 2024" for `EL/24/3`), the reprint is kept as a joined row with its own stated date and the disagreement is listed in the release check output, never silently resolved. The web `action-deadlines` capability reads the normalised values.

### D6. Same-reference edges and curation

Rule-generated lineage from a shared printed reference is retired: the release publishes `shares_reference_with` reference-family edges so every collision is visible (10 references), and lineage (`replaces`) comes only from curated `action_relationships.yml`. The 7 existing automatic `carried_forward_to` edges are reviewed: the 6 unrelated collision joins are replaced, and the valid one (`LU/25/1`) is curated with evidence. Each correction is named in the dataset changelog. `replaces` in `actions.json` and the dataset lineage use the curated edges.

### D7. `actions.json` is built before packing, shipped in the bundle and loose

The web seed reads optional files from `bundle.tar.gz`, so `actions.json` must be in the archive. `toc.json` counts also need it at pack time. Run order changes:

1. Document pipeline up to `extract_annex_status`.
2. Actions pipeline (`resolve_action_identity`, `extract_relationships`, …).
3. New document step `build_action_files` before `publish_bundles`. It reads `resolve_action_identity/output.json`, `extract_relationships/output.json` and each document's `assemble_sections` metadata for `source_pages`/text, and writes one `actions.json` per document into its step directory.
4. `publish_bundles` packs `actions.json` into the tar, writes the loose copy, and fills `toc.json` `action_count` and `action_count_by_theme`.
5. `transform_public_body_actions.py` publishes the dataset and checks every published `actions.json` agrees with the release.

`resolve_action_identity` records a sha256 of the `extract_actions` output it read; `build_action_files` refuses a mismatch. The exact ordering mechanism (cross-pipeline `input_steps` or a split run in the deploy script) is settled in task 8.1 and does not change file contents.

Shape: `{doc_slug, contract_version, actions:[...]}` with fields `id`, `id_printed`, `id_variants`, `action_id`, `text`, `lead_body`, `support`, `timeline`, `chapter_slug`, `section_slug`, `source_page`, `in_annex`, `in_annex_source`, `sector`, `original_due`, `stated_due`, `due_raw`, `recurring`, `status`, `status_as_of`, `status_source_doc`, `replaces`. Field mapping: `text` is `action_text_clean` when present else `action_text`; `timeline` is `original_deadline_label`; `lead_body` is `lead`; latest status fields are the latest observation for the `action_id` (or null); joined rows use the annex identity and the Plan's printed text/chapter/page, with annex lead/support/timeline; `replaces` lists lineage predecessors only.

Alternative: loose files only written by the dataset publisher. Rejected: the web seed reads the archive, and `toc.json` counts would stay null.

### D8. Dataset versioning

New columns, new rows and the corrected deadline values make a MINOR release, 3.4.0. `latest` moves. CSVW, JSON Schema, JSON-LD context and the changelog are updated together. Empty `in_annex` is an empty CSV cell and JSON null. New columns: `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector`, `recurring`. New action sources: CAP25 Plan 85, CAP24 Plan 109, CAP26/27 107. The dataset README documents each new column and the corrected relationships and deadline. The web consumer (`src/lib/datasets/publicBodyActions.ts`) must accept unknown fields; task 9.6 checks this.

### D9. Contract: additive minor bump

`CONTRACT_VERSION` goes to the next minor (3.2.0 if this lands first). The contract gets §2 (URLs for `actions.json`, loose section files), §4 (bundle interior, `actions.json` schema, new fields), and §8 (changelog and consumer migration note: accept the minor, ignore unknown files and fields). Several data changes bump the same version; the last to archive restates the union of the file lists (`toc.json`, `actions.json`, `crosswalk.json`, `changelog.json`, `action-register.json`, `targets.json`, `glossary.json`, `term-aliases.json`, `coverage.json`) and the contract version they reach together.

## Risks / Trade-offs

- [The owner's WIP is unmerged and may change] → Tasks start by rebasing on the merged WIP. If `cap-further-actions` changes shape, only D3 changes.
- [Font names differ across reissued PDFs] → The declaration is per document and backed by evidence. An all-or-nothing match logs an error and gives null, never a guess.
- [CAP24 Plan parser layout differs] → Task 3 checks row count and header first; add a fixture or a separate layout if rows do not reach 109.
- [New plan-only actions have no progress observations] → Correct: progress reports cover annex actions only. Body pages show them with no status.
- [Plan and annex texts differ for joined rows] → Both are kept and the difference is logged, like `ActionTextMismatch`.
- [Plan-only actions have no lead body] → The Plan's tables have no Lead column, so `lead` is null. `public_body_id` is the Plan's publisher (DCEE, 1198), the same as every CAP annex row today.
- [Correcting automatic carried_forward edges] → The changelog lists each removed edge and its replacement; a release invariant checks no same-reference lineage remains.

## Migration Plan

1. Land after the WIP branch merges. Run the PDF claims check and record the analysis file.
2. Publish dataset 3.4.0. Keep 3.3.0 untouched. `latest` moves to 3.4.0.
3. Rebuild bundles with `build_action_files`; publish the contract minor and loose files.
4. Rollback: point `latest` back to 3.3.0, and rebuild bundles without `build_action_files`. No identity published by 3.3.0 changes, so a rollback strands no citations; relationship changes remain listed in the changelog.
5. Spec merge: changes `track-pending-companion-documents`, `document-toc-and-section-titles`, `publish-climate-action-plan-chapter-actions`, `climate-action-plan-crosswalk-and-legacy-register`, `publish-document-coverage-manifest` and `publish-plan-targets-and-glossary` all modify "Bundle layout 3.1.0". The change that archives last restates the union of the file lists and the contract version.

## Open Questions

- Resolved by the owner: CAP 2026/2027 returns to `policy_role: primary` (D3), and cap-sector taxonomy and ID grammar are owned by this change.
- Whether plan-only actions should carry the lead body named in a chapter's prose. Deferred: prose attribution is unreliable, and the spec allows null.
- The owner will review the draft sector mapping and the six relationship corrections in the first corpus audit before release.
