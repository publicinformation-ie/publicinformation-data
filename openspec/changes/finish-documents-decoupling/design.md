# Design

## Context

Stages 1 to 3 of `decouple-documents-and-hosting` are complete. `data.publicinformation.ie` is served by Bunny from two storage zones (`data` and `documents`) and a pull zone with explicit content-type rules; `HOSTING.md` records the setup. Automatic GitHub Pages deploys stopped on 2026-12-21. Pages can be started by hand as a rollback path until it is retired. The live tree is about 937 MB.

Measured facts that shape the remaining work:

- The documents and actions pipelines read each other's outputs in both directions. `policy_library_pipeline` reads CSO and minutes step outputs and imports `document_pipeline/policies.py`.
- The published Public Bodies dataset identifies bodies only by URI, while `documents.yml`, motions and the policy library use the integer id.
- `verify` is the one required check. In a `main` run on 2026-12-20, document tests took 74 s, root tests 46 s and FOI tests 42 s, one after another.
- `https://data.publicinformation.ie/` is a page that redirects to `public/README.md` on github.com.
- `docs/` is gitignored, so committed documentation must live elsewhere.
- `openspec/specs/dataset-status-report/spec.md` still says `schema_version: 2` while the published file is 3. Fix that when this change modifies the capability.

## Goals / Non-Goals

**Goals:**
- Finish the boundary and CI work so that a later repo split is mostly a file move.
- Retire GitHub Pages without losing the rollback path until the owner approves.
- Keep each stage releasable and reversible on its own.
- Leave only thin, replaceable configuration tied to GitHub for publishing and checks.

**Non-Goals:**
- Splitting the repo, or packaging `src/lib` for use by two repos.
- Removing the two-way dependency between the document and actions pipelines. They stay on the same side.
- Untracking `public/documents` from git, or reducing LFS history.
- Moving old dataset versions off the site.
- Moving the repo, pull requests, CI runners or LFS storage to another provider, or changing repo links in published metadata.

## Decisions

### 6. Ownership by path rules, checked statically
`repo-boundary.yml` at the repo root lists path patterns per owner; the most specific pattern wins. `tests/test_repo_boundary.py` parses imports and path strings in tracked Python files and configuration. Archived changes, experiments and prose are excluded.

Static checks cannot see paths assembled at run time. A second check runs the documents-side test suites and transforms in a copy without data-owned files.

`src/lib` stays in place. Modules used by one side are assigned to it (`timeline_cells` and `action_dataset` to documents); the rest are shared.

### 7. The policy library belongs to the documents side
Its purpose is to find documents to add, and nothing on the data side reads its output. It needs two data-side inputs, and both have published equivalents: names and attributes match for all 883 bodies, and motion ids and text match for all 53,519 motions.

*Keeping it on the data side* was rejected: the documents side would have to publish its policy inventory only for this reader.

### 8. Add `public_body_id` to the dataset
The published Public Bodies dataset identifies bodies only by URI, while `documents.yml`, motions and the policy library use the integer id. Adding the field is a minor version under the existing version rules. *A separate id map* was rejected as a second source for one fact. *Joining on name* was rejected because names change.

### 9. CI scope comes from the boundary file
A small script maps changed paths to suites. The workflow has five jobs: `scope`, `common`, `data`, `documents` and `verify`. `common` always runs the boundary test, generated-docs check, type check, status and semantics checks. `verify` runs even when others are skipped, and compares their results with the scope.

Aggregates have their own class because nearly every data PR regenerates `public/status.json`. Treating it as shared would make every PR run everything.

*GitHub's `paths:` filters* were rejected: they would copy the ownership rules into the workflow, and a required check that is filtered out never reports.

### 10. One command to check
`scripts/ci.py` runs the checks, for a given scope or for everything. The workflow prepares the checkout, dependencies and browser tooling, then calls it. It reads nothing from a CI provider. The existing `scripts/deploy_site.py` already provides the same for publishing.

*A second workflow for another provider now* was rejected: it would be untested configuration with no host to run on.

### 11. Replace the homepage redirect after Pages retirement
The homepage is generated from `public/README.md`, which already lists every dataset, the documents index and the guides, so there is one source. It is committed, and CI checks that it is current. It changes only after Pages is retired, so no host comparison depends on the old redirect.

## Risks / Trade-offs

- **[A scoped PR breaks the other side]** → Crossings are blocked by the boundary test, shared changes run everything, and `main` always runs everything.
- **[The state file goes stale]** → Documents publishing regenerates it, and the status build fails if it is missing or incomplete. The entry's data date shows its age.
- **[Pages retirement removes the instant rollback]** → Wait seven days without a hosting fault, keep the owner approval recorded, and keep the rollback records and process in `HOSTING.md`. Restoring Pages from git works while the site is under 1 GB, after a manual Pages deploy refreshes its content.
- **[A future git host limits LFS]** → Git LFS is a standard format, but the new host must accept about 5.7 GB of history, or it must be trimmed first. Check this when choosing a host.

## Migration Plan

The stages are separate PRs. Task 4.1 cannot start before seven days without a hosting fault after 2026-12-21; stages 5 to 7 can run in parallel with the wait.

1. **Retire Pages** after owner approval: remove the Pages workflow and size guard, publish the homepage.
2. **Draw the boundary.**
3. **Remove the crossings,** one per PR, until no exceptions remain.
4. **Scope CI.**
5. **Integration check.**

## Open Questions

- Should old dataset versions move to cheaper storage later? Nothing here depends on it.
