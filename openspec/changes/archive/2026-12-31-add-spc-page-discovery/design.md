# Design

## Context

See proposal.md for motivation. These facts shape the approach:

- The runner passes each step the previous step's output, unless `input_steps` in `pipeline.json` names another. `find_spc_minutes_files` currently gets the local-authority list this way.
- The documented free run is `--to render_spc_minutes`. Any paid step placed before that point falls inside it.
- `status.py` treats the last step as the export, and treats a `page_url` or `file_url` field as belonging to a meeting.
- `www.meath.ie` serves an incomplete certificate chain, so requests need `lib.certs.requests_verify()`.

Two throwaway crawls of all 31 homepages on 2026-12-31 matched link and page wording. They did not confirm any page. The first looked only for SPC links, one level down. The second went three levels down, up to 30 pages per council, and also looked for general committee pages. Together they gave:

| Pattern | Councils |
|---|---|
| General committee page links to a separate SPC page | Carlow, Laois, Leitrim, Longford, Louth, Sligo, Westmeath |
| General committee page mentions SPCs, no separate landing page found | Clare, Cork City, Galway County |
| SPC page linked from the homepage or a council/governance page | Cavan, Dún Laoghaire-Rathdown, Fingal, Galway City, Kerry, Kilkenny, Limerick, Mayo, Meath, Tipperary, Waterford, Wexford |
| No SPC landing page found | Donegal, Dublin City, Kildare, Offaly, Roscommon, South Dublin, Wicklow |
| Homepage returned HTTP 403 | Cork County, Monaghan |

- The deeper crawl found likely pages for six councils that the first crawl missed or got wrong: Clare, Cork City, Galway County, Longford, Sligo and Westmeath.
- Neither crawl was complete. The second missed Mayo, which the first had found.
- Link wording alone is not enough. The first crawl matched a public notice for Cork City and one sub-committee for Roscommon. Carlow, Laois and Tipperary each offered both a scheme document and a likely landing page.
- Navigation menus often contain an SPC link, so a mention anywhere on a page proves little.

## Goals / Non-Goals

**Goals:**

- One confirmed page or one explained error for each of the 31 councils.
- No paid query for a council the crawl or an override already settles.

**Non-Goals:**

- A general site crawler. The crawl follows only committee and governance links, within fixed limits.
- Defeating bot protection.

## Decisions

### 1. Two steps, not one

`find_spc_pages` crawls and `find_spc_pages_search` searches. `paid_steps` applies to a whole step, so a combined step would mark the free crawl as paid and could not be run without a token. The FOI and minutes pipelines use the same split.

*Alternative:* search only. It is simpler and costs at most US$0.14, but it pays for pages the council's own menus already lead to.

### 2. Place them straight after the local-authority list

New order: `find_local_authorities`, `find_spc_pages`, `find_spc_pages_search`, `find_spc_minutes_files`, then the rest unchanged. `input_steps` keeps `find_spc_minutes_files` reading `/pipelines/minutes_pipeline/steps/find_local_authorities`.

The documented free run becomes `--from find_spc_minutes_files --to render_spc_minutes`.

*Alternative:* put them last, which leaves the free command alone. Rejected because `status.py` would report the page list as the export, and a later membership step would read backwards through the pipeline.

### 3. Crawl three levels, committee links first

The homepage is level 0. The crawl reads one level at a time, down to level 3, and fetches at most 30 pages per council. Within a level it takes SPC links first, then committee links, then council and governance links. It takes at most 10 governance links from one page, because a large menu would otherwise use up the page limit. Committee and governance wording counts only in the link text or the last part of the URL, because every page under `/your-council/` has that in its address. It skips documents, news, Irish-language duplicates and other sites.

It finishes the current level before stopping, so two landing pages at the same level are both seen. It stops after a level that gives a confirmed landing page. A general committee page is kept as a fallback and used only when the crawl ends without a landing page.

*Alternative:* one level, as first drafted. Rejected because it missed Longford, Sligo and others in the trial.

### 4. Confirm what each page is

The crawl and the search share one confirmation function, kept in `find_spc_pages`. It gives each page one of two types, or rejects it.

**`spc_landing`, from the heading.** The function fetches the candidate, reads its `h1` (or `title` if there is no `h1`) and lower-cases it. It then removes the council's name, the SPC words (`strategic policy committee(s)`, `strategic policy groups and committees`, `spc(s)`) and a short committed list of neutral words, such as `overview` and `support`. `meetings` is not neutral here: Cavan and Leitrim each have an "SPC Meetings" page beside the landing page. The page is a landing page only if SPC words were present and nothing is left over.

