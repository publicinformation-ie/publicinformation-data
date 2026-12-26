# Spec Delta

## Purpose

Defines how `data.publicinformation.ie` is served and published, so that published URLs stay stable, deploys are safe to repeat, and the size of the corpus is not limited by the host.

## ADDED Requirements

### Requirement: The homepage is served by the data site
The root URL SHALL return a page that links to every published dataset, the documents index and the user guides. It SHALL NOT redirect to another host.

#### Scenario: Visitor opens the root URL
- **WHEN** a client requests `https://data.publicinformation.ie/`
- **THEN** it gets status 200 with the dataset list, and no redirect to github.com

#### Scenario: New dataset published
- **WHEN** a dataset is added to `public/latest/` but is missing from the homepage
- **THEN** CI fails and names the dataset

### Requirement: CI refuses an incomplete site tree
CI SHALL fail when a built file that the publish needs is missing from the built `public/` tree, or when a file under `public/` is still a Git LFS pointer. It SHALL report the reason, and SHALL NOT limit the size of the tree.

#### Scenario: Built file missing
- **WHEN** a combined FOI form, document archive or combined motions file is missing after the builds
- **THEN** CI fails and names the file and the command that builds it

#### Scenario: LFS content was not downloaded
- **WHEN** a file under `public/` is a Git LFS pointer
- **THEN** CI fails and names the file

### Requirement: Each automated publish is checked on the live site
After an automated publish, the workflow SHALL compare a sample of live files with the published commit, and SHALL fail when any differs. The sample SHALL always include the homepage and the main indexes, and the other files SHALL vary by commit.

#### Scenario: Live file differs
- **WHEN** a sampled live file does not match the published commit after a retry
- **THEN** the workflow fails and names the file

## REMOVED Requirements

### Requirement: The site stays within its host's size limit

**Reason**: The limit belonged to GitHub Pages, which was retired on 2026-12-22. The active host does not limit the size of the published site.

**Migration**: The missing-file and Git LFS pointer checks that ran with the size guard are kept, restated in "CI refuses an incomplete site tree". Restoring GitHub Pages is described in `HOSTING.md` and needs the tree to be under 1,000,000,000 bytes.
