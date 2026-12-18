# Spec Delta

## MODIFIED Requirements

### Requirement: Bundle layout 3.1.0
A published bundle SHALL contain `meta.json`, `toc.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`. It SHALL also contain `actions.json` when the document prints actions, as `bundle-action-files` defines, and the optional files defined by other changes when applicable: `crosswalk.json`, `changelog.json` and `action-register.json` for the newer/newest edition of a series pair, `coverage.json`, `targets.json`, `glossary.json` and `term-aliases.json`, and nothing else. Per-section Markdown SHALL NOT be inside the bundle; it is published loose only. `index.json` SHALL declare the current 3.x contract `version`, no lower than `3.5.0`, the minor version that adds `actions.json` (`toc.json` and loose per-section Markdown arrived in 3.3.0; companions in 3.2.0). A minor version SHALL only add files or fields. Paths SHALL be relative, with no leading `./` and no parent traversal. `<asset-id>` SHALL match `^p\d{3,4}-[ftg]\d{2}$`: `f` for a figure, `t` for a table image, `g` for a rasterised graphic page.

#### Scenario: No Markdown sections

- **WHEN** a 3.x bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md`, `full.html` and `toc.json`, plus `actions.json` when the document prints actions and each optional file it applies to (`crosswalk.json`, `changelog.json`, `action-register.json`), are published inside the bundle and as loose files beside it, and each section's Markdown file is published loose at the path named by its `md_file`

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

### Requirement: index.json carries each document's role and the plans it reports on

Each `index.json` `documents[]` entry SHALL carry `role` (`plan`, `report` or null), `reports_on` (a list of doc slugs, or null) and `status_annex_url` (the declared status annex URL, or null), copied from the curated entry. A single `reports_on` slug SHALL be published as a one-item list. Every listed slug SHALL be a document in the curated corpus.

#### Scenario: Legacy progress report

- **WHEN** `index.json` is written
- **THEN** `climate-action-plan-2026-q1-q2-legacy-progress-report` has `role` `report`, `reports_on` listing the 2025, 2024 and 2023 annex slugs in curated order, and `status_annex_url` ending `Climate_Action_Plan_Q1__Q2_2026_Annex.xlsx`

#### Scenario: Single plan slug

- **WHEN** a report's curated `reports_on` is one slug
- **THEN** `index.json` publishes it as a one-item list

#### Scenario: Document outside a series

- **WHEN** a document has no curated `role`
- **THEN** its `role`, `reports_on` and `status_annex_url` are null, and its other fields are unchanged

#### Scenario: Reported-on plan is held

- **WHEN** a listed slug names a held document, such as `climate-action-plan-2023-annex-of-actions`
- **THEN** it is still listed, and consumers find it in `index.json` `failed[]`
