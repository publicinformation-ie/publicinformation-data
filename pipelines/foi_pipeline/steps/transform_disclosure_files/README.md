# transform_disclosure_files

Downloads each disclosure log file and converts spreadsheet, Word and PDF data into JSON row arrays for downstream processing.

## What it does

For each file record:
- **XLSX** — parsed with `openpyxl`, sheets joined as described under "Workbooks with several sheets". Cell values are serialised to JSON-safe types (dates to ISO strings, decimals to floats, other types to strings with a warning).
- **XLS** — parsed with `xlrd`. Same serialisation and sheet logic. A CSV file with an `.xls` name is read as CSV.
- **DOCX** — tables parsed with `python-docx`; cells stay text as written, dates included. Every table with the first table's column count is joined, and a repeated title and header block is dropped. A merged cell's value is in its first position only, as for XLSX. Tables of another width are not read: the record has `multiple_sheets: true` and `errors.json` gets `DocxTablesNotRead`. The file fails with an error, and gives no rows, when it has no table, a one-column first table before a wider one, tracked changes, a nested table, or a cell whose text would be incomplete (automatic numbering, symbol character, text box). Numbers of a simple list (one top-level `1.`, `a)` or `A.` list with its own counter and no overrides) are worked out and written into the cell; other numbering still fails the file. A table that holds nothing but another table is a layout frame and only the inner one is read. Text outside tables is not read.
- **PDF** — the extractor is chosen by measured table structure (`select_pdf_table`). `pdfplumber` runs first; if its table passes the structure thresholds in `lib/table_structure.py` it is kept and nothing else runs. Otherwise `camelot_lattice`, `pymupdf`, `mistral_cache` and `camelot_stream` are also run, a candidate that raises is skipped, and the best passing candidate wins, ranked by lowest worst-column role contamination (unmeasured counts as 1.0), then highest anchored-row share, then composite score, then header-mapping score, then that order. If none pass, the best-ranked candidate (same key) is kept unchanged (gating is a later step's job); if none produced a table the file fails with `no tables found`. With `--allow-paid-ocr` the pre-emptive Mistral OCR call runs first and, when it returns tables, its `mistral_ocr` rows are used directly: selection is skipped and the rows go straight to the structure gate (`assess_table_structure`). Every file with a `column_mappings.json` entry (manual override) bypasses selection and uses the pre-selection extraction (pdfplumber, then the `camelot_stream` fallback when fewer than 2 header columns map); entries with `skip_camelot_fallback` skip that fallback too; `skip_mistral` excludes `mistral_cache`. `sheet_name` is `"page 1"` for single-page PDFs, or `"pages 1-N"` otherwise.

When a table runs over a page break, some logs draw the first row's side borders but not its top border, and pdfplumber leaves that row out. `settings_for_page` adds the missing line across the table's own columns. Do not widen it to the whole page: a full-width line joins the table to page frames and changes its columns.

`ReferencesMissingFromTable` in `errors.json` lists request references printed in the PDF text that are not in the extracted table (`lib/reference_completeness.py`, needs `pdftotext`). It only covers logs with a regular reference format that contains letters, and cannot see requests merged into another row.

Warnings are appended to `errors.json` (not fatal) when:
- A workbook sheet with content was not read. (`SheetsNotRead`, with each sheet and the reason)
- A PDF has multiple table objects across its pages (all rows are still concatenated). (`MultipleTableWarning`)
- Any cell required a `str()` fallback for serialisation. (`CellSerializationWarning`)

Supports **incremental resumption** keyed on `file_url` and propagates upstream `dirty_ids`.

## Text hidden under a black box

Some bodies "redact" a PDF by drawing a black box over a name; the text is still in the file. Before any extractor runs, `hidden_text.py` removes it from the bytes in memory (the cached file is not changed), and `errors.json` gets `HiddenTextRemoved` with the file and page numbers, never the text. A file with nothing hidden passes through byte for byte. If the text cannot be removed, the file gives no rows.

Hidden means: a dark, solid box (page drawing, or Highlight or Square annotation) covers the centre of the character, and the box is painted after the text or the text is dark too. A page where only punctuation is hidden is left as it is.

Not detected: boxes that are images, thick strokes, dark grey (luminance 0.2 or more) or see-through fills, unapplied Redact annotations, and white text on white. Word and Excel files are not checked. Stored OCR output (`ocr_cache/`) is read from page images, not from the text layer.

## Failed downloads

If a file cannot be downloaded, its previous rows are kept unchanged and the body stays in `verify_disclosure_files/dirty_ids.json`, so the next ordinary run tries again. The download error is logged.

## Workbooks with several sheets

Some bodies keep one sheet per year. The first sheet is always read as it is, hidden or not, so its rows keep their positions (row ids depend on them). Rows of further sheets follow, in workbook order, when the sheet is clearly more of the same log:

- The first sheet has a header naming at least 2 columns.
- The further sheet's header is its first row with 2 or more values; rows above it are titles. Titles, repeats of the header and blank rows are dropped.
- Every column name of the first sheet is in that header, ignoring case, spacing and punctuation. Columns in another order are put into the first sheet's order, by name only.
- Every value lands in a column of the first sheet. A further column with nothing under it is ignored.

Hidden and very hidden sheets are never added. Blank sheets, and one-column lists of words (drop-down values), are ignored without an error. Any other sheet that is not added is logged as `SheetsNotRead`. A sheet that repeats rows of an earlier one is read; `extract_disclosures_deduplicate` removes the repeats.

### Sheets listed by hand (`sheet_overrides.json`)

For a log whose sheets changed layout, `sheet_overrides.json` maps a `file_url` to `{"reason", "sheets": [{"name", "columns"}]}`. `columns` names every heading of that sheet and gives the first sheet's heading it goes under, or `null` to leave it out. The first sheet is read as it is and the listed sheets follow. The file fails, with no rows, if a listed sheet is missing, its headings differ, or a value sits under no heading. Other sheets with content are logged as `SheetsNotRead`.

With `"period_from_sheet_name": true` every sheet must be named after its year. A last column (`__sheet_log_period`) carries it, and `extract_disclosures_canonicalize` puts it in `log_period` of rows with no date. A `header_overrides.json` entry for such a file must keep that column name.

## Hidden second text layer

Some PDF "remediator" tools lay a page's text a second time at about 0.01pt, so
every cell reads twice. When text under 1pt is at least half as long as the
readable text of a page, the pdfplumber extractor leaves it out. The camelot and
PyMuPDF candidates still see it.

## Web pages (`file_type: "html"`)

Bodies listed in `find_disclosure_files/html_logs.json` publish their log as HTML tables. `html_pages.py` reads each page from the copy `find_disclosure_files` saved in `verify_disclosure_files/cache/`; nothing is downloaded here. All log tables on a page become one record:

| Field | Description |
|---|---|
| `rows` | One header row, then the request rows, sorted by key. `sheet_name` is `null`. |
| `row_keys` | Parallel to `rows` (`null` for the header). `row_id` is derived from the page URL and this key, never from position. |
| `held` | `true` when the record was kept from the previous run (see below). |
| `removed_row_keys` | Keys released through `removed_rows`. |

A requester value is stored only if the whole of it is known categories (every part of a `/` value) or it is in the body's `requester_keep`; anything else is stored as `[name removed]`, before keys are computed. Names in descriptions are handled by `redactions` (below). A request already published from another page of the body is left out of the new page (`DuplicateAcrossHtmlPages`): same reference, date received and description.

A previous record whose page is missing from the input is kept (`HtmlLogPageMissing`) unless the URL is in `retired_pages`.

**Body wordings.** A decision cell listed in the body's `decisions` is replaced by its status before anything else reads it, so the page's wording is not kept for that row. Only a whole cell matches (case and spacing ignored). List a wording only when it states a decision: a date, a "sent" note or a section number does not. The setting is per body, so it changes no other body's rows.

A decision that `canonicalize_status` cannot map is not stored: it can name people. The row is kept with an empty decision, its key is listed in the record's `withheld_decision_keys` (canonicalize then adds `decision_status` to the row's `known_issues`), and `HtmlDecisionWithheld` gives the key, reference and page, without the text. Check the live page, add any legitimate wording to the body's `decisions`, and rerun the body. Keys are computed from the stored row, so changing withheld text changes no key. If the mapper or `decisions` learns a wording used by one of several rows that share a reference, date and description, that row's key changes and the page is held: link the keys in `row_aliases`.

