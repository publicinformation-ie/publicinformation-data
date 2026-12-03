# Spec Delta

## MODIFIED Requirements

### Requirement: Image-only pages are machine-read and labelled

A page that a curator has listed under `ocr_pages` in `documents.yml`, and that is a full-page raster image with no meaningful text layer, SHALL be machine-read so its content is covered rather than silently dropped or papered over as furniture. Published content SHALL come from the selected document converter's OCR, and each page SHALL be identified as OCR'd from the converter's per-page extraction record. The legacy `ocr_pages` step SHALL keep serving the action-extraction chain unchanged and SHALL never modify the upstream page extraction. Text derived from OCR SHALL be marked as machine-read in the pipeline's intermediate records and in the published bundle (`data-ocr` on the section's blocks for those pages, and the section's `ocr_pages` in `meta.json`). OCR pages that return no text or low confidence SHALL be logged for human review. An OCR page that returns no text SHALL NOT count as covered. A page the converter OCR'd that is not listed under `ocr_pages` SHALL be logged as `UndeclaredOcrPage`, and the document SHALL NOT be published until a curator lists the page or the page's OCR is otherwise resolved.

#### Scenario: Image-only page is read

- **WHEN** a progress-report page is a full-page image with no text layer and is listed under `ocr_pages`
- **THEN** its converter OCR text is assigned to a section, the section's blocks for that page carry `data-ocr`, and `meta.json` lists the page under the section's `ocr_pages`

#### Scenario: OCR is opt-in per page

- **WHEN** a page is image-only but not listed under its document's `ocr_pages`, and the converter OCR'd it
- **THEN** an `UndeclaredOcrPage` error is logged and the document is not published until the curator resolves it

#### Scenario: Listed page is not scanned

- **WHEN** `ocr_pages` lists a page that has a real text layer, no full-page image, or does not exist
- **THEN** an `OcrPageNotScanned` error is logged

#### Scenario: OCR finds nothing

- **WHEN** the converter's OCR of an image-only page returns no text
- **THEN** the page remains a coverage gap, an `OcrEmpty` error is logged, and the document stays withheld

#### Scenario: Action extraction is unaffected

- **WHEN** the converter is switched for a report document
- **THEN** the legacy `ocr_pages` and `clean_text` outputs that action extraction reads are unchanged
