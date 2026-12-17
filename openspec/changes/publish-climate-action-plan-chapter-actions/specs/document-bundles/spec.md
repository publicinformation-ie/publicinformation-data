# Spec Delta

## MODIFIED Requirements

### Requirement: Bundle layout 3.1.0
A published bundle SHALL contain `meta.json`, `llms.txt`, `full.html`, `full.md`, `style.css`, `sections/<chapter-slug>/<section-slug>.html` and `assets/<asset-id>.webp`. It SHALL also contain `actions.json` when the document prints actions, as `bundle-action-files` defines, and nothing else. `index.json` SHALL declare the current 3.x contract `version`, at least the minor version that adds `actions.json` (3.2.0 if it lands first). A minor version SHALL only add files or fields. Paths SHALL be relative, with no leading `./` and no parent traversal. `<asset-id>` SHALL match `^p\d{3,4}-[ftg]\d{2}$`: `f` for a figure, `t` for a table image, `g` for a rasterised graphic page.

#### Scenario: No Markdown sections

- **WHEN** a 3.x bundle is built
- **THEN** it contains no `sections/**/*.md` file, every section file listed in `meta.json` ends in `.html` and exists in the bundle, and `style.css` exists at the bundle root

#### Scenario: Loose files keep their URLs

- **WHEN** a document is published
- **THEN** `llms.txt`, `full.md` and `full.html`, and `actions.json` when present, are published inside the bundle and as loose files beside it

#### Scenario: actions.json is an additive minor version

- **WHEN** `index.json` is written after `actions.json` is added
- **THEN** its `version` has major 3 and a higher minor than before, and every file and field present under 3.1.0 is still present with the same meaning
