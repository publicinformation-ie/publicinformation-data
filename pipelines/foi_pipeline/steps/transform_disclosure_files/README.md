# transform_disclosure_files

Downloads each disclosure log file and converts spreadsheet and PDF data into JSON row arrays for downstream processing.

## What it does

For each file record:
- **XLSX** — parsed with `openpyxl` (first sheet only). Cell values are serialised to JSON-safe types (dates to ISO strings, decimals to floats, other types to strings with a warning).
- **XLS** — parsed with `xlrd` (first sheet only). Same serialisation logic.
- **PDF** — the extractor is chosen by measured table structure (`select_pdf_table`). `pdfplumber` runs first; if its table passes the structure thresholds in `lib/table_structure.py` it is kept and nothing else runs. Otherwise `camelot_lattice`, `pymupdf`, `mistral_cache` and `camelot_stream` are also run, a candidate that raises is skipped, and the best passing candidate wins, ranked by lowest worst-column role contamination (unmeasured counts as 1.0), then highest anchored-row share, then composite score, then header-mapping score, then that order. If none pass, the best-ranked candidate (same key) is kept unchanged (gating is a later step's job); if none produced a table the file fails with `no tables found`. With `--allow-paid-ocr` the pre-emptive Mistral OCR call runs first and, when it returns tables, its `mistral_ocr` rows are used directly: selection is skipped and the rows go straight to the structure gate (`assess_table_structure`). Every file with a `column_mappings.json` entry (manual override) bypasses selection and uses the pre-selection extraction (pdfplumber, then the `camelot_stream` fallback when fewer than 2 header columns map); entries with `skip_camelot_fallback` skip that fallback too; `skip_mistral` excludes `mistral_cache`. `sheet_name` is `"page 1"` for single-page PDFs, or `"pages 1-N"` otherwise.

When a table runs over a page break, some logs draw the first row's side borders but not its top border, and pdfplumber leaves that row out. `settings_for_page` adds the missing line across the table's own columns. Do not widen it to the whole page: a full-width line joins the table to page frames and changes its columns.

`ReferencesMissingFromTable` in `errors.json` lists request references printed in the PDF text that are not in the extracted table (`lib/reference_completeness.py`, needs `pdftotext`). It only covers logs with a regular reference format that contains letters, and cannot see requests merged into another row.

Warnings are appended to `errors.json` (not fatal) when:
- A file has multiple non-empty sheets (only the first is used). (`MultipleSheetWarning`)
- A PDF has multiple table objects across its pages (all rows are still concatenated). (`MultipleTableWarning`)
- Any cell required a `str()` fallback for serialisation. (`CellSerializationWarning`)

Supports **incremental resumption** keyed on `file_url` and propagates upstream `dirty_ids`.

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
{"page_url": "https://…", "row_key": "ref:2021-7", "text_sha256": "<64 hex>",
 "spans": [[20, 35]], "reason": "name of an office holder"}
```

Take `page_url` and `row_key` from the record in `output.json`. `text_sha256` is the SHA-256 of `" ".join(description.split())` as the step would store it without the entry, and `spans` are half-open character ranges into that string, in order and not overlapping. Each span becomes `[name removed]`. Never write the name in `reason`. Then rerun the body (the command under "Held pages"); editing the list alone does not rerun anything.

- One span over the whole text withholds the description: it is stored as `[withheld]`. Use this when the text identifies someone without a name.
- Rows are keyed before the name is removed, so adding an entry changes no `row_key` or `row_id`. The record's `redactions` marks the rows it was applied to.
- The page is **held** when an entry's `row_key` is not on its page, the hash does not match, a span does not fit, one row has two entries, its `page_url` is no page of the body (all the body's pages are held), or two different rows of a page would become identical (deduplication would drop one).
- A held or missing page keeps its stored record, with the listed spans removed from it. Where the stored text is not the text the entry was made from, the whole description becomes `[name removed]` (`HtmlRedactionWithheldCell`). Where the stored record has no row with that key, it cannot be searched: `HtmlRedactionNotInStoredRecord` asks you to check it, for example for an earlier wording under an old key.
- The same text on another row or page of the body is redacted too. So is a repeat of a redacted request that differs only in case or invisible characters (`HtmlRedactionFromRepeat`). Pages are compared on the text from before redaction.
- For a body with any entry, `errors.json` carries no description or row content.
- Remove an entry when its row is removed (`removed_rows`), or the page will be held.

The hash and, for `content` rows, the `row_key` and `row_id` are derived from the unredacted text. Someone who has the published row can test a guessed name against them.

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
| `sheet_name` | Name of the extracted sheet, page range (e.g. `"page 1"`, `"pages 1-3"`), or `null` on error |
| `rows` | 2D array of cell values (list of rows, each row a list of cells), or `null` on error |
| `pdf_extractor` | PDF only. The chosen extractor: `"mistral_ocr"` (live Mistral call), or a selection candidate: `"pdfplumber"`, `"camelot_lattice"`, `"pymupdf"`, `"mistral_cache"`, `"camelot_stream"` |
| `pdf_table_selection` | PDF only, absent for manual-override files and Mistral live results. `{"chosen", "kept_incumbent", "scores": {name: structure score \| {"error"} \| null}}` |
| `pdf_merge_stats` | PDF only. `{"page_split_merges": N, "header_rows_stripped": N}` (every candidate goes through `_merge_page_splits`). |
| `pdf_multiple_tables` | PDF only, present as `true` when the PDF holds more than one table object (rows are concatenated). |
| `multiple_sheets` | XLSX/XLS only, present as `true` when the workbook has more than one non-empty sheet (only the first is extracted). |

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
- Current entries: the four HSE disclosure logs (`pymupdf`). pdfplumber drops
  request dates and categories from rows whose left-hand cells are not ruled;
  PyMuPDF `find_tables` reads every date in those files.

### Errors

| Condition | error_type |
|---|---|
| Mistral API fails after 3 retries | `MistralOCRWarning` (non-fatal, falls back) |
| Mistral returns no tables | `MistralOCREmptyWarning` (non-fatal, falls back) |