### Names in descriptions

The body's `redactions` in `html_logs.json` remove names from a description before it is stored, without writing the name anywhere:

```json
{"page_url": "https://…", "row_key": "ref:2021-7", "text_fingerprint": "<64 hex>",
 "spans": [[20, 35]], "reason": "name of an office holder"}
```

Take `page_url` and `row_key` from the record in `output.json`. `text_fingerprint` is the keyed fingerprint of the description as the step would store it without the entry (`uv run python -m src.lib.redaction_key --description` asks for the text; see `src/lib/redaction_key.py` for the key), and `spans` are half-open character ranges into that string, in order and not overlapping. Each span becomes `[name removed]`. Never write the name in `reason`. Then rerun the body (the command under "Held pages"); editing the list alone does not rerun anything.

- One span over the whole text withholds the description: it is stored as `[withheld]`. Use this when the text identifies someone without a name.
- Rows are keyed before the name is removed, so adding an entry changes no `row_key` or `row_id`. The record's `redactions` marks the rows it was applied to.
- The page is **held** when an entry's `row_key` is not on its page, the hash does not match, a span does not fit, one row has two entries, its `page_url` is no page of the body (all the body's pages are held), or two different rows of a page would become identical (deduplication would drop one).
- A held or missing page keeps its stored record, with the listed spans removed from it. Where the stored text is not the text the entry was made from, the whole description becomes `[name removed]` (`HtmlRedactionWithheldCell`). Where the stored record has no row with that key, it cannot be searched: `HtmlRedactionNotInStoredRecord` asks you to check it, for example for an earlier wording under an old key.
- The same text on another row or page of the body is redacted too. So is a repeat of a redacted request that differs only in case or invisible characters (`HtmlRedactionFromRepeat`). Pages are compared on the text from before redaction.
- For a body with any entry, `errors.json` carries no description or row content.
- Remove an entry when its row is removed (`removed_rows`), or the page will be held.

