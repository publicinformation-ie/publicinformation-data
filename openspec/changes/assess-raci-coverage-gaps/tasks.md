# Tasks

## 1. Gap register and research scaffolding

- [x] 1.1 Generate `reference/transport-raci/coverage_gaps.csv` from published `rows.csv` and verify it lists exactly 429 rows across 66 activities, including 317 rows in 37 wholly-unassessed activities.
- [x] 1.2 Create empty `coverage_resolutions.csv` and `provision_index.csv` with the agreed headers and verify both parse as CSV with zero data rows.
- [x] 1.3 Document the bounded read set in `reference/transport-raci/coverage_research_README.md` and verify that every named input is `rows.csv`, a register or the generated reading view.

## 2. Wave 0 — activity triage

- [x] 2.1 Classify all 66 gap-bearing activities as `in-scope`, `no-council-role` or `mixed` with a cited provision per class in `coverage_wave0_triage.md`, and verify every activity has exactly one class and every no-role class carries a source ID.
- [x] 2.2 Draft the triage rulings into `coverage_resolutions.csv` and verify that no master or published file changes until a ruling records the ruler, date and rationale.
- [x] 2.3 Apply the ruled triage to the master, run `build_transport_raci.py --check` then write, and verify `rows.csv` coverage matches the master and the RACI test suite passes.

## 3. Wave 1 — generic lifecycle stages

- [x] 3.1 Research S15, S1, S2, S9, S10, S11 and S12 by provision for in-scope activities and record provision-to-rows mappings in `provision_index.csv`; verify every gap row in those stages appears exactly once.
- [x] 3.2 Draft the Wave 1 research log with evidence level, confidence label and source IDs, and verify each row group has either a source ID or an explicit `UNVERIFIED` note naming the missing evidence.
- [x] 3.3 Obtain the rulings, apply them, regenerate, restate the pinned row and line counts, and verify `rows.csv`, the README coverage figures and the tests agree.

## 4. Wave 2 — consent and statutory stages

- [x] 4.1 Research S5, S5G, S6, S7a, S7b, S7c and S8 statute-first, reusing registered sources, and verify each row group cites a provision or is marked `UNVERIFIED`.
- [x] 4.2 Update `provision_index.csv` and draft the Wave 2 research log, verifying that no indexed row has ceased to be a gap.
- [x] 4.3 Obtain the rulings, apply them, regenerate, restate the pinned counts and verify the RACI test suite passes.

## 5. Wave 3 — residual rows

- [x] 5.1 Research the remaining gaps in S3, S4, S13a, S13b and S14 plus one-off rows, and verify every remaining gap has an outcome of `ASSIGNED`, `NO_ROLE`, `UNVERIFIED` or `ERROR`.
- [x] 5.2 Add any new sources to `sources.csv` and draft the final research log, verifying each new source has a citation and URL and is referenced by at least one row group. (Drafted as W3S-01 to W3S-16 in `coverage_research_wave3.md`; the `sources.csv` write happens at the ruling, task 5.3.)
- [x] 5.3 Obtain the rulings, apply them, regenerate, and verify the RACI test suite and `build_transport_raci.py --check` both pass.

## 6. Integration review

- [x] 6.1 Verify all 429 original gap rows have a recorded outcome and that published coverage equals the master count, then list every `ERROR` and `UNVERIFIED` row for human review.
- [x] 6.2 Review the regenerated `public/` diff and error counts and verify no generated file was edited by hand.

## Workflow follow-up

- Trigger the Pages deploy only after the regenerated `public/` diff has been reviewed.
- Archive the change once all waves are ruled, regenerated and tested.
