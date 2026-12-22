# Tasks

Tasks marked **(owner)** need an account, a credential or an approval that only the owner has. Stages 1 to 4 and 5 to 7 can run in parallel.

**How to run this change**
- Opus orchestrates: it writes the task briefs, checks results directly and opens the PRs.
- Subagents on `opencode-go/deepseek-v4.1-flash`, at default effort, implement each task. A separate subagent on the same model reviews it.
- Never give live credentials to a subagent. The owner handles the Bunny account, credentials and DNS.
- One branch and PR per stage (stage 6: one per crossing). Leave PRs for the owner to merge.
- Never run a paid pipeline step. `docs/` and `.superpowers/` are gitignored, so do not put deliverables there.

**Confirmed by the owner on 2026-12-20**
- For 5.1: `policy_library_pipeline` belongs to the documents side (design decision 7).
- For 6.1: `public_body_id` is added to the `public-bodies` dataset (design decision 8).

## 4. Retire Pages

Stages 1 to 3 are done and the change is archived; `data.publicinformation.ie` has been served by Bunny since 2026-12-21.

- [x] 4.0 Stop automatic Pages deploys on 2026-12-21 (owner decision). Each run downloaded about 819 MB of LFS files uncached and would pass the 10 GiB monthly free allowance, which the owner will not pay to exceed. `deploy-pages.yml` now runs only on `workflow_dispatch` and pulls LFS from a cache, so Pages is a manual rollback only.
- [x] 4.1 **(owner)** Approve the retirement and record it here.
  - Approved by the owner on 2026-12-22. The owner waived the planned seven-day wait, judging the risk low.
  - Parity evidence on 2026-12-22: `scripts/check_site_parity.py build https://data.publicinformation.ie` at commit 272646b2 found no differences across 3194 files.
  - Monitors: the UptimeRobot monitors were confirmed green on 2026-12-21.
- [x] 4.2 Remove `deploy-pages.yml` and the size guard, and disable Pages in the repo settings. Update `README.md`, `AGENTS.md`, `document-bundle-contract.md` section 2, `HOSTING.md` and `public/CHANGELOG.md`. Verify no current document says the site is served by GitHub Pages, and that the next merge publishes correctly.
  - Repo side done on 2026-12-22: the workflow and the 1 GB limit are removed (the missing-file and LFS pointer checks stay, as `scripts/check_site_files.py`) and the documents are updated.
  - Finished on 2026-12-22 after the merge at 861e96c8: the live homepage returned 200 and its 36 links resolved, and `check_site_parity.py` found no differences across 3221 files. Pages was then disabled in the repo settings, and the unused `github-pages` environment and the old `_git-pages-repository.data` TXT record were deleted.
  - `deploy-bunny.yml` now checks a sample of the live site after every publish.
- [x] 4.3 Write failing tests, then generate `public/index.html` from `public/README.md` in place of the redirect, with a check that it is current. Update `tests/test_public_navigation.py`. Verify the root URL returns 200 with every dataset, the documents index and the guides, every link on it resolves, and nothing redirects to github.com.
  - Done locally on 2026-12-22 (`scripts/build_homepage.py`; links checked against `public/`). The live check of the root URL happens after merge.
- [x] 4.4 **(owner)** Publish once from a local machine by following `HOSTING.md`. Verify it makes no writes when the commit is already live.
  - Done by the owner on 2026-12-22 at commit e5aefd6c, already live: 3221 files unchanged, 0 uploaded, 0 deleted. A run with no changes does not use the purge key, so the key was not tested by hand.

## 5. Draw the boundary