The fingerprint cannot be tested against a guess without the redaction key. For `content` rows, the `row_key` and `row_id` are still plain hashes derived from the unredacted text, so someone who has the published row can test a guessed name against them.

### Held pages

A page is **held** when an update would lose a published row, or the page cannot be read safely (no saved copy, no log table, merged cells, two columns claiming one field). The previous record is written back unchanged with `held: true`, so nothing published changes and no new row is added. This also applies to forced runs, which compare with the committed `output.json`. A page with nothing published yet gives no record.

To review a held page:

1. Find its `HtmlLogHeld` entry in `errors.json`. `reason` says why. `missing` lists published rows the page no longer holds and `new` lists rows it holds instead, each with its `key`, reference, date received and description.
2. Open the page and decide what happened.
3. Record the decision in the body's entry in `find_disclosure_files/html_logs.json`:

   | What happened | Setting |
   |---|---|
   | A row was edited and is the same request | `"row_aliases": {"<new key>": "<old key>"}`. The row keeps its id with the new text. Keep the entry while the page shows that text. If it is edited again, replace the entry: the old key stays the same. |
   | The body removed a row | `"removed_rows": ["<old key>"]` |
   | A column means something else | `"columns": {"<heading>": "<field or null>"}` |
   | The page itself is gone for good | `"retired_pages": ["<url>"]` (this drops its rows; run from `find_disclosure_files`) |

4. Run the body again:

   ```bash
   cd pipelines/foi_pipeline
   uv run python process.py --from transform_disclosure_files \
     --to extract_disclosures_deduplicate --public-body <id> --stop-on-error
   ```

   This reads the saved copy. If the reason was `CachedPageMissing`, or the page has changed since, use `--from find_disclosure_files` to fetch it again. Neither command makes a paid call.

Setting a listed body to `ignore` drops its page records the next time this step runs for it, but steps after this one keep their rows until they are rebuilt without `--public-body` (`--from assess_table_structure --to extract_disclosures_deduplicate --force`).

An alias or removal that matches no row is logged (`HtmlRowAliasUnmatched`, `HtmlRemovedRowUnmatched`). Earlier HTML errors of a body are replaced each time it is read, so a released page stops reporting.

Because keys are computed after requester, email and address redaction (not after `redactions`), adding a name or address to `lib/redact_emails.py` or `lib/redact_personal.py` that occurs in a published HTML row changes that row's key (or its text) and can hold the page; link the two keys with `row_aliases`.

## Input

