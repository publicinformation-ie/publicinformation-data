# Spec Delta

## Purpose

Finds and confirms the web page where each local authority presents its Strategic Policy Committees, so later work on committees and their membership starts from a known page for every council.

## ADDED Requirements

### Requirement: Every local authority has an outcome

After an unscoped run of both discovery steps, each local authority in the local-authority list SHALL have either exactly one SPC page record or at least one error in the search step naming it. No authority SHALL have both a record and an unresolved-page error.

#### Scenario: Full run

- **WHEN** both steps finish for the 31 local authorities
- **THEN** the authorities with a record and the authorities with an unresolved-page error add up to 31, with none in both groups

#### Scenario: Unresolved councils do not stop the run

- **WHEN** some authorities have no confirmed page
- **THEN** both steps exit successfully and the later steps can run

### Requirement: Discovery crawls before it searches

The crawl step SHALL start at the authority's homepage and follow same-site committee and governance links, committee links first. It SHALL go at most three levels below the homepage and fetch at most 30 pages per authority. It SHALL make no paid call. The search step SHALL query only authorities that the crawl step did not resolve.

#### Scenario: Page linked from the homepage

- **WHEN** a homepage links to a page that is confirmed as the SPC landing page
- **THEN** the record has `source_method` `crawl` and the authority is not searched

#### Scenario: Page reached through a general committee page

- **WHEN** the homepage links to "Your Council", which links to "Committees and Groups", which links to the SPC landing page
- **THEN** the crawl step records the SPC landing page

#### Scenario: Page limit reached

- **WHEN** 30 pages have been fetched for an authority and none is confirmed
- **THEN** the crawl stops for that authority and its error states that the limit was reached

#### Scenario: Crawl finds nothing

- **WHEN** the crawl gives no confirmed page of either type
- **THEN** the crawl step records an error and the search step makes one query for that authority

### Requirement: Searches that cannot help are not made

The search step SHALL carry forward, without a query, the error of an authority whose crawl was ambiguous or that has no website address. It SHALL NOT query an authority that has not been crawled.

#### Scenario: Ambiguous crawl

- **WHEN** the crawl recorded `AmbiguousSpcPage` for an authority
- **THEN** the search step records the same error and makes no query for it

#### Scenario: Authority not crawled

- **WHEN** an authority has neither a record nor an error from the crawl step
- **THEN** the search step records a `CrawlMissing` error and makes no query for it

### Requirement: A page is confirmed before it is recorded

A candidate SHALL be recorded only after it has been fetched successfully and confirmed as one of the two page types. Link text, URL wording or search rank SHALL NOT be enough. Documents such as PDFs SHALL NOT be recorded. The record SHALL carry the page's heading and its `page_type`.

#### Scenario: Unreadable candidate

- **WHEN** a link reads "Strategic Policy Committees" but the page cannot be fetched
- **THEN** no record is made from it

#### Scenario: Document

- **WHEN** a link reads "Strategic Policy Committees" and leads to a PDF
- **THEN** no record is made from it

### Requirement: A dedicated SPC page is confirmed from its heading

A page SHALL have `page_type` `spc_landing` only when its heading names the authority's SPCs as a whole. When the main heading does not, the page title and a heading in the main content SHALL both do so.

#### Scenario: Landing page

- **WHEN** a candidate's heading is "Strategic Policy Committees"
- **THEN** it is confirmed as `spc_landing`

#### Scenario: Generic main heading

- **WHEN** a candidate's main heading is "Committees", its title is "Strategic Policy Committees" and its content has the heading "Strategic Policy Committee"
- **THEN** it is confirmed as `spc_landing`

#### Scenario: SPC meetings page

- **WHEN** a candidate's heading is "SPC Meetings 2024-2029"
- **THEN** it is not confirmed

#### Scenario: Scheme page

- **WHEN** a candidate's heading is "Strategic Policy Committee Scheme"
- **THEN** it is not confirmed

#### Scenario: Single committee

- **WHEN** a candidate's heading is "SPC Climate Action Sub-Committee"
- **THEN** it is not confirmed

#### Scenario: Expired term

- **WHEN** a candidate's heading prints a term that has ended, such as "Strategic Policy Committees 2019-2024"
- **THEN** it is not confirmed and the error states that the term has ended

### Requirement: A general committee page needs SPC content

