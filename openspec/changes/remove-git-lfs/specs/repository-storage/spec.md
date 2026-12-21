# Spec Delta

## Purpose

Defines how large and generated files are stored, so that the repository can be cloned, checked and published from any git host without Git LFS.

## ADDED Requirements

### Requirement: The repository does not use Git LFS
No tracked file on `main` SHALL be a Git LFS pointer, and no attribute rule SHALL send a file to LFS.

#### Scenario: Clone without LFS installed
- **WHEN** the current `main` is cloned on a machine without Git LFS
- **THEN** every tracked file has its real content

#### Scenario: LFS rule added
- **WHEN** a change adds an LFS rule or commits an LFS pointer
- **THEN** the storage test fails and names the rule or file

### Requirement: Committed files stay within git host limits
CI SHALL fail when a tracked file is larger than 90,000,000 bytes.

#### Scenario: File too large
- **WHEN** a tracked file exceeds the limit
- **THEN** the storage test fails and reports its path and size

### Requirement: Document archives are built from committed files
Document archives SHALL NOT be committed. One documented command SHALL build all of them from committed files, without network access.

#### Scenario: Build on a clean checkout
- **WHEN** the command runs on a clean checkout
- **THEN** every archive listed in `documents/index.json` exists and matches its recorded SHA-256

#### Scenario: Archive does not match
- **WHEN** a built archive does not match its recorded SHA-256
- **THEN** the build fails, names the document, and nothing is published

### Requirement: Changing storage does not change published content
Moving a file out of LFS SHALL leave its published URL and bytes unchanged.

#### Scenario: Comparison after conversion
- **WHEN** the site built after the conversion is compared with the site built before it
- **THEN** the same paths exist with the same SHA-256, apart from the recorded commit in the FOI manifest
