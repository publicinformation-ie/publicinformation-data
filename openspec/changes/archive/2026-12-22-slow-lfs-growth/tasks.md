# Tasks

Run this change the same way as `finish-documents-decoupling`: Opus writes the briefs and checks results, separate subagents implement and review, no credentials go to subagents, and no paid pipeline step runs. Use one branch and PR per stage. Leave PRs for the owner to merge.

**Approved by the owner on 2026-12-21**
- Stage 1, starting with the test in 1.1.
- Stage 2, including the one-time change of row order in the combined motions files.

**Before starting**
- LFS files must be present locally. Do not run a full `git lfs pull` in a new clone: it uses about 820 MB of the monthly allowance. A git worktree of the main checkout shares its LFS files.
- LFS usage: `gh api "organizations/publicinformation-ie/settings/billing/usage?year=<year>&month=<month>"`. Storage is reported in gigabyte-hours per day.
- Never merge a PR whose `deploy_site.py all --dry-run` shows an unexplained deletion. A dry run against Bunny needs the owner's credentials. Without them, publish `main` to `--target local:<dir>`, then run the branch as a dry run against the same folder.

## 1. Document archives

- [x] 1.1 Rebuild all 49 archives from their extracted contents on macOS and on the Linux runner. Verify every SHA-256 matches `documents/index.json` on both. If any differ, stop and ask the owner. The Linux test can run in a temporary workflow on a branch, using the LFS cache steps from `ci.yml`. *Passed on 2026-12-21: 49 of 49 match on macOS (zlib 1.2.12) and Linux (zlib 1.3.1).*
- [x] 1.2 Save a list of every path and SHA-256 in the built site, as the baseline for both stages.
- [x] 1.3 Write failing tests, then build `scripts/build_document_bundles.py`: missing file, unexpected file, LFS pointer, hash mismatch, no network access.
- [x] 1.4 Write failing tests, then extend the built-files list in `src/lib/site_files.py` to cover the archives in the documents part, as in design decision 4. Update `deploy_site.py` and `check_site_size.py`. Verify that a missing archive stops the publish before any write, and that built archives are never planned for deletion.
- [x] 1.5 Commit the archive-only files to LFS under `bundle_assets/`, make `publish_bundles` maintain them, and gitignore the archives. Replace `test_bundles_and_index_are_lfs_tracked` with tests for the new rules. Verify that rebuilding one document leaves no unexplained diff, and that removing a document removes its files.
- [x] 1.6 Run the build in `deploy_site.py`, CI and the manual Pages workflow. Verify the site matches the baseline and the dry run plans no deletions.
- [x] 1.7 Update the setup instructions here and the web repo's steps for the document seed. Verify the seed gives the same result before and after. *The seed of 49 documents gave the same 5,362 files from `main` and from this branch. The web repo note is in its own PR.*
- [x] 1.8 After the merge, verify on the live site that all 49 archives return their recorded SHA-256. Record LFS storage before and after. *2026-12-21: 49/49 match after a manual deploy (the push deploy was skipped: the merge changed more than 300 files). LFS storage before: about 5.27 GB (126.49 GB-hours on 2026-12-20); after: about 263 MB more expected, confirm from the 2026-12-22 daily figure.*

## 2. Combined motions files

- [x] 2.1 **(owner)** Accept or reject the one-time change of row order (design decision 5). *Accepted on 2026-12-21.*
- [x] 2.2 Write failing tests, then build the combined files from the per-council CSVs. Verify every CSV row and JSON-LD record equals the published one, with an empty cell read as an absent field. If any value cannot be recovered, stop and ask the owner.
- [x] 2.3 Make `transform_motions.py` write the per-council files first, then run the build. Stamp `dct:modified` only when a per-council file changes.
- [x] 2.4 In one PR, add the four current combined files to the built-files list and gitignore them in both folders. Run the build before publishing, status, semantics checks and tests that read them. Verify a missing file stops the publish, the dry run plans no deletions, a clean checkout passes CI, and the site differs from the baseline only in row order.
- [x] 2.5 Document how to commit a version's combined files when a new version replaces it, with a test that a replaced version has them.
- [x] 2.6 Update the motions README, changelog and setup instructions. After the merge, verify all four live files match the build, and record LFS storage. *2026-12-21: all four live files match the build (53,519 rows). LFS storage: 127.43 GB-hours on 2026-12-21 (about 5.31 GB averaged over the day), against 126.49 on 2026-12-20. The first full day after both merges is 2026-12-22, not yet complete when recorded.*

## Workflow follow-up

- Hold `curate-document-repairs` and large document batches until stage 1 is merged.
- Hold motions republishing until stage 2 is merged, where possible.
- When choosing a git host, require LFS support and check its AI contribution policy.
