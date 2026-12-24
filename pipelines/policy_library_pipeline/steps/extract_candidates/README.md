# extract_candidates

Parses cached listing HTML with BeautifulSoup. It scans all `<main>`
regions (or all `<article>` regions when there is no `<main>`), and if
those contain no document-like links falls back to scanning `<body>` for
PDF links (some WordPress/regional-assembly pages put PDFs outside
`<main>`). Links inside `header`/`nav`/`footer` chrome are always
skipped. A candidate is created for each document-like link: direct
`.pdf`/`.doc`/`.docx` links on any host, or `/publications/<slug>` item
pages (on gov.ie any `/publications/<slug>/` item; on other hosts only an
exact single-slug `/publications/<slug>` with facet/category/year/
pagination routes and known non-document routes such as
`question-from-deputy-…` rejected). Press-release cards, navigation,
filter and pagination links are ignored.

Title is the link text as listed (whitespace collapsed, never
filename-derived). When the link text is generic (`Download PDF`,
`Download 97 KB`, `PDF`, `Read more`), empty or image-alt cover text, the
title comes from the link's own card (`article`, `li`, `tr`, or a
card/item/publication class): first heading, then the text of another link
to the same URL, then image alt text. Only a link outside any card may take a
preceding section heading. An unlabelled generic link with no such title is
skipped rather than queued. A date is recorded only when the listing
card's subheading literally starts with a date (`date_evidence:
"listing"`); otherwise `published_date: null`, `date_evidence:
"not_stated"`. Lifecycle stage, document type and geographic scope stay
null unless the listing row states them (this extractor reads none of
them). A page with no `<main>`/`<article>` at all raises
`ListingParseFailed`; a page with no document-like links records
`NoCandidatesFound`.

**Variance risk:** the selector is pinned to real listing markup in
`tests/fixtures/` (`gov_ie_transport_publications.html`,
`gov_ie_transport_undated.html`, `heritage_council_publications.html`)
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
