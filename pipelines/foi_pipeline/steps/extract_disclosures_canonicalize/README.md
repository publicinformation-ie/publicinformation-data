# extract_disclosures_canonicalize

Maps raw spreadsheet column headers to canonical field names and emits flat, structured FOI request records.

## What it does

Each spreadsheet uses its own column naming conventions (`Our Ref`, `Reference Number`, `Case ID`, etc.). This step normalises them to a fixed set of canonical column names using a synonym dictionary defined in `column_map.py`.

For each file record with row data:
1. Reads the header row at `header_row_idx`.
2. Maps each header to a canonical key via the synonym lookup (case-insensitive, whitespace-normalised). Headers with a trailing year suffix (e.g. `Request 2023`) are also matched after stripping the suffix.
3. Checks that the two required columns (`foi_reference_id`, `request_description`) are present. Records missing either are logged to `errors.json` and skipped.
4. Emits one flat record per data row (rows after the header), with all canonical column values extracted.

### Row-length realignment

PDF table extraction (pdfplumber) sometimes splits a row into a different
number of cells than the header row has, most often because a wrapped
multi-line text cell (usually the description field) gets fragmented into
extra spurious columns. `canonicalize_file()` handles five shapes, in this
order:

1. **Repeated header row** (any length) — a page-break header reprint,
   detected by 2+ cells matching known header synonyms. Dropped before any
   length-based realignment runs (counted in `header_rows_dropped`).
2. **One cell short** (`len(row) == len(headers) - 1`) — a dropped spacer
   column is reinserted at its known position.
3. **One cell long** (`len(row) == len(headers) + 1`) — the first blank cell
   is removed. With no blank cell, a description broken over two cells is
   rejoined if the cells after it then line up.
4. **More than one cell long, blank-collapse recoverable** — if stripping all
   blank cells leaves exactly `len(headers)` non-blank values, the blanks are
   collapsed and the row is processed normally. Every real value is intact
   and in original order; only spurious blanks were injected.
5. **More than one cell long, unrecoverable** — anything else. Rows with ≤2
   non-blank cells are a stray continuation fragment of a wrapped line from a
   neighbouring row and are dropped silently. Everything else is logged to
   `errors.json` as `RowLengthMismatch` and dropped, since the field values
   cannot be reliably realigned.

On automatically mapped files, a `foi_reference_id` value with no digit, or of
eight or more words, or starting with a date, is not a reference (description text or a heading that
landed in that column). The field is left empty and the raw value is logged as
`InvalidReferenceValue`; a row with nothing else in it then drops as a phantom.
Files listed in `column_mappings.json` are not checked.

Files with `rows: null` (PDFs) are silently skipped.

Dates that the previous step could not reach are converted to ISO form here. A
value with no full date is left empty and logged, and kept in `known_issues`.

## Log period

A record with neither `date_received` nor `decision_date`, after `row_overrides.json`, gets `log_period` (`YYYY`, `YYYY-Qn` or `YYYY-MM`) when `lib/log_period.py` reads one period from the file URL and link text. It is the period the log names for itself, not a received or decision date. Other records have no such key. It plays no part in `row_id` or deduplication.

A workbook read with `period_from_sheet_name` (see the `transform_disclosure_files` README) gives each undated row the year of its own sheet instead.

A file name can give the day a running log was put online, so no record of a file gets `log_period` when the file's own dates contradict it: more than a quarter of the years named in its date fields (parsed, or kept as unread text in `known_issues`) are two or more years before the period, or more than a quarter of its receipt dates fall after the period ends.

## Canonical columns

| Column | Description |
|---|---|
| `foi_reference_id` | The body's internal FOI reference number |
| `decision_date` | Date the request was decided |
| `requester_type` | Category of requester (journalist, business, etc.) |
| `decision_status` | Outcome of the request |
| `review_status` | Internal review / appeal status |
| `related_request` | Reference to a related FOI request |
| `request_description` | Summary of what was requested |

## Input

