# find_disclosure_files

Crawls each body's disclosure log page and collects links to downloadable disclosure log files (PDF, XLSX, XLS).

## What it does

For each body:
1. Fetches the disclosure page.
2. Scans all links for files with `.pdf`, `.xlsx`, or `.xls` extensions.
3. Also follows links whose anchor text looks like a year (e.g. "2023", "2022") — these often lead to per-year sub-pages that contain the actual file links. Sub-pages are crawled one level deep.
4. Filters out false positives: links whose URL or anchor text matches "annual report" or "protected disclosure".

Produces one output record per file found (so a body with 5 disclosure files produces 5 records).

Supports **incremental resumption** and propagates upstream `dirty_ids`. A listed HTML log body with a page that cannot be fetched keeps its records and stays in the fingerprint step's `dirty_ids.json`, so each ordinary run retries it and logs the error until it succeeds. Bodies with an `override.json` entry are never live-fetched — see `override.json` below.

## HTML disclosure logs

`html_logs.json`, keyed by `public_body_id`, lists the bodies whose log is read from web page tables (`"action": "extract"`) and those deliberately left out (`"action": "ignore"`, with a `reason`). An invalid entry stops the run. Settings are validated in `lib.html_log_tables.load_html_logs`.

| Setting of an `extract` entry | Meaning |
|---|---|
| `page_url` (required) | The log page, without a fragment |
| `identity` (required) | `reference`, or `content` (date received and description): what a row's id comes from |
| `year_page_pattern` | Regex for linked pages that are also log pages |
| `columns` | `{heading: field or null}`, where the heading alone does not say what a column is |
| `requester_keep` | Requester values to publish although they are not a known category |
| `row_aliases`, `removed_rows`, `retired_pages` | Decisions on held pages (see the `transform_disclosure_files` README) |
| `decisions` | `{cell text: status}`: this body's own wordings. The whole cell, ignoring case and spacing. The status must be one of `CANONICAL_STATUSES` |
| `redactions` | Names to remove from descriptions (see the `transform_disclosure_files` README) |
| `linked_files` | `hold` (default) or `extract`: what to do with files the body's page links |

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