A page SHALL have `page_type` `general_committees` only when its heading names the authority's committees in general and its main content has a section headed with SPCs or names at least two different SPCs in a list, table or set of links. Navigation, header, footer and sidebar content SHALL NOT count.

#### Scenario: SPC section

- **WHEN** a page headed "Committees of the Council" has a section headed "Strategic Policy Committees" with text under it
- **THEN** it is confirmed as `general_committees`

#### Scenario: SPCs listed

- **WHEN** a page headed "Committees" lists a Housing SPC and a Transport SPC among its committees
- **THEN** it is confirmed as `general_committees`

#### Scenario: Passing mention

- **WHEN** a page headed "Committees" mentions SPCs in one sentence and has no SPC section or list
- **THEN** it is not confirmed

#### Scenario: Menu link only

- **WHEN** the only SPC wording on a general committee page is in its navigation menu
- **THEN** it is not confirmed

#### Scenario: Another kind of committee

- **WHEN** a page is headed "Local Community Development Committee"
- **THEN** it is not confirmed

### Requirement: A dedicated page is preferred to a general one

When a step confirms both types of page for an authority, it SHALL record the `spc_landing` page. It SHALL record a `general_committees` page only when it has finished looking and confirmed no landing page.

#### Scenario: General page links to a landing page

- **WHEN** a confirmed general committee page links to a page confirmed as `spc_landing`
- **THEN** the landing page is recorded and the pair is not treated as ambiguous

#### Scenario: Only a general page exists

- **WHEN** the crawl ends with one confirmed general committee page and no landing page
- **THEN** that page is recorded with `page_type` `general_committees` and the authority is not searched

### Requirement: Pages must be on the council's own site

A candidate SHALL be on the authority's own host, ignoring `www.`, or on a subdomain of it. This SHALL be checked again after redirects.

#### Scenario: Result on another site

- **WHEN** a search returns only SPC pages on another organisation's site
- **THEN** no record is made and an `OffHostResult` error lists the rejected URLs

### Requirement: Ambiguous results are not guessed

When two or more different landing pages are confirmed for one authority, or two or more general committee pages and no landing page, the pipeline SHALL record an `AmbiguousSpcPage` error listing them and SHALL NOT choose between them.

#### Scenario: Two confirmed pages

- **WHEN** two different pages on a council's site are both confirmed as `spc_landing`
- **THEN** no record is made and the error lists both URLs

#### Scenario: Same page under two addresses

- **WHEN** two links lead to the same page after redirects, or differ only by `www.`, letter case, a fragment or a trailing slash
- **THEN** they count as one page

### Requirement: Blocked sites are reported, not bypassed

The pipeline SHALL NOT solve or bypass bot protection, and SHALL NOT disable certificate verification. A search result that cannot be fetched SHALL produce an `SpcPageUnverified` error carrying the candidate URL, and no record.

#### Scenario: Council site returns 403

- **WHEN** a search returns a likely page on a site that answers with HTTP 403
- **THEN** an `SpcPageUnverified` error gives the URL for a person to check

### Requirement: Manual overrides take precedence

A page in the committed override file SHALL be used in place of automated discovery for that authority, with `source_method` `manual` and `overridden` true. Each entry SHALL state its `page_type`. Such an authority SHALL NOT be crawled or searched.

#### Scenario: Override present

- **WHEN** an authority has an override entry
- **THEN** both steps output that page unchanged and make no request for the authority

### Requirement: Paid searches are declared, capped and cached

The search step SHALL be declared as a paid `apify` step. It SHALL send all uncached queries in one Actor run, and SHALL stop before spending if the estimated cost exceeds the remaining budget less the reserve. A query with a cached response SHALL NOT be paid for again, including under `--force`.

#### Scenario: Repeat run

- **WHEN** the search step runs again with `--force` and every query is cached
- **THEN** it makes no Apify call and does not need `APIFY_TOKEN`

#### Scenario: Budget too low

- **WHEN** the estimated cost exceeds the remaining budget less the reserve
- **THEN** the step fails before any search is made

#### Scenario: Token missing

- **WHEN** an uncached query is needed and `APIFY_TOKEN` is not set
- **THEN** the step fails with a message naming the variable

### Requirement: Runs can be limited to one council

With `--public-body`, both steps SHALL process only that authority and SHALL keep every other authority's records and errors unchanged.

#### Scenario: Scoped run

- **WHEN** the steps run with `--public-body 1456`
- **THEN** only Kildare is crawled or searched, and the other authorities' output is unchanged
