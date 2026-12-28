# Spec Delta

## Purpose

Defines which web pages are read as FOI disclosure logs, how their tables become request rows, how each row keeps its identity as the page changes, and when a page is held for review instead of being updated.

## ADDED Requirements

### Requirement: Only listed bodies are read from HTML

The pipeline SHALL extract HTML tables only for bodies on a committed, reviewed list. For every other body, the files found, the change-detection hash and the extracted rows SHALL be the same as without this capability.

#### Scenario: Body is not listed

- **WHEN** the page of a body that is not listed holds a log table
- **THEN** no rows are extracted from it, and the page is reported as a candidate for review

#### Scenario: Body is listed as ignored

- **WHEN** a body is listed as ignored with a reason
- **THEN** its pages are neither extracted nor reported as candidates

#### Scenario: Invalid list

- **WHEN** a list entry lacks a required setting, names an unknown field or names an unknown body
- **THEN** the run stops with an error naming the entry

### Requirement: Log pages are identified by one stable URL

Each log page SHALL be identified by a single URL with no fragment, in one form of scheme and host. Links that differ only in fragment, scheme or `www` SHALL count as the same page. A listed body MAY have one page per year, found from links on its start page that match a listed pattern.

#### Scenario: Accordion links

- **WHEN** a page links to sections of itself with link text such as "2024"
- **THEN** the page is read once

#### Scenario: Year pages

- **WHEN** a listed start page links to a new year's page that matches the pattern
- **THEN** the new page is read as a log page of its own

#### Scenario: Year page disappears

- **WHEN** a log page read before is no longer linked, or cannot be fetched
- **THEN** its published rows are kept and an error is logged

### Requirement: Log tables are recognised by their header

A table SHALL be read as part of the log only when its first non-blank row names a request description and at least two other known fields, using the listed column names for that body where given. Other tables SHALL be left out. Rows of a nested table SHALL NOT be read as rows of the table around it.

#### Scenario: Unrelated tables on the page

- **WHEN** a page holds staff, supplier and grant tables as well as the log
- **THEN** only the log table yields rows

#### Scenario: Header without header cells

- **WHEN** the log's header row uses ordinary cells
- **THEN** the table is still recognised

#### Scenario: Table inside a cell

- **WHEN** a cell of the log holds another table
- **THEN** the request is one row, with the nested text in its cell once

#### Scenario: Table that is nearly a log

- **WHEN** a table on a listed page names two or more known fields but does not qualify as a log
- **THEN** it is left out and an error names its header

#### Scenario: No log table left

- **WHEN** a listed page no longer holds any log table
- **THEN** its published rows are kept and an error is logged

### Requirement: Columns are never guessed

Tables on one page MAY use different headers, and each value SHALL go to the field its own table's header names. When two columns of a table claim the same field and the list does not settle it, the page SHALL be held. A column that maps to no field SHALL be left out of the published record and kept in the extracted rows.

#### Scenario: Status and outcome

- **WHEN** a Gas Networks Ireland table has both "Status" and "Request Outcome"
- **THEN** the decision comes from "Request Outcome" only

#### Scenario: Date that is not first

- **WHEN** a column is headed only "Date", is not the first column, and the list does not say what it means
- **THEN** no date is published from it and an ambiguity error is logged

#### Scenario: Date settled by the list

- **WHEN** a Gas Networks Ireland table has a column headed "Date"
- **THEN** it is published as the decision date, as the list says

#### Scenario: Date in the first column

- **WHEN** a column headed only "Date" is the first column
- **THEN** it is published as the date received

#### Scenario: Target completion date

- **WHEN** a column is headed "Target Completion Date" or "Clock Started"
- **THEN** it is published neither as a decision date nor as a date received

### Requirement: Malformed rows are logged, not repaired

A row whose cell count differs from its header SHALL be left out with an error. A log table with cells merged across rows or columns SHALL cause the page to be held.

#### Scenario: Short row

- **WHEN** a row has fewer cells than its header
- **THEN** it is not published and an error gives its content

#### Scenario: Merged cells

- **WHEN** a cell in a log table spans two rows
- **THEN** the page is held and an error names the table

### Requirement: Row identity does not depend on position

The `row_id` of an HTML row SHALL be derived from its page URL and either its reference number or its date received and description, as listed for the body. It SHALL NOT depend on the row's position, its table, or the order of tables. Differences in spacing, letter case and invisible characters SHALL NOT change it.

#### Scenario: New requests at the top

- **WHEN** a body adds a table of new requests above the existing ones
- **THEN** every existing row keeps its `row_id`

#### Scenario: Decision added later

- **WHEN** a request first published as pending gains a decision and a decision date
- **THEN** its `row_id` is unchanged and its new values are published

#### Scenario: Reference used twice

- **WHEN** two rows on a page share a reference but differ in content
- **THEN** they get different ids that do not depend on their order

#### Scenario: Exact repeat

- **WHEN** two rows on a page are identical
- **THEN** one row is kept and the repeat is logged

### Requirement: Updates that lose a request are held

When an update would remove or re-identify a row already extracted from a page, the page SHALL be held: all its previous rows stay as they were, no new row from it is added, and an error lists the rows affected. A reviewer SHALL be able to release it by recording that a row was removed, or that a changed row is the same request as before.

