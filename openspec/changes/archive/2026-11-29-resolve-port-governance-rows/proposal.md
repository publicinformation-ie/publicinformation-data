# Proposal

## Why

The largest open theme in the transport RACI matrix was "council as harbour authority or pier owner
not sourced": 35 rows across four activities, left `unverified` because no source placed a Meath pier
or harbour with the council. A second port problem sat behind it: the 15 commercial-port rows named
the Department of Transport as a *representative* Accountable body on a note that said "Meath has no
commercial port and no port company".

Research supplied on 29 November 2026 establishes that the premise was wrong on both counts. The
statutory harbour limits under the Harbours Act 1996 run along the Meath coast to the southern limit
of Bettystown and the Mornington high water mark, and they belong to Drogheda Port Company — whose
shares vested in Louth County Council in 2017 but which was never dissolved. The company's registered
office is in Meath, and the proposed Bremore port is in the county. The council's own instrument is
its Foreshore Bye-Laws, not a harbour.

## What Changes

- Re-line the 15 `WT-01` rows: Drogheda Port Company becomes Accountable for planning, design,
  construction, operation, maintenance and monitoring; the Department of Transport keeps the policy
  stage; the Maritime Area Regulatory Authority joins the consulted parties for marine licensing.
- Rule `WT-02` and `WT-03` (30 rows) as no-role findings naming Drogheda Port Company, on the
  statutory harbour limits.
- Assign `WT-04.S3` to Waterways Ireland, matching its five ruled sibling rows.
- Assign `WT-05` (4 rows) from the Foreshore Bye-Laws: the elected members make the bye-laws
  (reserved), the executive operates and enforces them.
- Add two bodies to the party vocabulary, each linked to its `public-bodies` entry: `DPC` and `MARA`.
- Add seven sources and record the rulings, the provision index entries and the corrected open-items
  list.
- Publish a new minor version `0.3.0` (two new parties), keeping `v0.2.0` and `v0.1.0` frozen.

### Non-goals

- No new activities or stages, and no change to role semantics or evidence levels.
- No resolution of the remaining 127 unverified rows.
- No correction of the public-bodies dataset. `DPC` and `MARA` are used as published.
- No change to the analysis jurisdiction, which stays Meath County Council.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport-raci-dataset`: the published version moves from `0.2.0` to `0.3.0`, with `v0.2.0`
  retained as a frozen earlier release, and the coverage examples restated.
- `transport-raci-model`: the pinned counts are restated (613 rows, 486 assessed, 529 assessed
  lines), and the party-addition requirement gains the port example.

## Impact

- `reference/transport-raci/`: `parties.csv`, `sources.csv`, `assignments.csv`,
  `assignment_roles.csv`, `assignment_sources.csv`, `coverage_resolutions.csv`,
  `provision_index.csv`, `coverage_open_items.md`, and a new `coverage_research_ports.md`.
- `scripts/build_transport_raci.py` (`VERSION`, `VERSION_DIR`, released-version list),
  `public/catalog/dataset-transport-raci.ttl`, `public/CHANGELOG.md`.
- `tests/test_transport_raci_{master,dataset,migration,vocabularies}.py`.
- Published data: `public/latest/transport-raci/`, `public/v0.3.0/transport-raci/`, the party
  vocabulary and its namespace document.
