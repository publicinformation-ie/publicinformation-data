# Tasks

Run this change the same way as `finish-documents-decoupling`: Opus writes the briefs and checks results, separate subagents implement and review, no credentials go to subagents, and no paid pipeline step runs. Use one branch and PR per stage.

## 1. Document archives

- [ ] 1.1 Rebuild all 49 archives from their extracted contents on macOS and on the Linux runner. Verify every SHA-256 matches `documents/index.json` on both. If any differ, stop and ask the owner.
- [ ] 1.2 Save a list of every path and SHA-256 in the built site, as the baseline for later comparisons.
- [ ] 1.3 Write failing tests, then build `scripts/build_document_bundles.py`: missing asset, unexpected asset, hash mismatch, no network access.
- [ ] 1.4 Commit the archive-only files under `bundle_assets/`, make `publish_bundles` maintain them, and gitignore the archives. Verify a rebuild of one document leaves no unexplained diff, and that removing a document removes its assets.
- [ ] 1.5 Run the build in `deploy_site.py`, CI and the manual Pages workflow. Verify the site matches the baseline.
- [ ] 1.6 Update the web repo's setup steps for the document seed. Verify the seed gives the same result before and after.

## 2. Text files

- [ ] 2.1 Write failing tests for LFS rules, LFS pointers and the 90 MB limit.
- [ ] 2.2 Remove the LFS rules and convert the remaining files. Verify every file has the same SHA-256 as before, the built site matches the baseline, and `git lfs ls-files` is empty.

## 3. Workflows and documentation

- [ ] 3.1 Remove LFS steps from every workflow and update the workflow tests. Verify CI and one Bunny publish pass without LFS.
- [ ] 3.2 Update `README.md`, `AGENTS.md`, `HOSTING.md` and `scripts/README.md`. Verify a fresh clone without LFS installed can run all checks by following them.
- [ ] 3.3 Compare the live site with a local build. Verify no differences.
- [ ] 3.4 Record the repo size, checkout time and GitHub LFS usage after the change.

## Workflow follow-up

- Hold `curate-document-repairs` and large document batches until stage 1 is merged.
- Do task 7.2 of `finish-documents-decoupling` (one command for all checks), then choose a git host. Its AI contribution policy is a selection requirement.
- Keep a backup of the local LFS objects (6.1 GB) before ever leaving GitHub, because old commits need them.
