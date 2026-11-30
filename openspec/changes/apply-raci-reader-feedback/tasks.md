# Tasks

## 1. Labels in the master

- [x] 1.1 Edit `reference/transport-raci/parties.csv` `plain_label`: drop a leading "the ", capitalise the first character, keep `daa` as is (council placeholder labels become "Chief Executive and executive of the council" and "Elected members of the council"). Verify: a script shows no plain label starting with "the " or a lowercase letter except `daa`.
- [x] 1.2 Edit `reference/transport-raci/evidence_levels.csv`: plain labels "Set by law", "Stated in official guidance or observed practice", "Assumed by default (…)", "Not yet confirmed"; register label `UNVERIFIED` → "Unverified". Update the `not-assessed` label in the build to "Not yet assessed". Verify: `uv run pytest tests/test_transport_raci_vocabularies.py` after updating its pinned labels.
- [x] 1.3 Fix `party_label` placeholder replacement in `scripts/build_transport_raci.py` for the new capitalised council labels, and update tests and `.claude/skills/transport-governance/` table examples that pin "the …" labels. Verify: `uv run pytest tests/test_transport_raci_*.py tests/test_transport_governance_skill.py` passes.

## 2. Columns and COFOG join

- [x] 2.1 In `dataset_tables`, add `grouping_id`, `cofog_code`, `cofog_label` (primary grouping, label from `public/vocabularies/cofog-1999.json`) to `rows.csv` and `raci-wide.csv`, move `row_id` first in `raci-wide.csv`, capitalise coverage values. Update the CSVW column docs and foreign keys. Verify: new tests for the `RT-02.S2` COFOG scenarios, the header order, and `Assessed` count 605 of 613.
- [x] 2.2 Add a test that every human-readable label in the published CSVs starts with a capital or digit (proper-name allowlist: `daa`) and that no party in an R/A/C/I cell starts with "the ". Verify: test passes.

## 3. Plain-English public notes

- [x] 3.1 Write `scripts/check_transport_raci_public_notes.py` (citation-token comparison against `public/v0.13.1/transport-raci/assignments.csv`) with a unit test covering a kept citation and a dropped one. Verify: `uv run pytest` on its test passes; running it on the unchanged master exits 0.
- [x] 3.2 Rewrite `assignments.public_note` in the master with the `simple-english` skill (Plain mode, Irish/British spelling, citations exact, no banned terms, no internal references), in batches via a Sonnet subagent. Verify: the check script exits 0, the build's non-public-reference check passes, and no note contains ";" or "—". Exception approved by the user: three notes keep a semicolon because their text is reviewed (`RT-13.S12~nta-delivered-busconnects`, `RT-37.S11~garda-run-event-closures-eg-slane-2026` in `public_text.csv`) or ruled (`X-18.S13b` in `corrections.csv`); see design decision 9.
- [x] 3.3 Present the `public_note` diff to the user for review and apply their corrections. Verify: user approval recorded in the session.

## 4. Release 0.14.0

- [x] 4.1 Set the version to `0.14.0`; update CHANGELOG (renamed labels, new column order, new columns, note rewrite), README, METHODOLOGY, llms.txt and the JSON Schema where they quote labels or columns. Verify: `uv run python scripts/build_transport_raci.py --check` passes after a build.
- [x] 4.2 Build. Verify: `latest/` matches `v0.14.0/` byte for byte, `v0.13.1/` and earlier are unchanged (`git status` shows no edits under them), and the full `uv run pytest tests/test_transport_raci_*.py` suite passes.

## Workflow follow-up

- Commit, then `/opsx:archive apply-raci-reader-feedback`.
- Record the 0.14.0 release in `reference/transport-raci/handoff_funder_followup.md`.
