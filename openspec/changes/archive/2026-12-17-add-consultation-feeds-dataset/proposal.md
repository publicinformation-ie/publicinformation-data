# Proposal

Retro-documented on 2026-12-17. The dataset shipped on 2026-12-12 (commit `66711c5e`, `consultation-feeds` 1.0.0); this change records the intent and the behaviour that shipped.

## Why

Campaigners, councillors and activists want to hear about council consultations they can contribute to. Most councils publish an RSS feed of open consultations, but the addresses are hard to find and some published lists are out of date (a third-party scraper, an empty feed, a web page instead of a feed).

## What changes

- Add the `consultation-feeds` dataset: one checked feed record per council that publishes a working consultation RSS feed (26 of 31), joined to Public Bodies.
- Add one OPML file so a reader can subscribe to all feeds at once.
- Add a hand-kept register (`reference/consultation-feeds/feeds.csv`), a transform script, and a hand-run feed checker.
- Councils without a usable feed (Clare, Cork County, Dún Laoghaire-Rathdown, Leitrim, Wicklow) are named in the README, not given empty records.

## Capabilities

### New Capabilities
- `consultation-feeds`: the published dataset, its register, transform validation and feed checker.

## Impact

- New files: `public/latest/consultation-feeds/` and `public/v1.0.0/consultation-feeds/`, `scripts/transform_consultation_feeds.py`, `scripts/check_consultation_feeds.py`, the reference register, schema, DCAT entry, tests.
- Updated: `status_datasets.yml`, `public/status.json`, README counts, changelog.
- No pipeline, no scheduled job, no change to `publicinformation-news` or `publicinformation-web`.
