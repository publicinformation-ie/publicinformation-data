# find_foi_pages

Locates the FOI (Freedom of Information) page for each reachable public body website using a two-stage crawl strategy.

## What it does

A body whose website is not reachable is not crawled and gets an error in `errors.json`: `WebsiteMissing` if it has no URL, `WebsiteUnreachable` otherwise (unless it already has a record, e.g. an override).

For each reachable body:

1. **Homepage crawl** — fetches the body's homepage and scans for links whose href or anchor text contains FOI keywords (`foi`, `freedom of information`, etc.). Also checks whether the homepage itself IS the FOI page (URL path contains an FOI keyword and body text mentions FOI).
2. **Secondary crawl** — if no FOI link is found on the homepage, follows a contact/about page link and repeats the scan.

If neither crawl stage finds an FOI page, the body is written to `errors.json`. The next step (`find_foi_pages_search`) picks up these failures and searches for them via Apify.

After all bodies are processed, a **uniqueness pass** drops any automated results where the same `foi_page_url` was matched by multiple bodies (a sign of a false positive). Override records (`overridden: true`) always survive URL collisions.

A URL blocklist (`FOI_PAGE_BLOCKLIST`) prevents matching the generic gov.ie FOI topic page.

Supports **incremental resumption** and **`--retry`** mode (re-processes only bodies listed in `errors.json`).

## Input

`validate_websites/output.json` (only `is_reachable: true` records are crawled)

## Output

`output.json` — `{ metadata, results: [...] }`. Each record:

| Field | Description |
|---|---|
| `public_body_id` | Body identifier |
| `name` | Body name |
| `official_website_url` | Body's website |
| `foi_page_url` | Discovered FOI page URL |
| `source_method` | `crawl` |

## Notable files

- `errors.json` — bodies that were not crawled or where no FOI page was found; consumed by `find_foi_pages_search`. `context.website_url` is the full URL (`context.url` is cut down to the host).
- `override.json` — manually verified FOI page URLs that take precedence over automated results.
- `output_schema.json` — JSON Schema for the output format.
