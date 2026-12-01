# Design

## Context

See `proposal.md` — Why. The facts that shape the approach:

- `rows.csv` currently has `row_id, activity, grouping_id, cofog_code, cofog_label, stage, coverage, assessed_lines`; `raci-wide.csv` has `row_id, assignment_id, activity_id, activity, grouping_id, cofog_code, cofog_label, stage_id, …`.
- The master's `groupings.csv` already carries `l4_code` (from `feat/cofog-l4-vocabulary`), so the generator can read the notation rather than recompute it.
- `transport-raci.json` nests activities, and each activity carries a `groupings` array; each grouping currently has `grouping_id`, `name` and `primary`.
- `transport-raci.schema.json` forbids undeclared properties, so a new JSON field is a schema change.
- The dataset spec pins the column contents of both CSVs, the JSON schema contract and the current version. Its version text says `0.14.0` while `0.15.0` is published: the COFOG change bumped the release without a dataset delta. This change corrects it.

## Goals / Non-Goals

**Goals:**
- The level 4 notation and its label are readable in both CSVs and the nested JSON.
- One source of truth: the values come from the master, never recomputed in the generator.

**Non-Goals:**
- Changing `grouping_id`, `cofog_code` or `cofog_label`. The grouping ID stays the vocabulary join key and the COFOG class stays the official anchor.
- Adding the notation to the `transport-activity` vocabulary (its grouping terms already carry `l4_uri`; its CSV shape is fixed at four columns).
- Changing any assignment, role, evidence or source.

## Decisions

### 1. Add `l4_code` and `l4_label`, keep everything else

`grouping_id` is the join key to `transport-activity` and `activity_groupings`; replacing it with the notation would break that join and lose the RACI's own identifier. `cofog_code`/`cofog_label` are the official class, which the level 4 term extends. Three identifiers of increasing precision — grouping, class, level 4 term — is the honest shape.

*Rejected:* replacing `grouping_id` with the notation (breaks the vocabulary join); replacing `cofog_code` (hides the official anchor and contradicts the extension's own design, where a level 4 term is *related* to a class).

### 2. Two columns, inserted after `cofog_label`

A code alone is not readable (`04.5.1.1`), and a label alone cannot be joined to the vocabulary. The pair sits next to the COFOG pair so the four columns read as a hierarchy: `RT1 / 04.5.1 / Road transport / 04.5.1.1 / Road network infrastructure`.

Inserting rather than appending shifts every later column. That is breaking for positional CSV readers; the user confirmed there are no consumers yet, and it matches the 0.14.0 precedent of choosing readability over positional stability.

*Rejected:* appending at the end (keeps positions but separates the notation from the COFOG columns); a single combined `"04.5.1.1 Road network infrastructure"` column (unjoinable and unparseable).

### 3. `x-none` is published as the code for the unanchored grouping

`X7` has no COFOG anchor, so its term notation is the reserved `x-none`. The column documentation states that `x-none` means "no COFOG anchor" and is not a COFOG code. Leaving the cells empty would conflate "no anchor" with "missing value" and break the CSVW `required` flag.

*Rejected:* empty cells; omitting `X7` rows from the columns.

### 4. The level 4 term sits on the JSON grouping node

An activity can belong to more than one grouping (`X-04`, `X-07`, `X-12`), and the level 4 term belongs to the grouping, not the activity. The `cofog` array is activity-level and holds class codes, so mixing in a level 4 term there would misstate what those entries mean.

### 5. Schema: two fields on the closed `grouping` definition

`l4_code` is a required string; `l4_uri` is a required string with `format: uri`. The schema stays closed, so adding the properties is a schema-contract change and the dataset version moves.

### 6. Version `0.16.0`, and the spec's version pin is corrected

The release follows `0.15.0` and is additive in fields, positional in columns. The dataset spec's version text is replaced with `0.16.0`, which also removes the stale `0.14.0` claim.

### 7. The branch sits on `main` after the COFOG merge

`l4_code` arrived with PR #37 (`feat/cofog-l4-vocabulary`), which merged before this work began. The branch was re-pointed onto the merged `origin/main`, so its diff contains only this change.

## Risks / Trade-offs

- **Positional CSV breakage** → documented as **BREAKING** in the CHANGELOG; the user confirmed no consumers depend on positions.
- **`x-none` mistaken for a classification code** → described in the CSVW column description, the README and the methodology, and tested on the `X-06`/`X-17` lines.
- **Two identifiers for the same idea (`RT1` and `04.5.1.1`)** → each column says what it is, and the vocabulary already declares them `skos:exactMatch`.
- **A drifting version pin** → the dataset spec's version is a requirement; this change sets it to `0.16.0` and the release task checks it against `owl:versionInfo`.

## Migration Plan

Single branch on `main` after the COFOG merge: generator and schema → release `0.16.0` → documentation → tests. Rollback is `git revert` of the branch; nothing publishes until the `public/` diff is reviewed and merged.

## Open Questions

None that change the approach.
