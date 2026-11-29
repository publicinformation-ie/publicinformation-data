# Tasks

## 1. Extend the party vocabulary

- [x] 1.1 Add the bodies the rulings need to `reference/transport-raci/parties.csv` — `IE` (Iarnród Éireann), `CRR` (Commission for Railway Regulation), `IAA` (Irish Aviation Authority) and `daa` — each as `kind=body` with its `public-body_uri` from `public/latest/public-bodies/public-bodies.csv`, a plain label and a one-line description of its statutory function.
- [x] 1.2 Make `parties.csv` a hand-extended table: drop it from the migration test's byte compare and add assertions that every handoff party survives and every body URI resolves; confirm `uv run pytest tests/ -q -k transport_raci` passes and `scripts/build_transport_raci.py --check` reports no drift after the rebuild.

## 2. Rule and apply the 83 rows

- [x] 2.1 Draft the rulings for the nine activities (heavy railway infrastructure; railway services; railway freight interchanges; railway safety regulation; airport and airfield infrastructure; regional air services; local aerodrome administration; commercial port infrastructure; local water services), one concrete line or no-role finding per row group, each naming one Accountable body and stating whether it is the owner or a representative body. Write the research log and append the rows to `provision_index.csv`.
- [x] 2.2 Check the draft: every one of the 83 rows appears once, every party and source id exists, every line has exactly one Accountable party and none is a category, and each line matches or explains its departure from a published sibling at the same stage.
- [ ] 2.3 Obtain the ruler's decision on the draft.
- [x] 2.4 Apply the ruling: replace the 83 `unverified` resolutions, write the role lines and no-role findings, rebuild the master and published tables, restate the pinned counts and regenerate the gap register and open-items list; `--check` and the RACI tests pass.

## 3. Release version 0.2.0

- [x] 3.1 Bump `VERSION` to `0.2.0` and `VERSION_DIR` to `public/v0.2.0/transport-raci/`; list both releases in the generated README, point the catalogue download URLs at `0.2.0`, and add a `public/CHANGELOG.md` entry describing the party additions.
- [x] 3.2 Rebuild both folders; confirm `latest/` and `v0.2.0/` are identical, `v0.1.0/` is unchanged, and the dataset and vocabulary tests pass.
- [x] 3.3 Review the published diff against the branch point, then merge to `main` and archive the change.
