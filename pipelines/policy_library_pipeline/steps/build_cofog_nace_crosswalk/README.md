# build_cofog_nace_crosswalk

Validates `cofog_groups.json` strictly (required keys, `NN.N` COFOG codes,
duplicate codes, non-empty NACE class lists are process-fatal) and maps
each COFOG group to Irish public bodies whose CSO-derived `nace_class` is
in the group's `candidate_nace_classes`. Output per group:
`{"cofog_code", "candidate_nace_classes", "owner_bodies": [{"name",
"public_body_id", "nace_class"}], "discrimination": "good"|"coarse"}`.

`discrimination` is `"coarse"` when more than 50% of owner bodies share
one NACE class, or when a department/local-authority body (Vote / Local
Government aegis / Department or Council name) carries one of the coarse
administration classes `8411`/`8412`/`8413`. This records the verified
limits of the bodies dataset (departments collapse into a few classes;
councils share `8411`); department/agency sweeps remain authoritative over
the crosswalk.

`cofog_groups.json` codes and titles are taken from the published UN
COFOG classification (COFOG 1999, the current published structure);
`candidate_nace_classes` is a hand-authored judgement recorded with a
`note`.

- Reads: `cofog_groups.json` (`--cofog-groups`), bodies file (`--bodies`,
  default `pipelines/cso_pipeline/steps/resolve_website_urls/output.json`),
  and accepts `--input` per the runner contract (unused).
- Writes `output.json` (`results`: one record per COFOG group), empty
  `errors.json`, `pipeline-status.json`.
