# Proposal

## Why

The first public review of transport-raci 0.13.1 on the web found that `raci-wide.csv` is hard to sort and filter. The CSV has no COFOG code. Party cells start with "the". The same term appears in different cases in different columns. The public notes are terse legal shorthand. This change fixes these points in release 0.14.0.

## What Changes

- **BREAKING** `raci-wide.csv` and `rows.csv` gain three columns: `grouping_id`, `cofog_code` and `cofog_label`. The values come from the activity's primary grouping. The label is joined at build time from `public/vocabularies/cofog-1999.json`. The master still stores codes only.
- **BREAKING** `row_id` becomes the first column of `raci-wide.csv`. `assignment_id` stays, because it is the unique key: 184 of 655 assignments split a row by variant or council.
- **BREAKING** Party plain labels lose their leading "the" and start with a capital letter: "Department of Transport", "Elected members of Meath County Council", "Gardaí", "Third parties". Proper names keep their own casing (`daa`).
- **BREAKING** Every human-readable label in the published files starts with a capital letter. This covers evidence plain labels ("Set by law", "Not yet confirmed"), the evidence register label `UNVERIFIED` (now "Unverified") and the coverage values in `rows.csv` ("Assessed", "Not assessed"). IDs and URIs stay lowercase (`statute`, `…/raci-evidence-level#statute`).
- Assignment public notes are rewritten in plain English with the `simple-english` skill (Plain mode). Every legal citation, section number, date and figure stays exactly as written. Spelling stays Irish/British. A check script fails the build step if a citation token from the old note is missing from the new one.
- Version goes to `0.14.0`. `v0.13.1/` stays frozen.

Not changed, after review with the user:
- Activity names stay as they are. COFOG has no terms below class level (`04.5.1` Road transport), so the COFOG columns give the alignment instead.
- Rows with more than one R are not split. Each row already has at most one A, which is the RACI rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport-raci-dataset`: the wide view adds COFOG columns and puts `row_id` first; `rows.csv` adds COFOG columns and capitalised coverage values; public notes are in plain English with citations preserved; the current version is `0.14.0`.
- `transport-raci-vocabularies`: party and evidence plain labels have no leading article and start with a capital letter.

## Impact

- `reference/transport-raci/parties.csv`, `evidence_levels.csv`, `assignments.csv` (`public_note`): master data edits.
- `scripts/build_transport_raci.py`: column order, COFOG join, coverage labels, version.
- New `scripts/check_transport_raci_public_notes.py`: compares citation tokens between the 0.13.1 notes and the new notes.
- `public/latest/transport-raci/`, new `public/v0.14.0/transport-raci/`, vocabularies, catalogue, CHANGELOG, README, METHODOLOGY, llms.txt, JSON Schema if it names labels.
- Tests that pin labels or columns: `tests/test_transport_raci_*.py`, `tests/test_transport_governance_skill.py`.
- `.claude/skills/transport-governance/`: examples that quote "the …" party labels in table form.
- Consumers of 0.13.x who filter on exact label strings or column positions must update.
