# Consultation feeds dataset: design

Status: approved and implemented (2026-12-12)

## Intent

Campaigners, councillors and activists want to be notified of council
consultations they may want to contribute to. Most councils already publish an
RSS feed of open consultations, but the addresses are hard to find and some
published lists are out of date. This dataset gives one checked feed address per
council, in the same style as `who-does-what`.

## Goals

- One record for each council that publishes a working consultation RSS feed (26 of 31).
- One OPML file, so a reader can subscribe to all 26 at once.
- Each record joined to the Public Bodies dataset.

## Non-goals

- Making feeds for councils that do not publish a usable one. These are for a
  later session: Dún Laoghaire-Rathdown, Clare, Cork County, Leitrim, Wicklow.
- The National Transport Authority and government departments.
- Copying the consultations themselves. Records link to the council's live feed.
- Any scheduled job, and any change to `publicinformation-news` or
  `publicinformation-web`.

## Anti-goal

A feed that loads but is abandoned. A subscriber would see nothing and believe
nothing is open. The spreadsheet had three: Tipperary, Roscommon and Wicklow.

## Approaches

1. **Committed register plus one transform script (chosen).** A hand-kept CSV in
   `reference/`, as for `transport-raci`. Simple to review and edit.
2. **A new pipeline**, as for `who-does-what`. That pipeline exists to parse a
   page and match names. Here the 26 bodies are known, so there is nothing to
   parse or match.
3. **Publish our own copy of every feed** from `publicinformation-news`. This
   needs a nightly run and adds up to a day of delay to feeds that already work.

The user chose static links, limited to existing RSS feeds.

## Design

### Input

`reference/consultation-feeds/feeds.csv`, one row per council:
`public_body_slug, consultation_url, feed_url, platform, checked_on`.

Started from the "Sources" sheet, with these changes, each checked on 2026-12-12:

| Council | Sheet | Register |
|---|---|---|
| Tipperary | third-party scraper, last updated March 2025 | `https://yoursay.tipperarycoco.ie/en/rss/consultations/open.xml` |
| Longford | web page | `https://consult.longfordcoco.ie/en/rss/consultations/open.xml` |
| Roscommon | empty modern.gov feed | `https://consult.roscommoncoco.ie/en/rss/consultations/open.xml` |
| Offaly | roads news page | `https://www.offaly.ie/c/public-consultations/feed/` |
| Wicklow | CiviQ feed | left out: the portal lists nothing after 2022 |

25 of the 26 feeds are on CiviQ. Offaly's is WordPress.

### Output

`public/v1.0.0/consultation-feeds/`, copied to `public/latest/consultation-feeds/`:
JSON-LD, CSV, CSVW metadata, README and `consultation-feeds.opml`.

| Field | Meaning |
|---|---|
| `id` | `https://data.publicinformation.ie/consultation-feeds/<body slug>` |
| `public_body` | the council's `@id` in Public Bodies |
| `consultation_url` | the council's consultation page, for people |
| `feed_url` | the council's RSS feed |
| `platform` | `civiq` or `wordpress` |
| `checked_on` | date the feed was last checked by hand |

### Transform

`scripts/transform_consultation_feeds.py` uses the shared `body_refs` and
`dataset_publish` helpers. It stops with an error on an unknown body slug, a
duplicate council or feed, an empty field, or an unknown platform.

### Check

`scripts/check_consultation_feeds.py`, run by hand, never in CI. It fetches each
feed and reports any that fail, are not RSS, or have no items. An empty feed is
a prompt to look at the council's page, not a failure: on 2026-12-12 several
councils really had nothing open.

### Also updated

JSON Schema, DCAT catalog entry, `status_datasets.yml` and `status.json`, README
counts, "Get the data" pages, changelog, and tests for the transform and schema.

## Known limits, stated in the README

- CiviQ feeds list open and upcoming consultations. Offaly's lists recent
  consultation notices, which stay in the feed after they close.
- A council may run some consultations outside the page its feed covers.
- Addresses are checked by hand, so a moved feed can be wrong until the next check.

## Builder's calls

- Dataset name `consultation-feeds`, version 1.0.0.
- Wicklow left out although its feed loads.
- The five councils without a usable feed are named in the README, not given
  empty records. Adding one later is a content update with no schema change.
- A single combined RSS feed aggregating all councils' consultations,
  labelled by council, is future work for `publicinformation-news` (it cannot
  be static). Google Alerts cannot consume RSS or OPML.
- OPML file and check script added. Neither was requested.