#### Scenario: Description edited in a log without references

- **WHEN** a body rewords the description of a published request that has no reference
- **THEN** the page is held until a reviewer links the new wording to the existing id

#### Scenario: Reviewer links a changed row

- **WHEN** the reviewer records that link and the body is run again
- **THEN** the row keeps its original `row_id` with the new wording, and the page's other updates are applied

#### Scenario: Request removed by the body

- **WHEN** a published request no longer appears on the page
- **THEN** it stays published until a reviewer records its removal

#### Scenario: Forced rebuild

- **WHEN** the extraction is forced to run from scratch
- **THEN** the same check is made against the last committed rows

### Requirement: Personal names are withheld by default

A requester value on an HTML row SHALL be replaced before it is stored unless the whole of it is accounted for by known categories, or it is allowed for that body. An update to a page SHALL NOT cause a value redacted by a reviewer to be published.

#### Scenario: New row names a person

- **WHEN** a new row's requester column holds a value that is not a known or allowed category
- **THEN** the value is not stored or published, and the row records that it was withheld

#### Scenario: Name beside a category

- **WHEN** a requester value holds a known category and something else, such as "Journalist / Joe Bloggs"
- **THEN** the whole value is withheld

#### Scenario: Redacted row moves

- **WHEN** new rows push a row with a reviewer's redaction down the page
- **THEN** the redaction still applies to that row

#### Scenario: Redaction matches nothing

- **WHEN** a redaction recorded for an HTML page matches none of its rows
- **THEN** the run stops with an error

### Requirement: Unrecognised decision text is withheld

A decision on an HTML row that does not map to a known status SHALL NOT be stored or published. The row SHALL be kept with an empty decision, its `known_issues` SHALL name `decision_status`, and an error SHALL give its key, reference and page URL without the text. Row keys SHALL NOT depend on the withheld text.

#### Scenario: Note in the decision cell

- **WHEN** a decision cell holds free text, a date or a number that is not a known status
- **THEN** the row is published with no decision, flagged in `known_issues`, and the text appears nowhere in the stored rows or the error

#### Scenario: Blank or recognised decision

- **WHEN** a decision cell is blank or a known status
- **THEN** it is handled as before

#### Scenario: Withheld text is edited

- **WHEN** the text of a withheld decision changes on the page
- **THEN** no row key changes and the page is not held

### Requirement: A body's own decision wordings can be listed

A list entry MAY map decision cell text to a canonical status for that body. A match SHALL be on the whole cell, ignoring case and spacing. A target that is not a canonical status, or two texts that match the same cells, SHALL stop the run. Other bodies SHALL be unaffected.

#### Scenario: Listed wording

- **WHEN** a decision cell holds a wording listed for its body
- **THEN** the row is stored with the listed status

#### Scenario: Wording inside a longer note

- **WHEN** a decision cell holds a listed wording and other text
- **THEN** the listed status is not applied because of it

### Requirement: Listed names are removed from descriptions

A list entry MAY mark character spans of a description for removal, identified by page, row key and a hash of the text, without recording the name. They SHALL be removed before the extracted rows are stored. Adding one SHALL NOT change any row key.

#### Scenario: Name listed for a published row

- **WHEN** a reviewer lists the span of a name in a published row and the body is run again
- **THEN** each span reads "[name removed]" and the row keeps its `row_id`

#### Scenario: Entry does not fit

- **WHEN** an entry's row is not on its page, its hash does not match, or a span is out of bounds or overlaps
- **THEN** the page is held, the error names the row, page and reason but no row text, and nothing new is published from it

#### Scenario: Held page with a stored name

- **WHEN** a page with a listed redaction is held for any reason
- **THEN** the stored record it keeps does not contain the listed text, withholding the whole description if the spans cannot be placed

#### Scenario: Same request on two pages

- **WHEN** a redacted request appears on two pages of one body
- **THEN** it is published once and without the name

#### Scenario: Requests that differ only in the name

- **WHEN** two pages hold requests that are identical once the names are removed
- **THEN** both are published

### Requirement: A request is not published twice from pages and files

A listed body's linked files SHALL NOT be extracted unless its list entry allows it. The same request appearing on two pages of one body, with the same reference, date received and description, SHALL be published once, from the page where it was first published, with an error.

#### Scenario: Body starts linking a file

- **WHEN** a listed page begins to link a spreadsheet of the log
- **THEN** the HTML rows are unchanged, the file is not extracted, and an error asks for review

#### Scenario: Numbering restarts each year

- **WHEN** two pages of a body hold different requests with the same reference
- **THEN** both are published

#### Scenario: Quarter page replaced

- **WHEN** a body publishes the same requests again on a page with a new URL
- **THEN** the existing rows and ids stay, and the repeats are logged and not published

### Requirement: Table changes are detected

For a listed body, a change to the text of any log table SHALL cause the body to be processed again. A change elsewhere on the page SHALL NOT.

#### Scenario: New request, same URL

- **WHEN** a request is added to a listed page whose URL and links are unchanged
- **THEN** the next run reads the current page, not an earlier copy

#### Scenario: Unrelated change

- **WHEN** only a banner or script on the page changes
- **THEN** the body is not processed again
