# Coverage research: bounded read set

This README defines the working set for closing the 429 unassessed rows in the
transport RACI matrix. It is the input contract for the `raci-coverage-research`
workflow: research reads only the files in the first table, and writes only the
files in the second. Every ruling is human-gated; see below.

## Inputs — the bounded read set

Every named input below is either `rows.csv`, a register, or the generated
reading view. No other file is read to make a ruling.

| File | Kind | Used for |
|---|---|---|
| `public/latest/transport-raci/rows.csv` | `rows.csv` | The published coverage of every activity × stage row. Source of truth for which rows are gaps; `row_id` is the join key. |
| `public/latest/transport-raci/raci-wide.csv` | generated reading view | One line per assessed assignment, with the party names in `R`, `A`, `C` and `I`. Read instead of the nested JSON when an existing line is needed. |
| `reference/transport-raci/coverage_gaps.csv` | gap register | The derived list of rows published as `not assessed`, with activity and stage names, per-activity gap count and the wholly-unassessed flag. Regenerated after every wave. |
| `reference/transport-raci/provision_index.csv` | provision register | The cross-wave memory: which provision was researched, which source IDs it relies on and every `row_id` its ruling covers. |
| `reference/transport-raci/sources.csv` | source register | The committed sources already cited for a stage or activity family. Checked before any new external source is sought. |

## Excluded — never read for a ruling

These are published, derived or redundant artefacts. Loading them adds context
without adding evidence.

- The nested JSON (`transport-raci.json`).
- Combined exports and bundles built from the per-body or per-dataset tables.

## Outputs — written by the workflow, not read as inputs

| File | Written when |
|---|---|
| `reference/transport-raci/coverage_wave0_triage.md` | Wave 0, as a draft classification of every gap-bearing activity. |
| `reference/transport-raci/coverage_resolutions.csv` | After a human ruling, never before. One row per ruled key. |
| `reference/transport-raci/provision_index.csv` | Each wave, after research and before the ruling gate. |
| `reference/transport-raci/coverage_research_wave1.md`, `wave2.md`, `wave3.md`, `wave1_redraft.md`, `wave1_review.md`, `coverage_research_reopen.md`, `coverage_research_external_bodies.md`, `coverage_research_ports.md`, `coverage_research_siblings.md`, `coverage_research_bus_stops.md`, `coverage_research_competing.md` | One research log per wave or theme, with the draft recommendations and the rulings. |

The master tables under `reference/transport-raci/` and everything under
`public/` are regenerated from the master by `scripts/build_transport_raci.py`
after a ruling. They are never edited by hand.

## File contracts

`coverage_gaps.csv` (derived, regenerated each wave):

```
row_id,activity_id,activity_name,stage_id,stage_name,coverage,assessed_lines,activity_gap_count,activity_wholly_unassessed
```

- `activity_gap_count` — number of `not assessed` rows for the row's activity.
- `activity_wholly_unassessed` — `true` when the activity has no assessed row at all.

`coverage_resolutions.csv` (human-ruled; mirrors the columns of
`migration_resolutions.csv` so the two rulings sets stay comparable):

```
error_key,ruling,ruled_by,date,evidence_id,source_ids,rationale
```

- `error_key` — the `row_id` from `rows.csv`, extended with `|variant|role|party`
  where a ruling is narrower than the whole row.
- `ruled_by` — the human reviewer. A draft without a named reviewer is not a
  ruling and must not be applied.
- `date` — `YYYY-MM-DD`; `evidence_id` and `source_ids` — IDs from `sources.csv`.

`provision_index.csv` (one row per researched row group):

```
provision_id,provision,citation,source_ids,wave,stage_id,row_ids,ruling_key,evidence_level,note
```

- `row_ids` — semicolon-separated `row_id` values the ruling covers. Every gap
  row researched in a wave appears exactly once in this column.
- `ruling_key` — the matching `error_key` in `coverage_resolutions.csv`.
- `evidence_level` — one of the published `raci-evidence-level` notations.

## Regenerate the gap register after a wave

Run from the repository root. It reads only `rows.csv`, `activities.csv` and
`stages.csv`, and overwrites only `coverage_gaps.csv`.

```bash
python3 - <<'PY'
import csv, collections
rows = list(csv.DictReader(open('public/latest/transport-raci/rows.csv', newline='')))
acts = {a['activity_id']: a for a in csv.DictReader(open('reference/transport-raci/activities.csv', newline=''))}
stages = {s['stage_id']: s for s in csv.DictReader(open('reference/transport-raci/stages.csv', newline=''))}
gaps = [r for r in rows if r['coverage'] == 'not assessed']
per_activity = collections.Counter(r['activity'].rsplit('#', 1)[-1] for r in gaps)
assessed = {r['activity'].rsplit('#', 1)[-1] for r in rows if r['coverage'] == 'assessed'}
with open('reference/transport-raci/coverage_gaps.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['row_id','activity_id','activity_name','stage_id','stage_name','coverage','assessed_lines','activity_gap_count','activity_wholly_unassessed'], lineterminator='\n')
    w.writeheader()
    for r in gaps:
        a = r['activity'].rsplit('#', 1)[-1]
        s = r['stage'].rsplit('#', 1)[-1]
        w.writerow({'row_id': r['row_id'], 'activity_id': a,
                    'activity_name': acts[a]['public_name'] or acts[a]['name'],
                    'stage_id': s, 'stage_name': stages[s]['public_name'] or stages[s]['name'],
                    'coverage': r['coverage'], 'assessed_lines': r['assessed_lines'],
                    'activity_gap_count': per_activity[a],
                    'activity_wholly_unassessed': str(a not in assessed).lower()})
PY
```

## Verify the register

The initial register is pinned at 429 rows across 66 activities, of which 317
rows sit in 37 wholly-unassessed activities and 112 rows in 29 partly-assessed
activities.

```bash
python3 - <<'PY'
import csv
reg = list(csv.DictReader(open('reference/transport-raci/coverage_gaps.csv', newline='')))
per = {r['activity_id']: int(r['activity_gap_count']) for r in reg}
wholly = {r['activity_id'] for r in reg if r['activity_wholly_unassessed'] == 'true'}
rows = list(csv.DictReader(open('public/latest/transport-raci/rows.csv', newline='')))
assert {r['row_id'] for r in reg} == {r['row_id'] for r in rows if r['coverage'] == 'not assessed'}
assert len(reg) == 429 and len(per) == 66
assert len(wholly) == 37 and sum(per[a] for a in wholly) == 317
assert sum(per[a] for a in set(per) - wholly) == 112
print('gap register matches the published rows')
PY
```

## Human ruling gate

Research produces drafts only. A row enters the master and the published data
only when `coverage_resolutions.csv` records a ruling with `ruled_by`, `date`
and a rationale. Waves are sequenced: triage, generic lifecycle, consent and
statutory, then residual. A wave does not start until the previous wave's
rulings are committed, and the gap register is regenerated from the updated
`rows.csv` at that point.

Every researched row ends as `ASSIGNED`, `NO_ROLE`, `UNVERIFIED` or `ERROR`.
`UNVERIFIED` names the missing evidence; `ERROR` records the row, provision,
field and reason. No value is guessed, nulled or rewritten to make it fit.
