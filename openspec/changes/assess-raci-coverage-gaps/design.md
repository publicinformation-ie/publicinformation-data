# Design

## Context

See `proposal.md` for motivation. The master under `reference/transport-raci/`
is the source of truth; `scripts/build_transport_raci.py` validates it and writes
both `public/latest/transport-raci/` and `public/v0.1.0/transport-raci/`.
`transport-raci.json` builds from the same master. Coverage is a derived view:
613 generated activity × stage rows, of which 184 are assessed across 224 lines.

The precedent for this work is `reference/transport-raci/gs_research.md`: 35
cells were researched as a single batch, recommendations were ruled by a human,
and the rulings were committed as data before regeneration. That pattern is kept.

Constraints: the fail-closed principle in the root `AGENTS.md`; the accountability
and validation rules in the `transport-raci-model` spec; no change to vocabulary
URIs or dataset schema.

## Goals / Non-Goals

**Goals:**

- Give each of the 429 gap rows a reviewable disposition without guessing.
- Minimise the number of independent research questions by batching on provisions
  and by scoping activities before rows.
- Keep the research context small enough to run many waves reliably.
- Keep human review as an explicit, auditable gate.

**Non-Goals:**

- Changing generator code, validation rules or published schema.
- Treating a "no council role" finding as equivalent to "not assessed".
- Re-opening the five GS cells left unresolved, or Dave's earlier rulings.
- Publishing automatically at the end of a wave.

## Decisions

### 1. Triage activities before researching rows

**Decision:** Wave 0 classifies all 66 gap-bearing activities as in-scope,
no-council-role or mixed, then later waves operate only on in-scope rows.

**Rationale:** 317 of the 429 gaps sit in 37 wholly-unassessed activities, mostly
rail, aviation, ports and water transport. Their likely outcome is a finding that
Meath County Council has no role, not 15 separate role assignments. Scoping once
per activity removes most of the work.

**Alternative rejected:** Research every gap row independently. It would multiply
the same "does a council act here?" question across whole lifecycles and produce
inconsistent rulings.

### 2. Batch on provisions, not on rows

**Decision:** A research round targets one statutory section, guidance document
or documented default. A committed provision index records every row the ruling
covers, and one recommendation is drafted for the group.

**Rationale:** The GS research resolved 35 cells with roughly six provisions; a
single provision often covers 7–8 rows. Batching also keeps the research log
short and consistent.

**Alternative rejected:** One research note per row. High context cost, repeated
citations, and no mechanism to propagate a ruling consistently.

### 3. Separate research rulings from handoff rulings

**Decision:** New rulings go in `coverage_resolutions.csv`, not
`migration_resolutions.csv`. Both use the same columns: key, ruling, ruler, date,
evidence, sources, rationale.

**Rationale:** Handoff resolutions describe ambiguities in the original source
material; coverage rulings describe new research findings. Keeping them separate
preserves provenance and avoids a stale-key failure in the one-off migration.

**Alternative rejected:** Extending `migration_resolutions.csv`. It would mix two
provenances and make the migration's stale-key check misleading.

### 4. Four explicit outcome codes

**Decision:** Every researched row ends as `ASSIGNED`, `NO_ROLE`, `UNVERIFIED` or
`ERROR`. `UNVERIFIED` requires a note naming the missing evidence; `ERROR` is
unmapped data awaiting a human.

**Rationale:** This makes the fail-closed rule operational and keeps "not assessed"
distinct from "assessed as no role".

**Alternative rejected:** Leaving difficult rows blank. That hides the gap and
invites a later researcher to assume an answer.

### 5. Bounded read set

**Decision:** Research reads `rows.csv`, the gap register, the provision index and
the generated reading view. It does not load `transport-raci.json` (871 KB) or
combined exports.

**Rationale:** Those files are large, derived and redundant for a ruling. Reading
them would consume context without adding evidence.

**Alternative rejected:** Reading the nested JSON as the working copy. It is a
published artefact, not a source, and is regenerated from the master.

### 6. Content change, not a schema version bump

**Decision:** Adding assessed rows updates `dct:modified` only. `owl:versionInfo`
stays `0.1.0`.

**Rationale:** No field, type or vocabulary changes; this is a data refresh under
the repository's dataset-version rule.

## Risks / Trade-offs

- **Over-broad `NO_ROLE` finding** → Each finding must cite evidence and pass a
  human ruling; absence of a council role in a source is never inferred from
  absence of a mention.
- **Non-binding guidance used too strongly** → Record the confidence label and
  evidence level `source`; the human ruling decides whether it is enough.
- **Source unreachable in a session** → Log it in the research log's unreachable
  sources section and leave the cell `UNVERIFIED`; never rely on an unchecked
  excerpt.
- **Stale provision index** → Regenerate the index each wave and fail when an
  indexed row is no longer a gap.
- **Pinned test counts churn** → Restate the pinned counts only after a wave's
  rulings are applied, in the same commit as the regenerated outputs.
- **Context growth across waves** → Keep one research log per wave rather than a
  single growing document; the provision index is the cross-wave memory.

## Migration Plan

1. Generate the gap register from the current `rows.csv` and commit it.
2. Run Wave 0 (activity triage); commit `coverage_resolutions.csv` rulings.
3. For each later wave: regenerate the gap register, research by provision,
   draft the wave log, obtain rulings, apply rulings to master tables.
4. Add any new sources to `sources.csv` and any reviewed prose to
   `public_text.csv` / `corrections.csv` as required.
5. Run the generator, review the diff and error counts, restate pinned test
   counts, and run the RACI test suite plus `--check`.
6. Publish only after the diff is reviewed; a wave is independently revertible
   by reverting its master inputs and rebuilding.

## Open Questions

- Should the HSE be added as a party for X-18 event licensing (GS research Q6)?
  Deferrable; affects one row group, not the workflow.
- Should the five GS cells left unresolved be re-opened? Deferrable; they are
  outside the 429 gap rows.
- Is `default-s149-4` acceptable as the sole evidence for a published `R` on
  generic lifecycle stages? The evidence bar is settled for this change, but
  per-stage acceptance is a reviewer decision at each wave gate.
