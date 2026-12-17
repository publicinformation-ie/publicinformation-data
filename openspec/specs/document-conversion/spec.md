# document-conversion Specification

## Purpose
Converts each curated source PDF locally into page-addressed content blocks (text, tables, figures, OCR) with a pinned layout-model converter, so later steps can assemble published HTML without a paid API and with an explicit, reversible choice of converter.

## Requirements

### Requirement: Page-addressed conversion output
The conversion step SHALL emit, for every converted document, an ordered list of blocks. Each block SHALL carry its 1-based source page, its bounding box in PDF points (top-left origin, same frame as page extraction), a block type, and its content as HTML. A block SHALL never span two pages.

#### Scenario: Block positions are comparable with the structure tree
- **WHEN** a document is converted and its structure tree places a section start at page 12, y = 300 pt
- **THEN** every block on page 12 has a bounding box in the same point frame, so whether it lies above or below y = 300 is decidable without rescaling

#### Scenario: Converter output lacking page positions
- **WHEN** the converter returns content for a document without a page number or bounding box on some block
- **THEN** a `ConversionUnpositioned` error is logged for that document and no blocks are emitted for it

### Requirement: Explicit converter selection
The converter SHALL be chosen per document by a pipeline-level default plus an optional per-document `converter` field in `documents.yml`, whose only valid values are `marker` and `docling`. Any other value SHALL be process-fatal, like other malformed `documents.yml` entries. The selection SHALL never change at run time.

#### Scenario: Document without a converter field
- **WHEN** a document has no `converter` field and the pipeline default is `marker`
- **THEN** it is converted with Marker

#### Scenario: Per-document rollback
- **WHEN** a document declares `converter: docling`
- **THEN** it is converted with Docling, and every other document is unaffected

#### Scenario: Converter failure does not fail over
- **WHEN** the selected converter exits with an error on a document
- **THEN** a `ConversionFailed` error is logged with the converter, version and exit detail, no blocks are emitted for that document, and no other converter is tried

#### Scenario: Invalid converter value
- **WHEN** a document declares `converter: mineru`
- **THEN** loading `documents.yml` fails before any step runs

### Requirement: Per-document converter options
A document SHALL be able to override individual options of its converter's configuration with a `converter_options` mapping in `documents.yml`. The override SHALL apply to that document alone; every other document SHALL be converted with the committed configuration. An option the converter does not define, or one the pipeline manages itself (output format, page range), SHALL be process-fatal at load time.

#### Scenario: OCR a document whose text layer is unusable
- **WHEN** a document sets `converter_options: {force_ocr: true}`
- **THEN** its converter runs its recogniser on every page, and the published text comes from that recognition rather than the PDF text layer

#### Scenario: Unknown option
- **WHEN** a document declares a `converter_options` key its converter's `config.json` does not define
- **THEN** loading `documents.yml` fails before any step runs

### Requirement: Pinned, isolated converter runtimes
Each converter SHALL run from its own pinned environment, isolated from the pipeline's main environment. The pins SHALL be: Marker `marker-pdf==1.10.2` with `surya-ocr==0.17.1` and `six==1.17.0` on torch; Docling `2.151.1`. The step SHALL refuse to run a converter whose installed version differs from its pin.

#### Scenario: Version drift
- **WHEN** the Marker environment reports `marker-pdf` 2.2.0
- **THEN** the step logs `ConverterVersionMismatch` and converts nothing with that converter

### Requirement: Content-addressed conversion cache
Conversion results SHALL be cached under a key of source sha256, converter name, converter version and a hash of the converter configuration in effect for that document (the committed configuration, or the merged per-document `converter_options`). A run whose key is unchanged SHALL reuse the cached result without invoking the converter. A cache entry SHALL be written atomically so an interrupted conversion leaves no partial entry.

#### Scenario: Unchanged document is not reconverted
- **WHEN** the pipeline is re-run with `--force` and a document's PDF, converter and config are unchanged
- **THEN** its blocks come from the cache and the converter is not started

#### Scenario: Config change invalidates the cache
- **WHEN** the committed converter configuration changes
- **THEN** every document selecting that converter is reconverted

#### Scenario: Per-document options invalidate one cache entry
- **WHEN** a document's `converter_options` change and no other document's configuration does
- **THEN** only that document is reconverted; every other document's cached blocks are reused

#### Scenario: Interrupted conversion
- **WHEN** a conversion is killed partway through a document
- **THEN** the next run finds no cache entry for it and converts it from scratch

### Requirement: Local models and storage placement
Conversion SHALL run on the local machine with no network call other than a one-time model download. Model files, converter environments and the conversion cache SHALL be stored under one configurable root that is gitignored. The step SHALL refuse to start if that root lies on a volume with less than a configured minimum of free space.

#### Scenario: Low disk
- **WHEN** the storage root's volume has less free space than the configured minimum
- **THEN** the step logs `InsufficientDiskSpace` and converts nothing

### Requirement: Deterministic conversion
For a given cache key, conversion SHALL produce byte-identical blocks across runs. A converter upgrade SHALL NOT be adopted until a determinism check over at least one multi-page document passes.

#### Scenario: Determinism check after an upgrade
- **WHEN** a converter pin is changed
- **THEN** the change includes a determinism check converting the same document twice with the cache bypassed, and the two outputs compare byte-identical

### Requirement: Converter provenance
Every converted document's record SHALL name the converter and its exact version and configuration hash, so that published bundles can state how their content was produced.

#### Scenario: Provenance is carried to the record
- **WHEN** a document is converted with Marker 1.10.2
- **THEN** its conversion record states `converter: marker`, `converter_version: 1.10.2` and the configuration hash

### Requirement: Upstream outputs are never rewritten
The conversion step SHALL read only the source PDFs and `documents.yml`, and SHALL NOT modify the output of any other step.

#### Scenario: Legacy chain is untouched
- **WHEN** conversion runs over the whole corpus
- **THEN** the outputs of `extract_pages`, `ocr_pages`, `clean_text`, `detect_structure` and `extract_figures` are byte-identical before and after
