# graphic-page-rasterisation Specification

## Purpose
Publishes infographic and vector-map pages, which no converter reads correctly, as one faithful page image. Pages are proposed by a classifier and confirmed by a curator, so a page is never rasterised by auto-detection alone.

## Requirements

### Requirement: Graphic-page candidates across the corpus
A classifier SHALL score every page of every curated document from its extracted vector drawings and text blocks. It SHALL flag a page as a candidate when the page is dominated by vector paths and carries few real text blocks. The thresholds SHALL be committed configuration. Every run SHALL report the candidate set for the whole corpus.

#### Scenario: Known vector map pages are candidates
- **WHEN** the classifier runs over `gda-cycle-network-plan-2022`
- **THEN** cycle plan pp. 3 and 4 are flagged as candidates

#### Scenario: Scanned infographic is curator-declared, not detected
- **WHEN** the classifier runs over `climate-action-plan-2025-q4-progress-report`, whose p. 12 is a full-page scanned image with no vector paths, and p. 12 is listed in `graphic_pages`
- **THEN** p. 12 is not a candidate, a `GraphicPageNotCandidate` error is logged for review, and p. 12 is still rasterised

#### Scenario: Text pages with figures are not candidates
- **WHEN** the classifier runs over `gda-transport-strategy-2022-2042`
- **THEN** pp. 188 and 218 (body text with figures) are not flagged

### Requirement: Rasterisation is opt-in per page
A page SHALL be rasterised only when it is listed under its document's `graphic_pages` in `documents.yml`. A listed page that the classifier does not flag, and a flagged page that is not listed, SHALL each be logged for curator review. Neither case SHALL change which pages are rasterised.

#### Scenario: Candidate not declared
- **WHEN** a page is a classifier candidate but is not listed in `graphic_pages`
- **THEN** it is not rasterised and an informational `UndeclaredGraphicPage` error is logged

#### Scenario: Declared page not a candidate
- **WHEN** `graphic_pages` lists a page the classifier did not flag
- **THEN** the page is still rasterised and a `GraphicPageNotCandidate` error is logged for review

#### Scenario: Declared page does not exist
- **WHEN** `graphic_pages` lists a page number beyond the document's page count
- **THEN** a `GraphicPageOutOfRange` error is logged and the document is not publishable

### Requirement: A declared page becomes one image
Each declared page SHALL be rendered deterministically, at a fixed resolution, to one image asset. In the published section, that image SHALL replace every converter block on the page. Its caption SHALL be the page's own title or caption text when one is identifiable, and otherwise `Graphic from page N`.

#### Scenario: Infographic page
- **WHEN** CAP Q4 p. 12 is declared in `graphic_pages`
- **THEN** its section contains one image of the whole page with a caption, and none of the converter's text or figure blocks for p. 12

#### Scenario: Page counts as covered
- **WHEN** a declared page is rasterised
- **THEN** the page counts as covered in the bundle's coverage check

### Requirement: Rasterised pages keep their text accessible
When a rasterised page has a text layer, its words SHALL be published with the image as the image's long description, in reading order, so the page stays searchable and accessible. Map label lists SHALL NOT appear as body text.

#### Scenario: Map page with place-name labels
- **WHEN** cycle plan p. 3 is rasterised
- **THEN** its place-name labels appear only in the image's long description and not as body paragraphs
