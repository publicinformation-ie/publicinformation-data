# Proposal

## Why

83 of the transport RACI matrix's unassessed rows were left `unverified` for one
reason: the body that owns the activity is not in the party vocabulary. Those
rows cover heavy railway infrastructure, railway services and freight terminals,
railway safety regulation, airport and airfield infrastructure, regional air
services, local aerodrome administration, commercial port infrastructure and
local water services. The bodies exist as published public bodies — Iarnród
Éireann, the Commission for Railway Regulation, the Irish Aviation Authority,
daa — but the matrix cannot name them, so the rows cannot be ruled.

The previous change (`assess-raci-coverage-gaps`) explicitly excluded the party
vocabulary from its scope. Closing these rows needs that vocabulary decision
made as its own change.

## What Changes

- Add the missing transport bodies to `reference/transport-raci/parties.csv` as
  `body` parties, each linked by `public_body_uri` to its entry in the published
  `public-bodies` dataset. Only bodies a ruled line names are added.
- Re-rule the 83 rows: where a body holds the statutory function, a concrete
  RACI line; for activities that are conditional on the council owning an
  airport, port or water service it does not have, a "no local authority role"
  line that still names the representative body, so every row keeps an
  Accountable party.
- Make the party list hand-extensible after the handoff migration: the
  migration test stops byte-comparing `parties.csv` and instead asserts that the
  handoff parties are preserved and that every body link resolves.
- Publish a new minor version `0.2.0` (the party list is part of the published
  vocabulary, so an addition is an additive change): a `v0.2.0` folder, the
  catalogue download links and the changelog. `v0.1.0` stays frozen as
  published.
- Regenerate the master tables, both published folders, the coverage figures and
  the pinned test counts; restate the open-items list.

### Non-goals

- No new activities or stages.
- No change to the RACI role semantics, the accountability rules, or the
  evidence-level vocabulary.
- No attempt to resolve the other 162 unverified rows (harbour ownership,
  unknown funders, CPO practice, and so on).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport-raci-model`: the party table becomes hand-extensible after the
  handoff migration, with the determinism requirement narrowed accordingly, and
  new bodies must link to the public-bodies dataset.
- `transport-raci-dataset`: the published version moves from `0.1.0` to `0.2.0`,
  with `v0.1.0` retained as a frozen earlier release.

## Impact

- `reference/transport-raci/parties.csv`, `coverage_resolutions.csv`,
  `provision_index.csv`, `coverage_gaps.csv`, `coverage_open_items.md` and a new
  research log.
- `scripts/build_transport_raci.py` (`VERSION`, `VERSION_DIR`, released-version
  list), `public/catalog/dataset-transport-raci.ttl`, `public/CHANGELOG.md`.
- `tests/test_transport_raci_{master,dataset,migration,vocabularies}.py`.
- Published data: `public/latest/transport-raci/`,
  `public/v0.2.0/transport-raci/`, the party vocabulary and the namespace
  document.
