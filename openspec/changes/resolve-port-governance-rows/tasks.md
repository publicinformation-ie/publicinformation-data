# Tasks

## 1. Sources and parties

- [x] 1.1 Add `W7S-01` to `W7S-07` to `reference/transport-raci/sources.csv`, each with a citation and URL, covering the share transfer, the substituted harbour limits, the Foreshore Bye-Laws, the Beach Management Plan, the Bremore project page, MARA application MUL240011 and National Ports Policy 2013.
- [x] 1.2 Add `DPC` (Drogheda Port Company) and `MARA` (Maritime Area Regulatory Authority) to `parties.csv` as `body` parties with their `public-bodies` URIs, and verify validation resolves both.

## 2. Rule and apply the port rows

- [x] 2.1 Draft `reference/transport-raci/coverage_research_ports.md`: what the research establishes, what it does not, the correction to the Wave 3 ruling, the party and source tables, and a proposed ruling for each of the 50 rows.
- [x] 2.2 Check the draft: every one of the 35 open rows appears once, every party and source id exists, every line has exactly one Accountable party and none is a category, and each line matches or explains its departure from a published sibling.
- [x] 2.3 Obtain the ruling and record it in `coverage_resolutions.csv` with the ruler, date, evidence level, sources and rationale.
- [x] 2.4 Apply the ruling to `assignments.csv`, `assignment_roles.csv` and `assignment_sources.csv`; rebuild; verify `scripts/build_transport_raci.py --check` reports no drift and the RACI test suite passes.
- [x] 2.5 Append the wave 7 groups to `provision_index.csv` and restate `coverage_open_items.md` at 486 assessed and 127 not assessed.

## 3. Release version 0.3.0

- [x] 3.1 Bump `VERSION` to `0.3.0` and `VERSION_DIR` to `public/v0.3.0/transport-raci/`, list both earlier releases in the generated README, and point the catalogue download URLs at `0.3.0`.
- [x] 3.2 Add a `public/CHANGELOG.md` entry describing the two parties, the 35 closed rows and the re-lined commercial-port rows.
- [x] 3.3 Rebuild; confirm `latest/` and `v0.3.0/` are identical, `v0.2.0/` and `v0.1.0/` are unchanged, and the dataset, master, migration and vocabulary tests pass.
- [ ] 3.4 Review the published diff against the branch point, then merge to `main` and archive the change.
