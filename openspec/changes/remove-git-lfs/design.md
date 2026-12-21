# Design

## Context

Measured on `main` at `e76f1d56` on 2026-12-21:

| Content now in LFS | Size at HEAD | In ordinary git |
|---|---|---|
| JSON, JSON-LD, CSV, XLSX | 559 MB | 40 MiB packed |
| 49 document archives | 260 MB | About 252 MB of images, plus 11.5 MB of section HTML before compression |

- The full LFS history of the text formats is 2,880 versions and 1.9 GB. It packed to 203 MiB as ordinary git, so growth is slow.
- The archive history is 555 versions and 2.6 GB. It contains only 354 MB of distinct images, because most rebuilds change text and repeat the images.
- The other archive members are already committed beside the archive.
- `publish_bundles` already writes archives with fixed timestamps and ordering. `documents/index.json` records each archive's SHA-256.
- FOI data moved from LFS to ordinary git earlier, with combined files built at publish time. This change extends that pattern.
- The largest committed files would be the motions JSON-LD files, at 46.5 MB. GitHub warns at 50 MB and refuses files over 100 MB.

## Goals / Non-Goals

**Goals:** no LFS dependency for new work; identical published bytes; no new service or cost.

**Non-Goals:** shrinking history, moving host, moving old dataset versions, or changing the bundle contract.

## Decisions

### 1. Ordinary git for text formats
Remove the LFS rules and re-add the files with `-text`, so their bytes are unchanged.

### 2. Commit archive contents, build archives
Archive-only files go in `pipelines/document_pipeline/bundle_assets/<doc_slug>/`. This is outside `public/`, so they do not become new URLs or count towards the site size. `scripts/build_document_bundles.py` combines them with the committed files and writes `public/documents/<doc_slug>/bundle.tar.gz`, which becomes gitignored. The build fails if the result does not match the SHA-256 in `index.json`.

### 3. Prove the archives match across machines first
The compressed bytes can depend on the compression library, which may differ between macOS and the Linux runner. The first task tests this. If they differ, stop and return to the owner with options, such as fixing the compressor or recording the hash at publish time.

### 4. No history rewrite
Old commits keep their LFS pointers. This leaves about 5.4 GB in GitHub LFS, which is below the free limit and stops growing. A rewrite would change every commit id and break links to them. It can be reconsidered when the repo moves host.

### Alternatives rejected
- **Pay GitHub:** ruled out by the owner.
- **LFS files on Bunny:** needs custom transfer software or a service on every machine that uses the repo, and still stores a full copy of each version.
- **Images only on Bunny:** keeps git smaller, but the repo alone could no longer rebuild the site. Reconsider if images outgrow git.

## Risks / Trade-offs

- **[Images make the repo larger]** → About 5 MB per new document. Report the repo size in CI, and review image storage at 1.5 GB.
- **[Large files grow towards 100 MB]** → A test fails at 90 MB, naming the file. The motions files are already split per body, so the combined ones can be built at publish time later.
- **[A reader finds no archive locally]** → The build script's error and the setup instructions name the command to run.
- **[Open branches conflict]** → Convert when no other data PR is open.

## Migration Plan

Three PRs: archives, then text files, then workflows and documentation. LFS steps stay in the workflows until no file uses LFS. Each PR must publish with no unexpected content changes. Reverting a PR restores the LFS pointers, whose objects remain on GitHub.

## Open Questions

None that block the start. The result of task 1.1 decides whether the archive design stands.