- [ ] 5.1 Write failing tests for the ownership loader: unowned file, conflicting rules, most specific rule wins, malformed file is fatal. Add `repo-boundary.yml` covering every tracked file, and the loader. Verify every tracked file has exactly one owner.
- [ ] 5.2 Write failing tests, then build the crossing check for imports and path strings, with reasoned exceptions and stale-exception failure. List today's crossings as exceptions. Verify the list includes the known ones: policy library to CSO and minutes outputs, `transform_public_body_actions.py` to `find_public_bodies`, and `build_status.py` to pipeline outputs.
- [ ] 5.3 Move the root tests that serve only the documents side to `tests/documents/`. Verify the total number of collected tests is unchanged and all pass.
- [ ] 5.4 Explain the ownership rules and how to classify a new file in `AGENTS.md`. Verify `generate_pipeline_docs.py --check` passes.

## 6. Remove the crossings

- [ ] 6.1 Write failing tests, then add `public_body_id` to the Public Bodies CSV, JSON-LD and CSVW metadata as version 2.1.0. Update the catalog entry, README and changelog. Verify all 2.0.0 fields are unchanged, ids are complete and unique, and every motion joins to the body with the same URI.
- [ ] 6.2 Confirm that the web repo's reference mirror and any schema checks accept the added column. Verify by running them against the new files.
- [ ] 6.3 Switch the policy library's body and motion inputs to the published datasets. Verify with a before-and-after run that the exported inventory has identical records, then remove the exceptions.
- [ ] 6.4 Switch `transform_public_body_actions.py` to the published Public Bodies dataset. Verify every output file is byte-identical, then remove the exception.
- [ ] 6.5 Write failing tests, then generate `public/documents/pipeline-state.json` on the documents side, with a schema in `public/schemas/`. Make sure `publish_bundles` does not delete it. Verify no message, path or raw value appears in it.
- [ ] 6.6 Build the `public-body-actions` status entry from the state file. Verify the entry is identical before and after, the build works without documents-side outputs, and a missing or incomplete state file fails without changing `status.json`. Remove the exception.
- [ ] 6.7 Remove any crossing that task 5.2 found beyond those above. Verify the exception list is empty.
- [ ] 6.8 Run the documents-side tests and transforms in a copy of the repo without data-owned files, and the data-side tests in a copy without documents-owned files. Verify both pass, or fix the run-time crossings they show.

## 7. Scope CI

- [ ] 7.1 Write failing tests, then build the script that maps changed files to suites from `repo-boundary.yml`. Cover data-only, documents-only, shared, aggregate-only, unowned and workflow changes, pushes to `main`, and a failed diff. Verify each gives the scope in the spec.
- [ ] 7.2 Write failing tests, then build `scripts/ci.py` to run the checks for a scope, or all of them by default. List its prerequisites in `README.md`. Verify it runs every check in the old workflow, exits non-zero when one fails, and works with every `GITHUB_*` variable unset.
- [ ] 7.3 Split `ci.yml` into `scope`, `common`, `data`, `documents` and `verify`, keeping the required check name and running every check through `scripts/ci.py`. Update the workflow tests so a check that exists only in the workflow fails them. Verify that every check in the old workflow runs in exactly one new job.
- [ ] 7.4 Test `verify` with suites that fail, are cancelled, are skipped in scope, and are skipped out of scope. Verify only the last one passes.
- [ ] 7.5 Open a data-only and a documents-only PR. Verify the expected suites ran in each, and record their times beside the 2026-12-20 baseline in this change.

## 8. Integration check

- [ ] 8.1 After stages 4 and 7, merge one documents change and one data change. Verify each runs the right suites, publishes only its own part, and is live within 10 minutes.
- [ ] 8.2 Run every test suite, `pyright`, `build_status.py --check` and `build_semantics.py --check`. Verify all pass with no boundary exceptions.

## Workflow follow-up

- Check LFS storage and bandwidth on the GitHub billing page before adding a large batch of documents.
- Decide whether to split the repo, using the timings from 7.5 and the empty exception list.
- When choosing an EU git host, check its LFS limits, CI runners and pull request support, then plan the repo move and the published repo links as a separate change.
- Owner: keep a copy of the Bunny credentials (storage zone passwords and the scoped purge key) in a password manager, and note the purge key's expiry date.
- Archive this change after the owner's review.
