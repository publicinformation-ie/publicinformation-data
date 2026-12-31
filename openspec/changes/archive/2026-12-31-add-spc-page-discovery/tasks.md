# Tasks

## 1. Page confirmation

- [x] 1.1 Create `pipelines/spc_pipeline/steps/find_spc_pages/` with a discovery module holding the page-type rules, own-site check and URL comparison (design decisions 4 and 5). Verify with unit tests covering every confirmation scenario in the spec, including the menu-only and passing-mention cases, an expired term, `www.`/fragment/slash variants and an off-site redirect.
- [x] 1.2 Add fetching with `lib.certs.requests_verify()`, HTTP status checks and bot-challenge detection. Verify with stubbed tests for a 403, a challenge page and a certificate failure, each giving an error and no record.

## 2. Crawl step

- [x] 2.1 Implement `find_spc_pages/process.py`: overrides first, then the crawl in design decision 3 (three levels, 30 pages, committee links first). Verify with fixture tests for a homepage link, a page three levels down, a landing page preferred to a general page, a general page alone, two landing pages, the page limit and no page.
- [x] 2.2 Add `output_schema.json` and an empty `override.json`, and support `--force` and `--public-body`. Require `page_type` in both. Verify that output matches the schema, that an override without `page_type` is rejected, that a scoped run leaves other councils' records and errors unchanged, and that an override makes no request.
- [x] 2.3 Write the step README (input, output, page types, error types, override format). Verify that every error type in the code is listed in it.

## 3. Search step

- [x] 3.1 Implement `find_spc_pages_search/process.py`: pass through crawl records, send one batched `cached_search` for unresolved councils, and confirm up to 5 results each with the shared function. Verify with a stubbed search that only unresolved councils are queried and that `OffHostResult`, `SpcPageUnverified`, `AmbiguousSpcPage` and `SpcPageNotFound` are each produced.
- [x] 3.2 Cover cost control. Verify by test that a cached `--force` run makes no call and needs no token, that a low budget stops the step before any search, and that a missing token fails with a message naming `APIFY_TOKEN`.
- [x] 3.3 Add `output_schema.json` and the step README, including cost, cache location and how to clear one cached response. Verify that output matches the schema.

## 4. Pipeline wiring

- [x] 4.1 Update `pipelines/spc_pipeline/pipeline.json`: add both steps after the local-authority list, point `input_steps` for `find_spc_minutes_files` at the local-authority list, and add `find_spc_pages_search: ["apify"]` to `paid_steps`. Verify by test that `find_spc_minutes_files` still receives the local-authority list.
- [x] 4.2 Add stage labels for both steps to `status.py`. Verify with a test that council page records and errors do not appear as meetings and that the exported meeting count is unchanged.
- [x] 4.3 Change the free command to `--from find_spc_minutes_files --to render_spc_minutes` in the SPC pipeline README and `CLAUDE.md`, and describe the new steps in the README. Verify with `grep` that no document still calls an unbounded `--to render_spc_minutes` free.
- [x] 4.4 Run `uv run python scripts/generate_pipeline_docs.py`. Verify that `AGENTS.md` lists the new steps and the paid step, and that existing uncommitted edits in that file are preserved.

## 5. Live run and review

- [x] 5.1 Run `--from find_spc_pages --to find_spc_pages --force --stop-on-error` (free). Verify that every council has a record or an error, and report the counts by `page_type` and error type.
- [x] 5.2 State the number of queries and the estimated cost, then run `--from find_spc_pages_search --to find_spc_pages_search --stop-on-error` (paid, at most about US$0.14). Verify that a second run with `--force` makes no Apify call.
- [x] 5.3 Give the user a table of all 31 councils with the page, `page_type` or error for each. Open every recorded page to check it is right, check that each `general_committees` council has no dedicated SPC page, and fix any wrong confirmation in the rule with a regression test.
- [x] 5.4 Add pages the user has confirmed for unresolved councils to `find_spc_pages/override.json`, then rerun both steps. Verify that records and unresolved errors add up to 31.

## 6. Integration checks

- [x] 6.1 Run `uv run pytest pipelines/spc_pipeline/tests -q`, `uv run pytest tests/ -q` and `uv run pyright`. Verify that all pass. Result on 2026-12-31: all pass except `test_rerun_reproduces_the_committed_master` in `tests/test_transport_raci_migration.py`. The owner accepted it as unrelated: it does not expect five CSV files already in `reference/transport-raci/`.
- [x] 6.2 Run `git status --short`. Verify that nothing under `public/` changed and that `extract_spc_items` was not run.
