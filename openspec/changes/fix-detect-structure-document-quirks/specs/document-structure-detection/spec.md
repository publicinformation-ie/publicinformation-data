## MODIFIED Requirements

### Requirement: TOC entry continuation

When the system parses a TOC page, it SHALL join a line that has no heading number onto the entry before it when that entry has no page number yet and the line sits directly below it. The joined entry's page number is the one on its last line, and its indentation is that of its first line. A line that has its own heading number SHALL start a new entry. A line that follows an entry that already has a page number SHALL start a new entry, except as follows. The line SHALL be joined when it has no page number of its own, the entry before it has a heading number, and the line is indented past that entry's left edge (a hanging indent). The line boxes of two such lines MAY overlap slightly and still count as directly below. The joined entry keeps the first line's page number.

#### Scenario: Wrapped TOC entry joined

- **GIVEN** TOC lines `3 Long Term Strategic Issues` (no page number) followed by `for National Roads` with page number `11`
- **WHEN** the TOC is parsed
- **THEN** one entry, `Long Term Strategic Issues for National Roads`, numbered `3` and with printed page `11`, is produced, and no entry is produced for `for National Roads`

#### Scenario: Separate entries stay separate

- **WHEN** two consecutive TOC lines each carry their own page number
- **THEN** they produce two entries

#### Scenario: Page number on the first line of a wrapped title

- **GIVEN** the TOC line `3.3 Grid Development and Resilience for Delivery of Higher-Speed Charging` with page number `31`, followed directly below by the unpaged line `Infrastructure`, indented past the `3.3` entry's left edge, with line boxes that overlap by half a point
- **WHEN** the TOC is parsed
- **THEN** one entry, `Grid Development and Resilience for Delivery of Higher-Speed Charging Infrastructure`, numbered `3.3` and with printed page `31`, is produced, and no entry is produced for `Infrastructure`

#### Scenario: An unpaged line under an unnumbered paged entry stays separate

- **GIVEN** an unnumbered TOC entry with a page number, followed by an indented line with no number and no page number
- **WHEN** the TOC is parsed
- **THEN** the two lines produce two entries

### Requirement: TOC continuation pages

The system SHALL treat a page as a continuation of the main TOC when it directly follows the last page of the TOC block, has no title of its own or only repeats the contents title, and shows page numbers for at least three entries, either in the right column or as lines of spaced dot leaders ending in a number. Its entries SHALL be parsed as part of the main TOC.

#### Scenario: Untitled second contents page parsed

- **GIVEN** a TOC on page 4 and, on page 5, an untitled page with 22 right-column page numbers under the running header `… | Table of Contents`
- **WHEN** the TOC is parsed
- **THEN** the entries on page 5 are part of the main TOC

#### Scenario: Repeated contents title

- **GIVEN** a TOC on page 3 and, on page 4 directly after it, a small `Contents` title over entries set in spaced dot leaders (`Introduction. . . . . 68`)
- **WHEN** the TOC is parsed
- **THEN** the entries on page 4 are part of the main TOC

#### Scenario: Continuation under a document-title running header

- **GIVEN** a TOC on page 4 whose last printed page number is `37`, and on page 5 an untitled page with 17 right-column page numbers starting at `38`, both under the running header `Electric Vehicle Charging Infrastructure Strategy 2022-2025`
- **WHEN** the TOC is parsed
- **THEN** the entries on page 5 are part of the main TOC

### Requirement: Pages that stay out of the TOC

A page SHALL NOT be added to the TOC when it opens with a `List of …` title, or when it follows a gap. A page SHALL NOT be added when it shares a running header with the TOC page, that header does not name the contents, and its printed page numbers do not continue from the last printed page number of the TOC page before it. Its numbers continue when its first arabic page number is at least that last page number. Such a page remains a part TOC and SHALL NOT be parsed.

#### Scenario: Later part TOC still ignored

- **WHEN** a page with many right-column page numbers sits after the TOC block with other pages in between
- **THEN** it is flagged as a part TOC and contributes no entries

#### Scenario: Shared header and numbers that restart

- **GIVEN** a TOC page whose last printed page number is `37`, and directly after it an untitled page under the same non-contents running header whose right-column numbers start at `2`
- **WHEN** the TOC is parsed
- **THEN** the page is not added to the TOC
