# Proposal

## Why

GitHub's free plan allows 10 GiB of Git LFS storage. The repo holds about 5.4 GB and added about 3.8 GB in December 2026, so it would reach the limit in about six weeks. The owner will not pay for more.

LFS stores a full copy of a file each time it changes. Two kinds of generated file caused 90% of December's growth:

| Source | Added in December | Share |
|---|---|---|
| Document archives (`bundle.tar.gz`) | 2.4 GB | 63% |
| Combined motions files | 1.0 GB | 27% |
| Everything else | 0.35 GB | 9% |

LFS itself stays. The project adopted it to keep large generated files from bloating history and diffs. Of 105 merges that changed LFS data files, 21 would have shown more than 20,000 changed lines in ordinary git, and the largest about 2 million.

## What Changes

- Stop committing document archives. Commit the files that exist only inside them, mostly images, to LFS as separate files, and build the archives when publishing.
- Stop committing the combined motions files for the current version, in both its version folder and `latest/`. Build them from the per-council CSVs, which are already in ordinary git.
- Commit the combined motions files of a version once, when a newer version replaces it.
- **One-time published change:** the rows in the combined motions files change order. No row or value changes. The owner accepted this on 2026-12-21.

**Not in this change:** removing LFS, moving other files out of LFS, rewriting history, or choosing a git host.

## Capabilities

### New Capabilities
- `built-artifacts`: which published files are built from committed files, and how the build is checked.

### Modified Capabilities
- `motions-dataset`: where the combined files come from, and their row order.

## Impact

- **LFS growth:** at December's pace, about 0.7 GB a month instead of 3.8 GB. The limit is then about seven months away. New documents and motions releases shorten this.
- **Git size:** almost unchanged.
- **Published URLs:** unchanged.
- **Code:** `.gitattributes`, `.gitignore`, `publish_bundles`, `transform_motions.py`, `build_status.py`, `deploy_site.py`, `site_files.py`, `check_site_size.py`, the workflows, and a build script for each kind of file.
- **Local use:** a fresh checkout must run the builds before anything reads these files. The web repo's document seed is one such reader.
