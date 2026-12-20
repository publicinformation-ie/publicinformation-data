# Design

## Context

See `proposal.md` for why. Facts measured on 2026-12-20 that shape the approach:

- The built `public/` tree is 937 MB, including about 138 MB of FOI files that the deploy builds. `public/documents/` is 287 MB of that.
- DNS for `publicinformation.ie` is already at Bunny, and the main site is served from Bunny storage. `data.publicinformation.ie` points to GitHub Pages.
- Pages returns `access-control-allow-origin: *`, byte ranges, `max-age=600`, correct types for `.jsonld`, `.ttl` and `.md`, and a 301 from a directory URL without its slash. `.ndjson` is served as `application/octet-stream`.
- The main Bunny site returns 200 without a redirect for a directory URL that lacks its slash, so Bunny does not match Pages by default.
- `scripts/publish_artifacts.py` has a tested Bunny storage client. Its only release run succeeded on 2026-11-13, but the release URLs now return 404, so that path is not proof of a working host.
- `https://data.publicinformation.ie/` is a page that redirects to `public/README.md` on github.com.
- `docs/` is gitignored, so committed documentation must live elsewhere.
- `verify` is the one required check. In the last `main` run, document tests took 74 s, root tests 46 s and FOI tests 42 s, one after another.
- The documents and actions pipelines read each other's outputs in both directions. `policy_library_pipeline` reads CSO and minutes step outputs and imports `document_pipeline/policies.py`.

## Goals / Non-Goals

**Goals:**
- Finish hosting and boundary work so that a later repo split is mostly a file move.
- Keep each stage releasable and reversible on its own.
- Leave only thin, replaceable configuration tied to GitHub for publishing and checks.

**Non-Goals:**
- Splitting the repo, or packaging `src/lib` for use by two repos.
- Removing the two-way dependency between the document and actions pipelines. They stay on the same side.
- Untracking `public/documents` from git, or reducing LFS history.
- Moving old dataset versions off the site.
- Moving the repo, pull requests, CI runners or LFS storage to another provider, or changing repo links in published metadata. Those links are correct until the repo moves.

## Decisions

### 1. Move the whole host to Bunny
The hostname points to one Bunny pull zone. Its default origin is a `data` storage zone, and an edge rule sends `/documents/*` to a `documents` storage zone.

- *Bunny in front, with Pages as the origin for everything else:* rejected. While Pages has the custom domain, its `github.io` address redirects back to that domain, so the origin would loop. Removing the domain first means there is no way to test before cutover.
- *A new hostname for documents:* rejected. It changes published URLs, which the project treats as permanent.
- *Removing old versions to free space:* rejected. `v3.0.0` and `v3.1.0` would free about 154 MB, but they are published snapshots, and it only delays the limit.

### 2. Two storage zones, one per side
Each zone has its own credential, so one publisher cannot damage the other's files. The documents zone keeps the `documents/` prefix in its paths, so the edge rule needs no path rewriting.

### 3. One sync tool with a manifest
`scripts/deploy_site.py` compares local sha256 values with a manifest stored in the zone, then:

1. Checks for LFS pointers, stray files such as `.DS_Store`, uncommitted changes, an older commit, and mass deletion.
2. Uploads changed data files.
3. Uploads changed indexes and manifests.
4. Purges changed URLs.
5. Deletes removed files.
6. Saves the new manifest, with the published commit.

The storage client moves out of `publish_artifacts.py` into `src/lib/bunny_storage.py`, and both scripts use it. Failed deletions stay in the manifest for the next run, as in the web repo's deploy script. The web script itself is not reused: it is Bash tied to `dist/`, has no safe ordering, and lives in another repo.

If a run stops between steps 2 and 3, a reader may briefly get a new bundle with the old index, and its checksum will not match. The next run repairs this. Pages did not have this window because its deploys are atomic.

