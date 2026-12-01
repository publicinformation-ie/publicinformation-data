# Proposal

## Why

The transport RACI classifies each activity through a project-defined fourth level of COFOG — 31 groupings such as `RT1 Road network infrastructure` — but that level is published only inside `transport-activity`, a vocabulary named for transport activities rather than for the classification it extends. As a result the classification itself stops at class level (`04.5.1`), and a consumer reading the COFOG vocabulary cannot discover that PublicInformation.ie has a level below it. The RACI, the SPC topics and any future topic classification all need one place to point at for level 4.

## What Changes

- Publish a new vocabulary family `cofog-1999-x-<subject>`, starting with `cofog-1999-x-transport`, that holds the project-defined level 4 under COFOG 1999 classes. Each term carries a dotted notation (`04.5.1.1`), a label, a parent class code, a COFOG link status and a term status, and is published as JSON, CSV with CSVW, and SKOS Turtle with a resolver page, following the existing vocabulary conventions.
- Generate the vocabulary from the RACI master rather than hand-authoring a second copy: `reference/transport-raci/groupings.csv` stays the single source of the L4 terms' labels, anchors and statuses, and gains a stable `l4_code` column so a published URI never renumbers.
- Re-anchor grouping `X6 Education and school-facility functions` from COFOG division `09` to class `09.6.0 Subsidiary services to education`, whose UNSD note covers the operation or support of transportation for students. Every grouping then anchors at a class, so every term takes a dotted code. The placement stays `candidate`, so the published link stays `skos:related`; only its target becomes precise.
- Link the two published vocabularies explicitly. Where a grouping has a `confirmed` COFOG class, the L4 term is `skos:broader` the official class URI and the official class states the extension with `skos:narrower`/`dct:relation`; where the class is `candidate`, both sides use `skos:related` only. `transport-activity` groupings gain `skos:exactMatch` to their L4 terms, so the existing published grouping URIs keep working unchanged.
- Add a documentation link from the official `cofog-1999` README, resolver page and DCAT record to the L4 extensions. The official terms, their URIs, their counts and the SPC schema enum do not change.
- Publish the new vocabulary with its own DCAT record, named so that further extensions of other COFOG areas can be added under the same pattern without touching this one.

## Capabilities

### New Capabilities

- `cofog-l4-vocabulary`: a project-defined level 4 beneath COFOG 1999 classes — the naming and namespace pattern for extensions, the notation rule, term identity and statuses, the link to the official class, the three distributions and resolver, the generation contract, and the catalogue and documentation duties. It also owns the rule that an extension never changes an official COFOG term or URI.

### Modified Capabilities

- `cofog-vocabulary`: the published vocabulary points to the level 4 extensions that sit beneath it, from the README, the resolver page and the catalogue record, without any official term, count, URI or version changing.
- `transport-raci-vocabularies`: a fifth vocabulary is published from the same generator; `transport-activity` groupings carry `skos:exactMatch` to their L4 terms; the rule that no COFOG concept is declared in `transport-activity` is restated so the L4 vocabulary may declare project-defined terms while still never copying an official COFOG label.
- `transport-raci-model`: `groupings.csv` anchors every grouping at a COFOG class or none, and carries a stable `l4_code`, unique across the master and consistent with that anchor; the handoff migration reproduces both deterministically.

## Impact

- New: `reference/cofog-l4/` (extension registry), `scripts/build_cofog_l4_vocabulary.py` or an added vocabulary in `scripts/build_transport_raci.py`, `public/vocabularies/cofog-1999-x-transport.*`, `public/ns/cofog-1999-x-transport/`, `public/catalog/dataset-cofog-1999-x-transport.ttl`, `openspec/specs/cofog-l4-vocabulary/`.
- Changed: `reference/transport-raci/groupings.csv` (new column, and `X6`'s anchor moves from `09` to `09.6.0`), `reference/transport-raci/activity_cofog.csv` (the three `X-10`, `X-11` and `X-12` links follow the anchor), `reference/transport-raci/corrections.csv` and `added_sources.csv` (the ruling and its source), `reference/transport-raci/coverage_open_items.md` (the ruling is recorded), `src/lib/transport_raci/model.py` and `validate.py` (column and anchor rules), `scripts/migrate_transport_raci_handoff.py`, `scripts/build_transport_raci.py` (exact-match links, version bump), `public/vocabularies/transport-activity.*`, `public/latest/transport-raci/` and the new `public/v0.15.0/transport-raci/` (`rows.csv` and `raci-wide.csv` show `09.6.0` for the two activities whose primary grouping is `X6`), `public/vocabularies/cofog-1999.md`, `public/ns/cofog/index.html`, `public/catalog/dataset-cofog-1999.ttl`, `public/README.md`, `public/GET_THE_DATA.md`, `public/CHANGELOG.md`, `DATA_SOURCES.md`.
- Unchanged: `pipelines/spc_pipeline/reference/cofog_1999.json`, `scripts/build_cofog_vocabulary.py`, the COFOG distributions' 188 terms, `public/schemas/spc-meetings.schema.json` and its enum, and every published RACI assignment.
- Tests: new `tests/test_cofog_l4_vocabulary.py`; extended `tests/test_cofog_vocabulary.py`, `tests/test_transport_raci_model.py`, `tests/test_transport_raci_vocabularies.py`, `tests/test_migrate_transport_raci_handoff.py`.
- No network, LLM, Apify or database use. Publishing happens only when the generated `public/` diff is reviewed and merged.