`extract_disclosures_detect_header_row/output.json`

## Output

`output.json` — `{ metadata, results: [...] }` — a flat list of canonical FOI request records, one per spreadsheet data row.

## Column Mapping Overrides

When a file's headers cannot be mapped automatically (for example, bilingual Irish/English PDFs where pdfplumber merges header cells in ways the synonym dictionary cannot resolve), you can add a manual override to `column_mappings.json`.

Each entry maps a `file_url` to an object with:
- `source_method` — typically `"manual"`
- `overridden` — `true`
- `column_mapping` — an object whose keys are **string column indices** (`"0"`, `"1"`, …) and whose values are:
  - A **string** canonical field name — the cell value is assigned directly to that field.
  - An **array** of canonical field names — the cell is split by whitespace and each token is assigned to the corresponding field. Use this when a single column contains combined values (e.g. `"05/01/2016 FOI/2016/0001"` → `["date_received", "foi_reference_id"]`).
  - **`null`** — the column is skipped entirely.

**When to add an entry:** when `errors.json` reports `InsufficientColumns` for a file and the headers are in a format the synonym dictionary cannot handle (e.g. bilingual Irish PDFs, heavily OCR-corrupted PDFs, or PDFs where date and reference are merged into one column).

Prefer `header_overrides.json` in `extract_disclosures_normalize_header`, which corrects the header before dates are parsed.

## Redactions

`redactions.json` lists fields that hold a personal name, keyed by `row_id`. The field is emptied and flagged in `known_issues`. Never write the name in that file.

HTML log rows can also arrive with `[name removed]` inside the description: `transform_disclosure_files` applies the body's `redactions` from `html_logs.json`. This step leaves that text as it is. It likewise sees the canonical status where the body's `decisions` named a wording.

An entry for a row from a web page also records `"file_url"` (the page URL). If it matches no row of that page, the step stops: the page no longer gives the row that id, and the name would otherwise be published. A `--public-body` run checks only that body's pages.

A web page row's `row_id` comes from `row_keys` (the request), not its position. The step stops if `row_keys` and `rows` differ in length.

## Notable files

- `column_map.py` — the synonym dictionary and `canonicalize_headers()` function.
- `column_mappings.json` — file-level manual column mapping overrides for files that fail automated canonicalization.
- `column_swaps.json` — per-file pair swaps applied after automated canonicalization (fixes transposed columns).
- `published_row_ids.json` — for files whose rows moved when they were read again: `moved` maps the id a row gets from its position to the id it was published under, and `retired` lists published ids that no row has now. No row takes over the id of another request.
- `page_address_changes.json` — website `/foi/<page_id>/` addresses that changed because a reference was corrected (`page_id` hashes the body, reference and file URL), so redirects can be built.
- `errors.json` — files where required columns could not be found.

## Continuation rows and row overrides

Both run after `row_id` is assigned (`row_repairs.py`), so only the absorbed row's id disappears. A merged or removed record needs a redirect in the web repository.

- A row whose reference is the previous row's plus a continuation mark ("X - cont", "X continued") joins that request. If the two disagree on a field, or the row above is another request, both are kept and `ContinuationConflict` or `OrphanContinuation` is logged.
- `row_overrides.json` holds corrections checked against the source file, keyed by `row_id`: `set`, `append_to`, `duplicate_of`, `exclude` or `log` (keeps the row and logs `error_type`, for a value the log itself has wrong), each with `file_url`, `reason` and `expect` (text the row must contain). A mismatch changes nothing and logs `RowOverrideMismatch`.

`filter_phantom_rows/bottom_aligned_tables.json` lists files whose reference, date and decision sit on the last line of a tall row, so loose description lines join the row below.

## Unmapped headings

A heading that maps to no field but has values under it is logged in `errors.json` as `UnmappedColumn` (`header`, `values`). It does not stop the file. Add a synonym in `lib/column_map.py` when the heading is clearly one of our fields; leave ambiguous ones.
