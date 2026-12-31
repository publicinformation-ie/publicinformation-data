# find_spc_pages_search

**Paid step (Apify).** Searches Google for the SPC pages that `find_spc_pages`
could not find.

## Input

- `find_spc_pages/output.json`: its records pass through unchanged.
- `find_spc_pages/errors.json`: which councils to search for.
- `find_local_authorities/output.json`: names and website addresses.

## How it works

1. It makes one query per unresolved council:
   `site:<council host> "strategic policy committees"`.
2. All queries that are not in the cache go to Apify in one run.
3. It reads the first five results on the council's own site, leaving out
   documents. A page must pass the same checks as in the crawl. The
   [page types](../find_spc_pages/README.md#page-types) and the preference for a
   dedicated page are the same.

A council is not searched for if the crawl found two possible pages or if it has
no website address. A search cannot settle either case, so the error is carried
forward.

## Cost

About US$0.0045 per query plus US$0.001 per run, so at most about US$0.14 for all
31 councils (prices in `src/lib/apify_search.py`). Before it pays, the step checks
the Apify budget and stops if the cost would go into the reserve
(`APIFY_RESERVE_USD`, default 0.50).

Responses are kept in `pipelines/spc_pipeline/cache/apify/`, which is not in git.
A cached query is never paid for again, even with `--force`, and needs no token.
An empty response is cached too. To search for one council again, find its file
with `grep -l "site:<host>" pipelines/spc_pipeline/cache/apify/*.json`, delete it
and rerun. That query is then paid for again.

`APIFY_TOKEN` is needed only when a query is not in the cache.

## Output

The same records as [`find_spc_pages`](../find_spc_pages/README.md#output), for
all settled councils. `source_method` is `crawl`, `apify` or `manual`.

## Errors

The step succeeds when some councils stay unresolved. It fails, and writes
nothing, if the token is missing, the budget is too low or the Apify run fails.

| Type | Meaning |
|---|---|
| `SpcPageNotFound` | No result passed the checks. The message includes the crawl's reason. |
| `SpcPageUnverified` | A result could not be read, for example because the site blocks automated requests. Open its `url` and add an override if it is right. |
| `AmbiguousSpcPage` | Two or more different pages passed. `urls` lists them. |
| `OffHostResult` | Every result was on another site. |
| `MissingWebsiteUrl` | Carried forward from the crawl. |
| `CrawlMissing` | The council has not been crawled yet, so it was not paid for. |

Overrides for both steps go in `../find_spc_pages/override.json`.