`find_disclosure_files/output.json`

## Output

`output.json` — `{ metadata, results: [...] }`. Passes through all input fields and adds:

| Field | Description |
|---|---|
| `sheet_name` | Name of the extracted sheet (names joined with `, ` when rows come from several), page range (e.g. `"page 1"`, `"pages 1-3"`), or `null` on error |
| `rows` | 2D array of cell values (list of rows, each row a list of cells), or `null` on error |
| `pdf_extractor` | PDF only. The chosen extractor: `"mistral_ocr"` (live Mistral call), or a selection candidate: `"pdfplumber"`, `"camelot_lattice"`, `"pymupdf"`, `"mistral_cache"`, `"camelot_stream"` |
| `pdf_table_selection` | PDF only, absent for manual-override files and Mistral live results. `{"chosen", "kept_incumbent", "scores": {name: structure score \| {"error"} \| null}}` |
| `pdf_merge_stats` | PDF only. `{"page_split_merges": N, "header_rows_stripped": N}` (every candidate goes through `_merge_page_splits`). |
| `pdf_multiple_tables` | PDF only, present as `true` when the PDF holds more than one table object (rows are concatenated). |
| `multiple_sheets` | XLSX/XLS (and DOCX, for tables) only, present as `true` when something with content was left unread. |

## Notable files

- `html_pages.py` — the web page branch.
- `errors.json` — download failures, multi-sheet/table warnings, and cell serialisation warnings.

## Testing

### Helper pattern for adding new format tests

Integration tests for `process()` follow this pattern:

1. **Build file bytes** using one of the `_make_*` helpers in the test file (`_make_xlsx`, `_make_xls`, `_make_pdf`).
2. **Mock the HTTP fetch** with `requests_mock.get(url, content=bytes)`.
3. **Create a writer** with the `make_writer` fixture.
4. **Call `process(input_data, tmp_path, writer)`** where `input_data` is a dict matching the `find_disclosure_files/output.json` structure (see `PDF_INPUT`, `XLSX_INPUT`, `XLS_INPUT` at the top of the test file).
5. **Assert on `writer.results`** and `(tmp_path / "errors.json").read_text()`.

To add a new file format or error case: add a `_make_<format>` helper if needed, add a `<FORMAT>_INPUT` fixture, and write tests following the existing naming convention (`test_process_<format>_<scenario>`).

### `_make_pdf` helper

`_make_pdf(tables_per_page)` builds minimal in-memory PDF bytes using `reportlab`. `tables_per_page` is a list of pages; each page is a list of tables; each table is a list of rows. The helper renders tables as bordered grids so pdfplumber can detect them reliably. Single-page single-table PDFs are the common case: `_make_pdf([[table_rows]])`.

## Evaluation (`eval/`)

