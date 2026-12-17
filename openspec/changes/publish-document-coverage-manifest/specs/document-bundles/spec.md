# Spec Delta

## MODIFIED Requirements

### Requirement: Bundle layout 3.1.0
A published bundle SHALL contain `meta.json`, `toc.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`. It SHALL also contain `actions.json` when the document prints actions, as `bundle-action-files` defines, plus optional `coverage.json` (this change) and the other optional files defined by sibling changes when applicable (`crosswalk.json`, `changelog.json`, `action-register.json`, `targets.json`, `glossary.json`, `term-aliases.json`), and nothing else. Per-section Markdown SHALL NOT be inside the bundle; it is published loose only. `index.json` SHALL declare the current 3.x contract `version`, no lower than `3.5.0`, the minor version that adds `actions.json` (`toc.json` and loose per-section Markdown arrived in 3.3.0; companions in 3.2.0). A minor version SHALL only add files or fields. Paths SHALL be relative, with no leading `./` and no parent traversal. `<asset-id>` SHALL match `^p\d{3,4}-[ftg]\d{2}$`: `f` for a figure, `t` for a table image, `g` for a rasterised graphic page.

#### Scenario: No Markdown sections

- **WHEN** a 3.x bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md`, `full.html` and `toc.json`, plus `actions.json` when the document prints actions and `coverage.json` and each other optional file it applies to, are published inside the bundle and as loose files beside it, and each section's Markdown file is published loose at the path named by its `md_file`

#### Scenario: toc.json is an additive minor version

- **WHEN** `index.json` is written after `toc.json` is added
- **THEN** its `version` has major 3 and is at least `3.3.0`, and every file and field present under 3.1.0 is still present with the same meaning

#### Scenario: Companion fields are an additive minor version

- **WHEN** `index.json` is written after companion fields are added
- **THEN** its `version` has major 3 and is at least `3.2.0`, and every field present under 3.1.0 is still present with the same meaning

#### Scenario: actions.json is an additive minor version

- **WHEN** `index.json` is written after `actions.json` is added
- **THEN** its `version` has major 3 and is at least `3.5.0`, and every file and field present under 3.1.0 is still present with the same meaning

#### Scenario: Optional files are an additive minor version

- **WHEN** `index.json` is written after these files are added
- **THEN** its `version` has major 3 and a higher minor than before, and every file and field present under 3.1.0 is still present with the same meaning

## ADDED Requirements

### Requirement: index.json carries per-document coverage flags

Each `index.json` `documents[]` entry SHALL carry `coverage_flags`, a sorted list of short codes derived from `coverage.json`, or an empty list. The codes are defined by `document-coverage`. The index SHALL reflect the latest coverage result even when the document's bundle was not rebuilt.

#### Scenario: Flagged document

- **WHEN** `climate-action-plan-2024` has a missing action or part in its coverage manifest
- **THEN** its `index.json` entry has a non-empty `coverage_flags` list containing the matching code

#### Scenario: No coverage data

- **WHEN** an `index.json` entry has no coverage result
- **THEN** `coverage_flags` is empty and consumers treat it as no flags
