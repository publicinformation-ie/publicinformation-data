# Tasks

Run this change the same way as `finish-documents-decoupling`: Opus writes the briefs and checks results, separate subagents implement and review, no credentials go to subagents, and no paid pipeline step runs. Use one branch and PR per stage.

## 1. Document archives

- [ ] 1.1 Rebuild all 49 archives from their extracted contents on macOS and on the Linux runner. Verify every SHA-256 matches `documents/index.json` on both. If any differ, stop and ask the owner.
- [ ] 1.2 Save a list of every path and SHA-256 in the built site, as the baseline for both stages.
- [ ] 1.3 Write failing tests, then build `scripts/build_document_bundles.py`: missing file, unexpected file, LFS pointer, hash mismatch, no network access.
- [ ] 1.4 Commit the archive-only files to LFS under `bundle_assets/`, make `publish_bundles` maintain them, and gitignore the archives. Verify that rebuilding one document leaves no unexplained diff, and that removing a document removes its files.
- [ ] 1.5 Run the build in `deploy_site.py`, CI and the manual Pages workflow. Verify the site matches the baseline.
- [ ] 1.6 Update the setup instructions here and the web repo's steps for the document seed. Verify the seed gives the same result before and after.
- [ ] 1.7 Record LFS storage before and after the merge.

## 2. Combined motions files

- [ ] 2.1 **(owner)** Accept or reject the one-time change of row order (design decision 4).
- [ ] 2.2 Write failing tests, then build the combined files from the per-council CSVs. Verify every CSV row and JSON-LD record equals the published one, including null and empty values. If any value cannot be recovered, stop and ask the owner.
- [ ] 2.3 Make `transform_motions.py` write the per-council files first, then run the build. Stamp `dct:modified` only when a per-council file changes.
- [ ] 2.4 Gitignore the current version's combined files in both folders. Run the build before publishing, status, semantics checks and tests that read them. Verify a clean checkout passes CI and the site differs from the baseline only in row order.
- [ ] 2.5 Document how to commit a version's combined files when a new version replaces it, with a test that a replaced version has them.
- [ ] 2.6 Update the motions README, changelog and setup instructions. Record LFS storage after the merge.

## Workflow follow-up

- Hold `curate-document-repairs` and large document batches until stage 1 is merged.
- Hold motions republishing until stage 2 is merged, where possible.
- When choosing a git host, require LFS support and check its AI contribution policy.
