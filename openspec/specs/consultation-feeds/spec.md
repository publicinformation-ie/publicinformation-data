# consultation-feeds Specification

## Purpose

Publishes one checked consultation RSS feed address per council, with an OPML file, so people can subscribe to council consultations without finding each feed themselves.

## Requirements

### Requirement: One record per council with a working feed
The dataset SHALL contain one record per council that publishes a working consultation RSS feed, with `id` `https://data.publicinformation.ie/consultation-feeds/<public body slug>`, `public_body` (the council's `@id` in Public Bodies), `consultation_url`, `feed_url`, `platform` (`civiq` or `wordpress`) and `checked_on`. Councils without a usable feed SHALL NOT have a record; the README SHALL name them.

#### Scenario: Council without a usable feed
- **WHEN** a council publishes no usable feed
- **THEN** it has no record and is named in the dataset README

### Requirement: Feeds are not abandoned
A feed that loads but lists nothing current SHALL NOT be registered, because a subscriber would see nothing and believe nothing is open.

#### Scenario: Abandoned feed
- **GIVEN** a council whose feed loads but whose portal lists nothing after 2022
- **WHEN** the register is curated
- **THEN** the council is left out

### Requirement: Register is the source of truth and the transform fails closed
The register `reference/consultation-feeds/feeds.csv` SHALL hold `public_body_slug, consultation_url, feed_url, platform, checked_on`. The transform SHALL stop with an error on an unknown body slug, a duplicate council, a duplicate feed, an empty field, a non-https URL, a non-ISO `checked_on`, an unknown platform, or an empty register.

#### Scenario: Duplicate feed
- **WHEN** two rows share a `feed_url`
- **THEN** the transform stops with an error and publishes nothing

### Requirement: Published formats
The dataset SHALL be published as JSON-LD, CSV, CSVW metadata, a README and `consultation-feeds.opml`, under `public/v<version>/consultation-feeds/` and copied to `public/latest/consultation-feeds/`. The OPML file SHALL list every record's feed under the council's name.

#### Scenario: Subscribe to all
- **WHEN** a reader imports the OPML file
- **THEN** it holds one outline per record

### Requirement: Feed checker is manual and non-blocking
`scripts/check_consultation_feeds.py` SHALL be run by hand, never in CI. It SHALL report feeds that fail to load, are not RSS, or have no items. An empty feed SHALL prompt a look at the council's page and SHALL NOT be a failure.

#### Scenario: Empty feed
- **WHEN** a feed loads with no items
- **THEN** the checker reports it as empty for review, not as an error

### Requirement: Known limits are stated
The README SHALL state that CiviQ feeds list open and upcoming consultations while Offaly's lists recent notices that stay after closing, that a council may run consultations outside the page its feed covers, and that addresses are checked by hand so a moved feed can be wrong until the next check.

#### Scenario: README limits
- **WHEN** a reader opens the dataset README
- **THEN** all three limits are stated