- "Strategic Policy Committee Support" is confirmed.
- "Strategic Policy Committee Scheme" and "SPC Climate Action Sub-Committee" are not.

Some sites put the section's name in the `h1`. Kildare's SPC page has the `h1` "Committees", the title "Strategic Policy Committees" and the content heading "Strategic Policy Committee". When the `h1` does not qualify, the page is still a landing page if its title and a heading in its main content both do. The title alone is not enough, because it can be a template.

**`general_committees`, from the heading and the main content.** The heading must name committees in general, such as "Committees of Cork City Council" or "Policy groups and committees", with nothing left over after the council's name and neutral words are removed. The function then removes the navigation, header, footer and sidebars. What remains must have either:

- a section heading that names SPCs, their meetings or their membership, with text or a list under it (the button that opens an accordion section counts as a heading); or
- at least two different SPCs named in list items, table rows or links.

A passing mention, or a link that appears only in a menu, is not enough. If the general page links to a landing page, the crawl follows that link and the landing page is preferred.

These rules can reject a real page with an unusual heading. That gives an error and a one-line override, which is better than a wrong page.

If the heading prints a term that has ended, such as "2019-2024", the page is not confirmed and the error says why. A term in the URL alone is ignored, because councils reuse old addresses: Kerry's link text is current but its URL says 2019-2024.

### 5. More than one page of the preferred type is an error

Candidates are compared after redirects, ignoring `www.`, letter case, fragments and trailing slashes. Limerick links the same page with capitals and without. If a council has two different landing pages, or no landing page and two different general pages, the step records `AmbiguousSpcPage` with both URLs. The FOI step takes the first match, but guessing here would break the repository's data-handling rule.

### 6. Search details

- Query: `site:<host> "strategic policy committees"`, one per council. The host already identifies the council.
- Results must be on the council's own host or a subdomain, as in `find_foi_pages_search`. The gov.ie path rule there is not needed.
- At most the first 5 eligible results are fetched. The same page types and the same preference apply.
- A council whose crawl was ambiguous is not searched. The search could return only one of the two pages and so hide the ambiguity. The crawl's error is carried forward. The same applies to a council with no website address.
- A council with no crawl result at all, for example after a scoped first run, gets a `CrawlMissing` error and is not paid for.
- A council settled by a general committee page in the crawl is not searched for a landing page.
- Use `cached_search`, not the older `batch_search`. It stores responses in the git-ignored `pipelines/spc_pipeline/cache/apify/` and stops before spending if the estimate exceeds the remaining budget. `--force` re-reads pages but reuses cached responses. Deleting the cache is the only way to pay again.

### 7. Blocked sites

A 403 or a bot challenge is recorded and never bypassed. The search can still suggest a URL for such a council, but it cannot be confirmed, so it goes in an `SpcPageUnverified` error for a person to open and add as an override.

### 8. Record shape

Fields: `public_body_id`, `name`, `official_website_url`, `spc_page_url`, `page_type` (`spc_landing` or `general_committees`), `page_heading`, `source_method` (`crawl`, `apify` or `manual`), and `overridden` on manual records. The field is `spc_page_url`, not `page_url`, so `status.py` does not mistake a council page for a meeting. Error contexts use `url` for the same reason.

`page_type` tells the later membership step whether to read a whole page or one section of it. An override must state it.

Overrides live only in `find_spc_pages/override.json`. The search step passes them through.

### 9. Unresolved councils do not stop the pipeline

Both steps exit successfully when some councils are unresolved, because minutes ingestion does not depend on them. A missing token when a query is needed, a failed Apify run or an exceeded budget does fail the step.

## Risks / Trade-offs

- [Someone runs the old free command and reaches a paid step] → Update every documented command. The cost is capped at about US$0.14, and a cached run costs nothing.
- [A site redesign makes a saved page out of date] → `--force` checks every page again. An ordinary run keeps confirmed records.
- [An empty search response is cached for good] → Record it as `SpcPageNotFound`, and document deleting the cache entry.
- [A council has a landing page the crawl missed, so its general page is recorded] → `page_type` makes these easy to list, and a person checks each one in the review.
- [The crawl adds load to council sites] → 30 pages per council at most, with the shared per-site delay in `lib.http_utils`.
- [Confirmation rules tuned to the pages seen so far] → A person reviews all 31 results before the change is finished. The set is small enough to check in full.

## Migration Plan

Add the steps and configuration together. To roll back, remove the two entries from `steps` and `paid_steps`, and the `input_steps` entry. No published data is affected.
