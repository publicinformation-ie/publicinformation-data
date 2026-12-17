# Spec Delta

## MODIFIED Requirements

### Requirement: Bundle layout 3.1.0
A published bundle SHALL contain `meta.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`, and nothing else. `index.json` SHALL declare the current 3.x contract `version`, no lower than `3.2.0`, the minor version that adds companion fields to `meta.json` and `index.json`. A minor version SHALL only add files or fields. Paths SHALL be relative, with no leading `./` and no parent traversal. `<asset-id>` SHALL match `^p\d{3,4}-[ftg]\d{2}$`: `f` for a figure, `t` for a table image, `g` for a rasterised graphic page.

#### Scenario: No Markdown sections

- **WHEN** a 3.x bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md` and `full.html` are published inside the bundle and as loose files beside it

#### Scenario: Companion fields are an additive minor version

- **WHEN** `index.json` is written after companion fields are added
- **THEN** its `version` has major 3 and is at least `3.2.0`, and every field present under 3.1.0 is still present with the same meaning
