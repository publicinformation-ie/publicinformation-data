# fetch_listings

Fetches each enumerated source's `listing_url` with `urllib` (descriptive
User-Agent, 30 s timeout) and caches the response HTML at
`cache/<source_id>.html`; the normalised URL hash (`url_hash`) is recorded
in the output row. A source that fails to fetch records `fetch_ok: false`,
a `FetchFailed` entry in `errors.json` (with `source_id`, `listing_url`,
error), and the run continues with the remaining sources.

The step carries `seed_candidates` from its predecessor output forward so
`extract_candidates` can pass both listing and seed candidates downstream.

- Reads: predecessor output (`--input`, `sources` and seed candidates).
- Writes: cached HTML under `cache/`, `output.json` (`results`: one fetch
  record per source with `fetch_ok`, `cache_path`, `url_hash`,
  `accessed_on`, `error`; `seed_candidates` carried forward),
  `errors.json`, `pipeline-status.json`.
- No paid services or API keys.
