# get_foi_emails

Extracts the FOI contact email address from each body's FOI page.

## What it does

For each reachable FOI page:
1. Fetches the page HTML.
2. Collects all email addresses from `mailto:` links and from regex matches in the visible text.
3. Applies a selection strategy:
   - If exactly one email is found, uses it.
   - If multiple emails are found, prefers any address containing `foi` or `freedom`.
   - If multiple emails are found but none match the keywords, records `email_status: multiple_found` (no email selected).
   - If no emails are found, records `email_status: not_found`.

Only processes bodies whose FOI page was reachable (`is_reachable: true` from the previous step).

Supports **incremental resumption**.

## Input

`check_foi_pages/output.json` (only `is_reachable: true` records are processed)

## Output

`output.json` — `{ metadata, results: [...] }`. Each record:

| Field | Description |
|---|---|
| `public_body_id` | Body identifier |
| `name` | Body name |
| `foi_page_url` | The FOI page that was scraped |
| `foi_email` | Extracted email address, or `null` |
| `email_status` | `found`, `not_found`, `invalid`, or `multiple_found` |

## Notable files

- `errors.json` — network errors fetching FOI pages.
- `output_schema.json` — JSON Schema for the output format.

## Text extraction

Block-level elements (`div`, `p`, `li`, `td`, `br`, ...) are separated before the page text is searched, so an address does not run into the next block (`foi@example.ieaddress`). Inline elements stay joined, because addresses are often split across them; text glued only by inline elements is therefore still possible. `find_foi_email_pages` uses the same function.

Cloudflare-obfuscated addresses (`data-cfemail`, `/cdn-cgi/l/email-protection#…`), which browsers show as normal text, are decoded from the page as served. Malformed values are ignored. Nothing here gets past bot challenges or 403s.

## Stale records

An unscoped run drops a cached record, unless it is overridden, when the body's `foi_page_url` in the input has changed or the body has left the input. A changed page is then processed again.

An `override.json` record may give `source_url`, the page the address was seen on. Without it, no source page is published for that address.
