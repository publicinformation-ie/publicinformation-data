# find_disclosure_files

Crawls each body's disclosure log page and collects links to downloadable disclosure log files (PDF, XLSX, XLS, DOCX).

## What it does

For each body:
1. Fetches the disclosure page.
2. Scans all links for files with `.pdf`, `.xlsx`, `.xls`, or `.docx` extensions.
3. Also follows links whose anchor text looks like a year (e.g. "2023", "2022") — these often lead to per-year sub-pages that contain the actual file links. Sub-pages are crawled one level deep.
4. Filters out false positives: links whose URL or anchor text matches "annual report" or "protected disclosure".

**A page that cannot be read removes nothing.** If the disclosure page fails (network error, bot challenge, or any answer other than 200), the body keeps its previous records unchanged. If a year sub-page fails, the body keeps its previous records as well as what was read. In both cases an error is logged and the body stays in the fingerprint step's `dirty_ids.json`, so each ordinary run retries it until the read succeeds. A file is dropped only when every page was read and none links it. So a permanently dead year link stops delisted files being dropped for that body until someone looks at the error.

Produces one output record per file found (so a body with 5 disclosure files produces 5 records).

Supports **incremental resumption** and propagates upstream `dirty_ids`. Bodies with an `override.json` entry are never live-fetched — see `override.json` below.

## CSV and ODS logs

A `.csv` or `.ods` log is read only when `override.json` lists it (`file_type` `csv` or `ods`). The crawl never collects one: some bodies publish the same log as PDF and CSV, and reading both would repeat rows. An override replaces the body's whole crawl.

## HTML disclosure logs

`html_logs.json`, keyed by `public_body_id`, lists the bodies whose log is read from web page tables (`"action": "extract"`) and those deliberately left out (`"action": "ignore"`, with a `reason`). An invalid entry stops the run. Settings are validated in `lib.html_log_tables.load_html_logs`.

| Setting of an `extract` entry | Meaning |
|---|---|
| `page_url` (required) | The log page, without a fragment |
| `identity` (required) | `reference`, or `content` (date received and description): what a row's id comes from |
| `year_page_pattern` | Regex for linked pages that are also log pages |
| `page_pattern` | Regex for the other pages of one paginated list. They are followed from page to page and joined into one record at `page_url`, so a row's id does not depend on its page. One unreadable page fails the whole list. Not with `year_page_pattern` |
| `layout` | `disclosure-cards`: the log is a list of `div.disclosure-wrapper` cards (title, labelled values, labelled text), read as a table. A card laid out differently holds the page |
| `columns` | `{heading: field or null}`, where the heading alone does not say what a column is |
| `requester_keep` | Requester values to publish although they are not a known category |
| `row_aliases`, `removed_rows`, `retired_pages` | Decisions on held pages (see the `transform_disclosure_files` README) |
| `decisions` | `{cell text: status}`: this body's own wordings. The whole cell, ignoring case and spacing. The status must be one of `CANONICAL_STATUSES` |
| `redactions` | Names to remove from descriptions (see the `transform_disclosure_files` README) |
| `linked_files` | `hold` (default) or `extract`: what to do with files the body's page links |
| `index_pattern` | Regex for pages linked from `page_url` that only list year pages; `year_page_pattern` is then applied to their links. Needs `year_page_pattern` |
| `reference_from` | `{headings, pattern}`: the column holds document links, not request data. It is replaced by the reference the pattern finds, written with hyphens. None, or more than one (`AmbiguousReference`), leaves it empty |
| `exclude_rows` | `{headings, pattern}`: rows whose cell matches are not published (`ExcludedRows`) |
| `continuation_rows` | A row with no description, no requester, no other decision and no other reference only lists further documents of the row above. Any other row without a description is left out (`RowWithoutDescription`) |
| `headerless_columns` | Headings for a table of that width whose first row names no column |
| `repeat_rows` | `[{page_url, row_key, reason}]`: reviewed rows that repeat a request published under another key (`HtmlRepeatRowUnmatched` if no row has the key) |

With `index_pattern`, an index page is never a record; one that cannot be read is logged, and the year pages already held are kept.

For an extracted body, each log page also becomes one record with `file_type` `html` and `file_url` the page URL: `page_url` itself, plus the pages linked from it that match `year_page_pattern`. A `page_url` that only lists the year pages is not a record. Links that differ only in fragment, scheme or `www` are one page, written with the scheme and host of `page_url`.

The page text is saved (UTF-8) in `verify_disclosure_files/cache/`, only after a complete 200 HTML response; later steps read that copy. A page read before is kept, with an error, when it cannot be fetched or is no longer linked (`HtmlLogPageMissing`). Listing it in `retired_pages` drops it.

For bodies not on the list, a start page with a log table is written to `html_candidates.json` (not committed). No extra request is made and no record is added. `scripts/find_html_logs.py` surveys further.

## Input

`find_disclosure_pages/output.json`

## Output

`output.json` — `{ metadata, results: [...] }`. Each record:

| Field | Description |
|---|---|
| `public_body_id` | Body identifier |
| `name` | Body name |
| `disclosure_page_url` | Page the file was found on |
| `file_url` | Direct URL to the disclosure log file |
| `file_type` | `pdf`, `xlsx`, `xls`, or `html` (a log page of a listed body) |
| `link_text` | Anchor text of the link pointing to this file (empty string for direct-file URLs) |

## Notable files

- `override.json` — manually curated file links for bodies whose disclosure page returns a bot-protection challenge instead of real content (see `fingerprint_disclosure_pages`'s `BotChallengeError` handling). Populated by fetching the page with a real browser or a browser-like User-Agent and running the result through this step's own `find_file_links` for consistent filtering. Static snapshot — must be manually refreshed when the source page gets new entries, since these bodies never produce a `dirty_ids` signal.
- `errors.json` — network errors fetching disclosure pages.
- `html_logs.json` — the reviewed list of HTML disclosure logs (see above).
- `html_candidates.json` — log tables seen on unlisted start pages, for review.
- `output_schema.json` — JSON Schema for the output format.
