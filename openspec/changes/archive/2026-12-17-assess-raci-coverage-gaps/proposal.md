# Proposal

## Why

The transport RACI matrix has 613 activity × stage rows, but only 184 are
assessed (224 assignment lines); 429 are published as `not assessed`. The gaps
are not evenly spread: 317 sit in 37 wholly-unassessed activities and many of
the rest sit in a few cross-cutting stages. A row-by-row research effort would
be slow, expensive and likely to produce inconsistent rulings. A provision-first
workflow, with human rulings and fail-closed outcomes, closes the gap without
guessing.

## What Changes

- Add a repeatable research workflow that triages all 66 gap-bearing activities
  into in-scope, no-council-role and mixed before researching any row, then
  works wave by wave: generic lifecycle stages, consent and statutory stages,
  then residual rows.
- Research by **provision**, not by row. Each legal provision or guidance
  document produces one ruling template that propagates to every matching row.
  The GS-cell research showed the leverage: ~6 provisions resolved 35 cells.
- Record research as committed, reviewable data: a gap register, a
  provision-to-rows index, a research log (row group, recommendation, evidence,
  provision, source IDs) and a rulings file.
- Require fail-closed cell outcomes: an evidenced line; a "no local authority
  role" finding with evidence; an `unverified` line with an explicit note saying
  what is missing; or an error logged for human review. No guessed values, no
  silently nulled or rewritten fields.
- Gate every ruling on human review before publication, following the GS-cell
  precedent (draft recommendations, Dave rules, then regenerate).
- Regenerate the master tables and both published dataset folders, restate the
  coverage figures, and update the pinned test constants.
- Keep research context bounded: work from `rows.csv`, the gap register and the
  provision index. Never load the nested JSON or combined exports into the
  research context.

### Non-goals

- No change to the stage, activity, party or evidence-level vocabularies.
- No change to the RACI model's validation or accountability rules.
- No claim that an unassessed row means "nobody" has a role.
- No automated publication without a human ruling.

## Capabilities

### New Capabilities

- `raci-coverage-research`: The repeatable workflow that turns unassessed
  activity × stage rows into reviewed, evidenced assignments or explicit
  "no council role" findings, with a human ruling gate and committed
  provenance.

### Modified Capabilities

- None. The model, dataset and vocabulary specs describe behaviour that does
  not change; only the data content and the pinned counts do.

## Impact

- `reference/transport-raci/`: new gap register, provision index, research log
  and rulings inputs; `sources.csv` gains sources cited by the research.
- `public/latest/transport-raci/` and `public/v0.1.0/transport-raci/`:
  regenerated; `rows.csv`, the README coverage figures and all derived views
  change.
- `tests/test_transport_raci_master.py`: pinned row, assessed-row and
  assessed-line counts must be restated after each wave.
- `scripts/build_transport_raci.py`: regeneration only; no generator change
  expected.
- Human time: one ruling gate per wave.
