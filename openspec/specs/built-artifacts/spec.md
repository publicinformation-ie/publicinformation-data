# built-artifacts Specification

## Purpose
Defines which published files are built from committed files instead of being committed, so that repeated copies of large generated files do not fill Git LFS.

## Requirements

### Requirement: Document archives are built from committed files
Document archives SHALL NOT be committed. One documented command SHALL build all of them from committed files, without network access.

#### Scenario: Build on a complete checkout
- **WHEN** the command runs on a checkout with its LFS files present
- **THEN** every archive listed in `documents/index.json` exists and matches its recorded SHA-256

#### Scenario: Archive does not match
- **WHEN** a built archive does not match its recorded SHA-256
- **THEN** the build fails, names the document, and nothing is published

#### Scenario: Content is an LFS pointer
- **WHEN** a file needed for an archive is a Git LFS pointer
- **THEN** the build fails and names the file

### Requirement: Publishing includes every built file
The publish SHALL treat every built file as part of the site, although git ignores it. It SHALL stop before its first write when a built file is missing.

#### Scenario: Built file is missing
- **WHEN** a publish starts and a document archive or combined motions file has not been built
- **THEN** the publish fails, names the file, and neither uploads nor deletes anything

#### Scenario: First publish after the change
- **WHEN** the site is published for the first time after a file stops being committed
- **THEN** that file is still served at its URL

### Requirement: Archive-only files are stored separately in LFS
Files that are published only inside a document archive SHALL be committed as separate files in Git LFS, outside `public/`.

#### Scenario: Document rebuilt with the same images
- **WHEN** a document's text changes and its images do not
- **THEN** no image is stored again in LFS

#### Scenario: Document removed
- **WHEN** a document is no longer published
- **THEN** its archive-only files are removed from the current tree
