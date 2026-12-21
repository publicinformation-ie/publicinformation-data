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

- [x] 3.1 **(owner)** Create the `data` and `documents` storage zones in an EU region, one pull zone, and a purge-only API key. Store the credentials in a GitHub environment limited to `main`, and keep a copy in a password manager. Verify the workflow can read them and a PR from a branch cannot. *Zones, pull zone, `data-site` environment (main only, password-manager copy tracked in the follow-up change) and scoped `BUNNY_PURGE_KEY` set by the owner; `deploy-bunny.yml` read them successfully on 2026-12-21.*
- [x] 3.2 Configure the pull zone: the `/documents/*` storage rule, CORS, the missing-slash redirect, 600 s browser cache, and a real 404. Record the settings in a new `HOSTING.md` at the repo root, with how to publish by hand, roll back and replace a credential. Verify each with one request on the pull zone hostname.
- [x] 3.3 Add the Bunny publish workflow for pushes to `main` that change `public/`, and for manual runs, with the LFS cache from `ci.yml` and full commit history. It only prepares the checkout and credentials and calls `deploy_site.py`. Leave the Pages workflow running. Extend the workflow tests. Verify one merge publishes to both hosts. *Verified on 2026-12-21: manual dispatch from `main` published commit `ac8ad61f` (3,158 files unchanged, FOI manifest only) and a second run wrote nothing. A merge without a `public/` change does not trigger it; 8.1 checks a merge.*
- [x] 3.4 Run the parity check for the full file list, with Pages against the pull zone hostname at the same commit. Verify the only difference is the `.ndjson` type, and save the report in this change. *Report: `reports/parity-2026-12-21-pages-vs-bunny.json` (107 differences, all the `.ndjson` type). The comparison ran after both hosts served commit `ac8ad61f`.*
- [x] 3.5 In the web repo, run the document seed and the reference mirror against the pull zone hostname. Verify both give the same result as against the live host. *Run on 2026-12-21 against the pull zone hostname and the live host: the reference mirror was byte-identical (67 files) and the document seed produced identical output (5,360 files; 49 documents, 2 failed upstream on both).*
- [x] 3.6 Confirm the certificate for `data.publicinformation.ie` is active on the pull zone. Verify with a TLS request that sends that hostname to the pull zone address.
- [x] 3.7 **(owner)** Lower the DNS TTL, wait for the old TTL to pass, then point `data.publicinformation.ie` to the pull zone. Verify responses come from Bunny, the UptimeRobot monitors stay green, and the parity check passes on the real hostname against the local build. *Switched on 2026-12-21: `data` CNAME to `data-publicinformation-ie.b-cdn.net`, TTL 60. `build` against the real hostname passed (3,159 files, report saved), and `SITE_BASE_URL` now uses the real hostname. Owner to confirm the UptimeRobot monitors.*


## Moved to the follow-up change

Stages 4 to 8 and the workflow follow-up moved to `openspec/changes/finish-documents-decoupling/tasks.md` when the completed hosting work was archived.
