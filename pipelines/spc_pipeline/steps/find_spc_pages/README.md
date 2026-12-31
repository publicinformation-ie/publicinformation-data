# find_spc_pages

Finds the web page where each council presents its Strategic Policy Committees
(SPCs), by crawling from the council's homepage. It is free and needs no
credentials. `find_spc_pages_search` then searches for the councils this step
could not settle.

The result does not affect minutes ingestion. Only
`../find_spc_minutes_files/committees.json` decides which committees are ingested.

## Input

`find_local_authorities/output.json`: the 31 councils and their website addresses.

## How it works

1. A council with an entry in `override.json` uses that entry. No request is made.
2. The crawl reads the homepage, then up to three levels below it, and at most
   30 pages per council. On each level it reads SPC links first, then committee
   links, then other council and governance links (at most 10 of these per page).
3. It skips documents, news, Irish-language copies and other sites.
4. It stops after the first level that has a dedicated SPC page.

## Page types

A page counts only for what it says itself. Link text and URLs are not enough.

| `page_type` | Rule |
|---|---|
| `spc_landing` | The heading names the council's SPCs as a whole, such as "Strategic Policy Committees". The heading is the `h1`, or the page title if there is no `h1`. If the `h1` is something else, the page title and a heading in the content must both name the SPCs. |
| `general_committees` | The heading names the council's committees in general, and the main content has an SPC section or lists at least two different SPCs. Menus, headers, footers and sidebars do not count. |

A dedicated page is always preferred. A general page is used only if the crawl
ends without a dedicated one. Pages about one SPC, SPC meetings, SPC membership
or an SPC scheme are not accepted, nor is a heading for a term that has ended.

## Output

`output.json` has one record per settled council, checked by `output_schema.json`:

| Field | Meaning |
|---|---|
| `public_body_id`, `name`, `official_website_url` | The council |
| `spc_page_url` | The page, after redirects |
| `page_type` | See above |
| `page_heading` | The heading that confirmed the page (may be null on an override) |
| `source_method` | `crawl` or `manual` |
| `overridden` | `true`, on overrides only |

An ordinary run keeps confirmed pages and tries the other councils again.
`--force` checks every page again. `--public-body <id>` checks one council and
leaves the rest unchanged.

## Errors

A council with no record has an error in `errors.json`. The step still succeeds.

| Type | Meaning |
|---|---|
| `SpcPageNotFound` | No page passed the checks. The message says if the page limit was reached or if a page was rejected for a term that has ended. |
| `AmbiguousSpcPage` | Two or more different pages passed. `urls` lists them. |
| `HomepageFetchFailed` | The homepage could not be read, for example because the site blocks automated requests. Blocks are never bypassed. |
| `MissingWebsiteUrl` | The council has no usable website address. |
| `SpcLinkUnreadable` | A note, not a failure: pages linked as SPC pages could not be read. The council may still have a record. |

## Overrides

Open the page first and check it is right. Then add an entry to `override.json`:

```json
{
  "public_body_id": 1163,
  "spc_page_url": "https://www.example.ie/spcs",
  "page_type": "spc_landing",
  "page_heading": "Strategic Policy Committees",
  "source_method": "manual",
  "overridden": true
}
```

All fields are required except `page_heading`. You can add `notes` for
other reviewers; it is not copied to the output. The page must be on the council's
own site. A bad entry stops the step. After an edit, run this step and
`find_spc_pages_search` again (`--from find_spc_pages --to find_spc_pages_search`);
the override also stops the search for that council.
