# Spec Delta

## ADDED Requirements

### Requirement: Heading-only sections are written
A section with no rendered content but a matched heading block SHALL be written with that heading block as its only content, and SHALL log an informational `HeadingOnlySection`. A section with no rendered content and no matched heading SHALL NOT be written and SHALL log `EmptySection`. The recall guard SHALL count the heading's words once.

#### Scenario: Heading with nothing under it
- **WHEN** a section's matched heading is followed directly by the next section's heading
- **THEN** the section file holds the heading, `word_count` counts its words, `source_pages` is its page, and `HeadingOnlySection` is logged

#### Scenario: Empty section with no matched heading
- **WHEN** a section has no content and no converter heading matched it
- **THEN** no file is written and `EmptySection` is logged
