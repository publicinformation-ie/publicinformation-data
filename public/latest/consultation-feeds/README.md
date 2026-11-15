# Consultation Feeds Dataset

**Dataset URI:** `https://data.publicinformation.ie/dataset/consultation-feeds`

Links from Irish local authorities to their RSS feed of open and upcoming public consultations, plus a link to each council's consultation page for people reading in a browser. Each feed is joined to exactly one council via the [Public Bodies dataset](../public-bodies/README.md). Part of the PublicInformation.ie Open Data Publishing initiative.

Subscribe to one council with its `feed_url`, or import [consultation-feeds.opml](consultation-feeds.opml) into a feed reader to follow all of them at once. This dataset points at the councils' own live feeds; it does not copy the consultations themselves.

**Base URI:** `https://data.publicinformation.ie/`

## Versioning

This directory (`v1.0.0/`) is an immutable, versioned release. `../../latest/consultation-feeds/` always mirrors the newest version. Releases are also tagged in git (`consultation-feeds-v1.0.0`). This dataset versions independently of the Public Bodies dataset. Adding a council, or correcting a feed address, is a content update: the transform re-runs and `dct:modified` is restamped. The register is hand-kept, so addresses are only as fresh as the last hand check (`checked_on`).

## Data Model

Each consultation-feed record contains:

| Property | Type | Description | Required |
|----------|------|--------------|----------|
| `@id` | URI | Persistent Cool URI for the record, under `/consultation-feeds/`; the path segment is the council's permanent slug from the Public Bodies dataset | Yes |
| `@type` | String | Entity type (`cf:ConsultationFeed`) | Yes |
| `public_body` | URI | The `@id` of the council this feed belongs to, from the [Public Bodies dataset](https://data.publicinformation.ie/latest/public-bodies/public-bodies.jsonld) | Yes |
| `consultation_url` | URI | The council's consultation page, for people reading in a browser | Yes |
| `feed_url` | URI | The council's RSS feed of open and upcoming consultations | Yes |
| `platform` | String | Platform publishing the feed: `civiq` or `wordpress` | Yes |
| `checked_on` | Date | Date the feed address was last checked by hand | Yes |

## Files

- **[consultation-feeds.jsonld](https://data.publicinformation.ie/latest/consultation-feeds/consultation-feeds.jsonld)** — JSON-LD, single `@context` + `@graph` of all records
- **[consultation-feeds.csv](https://data.publicinformation.ie/latest/consultation-feeds/consultation-feeds.csv)** — CSV, one row per council
- **[consultation-feeds.csv-metadata.json](https://data.publicinformation.ie/latest/consultation-feeds/consultation-feeds.csv-metadata.json)** — CSV on the Web (CSVW) metadata for the CSV file
- **[consultation-feeds.opml](consultation-feeds.opml)** — OPML 2.0 subscription list of all 26 feeds, titled by council name, for importing into a feed reader
- **[../../schemas/consultation-feeds.schema.json](https://data.publicinformation.ie/schemas/consultation-feeds.schema.json)** — JSON Schema
- **[../../catalog/dataset-consultation-feeds.ttl](../../catalog/dataset-consultation-feeds.ttl)** — DCAT-AP 3.0 dataset metadata (RDF/Turtle), related to the Public Bodies dataset via `dct:relation`

## Relationship to Public Bodies

Every record's `public_body` field is the exact same URI published as `@id` in the [Public Bodies dataset](https://data.publicinformation.ie/latest/public-bodies/public-bodies.jsonld). To join the two datasets, match `consultation-feeds[].public_body` against `public-bodies[].@id`.

## Provenance

Source: the hand-kept register `reference/consultation-feeds/feeds.csv` in the source repository, built from council consultation portals and checked by hand on 2026-12-12. `scripts/transform_consultation_feeds.py` validates each register slug against the Public Bodies dataset and fails on an unknown slug, a duplicate council or feed, an empty field, or an unknown platform. `scripts/check_consultation_feeds.py` (run by hand, never automatically) fetches each feed and reports any that fail to load or are no longer RSS.

## Coverage

26 of the 31 local authorities publish a working consultation RSS feed and are included: 25 on the CiviQ platform, and Offaly County Council on WordPress.

Not yet covered — these five councils do not publish a usable consultation RSS feed, so they have no record here rather than an empty or abandoned one:

- Clare County Council
- Cork County Council
- Dún Laoghaire-Rathdown County Council
- Leitrim County Council
- Wicklow County Council

Wicklow is excluded although its CiviQ feed loads: its portal lists nothing after 2022, so subscribers would wrongly believe nothing is open. Making feeds for the five councils above is future work, as is a single combined feed aggregating every council's consultations (labelled by council) in the `publicinformation-news` repository. Google Alerts cannot consume RSS or OPML, so neither helps there.

## Usage

### JSON-LD Example

```json
{
  "@id": "https://data.publicinformation.ie/consultation-feeds/tipperary-county-council",
  "@type": "cf:ConsultationFeed",
  "public_body": "https://data.publicinformation.ie/body/tipperary-county-council",
  "consultation_url": "https://yoursay.tipperarycoco.ie/en/browse",
  "feed_url": "https://yoursay.tipperarycoco.ie/en/rss/consultations/open.xml",
  "platform": "civiq",
  "checked_on": "2026-12-12"
}
```

### Accessing Data

```bash
curl -L https://data.publicinformation.ie/latest/consultation-feeds/consultation-feeds.jsonld
curl -L https://data.publicinformation.ie/latest/consultation-feeds/consultation-feeds.csv
curl -L https://data.publicinformation.ie/latest/consultation-feeds/consultation-feeds.opml
```

## Known Limitations

- **CiviQ feeds list open and upcoming consultations only.** Offaly's WordPress feed instead lists recent consultation notices, which stay in the feed after they close.
- **A council may run some consultations outside the page its feed covers.** Notably, planning statutory notices are often published elsewhere.
- **Addresses are checked by hand, so a moved feed can be wrong until the next check.** An empty feed can also mean the council genuinely has nothing open; check the council's consultation page before concluding a feed has died.

## Conformance

| Standard | Level | Notes |
|----------|-------|-------|
| DCAT-AP 3.0 | Full | Complete dataset metadata, related to Public Bodies via `dct:relation` |
| JSON Schema | Full | All properties defined and required |

## License

Creative Commons Attribution 4.0 International (CC-BY 4.0). See [LICENSE](../../LICENSE).

## Contact

**Publisher:** [PublicInformation.ie](https://www.publicinformation.ie/)
**Email:** dave@publicinformation.ie
**Repository:** https://github.com/publicinformation-ie/publicinformation-data
