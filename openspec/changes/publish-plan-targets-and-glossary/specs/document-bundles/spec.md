# Spec Delta

## MODIFIED Requirements

### Requirement: Bundle layout 3.1.0
A published bundle SHALL contain `meta.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`, plus optional `targets.json` and `glossary.json` (this change), `term-aliases.json` on the newest edition, and the other optional files defined by sibling changes when applicable (`toc.json`, `actions.json`, `coverage.json`, `crosswalk.json`, `changelog.json`, `action-register.json`), and nothing else. `index.json` SHALL declare the current 3.x contract `version`, at least the minor version that adds these optional files. A minor version SHALL only add files or fields. Paths SHALL be relative, with no leading `./` and no parent traversal.

#### Scenario: No Markdown sections

- **WHEN** a 3.x bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md`, `full.html` and `toc.json`, plus `targets.json`, `glossary.json`, `term-aliases.json` and each other optional file it applies to, are published inside the bundle and as loose files beside it

#### Scenario: Optional files are an additive minor version

- **WHEN** `index.json` is written after these files are added
- **THEN** its `version` has major 3 and a higher minor than before, and every field present under 3.1.0 is still present with the same meaning
