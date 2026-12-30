# Scripts — Agent Instructions

For the top-level overview, see the parent [AGENTS.md](../AGENTS.md). For full usage details of each script, see [README.md](README.md).

## When to use which script

Before writing a new one-off analysis snippet, check whether one of these already answers the question:

| Need | Script |
|---|---|
| Which pipeline files/bodies are contributing the most errors, and why? | `file_issues.py` — grouped by issue type (default), or `--by-file` to rank files/bodies by total issue count and find outliers. Reads step `output.json`/`errors.json` directly; no DB needed. |
| Is the **exported/deployed** `foi_disclosures` data still showing quality issues, ranked by source file? | `audit_disclosures.py` — SQL checks against the live DB, post `export_status`. Use this instead of `file_issues.py` when you need the actual exported state rather than intermediate pipeline artifacts. |
| Which department units relate to which aegis bodies, and what has no link? | `report_department_units.py` — reads departmentunits_pipeline's `apply_links` output; `--department <slug>` lists bodies with no unit, `--json` for agents. |
| Is the public-bodies `parent_id` / `government_department_id` hierarchy consistent (dangling, cycles, department mismatches)? | `audit_body_hierarchy.py` — reads `public/latest/public-bodies/public-bodies.jsonld`; `--check` exits 1 only on hard findings. See `docs/body-hierarchy.md`. |
| Do the public-body-actions text fields still carry PDF extraction artefacts (e.g. `staf.f`, `betet r`)? | `audit_text_artefacts.py` — reads `resolve_action_identity/output.json`; `--check` exits 1 if a clean field has a mapped artefact or is missing; raw-only fields are reported as `flagged`. |
| Why did one specific file drop out of the pipeline, or at which step did it start failing? | `trace_file.py --url <file_url>` — walks one file through every step and reports SUCCESS/PARTIAL/FAILED per step. |
| One-time, idempotent bulk remapping of pipeline data (e.g. an ID namespace migration) | `migrate_foi_ids_to_cso.py` as a reference implementation — idempotent, dry-run first, aborts loudly on unresolved records rather than guessing. |
| Publish the public-body-actions dataset (3 tables) from actions_pipeline output | `transform_public_body_actions.py` — asserts the §12 validation invariants before writing. |
| Which later actions are candidates for the open CAP actions (review aid, never published)? | `legacy_successor_candidates.py` — reads the action register, crosswalk and newer `actions.json`; lists all open rows with up to 3 crosswalk-mapped candidates, flags explicit "In addition to <ref>" citations as `complements`, and never writes under `public/`. |
| Publish the consultation-feeds dataset (JSON-LD, CSV, OPML) from the hand-kept register | `transform_consultation_feeds.py` — validates slugs against the published Public Bodies dataset and fails closed on unknown/duplicated/empty input; `check_consultation_feeds.py` is its hand-run (never CI) live-feed health check |
| Publish the SPC meetings dataset (5 tables, verbatim minutes, README) from spc_pipeline output | `transform_spc_meetings.py` — writes `public/v<schema>/spc-meetings/`, deletes stale files, and stamps `dct:modified` only on a content change. |
| Publish the COFOG 1999 vocabulary (JSON, CSV + CSVW, SKOS Turtle) from the pinned SPC reference | `build_cofog_vocabulary.py` — validates fail closed, single writer of `public/vocabularies/cofog-1999.*`; `--check` compares without writing. |
| Publish the motions dataset (JSON-LD + CSV) from minutes_pipeline output | `transform_motions.py` — resolves `public_body_id` through the permanent slug machinery (never the motion's own slug) and raises on an unresolvable id. |
| Publish the semantics layer (local SKOS vocabularies, bindings, metrics, registry, glossary) from `reference/semantics/` | `build_semantics.py` — run it after any `transform_*` refresh and after any scheme, bindings or metrics edit; refuses sources with no review record; `--check` compares without writing (a stale metric example fails it). |
| Publish the transport RACI vocabularies and dataset | `build_transport_raci.py` — single writer of `public/vocabularies/transport-*`, `raci-evidence-level.*`, `management-function.*`, `public/ns/<vocabulary>/`, `public/latest/transport-raci/`, `public/v<VERSION>/transport-raci/` (including the stage crosswalk) and the DCAT record; inputs include the stage anchor and `crosswalk_*.csv` tables; validates and leak-checks fail closed. `--check` compares without writing. |
| Rebuild the transport RACI master from the L4 handoff | `migrate_transport_raci_handoff.py` — exact mapping only, logs every unmappable value, applies human rulings, public-text rewrites, corrections and added sources as data. One-off; the committed master is the source of truth after it runs. |
| Fix (or check) data-file links in the published docs | `absolutize_public_links.py` — rewrites relative `.csv`/`.json`/`.jsonld`/`.ndjson`/`.xlsx` links in the mutable docs under `public/` as absolute `data.publicinformation.ie` URLs; a relative link serves a Git LFS pointer on GitHub. `--check` verifies without writing. |
| Rebuild the homepage after editing `public/README.md` | `build_homepage.py` — single writer of `public/index.html`; stops on Markdown it cannot render; `--check` compares without writing. |
| Is `public/` complete enough to publish (built files present, no LFS pointer)? | `check_site_files.py` — fails on a missing built file or a Git LFS pointer and reports the total size of `public/`; `--root DIR` checks another checkout. |
| Publish the built `public/` tree to the `data`/`documents` storage zones | `deploy_site.py` — plans uploads and deletions from the manifests, refuses unsafe runs, then uploads in ordered batches with CDN purges; `--target local:<dir>` is a local trial, `--dry-run` prints the plan without writing. The live site is served by Bunny via `deploy-bunny.yml`; `--target bunny` publishes to the live storage zones. |
| Does the live site match this checkout, or another host? | `check_site_parity.py` — compares every site file on two base URLs, or local `build` against a URL (status, SHA-256, content type, CORS, Range, directory redirects, missing-path 404s); `--only PREFIX` scopes a run, `--sample N` checks the entry points and N other files (run after every Bunny deploy), `--report FILE` writes JSON, exit 1 on differences, 2 on usage error. A full run downloads the whole site from both hosts. |
| Did an FOI export change or lose any published row? | `compare_foi_rows.py <old_folder> <new_folder>` — compares two folders of per-body NDJSON by `row_id`; exit 1 if a row changed or disappeared, added rows are listed per file. |
| Which bodies publish their FOI log as a table on a web page and are not on the list? | `find_html_logs.py` — on-demand survey of each disclosure page and links up to two clicks out (`--public-body`, or `--saved DIR` offline). Plain GETs, report only. |
| Which bodies may have an FOI log for a year that we have not processed? | `check_foi_coverage.py --year 2026 --out DIR` — live, read-only check of every body's disclosure page; writes `ledger.json`/`ledger.md`, `--claims` re-checks research claims. Plain GETs, no paid calls. |
| Does a code change alter any published FOI row? | `replay_foi_rows.py` — runs old (`origin/main`) and new code from the committed transform output to per-body files in temp dirs and compares bytes. No network. |
| Does a code change alter which FOI files are found, or a page hash? | `replay_foi_discovery.py --pages DIR [--save]` — runs old and new fingerprint and file discovery on the same saved page bytes (plain GETs, no paid calls). |

## Prefer extending over duplicating

`file_issues.py` and `audit_disclosures.py` both already support filters (`--step`, `--issue`, `--check`, `--min-errors`). If an existing script is close but missing a view you need (as with the `--by-file` flag), add a flag and a test rather than writing a new throwaway script that re-implements the same data loading.

## Keeping this in sync

When you add a new script to `scripts/`, add a full usage section to `README.md` and a one-row pointer to the table above.

`generate_pipeline_docs.py` maintains generated sections in the repository's `AGENTS.md` from each pipeline's `pipeline.json`. Run it after changing pipeline configuration, or use `--check` to verify that documentation is current.
