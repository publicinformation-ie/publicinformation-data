# build_series_files

Builds the machine-readable Climate Action Plan series files for the newer/newest edition:

- `crosswalk.json` — curated chapter map between consecutive Plan editions (`plan_crosswalks.yml`, validated strictly; titles copied from published `meta.json`).
- `changelog.json` — deterministic "what changed" log built from published data: chapters from the crosswalk, actions from both editions' `actions.json` (matched by lineage or `id`+`sector`) plus reprint due-date changes, targets from `targets.json`, terms from `term-aliases.json` and glossaries. A missing source file makes that group empty, not an error.
- `action-register.json` — derived view of the actions release for the newest edition: every CAP action across editions (annex and Plan-only), newest first, natural ID order within an edition. It carries identity, dates, latest status + timeline, lineage predecessors/successors, progress-report citations (`report_mentions`) and `unmatched_ids`, and reconciliation (`complete`, `succeeded`, `reviewed-no-successor`, `open`, `unreported`). It is not a dataset table.

## Run order

Runs after `build_action_files` and `extract_targets_glossary`, before `publish_bundles`. It reads the actions pipeline output (`resolve_action_identity`, `extract_stated_deadlines`, `extract_relationships`), `build_action_files/*/actions.json`, `extract_targets_glossary` files, `plan_crosswalks.yml`, `action_relationships.yml` (including `reviewed_without_successor`), published `meta.json` chapter titles, and the assembled report section text for citation scanning.

It is in `always_run` because the actions pipeline and curated files are inputs outside this pipeline's step tree.

## Output

`<doc_slug>/crosswalk.json` and `changelog.json` on each crosswalk's `to_doc`; `<doc_slug>/action-register.json` on the newest edition (a `to_doc` with no newer crosswalk). `publish_bundles` packs these files in the bundle and writes loose copies with identical bytes. `output.json` lists each document as `written` (with its file names; the register result also gives `action_count`/`counts`) or `skipped`.

## Options

`--dry-run` prints counts and writes nothing. `--doc <slug>` limits the run to one target document.
