# Proposal

## Why

The repo depends on Git LFS, and GitHub's free plan allows 10 GiB of LFS storage and 10 GiB of downloads a month. November's downloads stopped at that limit. LFS storage grew from about 1.7 GB to 5.3 GB between 1 and 21 December 2026. The owner has decided not to pay for more.

LFS also limits where the repo can move, because each host sets its own LFS quota. Codeberg is ruled out for a separate reason: the owner reports that it does not allow AI contributions.

LFS is a poor fit for these files. It stores a full copy of every version, while ordinary git stores differences and stores an unchanged file once.

## What Changes

- Store the JSON, JSON-LD, CSV and XLSX files that are now in LFS as ordinary git files.
- Stop committing document archives (`bundle.tar.gz`). Commit the files that exist only inside them, mostly images, and rebuild the archives when publishing.
- Remove LFS steps from CI, publishing and release workflows, and from the setup instructions.
- Add a check that no file is in LFS and that no committed file is close to GitHub's 100 MB file limit.

**Not in this change:** rewriting git history, deleting old LFS objects, choosing a new git host, or changing any published URL or file format.

## Capabilities

### New Capabilities
- `repository-storage`: how large and generated files are stored, so the repo works on any git host without LFS.

## Impact

- **Repo size:** measured estimate is about 214 MiB today to about 510 MiB.
- **Published site:** no URL changes.
- **Code:** `.gitattributes`, `.gitignore`, `publish_bundles`, `deploy_site.py`, a new archive build script, and the workflows.
- **Local use:** archives must be built before anything reads them from `public/documents/`. The web repo's document seed is one such reader.
- **Old commits:** checking out large files from before this change still needs GitHub LFS.
