# Tasks

Tasks marked **(owner)** need an account, a credential or an approval that only the owner has. Stages 1 to 4 and 5 to 7 can run in parallel.

**How to run this change**
- Opus orchestrates: it writes the task briefs, checks results directly and opens the PRs.
- Subagents on `opencode-go/deepseek-v4.1-flash`, at default effort, implement each task. A separate subagent on the same model reviews it.
- Never give live credentials to a subagent. The owner handles the Bunny account, credentials and DNS.
- One branch and PR per stage (stage 6: one per crossing). Leave PRs for the owner to merge.
- Never run a paid pipeline step. `docs/` and `.superpowers/` are gitignored, so do not put deliverables there.
- Start with stages 1 and 2. They need no Bunny account and do not change the live site.

**Confirmed by the owner on 2026-12-20**
- For 5.1: `policy_library_pipeline` belongs to the documents side (design decision 7).
- For 6.1: `public_body_id` is added to the `public-bodies` dataset (design decision 8).

## 1. Size guard

- [x] 1.1 Write a failing test, then add a check that measures the built `public/` tree after `build_foi_combined.py` and fails above 1,000,000,000 bytes, reporting the size and limit. Verify it passes on the current tree and fails on a fixture over the limit.
- [x] 1.2 Run the check in `ci.yml` and before upload in `deploy-pages.yml`. Update `tests/test_github_workflows.py` and the hosting section of `AGENTS.md`. Verify the size appears in the CI log.

## 2. Publish tool and parity check

- [x] 2.1 Move the Bunny storage client from `scripts/publish_artifacts.py` to `src/lib/bunny_storage.py` and add list, delete, content type and retry support. Verify `tests/test_publish_artifacts.py` still passes and new tests cover each addition with a fake transport.
- [x] 2.2 Write failing tests, then build the planning half of `scripts/deploy_site.py`: part selection (`data` or `documents`), manifest comparison, index-last ordering, LFS pointer refusal, stray file exclusion, refusal of uncommitted changes or an older commit, and the 10% deletion limit. Verify each refusal has a test and a dry run lists uploads and deletions and writes nothing.
- [x] 2.3 Implement the execution half as one command that builds the FOI combined files, then uploads, purges, deletes and saves the manifest with the commit. Use provider-neutral environment variables. Verify with a fake zone that a failed upload leaves the old index and deletes nothing, that a failed deletion is retried next run, that a second run makes no writes, and that the command works with every `GITHUB_*` variable unset.
- [x] 2.4 Add the content type table. Verify a test fails if any extension in tracked `public/` files has no entry.
- [x] 2.5 Write failing tests, then build `scripts/check_site_parity.py` to compare status, sha256, type, CORS, byte ranges, directory redirects and 404s between two base URLs. Verify it reports each kind of difference against a local fixture server, and reports none when it compares the live site with itself.
- [x] 2.6 Document both scripts in `scripts/README.md` and `scripts/AGENTS.md`. Verify the documented commands run as written.
- [x] 2.7 Make the FOI workbook build reproducible: `write_xlsx` embeds the build time, so every build gives different bytes. Without this a repeated publish always uploads the file, and the two hosts never match. Do this before 2.3. Verify two builds at the same commit give identical files.

## 3. Bunny in parallel, then cutover

- [ ] 3.1 **(owner)** Create the `data` and `documents` storage zones in an EU region, one pull zone, and a purge-only API key. Store the credentials in a GitHub environment limited to `main`, and keep a copy in a password manager. Verify the workflow can read them and a PR from a branch cannot. *Done on 2026-12-20 except `BUNNY_PURGE_KEY` (scoped keys can only be created in the dashboard), the password manager copy, and the check that the workflow can read the credentials, which needs 3.3.*
- [x] 3.2 Configure the pull zone: the `/documents/*` storage rule, CORS, the missing-slash redirect, 600 s browser cache, and a real 404. Record the settings in a new `HOSTING.md` at the repo root, with how to publish by hand, roll back and replace a credential. Verify each with one request on the pull zone hostname.
- [x] 3.3 Add the Bunny publish workflow for pushes to `main` that change `public/`, and for manual runs, with the LFS cache from `ci.yml` and full commit history. It only prepares the checkout and credentials and calls `deploy_site.py`. Leave the Pages workflow running. Extend the workflow tests. Verify one merge publishes to both hosts. *Verified on 2026-12-21: manual dispatch from `main` published commit `ac8ad61f` (3,158 files unchanged, FOI manifest only) and a second run wrote nothing. A merge without a `public/` change does not trigger it; 8.1 checks a merge.*
- [x] 3.4 Run the parity check for the full file list, with Pages against the pull zone hostname at the same commit. Verify the only difference is the `.ndjson` type, and save the report in this change. *Report: `reports/parity-2026-12-21-pages-vs-bunny.json` (107 differences, all the `.ndjson` type). The comparison ran after both hosts served commit `ac8ad61f`.*
- [x] 3.5 In the web repo, run the document seed and the reference mirror against the pull zone hostname. Verify both give the same result as against the live host. *Run on 2026-12-21 against the pull zone hostname and the live host: the reference mirror was byte-identical (67 files) and the document seed produced identical output (5,360 files; 49 documents, 2 failed upstream on both).*
- [x] 3.6 Confirm the certificate for `data.publicinformation.ie` is active on the pull zone. Verify with a TLS request that sends that hostname to the pull zone address.
- [x] 3.7 **(owner)** Lower the DNS TTL, wait for the old TTL to pass, then point `data.publicinformation.ie` to the pull zone. Verify responses come from Bunny, the UptimeRobot monitors stay green, and the parity check passes on the real hostname against the local build. *Switched on 2026-12-21: `data` CNAME to `data-publicinformation-ie.b-cdn.net`, TTL 60. `build` against the real hostname passed (3,159 files, report saved), and `SITE_BASE_URL` now uses the real hostname. Owner to confirm the UptimeRobot monitors.*

## 4. Retire Pages

- [ ] 4.1 **(owner)** After seven days without a hosting fault, approve the retirement. Record the date and the monitor history in this change.
- [ ] 4.2 Remove `deploy-pages.yml` and the size guard, and disable Pages in the repo settings. Update `README.md`, `AGENTS.md`, `document-bundle-contract.md` section 2, `HOSTING.md` and `public/CHANGELOG.md`. Verify no current document says the site is served by GitHub Pages, and that the next merge publishes correctly.
- [ ] 4.3 Write failing tests, then generate `public/index.html` from `public/README.md` in place of the redirect, with a check that it is current. Update `tests/test_public_navigation.py`. Verify the root URL returns 200 with every dataset, the documents index and the guides, every link on it resolves, and nothing redirects to github.com.
- [ ] 4.4 **(owner)** Publish once from a local machine by following `HOSTING.md`. Verify it makes no writes when the commit is already live.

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
- Archive this change after the owner's review.
