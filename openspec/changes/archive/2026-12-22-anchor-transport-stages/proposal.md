## Why

The `transport-stage` axis of the transport RACI refers to nothing outside the project. Its terms cannot be checked against a published structure, and readers who know other frameworks cannot find our word for theirs.

## What Changes

- Place each of the 20 stages under one of seven cited management functions, with a status of `confirmed`, `candidate` or `none`.
- Publish a two-way crosswalk from four outside frameworks to our stages, as CSV, JSON and Markdown.
- Route outside framework terms through the crosswalk in the transport-governance skill.
- Release as transport RACI 0.17.0. Stage IDs, URIs, definitions, rows and assignments do not change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport-raci-model`: placement and crosswalk tables with validation.
- `transport-raci-vocabularies`: a fifth vocabulary and stage-to-function links.
- `transport-raci-dataset`: the published crosswalk.
- `transport-governance-skill`: routing of outside terms.

## Impact

`reference/transport-raci/`, `src/lib/transport_raci/`, `scripts/build_transport_raci.py`, `public/` and `.claude/skills/transport-governance/`.