### 4. Set types and headers explicitly
Content types come from one extension table, `CONTENT_TYPES` in `src/lib/site_files.py`, covering at least every extension now in `public/`. Pull zone rules set them, one per extension. The sync tool also sends the type on upload, but a test on 2026-12-20 showed that Bunny Storage ignores it. Pull zone rules also add the CORS header and the missing-slash redirect. Browser cache time stays at 600 s. `.ndjson` becomes `application/x-ndjson`, the one deliberate header change.

### 5. Prove parity before cutover
`scripts/check_site_parity.py` compares two base URLs over the full file list: status, sha256, type, CORS, ranges, directory redirects and 404s. It runs against the pull zone's own hostname before DNS changes, and against the real hostname afterwards.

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

### 10. One command to publish, one to check
`scripts/deploy_site.py` builds the FOI combined files, then publishes one part or both. `scripts/ci.py` runs the checks, for a given scope or for everything. Workflows prepare the checkout, dependencies and credentials, then call them. Both scripts read the commit from git and take credentials from provider-neutral environment variables.

Because anyone with credentials can then publish from a laptop, the manifest records the published commit and the tool refuses an older or uncommitted tree unless told otherwise. The check needs commit history, so the workflow checkout must not be shallow.

*A second workflow for another provider now* was rejected: it would be untested configuration with no host to run on.

### 11. Replace the homepage redirect after cutover
The homepage is generated from `public/README.md`, which already lists every dataset, the documents index and the guides, so there is one source. It is committed, and CI checks that it is current. It changes after the DNS switch, because the parity check needs identical bytes on both hosts.

## Risks / Trade-offs

- **[A file or header differs after cutover]** → Full parity check before and after, then a DNS rollback if needed.
- **[The certificate is not ready at cutover]** → The certificate for the hostname must be active on the pull zone before DNS changes. If Bunny cannot issue it in advance, upload one obtained through DNS validation.
- **[The size limit still applies until Pages is retired]** → The guard protects deploys in the meantime. Large document additions wait for stage 4.
- **[Git LFS has its own limits]** → The organisation is on the free plan, with 10 GiB of LFS storage and 10 GiB of monthly bandwidth. Local LFS history is already about 5.7 GB, and each Pages deploy downloads all LFS files. The new workflow uses the same LFS cache as CI. Storage will still grow, so check the billing page before a large expansion.
- **[Credentials are lost with GitHub access]** → GitHub does not show a stored secret again. The owner keeps a copy in a password manager, and `HOSTING.md` explains how to replace each one.
- **[Two publishes overlap]** → The workflow queues its own runs. A manual publish can still overlap with one, so `HOSTING.md` says to pause the workflow first. A later run repairs any mix of files.
- **[A future git host limits LFS]** → Git LFS is a standard format, but the new host must accept about 5.7 GB of history, or it must be trimmed first. Check this when choosing a host.
- **[A scoped PR breaks the other side]** → Crossings are blocked by the boundary test, shared changes run everything, and `main` always runs everything.
- **[The state file goes stale]** → Documents publishing regenerates it, and the status build fails if it is missing or incomplete. The entry's data date shows its age.

## Migration Plan

The stages are separate PRs. Stages 1 to 4 (hosting) and 5 to 7 (boundary and CI) can run in parallel.

1. **Guard.** Add the size check while Pages is still the host.
2. **Build.** Add the sync tool and parity check. The owner creates the zones and credentials. Publish to Bunny alongside Pages.
3. **Cut over.** Pass the parity check on the pull zone hostname, confirm the certificate, lower the DNS TTL, switch DNS, then repeat the check on the real hostname.
   *Rollback:* point DNS back to Pages, which is still deployed on every merge.
4. **Retire Pages.** After seven days without a hosting fault, and with the owner's approval, remove the Pages workflow and the guard. Then replace the homepage redirect.
   *Rollback after this point:* restore the workflow from git. This works only while the site is under 1 GB.
5. **Draw the boundary.** Add the ownership file and test, with today's crossings listed as exceptions.
6. **Remove the crossings,** one per PR, until no exceptions remain.
7. **Scope CI.**

## Open Questions

- Should old dataset versions move to cheaper storage later? Nothing here depends on it.
