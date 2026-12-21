# Design

## Context

Why LFS is used, from earlier records:

- **July 2026** (`docs/superpowers/plans/2026-07-04-untrack-ephemeral-outputs-protect-lfs.md`, not committed): LFS was chosen for the "large/growing blob, don't want repeated diffs bloating history" case.
- **September 2026** (`docs/superpowers/specs/2026-09-26-repo-size-reduction-design.md`, not committed): history was cut down before the move to GitHub. The goal was no file over 1 MB in ordinary git. Small outputs stayed in ordinary git because it "keeps diffs reviewable".
- **November 2026** (archived change `foi-outputs-out-of-lfs`): FOI data left LFS only after being split into one file per body. The combined files are built and not committed.

Measured on 2026-12-21:

- 555 committed archive versions total 2.6 GB. They contain 354 MB of distinct images and about 90 MB of distinct HTML, because most rebuilds repeat the images.
- At HEAD, 252 MB of images and 11.5 MB of section HTML exist only inside archives. The other members are already committed beside them.
- `public/latest/motions/` and `public/v3.1.0/motions/` hold identical combined files. LFS stores identical files once, so building only `latest/` would save nothing.
- The per-council CSVs contain exactly the same 53,519 rows as the combined CSV, in a different order.

## Goals / Non-Goals

**Goals:** cut LFS growth by about 80%; add no large diffs to PRs; keep published URLs and content; keep the repo able to rebuild the site by itself.

**Non-Goals:** leaving LFS, reducing what LFS already holds, or lowering the size of a full LFS download.

## Decisions

### 1. Archive contents in LFS, archives built
Archive-only files go in `pipelines/document_pipeline/bundle_assets/<doc_slug>/`, with every file there in LFS. An unchanged image is then stored once, and changed HTML adds no diff to a PR. The folder is outside `public/`, so it creates no new URLs.

`scripts/build_document_bundles.py` combines them with the committed files and writes `public/documents/<doc_slug>/bundle.tar.gz`, which becomes gitignored. The build fails if an archive does not match the SHA-256 in `documents/index.json`.

*Images in ordinary git* was rejected: it adds about 250 MB of binary files to every clone and goes against the September decision.

### 2. Prove the archives match across machines first
Compressed bytes can depend on the compression library, which may differ between macOS and the Linux runner. Task 1.1 tests this before anything changes. If they differ, stop and return to the owner with options.

### 3. Build the current motions version, commit a version once
The per-council CSVs become the source for the combined files, as the per-body files are for FOI. One script writes the current version folder and `latest/`. When a new version starts, the last build of the old one is committed to LFS and not changed again. Already published older versions are not touched.

A combined motions version is about 77 MB. It was rewritten many times in December, so this removes almost all of its growth.

### 4. Fixed row order
The build sorts by council, meeting date, then motion id, the order the per-council files already use. The current order cannot be recovered from those files. Keeping it would need an extra committed order file that changes with every update.

### Alternatives rejected
- **Remove LFS:** brings back the large diffs and history growth that LFS was adopted to prevent. Hiding diffs with git attributes does not stop the history growth.
- **Run our own LFS storage:** adds a service or custom software to maintain, and keeps the repeated copies.
- **Change nothing:** the limit is about six weeks away.

## Risks / Trade-offs

- **[A reader finds a file missing locally]** → Setup instructions and error messages name the build commands. Tests and `build_status.py` run after the builds in CI.
- **[Null and empty values differ between CSV and JSON-LD]** → Compare every record before switching. If a value cannot be recovered from the CSV, stop.
- **[`dct:modified` changes on every build]** → Update it only when a per-council file changes, as FOI does.
- **[LFS storage still grows]** → Record it after each stage. Review at 8 GB.
- **[A future git host]** → It must support LFS, with room for about 6 GB if the full history moves.

## Migration Plan

Two PRs that do not depend on each other: archives first, then motions. Each must publish with no unexpected differences. Reverting a PR restores the LFS pointers, whose files remain on GitHub.

## Open Questions

- Does the owner accept the one-time change of row order in the combined motions files? Stage 2 waits for this. Stage 1 does not.