`eval/evaluate.py` measures **extraction quality** of successfully-converted PDF files. It does not re-evaluate extraction success (that's implicit — only PDFs where `rows is not None` are included).

### Primary metric: `clean_extraction_rate`

Fraction of PDFs with no detected quality issues. Supplementary metrics track each issue type:

| Metric | What it detects |
|---|---|
| `null_first_row_rate` | First row contains one or more null cells (may indicate a header detection problem upstream) |
| `null_column_rate` | An entire column is null across all data rows (structural extraction alignment issue) |
| `newline_split_row_rate` | A data row has exactly 1 non-null value in a 3+-column table (PDF cell with embedded newline split across rows) |
| `camelot_fallback_rate` | (legacy; relies on `pdf_camelot_attempted`, no longer written — always 0 for new output) |
| `camelot_win_rate` | camelot stream extraction was used in the final output |
| `mistral_ocr_rate` | Fraction of PDFs extracted via the Mistral OCR path |

### Predicates

`has_null_column` skips newline-split rows before checking for always-null columns, preventing false positives where a split row's structural nulls would flag a column as always-null.

### Running

```bash
cd pipelines/foi_pipeline
uv run python steps/transform_disclosure_files/eval/evaluate.py
```

Output: `eval/eval_results.json`, `eval/issues.json`, `eval/quality_by_body.json`.

## Parallel Processing and Caching

As of 2025-06, this step uses parallel processing and persistent caching to improve performance:

### Parallel Processing
- Files are processed in parallel using `ThreadPoolExecutor`
- Default: 4 workers (configurable via `--workers N` CLI argument)
- Threading parallelises network I/O (file downloads) effectively, since I/O releases the GIL
- **PDF parsing (pdfplumber) is pure Python and does NOT release the GIL** — CPU-bound PDF work runs serially even with multiple workers; the speedup comes from overlapping downloads with parsing of already-cached files
- For workloads that are predominantly cached PDFs, increasing `--workers` beyond 1 provides minimal benefit; use `--processes N` instead
- `--processes N` runs a `ProcessPoolExecutor`, so parsing spreads across cores. It cannot be combined with `--allow-paid-ocr` (the Mistral semaphore is thread-only)

### Caching
- Downloaded files are cached in `cache/` directory (ignored via `.gitignore`)
- Cache key: SHA256 hash of URL, stored with `.bytes` extension
- Files are downloaded once and reused on subsequent runs
- Cache is thread-safe with file locking for concurrent access
- Atomic writes via temp file + rename prevent partial/corrupted cache files
- Corrupted cache files are detected and re-downloaded

### Performance
- ~4x speedup on 4-core machines (with ThreadPoolExecutor and GIL-releasing operations)
- 900 files: reduced from 5+ minutes to ~75-90 seconds

### CLI Options
- `--workers N`: Number of parallel workers (default: 8)
- `--processes N`: Use N worker processes instead of threads (CPU-bound runs; default 0 = threads). Not compatible with `--allow-paid-ocr`
- `--mistral-workers N`: Number of concurrent Mistral OCR API calls, independent of `--workers` (default: 2)

### Thread Safety
- Threads are the default; `--processes N` opts into a process pool (each worker process is pinned to one core to stop native libraries oversubscribing the CPU)
- Results are collected and appended sequentially to maintain thread safety with `IncrementalWriter`

## Mistral OCR

**Do not use `--allow-paid-ocr`.** All image OCR uses Tesseract (see [OCR: Always Tesseract](../../../../AGENTS.md#ocr-always-tesseract)). This section describes the older paid path, which is still in the code.

With `--allow-paid-ocr`, PDF extraction tries Mistral OCR first, falling back to
structure-based selection (see above) on failure.

**Cache-only by default.** Unless `--allow-paid-ocr` is passed, this step makes
no Mistral calls and constructs no Mistral client, whatever the env vars say;
all PDFs go through structure-based selection; the OCR cache is consulted only
as the scored `mistral_cache` candidate. **`--allow-paid-ocr` makes paid
Mistral API calls (one per uncached PDF) — only use it deliberately.** With the
flag, a missing `MISTRAL_API_KEY` or `MISTRAL_OCR_PDF_BASE_URL` raises
`MistralConfigError` instead of silently falling back.

### Configuration

| Setting | Type | Behavior |
|---|---|---|
| `MISTRAL_API_KEY` | env var | Required with `--allow-paid-ocr`; if unset the run fails with `MistralConfigError`. Ignored without the flag. |
| `MISTRAL_OCR_PDF_BASE_URL` | env var | Base URL the cached PDF bytes are served from (e.g. `https://<host>`); Mistral fetches `{MISTRAL_OCR_PDF_BASE_URL}/{sha256}.bytes`. Providing this URL (ngrok, a file server, etc.) is an infrastructure concern outside this step. |
| `--allow-paid-ocr` | CLI flag | Opt in to live (paid) Mistral calls. Default off. |
| `--mistral-workers N` | CLI flag | Bounds concurrent Mistral API calls, independent of `--workers` (default: 2, conservative given Mistral's rate limits). |

### Caching

Raw Mistral markdown responses are cached in `ocr_cache/` (gitignored), keyed
by SHA256 of `file_url`: `ocr_cache/{sha256}.json` =
`{"file_url": ..., "markdown": ..., "cached_at": <iso8601>}`. This cache is
checked before every Mistral API call, independent of the incremental
writer's processed-keys skip — `--force` reruns don't re-incur OCR cost for
files already OCR'd. No expiry: delete the specific `ocr_cache/{sha256}.json`
file to force a re-OCR.

### Manual overrides

`extract_disclosures_canonicalize/column_mappings.json` entries support a
`skip_mistral: true` flag (independent of, and can coexist with,
`skip_camelot_fallback`). Files with this flag go straight to the
pdfplumber/camelot path — protects manual `column_mapping`s calibrated
against pdfplumber's row structure from silently breaking under Mistral's
different row structure.

An entry may also set `pdf_extractor: "<candidate>"` (one of `CANDIDATE_ORDER`);
the file is then extracted with that candidate instead of `_extract_pdf`.

### Per-file extractor overrides (`extractor_overrides.json`)

This step's `extractor_overrides.json` (committed, opt-in) maps a `file_url` to
`{"extractor": "<candidate>", "reason": "<non-empty text>"}`. The named candidate
extracts that file and PDF structure selection (`select_pdf_table`) is skipped.
Mistral is not called for that file either.

- An unknown `extractor` name, a missing or blank `reason`, or a URL that also
  sets `pdf_extractor` in `column_mappings.json` raises at the start of the step.
  The whole step fails so the problem is seen; nothing falls back to selection.
- If the named candidate finds no table, the file gets a `ValueError` entry in
  `errors.json` (`no tables found (<extractor>)`) and no record. It is not retried
  with another extractor.
- Files without an entry are unchanged.
- Two candidates exist only for overrides. `header_position` reads columns by
  where they start (it also takes `headers` and optional `positions`).
  `pdfplumber_visible` is pdfplumber without text under 1pt, for files with a
  hidden second copy of their text; it also drops a leading column that holds
  only quarter labels. `pymupdf_without_titles` is pymupdf without one-cell
  rows printed on three or more pages (a page title drawn inside the table), and without blank rows.
- A `camelot_stream` entry may add `"positions"`: the x coordinates where the
  columns part, for a file whose columns it runs together.
- Current entries: the four HSE disclosure logs (`pymupdf`). pdfplumber drops
  request dates and categories from rows whose left-hand cells are not ruled;
  PyMuPDF `find_tables` reads every date in those files.

### Errors

| Condition | error_type |
|---|---|
| Mistral API fails after 3 retries | `MistralOCRWarning` (non-fatal, falls back) |
| Mistral returns no tables | `MistralOCREmptyWarning` (non-fatal, falls back) |

## CSV logs

`lib.tabular_files.read_csv` decodes strictly (UTF-8 with or without BOM, else cp1252) and records `csv_encoding`. A data row with a date in the requester column is not laid out as the header says: it is left out and `CsvRowsNotInHeaderLayout` gives its row number. `csv_layouts.json` (`{file_url: {"reason", "second_layout": [column names]}}`) names the columns of such rows after a reviewer has checked the file; a row is placed only if it has that many cells, a known requester category and dates in the date columns.

ODS files are read by `lib.tabular_files.read_ods` (standard library; a document type declaration and oversized content are refused), and their sheets are joined as for XLSX.

`extractor_overrides.json` also takes `labelled_blocks`, for a log printed as one block of "Label: value" lines per request: it needs `labels` in order, `pages` (first and last), the `end` line and each page's `footer` line. A block laid out otherwise fails the whole file.

A `header_position` entry may also list `titles`: page title lines to drop.

It also takes `shaded_rows`, for a four-column log whose rows are marked only by cell shading or thin rules, with wrapped description lines that other extractors read as rows. It needs the four `headers` and a `reference` regex for the first column. Each band between row borders is one request; only the first band of a page may lack a reference, as the rest of the request above. A band that is not one request, text outside the columns or a missing heading row fails the whole file, so it gives no rows.

It also takes `positioned_rows`, for a log whose columns have no borders. It needs `headers`, `positions` (the left edge of each column, or `"borders"` to take them from each page's upright rules), a `reference` regex for the first column and `rows`: `"rules"` when a ruled line closes each row, so the reference may sit on any line of it (bottom-aligned cells), `"references"` when each request starts on the line that holds its reference, or `"centred"` when every cell is vertically centred (each request is then the run of lines centred on its reference; unless exactly one split of the page fits, the file fails; `reference_column` names the reference's column), or `"starts"` when the rows can only be told apart by eye: `starts` lists, per page, the top of each request's first line, checked against the page. Characters are cut into columns one by one. `header_height` covers a heading printed over several lines and `footer` is a regex for footer lines (page numbers by default). `ligatures` (`{glyph number: letters}`) puts back letters printed as `(cid:N)`; a glyph it does not list fails the file. `pages` (first and last) leaves covers out. A band that is not one request, or text left of the first column, fails the whole file.
