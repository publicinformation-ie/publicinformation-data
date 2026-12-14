# extract_candidates

Parses cached listing HTML with BeautifulSoup. It scans all `<main>`
regions (or all `<article>` regions when there is no `<main>`), and if
those contain no document-like links falls back to scanning `<body>` for
PDF links (some WordPress/regional-assembly pages put PDFs outside
`<main>`). A candidate is created for each document-like link: direct
`.pdf`/`.doc`/`.docx` links, or gov.ie-style `/publications/<slug>/`
item pages. Press-release cards, navigation, filter and pagination links
are ignored. A page with no `<main>`/`<article>` at all raises
`ListingParseFailed`; a page with no document-like links records
`NoCandidatesFound`. Title is the link text as listed (whitespace
collapsed, never filename-derived). A date is recorded only when the
listing card's subheading literally starts with a date
(`date_evidence: "listing"`); otherwise `published_date: null`,
`date_evidence: "not_stated"`. Lifecycle stage, document type and
geographic scope stay null unless the listing row states them (this
extractor reads none of them).

**Variance risk:** the selector is pinned to the real gov.ie listing
markup captured in `tests/fixtures/gov_ie_transport_publications.html`
(`div.gi-card`, `.gi-card-subheading`, `/publications/<slug>/` paths)
with the regional-assembly fallbacks above. A page restructure, a
category-index page (e.g. Southern Regional Assembly
`resources-publications/` links only to `/resource-publication-category/`
pages), or a non-listed agency layout can yield zero candidates or miss
documents; that source records a `ListingParseFailed` or
`NoCandidatesFound` error in `errors.json` with zero candidates from it,
while other sources are unaffected. Generalising selectors is post-pilot
work.

Failed fetch rows (`fetch_ok: false`) are skipped; their `FetchFailed`
error lives in `fetch_listings/errors.json`. Seed candidates are appended
to the listing candidates without modification for the merge step.

- Reads: predecessor output (`--input`), cache files under the
  `fetch_listings` step directory (`--cache-root` override).
- Writes `output.json` (`results`: listing candidates plus carried seed
  candidates), `errors.json` (`ListingParseFailed`, `CacheMissing`,
  `NoCandidatesFound`), `pipeline-status.json`.
