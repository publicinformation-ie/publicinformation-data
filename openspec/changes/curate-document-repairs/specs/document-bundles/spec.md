## ADDED Requirements

### Requirement: Status glyph maps accept alias keys and image placeholders
A `status_glyphs` map in `documents.yml` SHALL apply when its key is a literal glyph, a named alias (for example `tick`) or the image placeholder that the converter emits for a glyph image. A map whose keys match nothing in the document SHALL log `UnmappedStatusGlyph` for each glyph found, and the cells SHALL stay unchanged.

#### Scenario: Alias key maps a tick glyph
- **WHEN** a document declares `status_glyphs: {tick: Delivered}` and a status cell holds the tick glyph
- **THEN** the published HTML and `full.md` cell reads `[Delivered]`

#### Scenario: Image placeholder maps to text
- **WHEN** a status cell holds the converter's image placeholder for a declared glyph
- **THEN** the published cell reads the mapped status word
