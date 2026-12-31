# Proposal

## Why

The SPC pipeline covers 3 of the 31 local authorities, because each committee page was found by hand. We need to know where every council publishes its Strategic Policy Committees (SPCs) before we can add more transport committees or collect their membership.

## What Changes

- Add a free step, `find_spc_pages`. It crawls from each council's homepage, up to three levels deep, and follows committee links first.
- Add a paid step, `find_spc_pages_search`. It searches Google through Apify for the councils the crawl did not resolve. This is the crawl-then-search approach the FOI pipeline uses.
- Accept a page only after fetching it and confirming what it is. A dedicated SPC landing page is preferred. If a council has none, accept its general committee page, but only when the main content has an SPC section or lists the SPCs. A page about one committee, an SPC scheme document or a news notice is not accepted.
- Record which kind of page was found in `page_type`: `spc_landing` or `general_committees`.
- Record an error for every council without a confirmed page, with any candidate URLs, so a person can settle it in `override.json`.
- Declare `find_spc_pages_search` as a paid step (`apify`), and cache its responses so a repeat run costs nothing.
- Keep the existing steps' inputs and outputs unchanged. `committees.json` still decides which committees are ingested.
- Update the documented free command, because a paid step now sits near the start of the pipeline.

Out of scope:

- SPC membership. It is the likely next change, and it needs these pages first.
- Finding each council's transport committee page, or adding entries to `committees.json`.
- Publishing the page list as a dataset.

## Capabilities

### New Capabilities

- `spc-page-discovery`: finding, confirming and recording the page where each local authority presents its SPCs, by crawl, then paid search, then manual override.

### Modified Capabilities

- `spc-minutes-ingestion`: the rule that the pipeline reads only declared pages now applies to minutes ingestion, not to the whole pipeline. Discovered pages never cause a committee to be ingested.

## Impact

- New code: `pipelines/spc_pipeline/steps/find_spc_pages/` and `pipelines/spc_pipeline/steps/find_spc_pages_search/`, with tests under `pipelines/spc_pipeline/tests/`.
- Changed configuration: `pipelines/spc_pipeline/pipeline.json` (`steps`, `input_steps`, `paid_steps`).
- Changed documentation: the SPC pipeline README, `CLAUDE.md` (the bounded-run example) and the generated step tables in `AGENTS.md`.
- Reused code: `lib.apify_search.cached_search`, `lib.http_utils`, `lib.certs`. No new dependency.
- Cost: one query per unresolved council. The most a full run can cost is about US$0.14 (31 queries), at the prices recorded in `src/lib/apify_search.py`. Trial crawls suggest the free step will leave about 9 to 15 councils to search, or about US$0.04 to US$0.07.
- Credentials: `APIFY_TOKEN`, needed only when a query is not already cached.
- No change to `public/` or any published dataset.
