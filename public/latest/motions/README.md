# Motions at Irish Local Authority Meetings

**Dataset URI:** `https://data.publicinformation.ie/dataset/motions`

Motions moved at meetings of Irish local authorities, extracted from the authorities' published meeting minutes. Each motion records who proposed and seconded it, the meeting date and type, and its outcome. Part of the PublicInformation.ie Open Data Publishing initiative.

**Base URI:** `https://data.publicinformation.ie/`

## Versioning

This directory (`v3.1.0/`) is the current versioned release. Its combined `motions.csv` and `motions.jsonld` are built from the committed per-council CSVs in `../../latest/motions/bodies/` and change on a content refresh; when a newer version replaces it, its final combined files are committed once and do not change afterwards. `../../latest/motions/` always mirrors the newest version. Releases are also tagged in git (`motions-v3.1.0`). This dataset versions independently of the Public Bodies dataset. `dct:modified` in the catalogue metadata is updated automatically only when the published payload content actually changes; `owl:versionInfo` is bumped by hand only for breaking or additive schema changes.

**3.1.0** adds two optional fields, `proposer_councillor_id` and `seconder_councillor_id` (and the matching CSV columns). They identify the proposer or seconder as a current-term councillor where the occurrence is dated on/after 2024-06-07 and the person is linked in the reviewed person registry. `proposer_councillor_id` and `seconder_councillor_id` are derived from councillor names matched to contactyourtd.ie, an unofficial, independently maintained aggregator; treat as leads to confirm, not proof. The schema, identifiers and counts are unchanged; a 2026-12-15 content refresh populated the ID fields for linked current-term occurrences and refreshed proposer/seconder display forms from the reviewed registry.

**3.0.0** labels each motion from the minutes file it came from. District and committee minutes that a council publishes on its full-council page were labeled `council` before. They now get `meeting_type` `municipal_district` or `committee`. A new `committee` field names the committee. The identifier of such a motion includes the district or committee slug, so 65 identifiers from 2.0.0 changed: 63 Offaly motions (now `offaly/edenderry/...`) and 2 Mayo motions. Repeated copies of one minutes document are now published once.

**2.0.0** changed the identifier of every municipal district motion: `motion_id` and `@id` now include the district, because districts meeting on the same day previously shared identifiers. Full-council identifiers are unchanged. `v1.0.0/` and `v2.0.0/` stay available as released.

## Per-body and per-municipal-district CSVs

Smaller CSV extracts of the same records, with the same columns as `motions.csv`, for consumers that need one body or one district. They are served from `latest/` only.

- `bodies/<body-slug>.csv`: every motion of one public body.
- `districts/<body-slug>/<district-slug>.csv`: motions moved in one municipal district. Full-council and committee motions have no district and appear only in the body file.
- `manifest.json`: lists every file with its `kind`, `public_body`, `municipal_district`, `path`, `url`, `row_count` and `sha256`, plus total counts.

Rows are ordered by meeting date, then `motion_id`. `<body-slug>` is the last segment of the body's `@id`. `<district-slug>` is the lower-case, hyphenated district name.

## Data Model

Each motion record contains:

| Property | Type | Description | Required |
|----------|------|--------------|----------|
| `@id` | URI | Persistent Cool URI for the motion, `https://data.publicinformation.ie/motion/{motion_id}` | Yes |
| `@type` | String | Entity type (`mot:Motion`) | Yes |
| `public_body` | URI | The `@id` of the public body (local authority) whose meeting this motion was moved at, from the [Public Bodies dataset](https://data.publicinformation.ie/latest/public-bodies/public-bodies.jsonld) | Yes |
| `public_body_id` | Integer | The body's internal `public_body_id`, retained as a join key | Yes |
| `motion_id` | String | Canonical motion identifier, `<body slug>/[<district or committee slug>/]<meeting date>/m<NNN>`; the second segment is the district slug for a municipal district meeting and the committee slug for a committee meeting | Yes |
| `municipal_district` | String | Municipal district the motion was moved in; absent for full-council and committee meetings | No |
| `committee` | String | Committee the motion was moved at, for example `Environmental Protection and Agriculture Strategic Policy Committee`; absent for full-council and municipal district meetings | No |
| `meeting_date` | Date | Date of the meeting at which the motion was moved (`YYYY-MM-DD`) | Yes |
| `meeting_type` | String | `council`, `municipal_district` or `committee` | Yes |
| `source_file_url` | URI | URL of the source meeting minutes file the motion was extracted from | Yes |
| `motion_text` | String | The motion as recorded in the minutes | Yes |
| `proposer` | String | Councillor who proposed the motion; may be absent if not recorded | No |
| `proposer_councillor_id` | String | Canonical identifier (`<authority-slug>/<name-slug>`) of the proposer as a current-term councillor; present only for linked occurrences dated on/after 2024-06-07. Derived from councillor names matched to contactyourtd.ie, an unofficial, independently maintained aggregator; treat as a lead to confirm, not proof | No |
| `seconder` | String | Councillor who seconded the motion; may be absent if not recorded | No |
| `seconder_councillor_id` | String | Canonical identifier (`<authority-slug>/<name-slug>`) of the seconder as a current-term councillor; present only for linked occurrences dated on/after 2024-06-07. Derived from councillor names matched to contactyourtd.ie, an unofficial, independently maintained aggregator; treat as a lead to confirm, not proof | No |
| `status` | String | Outcome of the motion, one of the [motion-status vocabulary](https://data.publicinformation.ie/vocabularies/motion-status.csv) terms | Yes |

## Files

- **[motions.jsonld](https://data.publicinformation.ie/latest/motions/motions.jsonld)** — JSON-LD, single `@context` + `@graph` of all records
- **[motions.csv](https://data.publicinformation.ie/latest/motions/motions.csv)** — CSV, one row per motion
- **[motions.csv-metadata.json](https://data.publicinformation.ie/latest/motions/motions.csv-metadata.json)** — CSV on the Web (CSVW) metadata for the CSV file
- **[../../schemas/motions.schema.json](https://data.publicinformation.ie/schemas/motions.schema.json)** — JSON Schema
- **[../../vocabularies/motion-status.csv](https://data.publicinformation.ie/vocabularies/motion-status.csv)** — the closed `status` vocabulary
- **[../../catalog/dataset-motions.ttl](../../catalog/dataset-motions.ttl)** — DCAT-AP 3.0 dataset metadata (RDF/Turtle), related to the Public Bodies dataset via `dct:relation`

Rows in the combined `motions.csv` and records in `motions.jsonld` are ordered by council (`public_body`), then meeting date, then `motion_id`.

## Relationship to Public Bodies

Every record's `public_body` field is the exact same URI published as `@id` in the [Public Bodies dataset](https://data.publicinformation.ie/latest/public-bodies/public-bodies.jsonld). The link is resolved through the same permanent slug machinery as public-bodies (seeded in `slug_seed.json`), never through the minutes pipeline's own body slug — so even if that slug drifts, the published URI always matches public-bodies. A motion whose `public_body_id` does not resolve to a known body fails publication rather than being guessed or dropped. To join the two datasets, match `motions[].public_body` against `public-bodies[].@id`, or use the retained `public_body_id`.

## Status Vocabulary

`status` is a closed set of six terms, published at [../../vocabularies/motion-status.csv](https://data.publicinformation.ie/vocabularies/motion-status.csv) and mirrored by the JSON Schema's `status` enum:

| Notation | Meaning |
|----------|---------|
| `carried` | The motion was carried (passed) |
| `carried_as_amended` | The motion was carried with amendments |
| `not_carried` | The motion was defeated |
| `withdrawn` | The motion was withdrawn by its proposer |
| `deferred` | The motion was deferred to a later meeting |
| `not_recorded` | No outcome for the motion was recorded in the minutes |

`meeting_type` is a three-value derived flag (`council` | `municipal_district` | `committee`), not a controlled list, so it is constrained only by the schema. The minutes pipeline sets it from the minutes file itself: its link text, its file name and the heading on its first page.

## Provenance

Source: the `minutes_pipeline` (`pipelines/minutes_pipeline/`), which discovers meeting-minutes PDFs published by local authorities, converts and OCRs them, extracts the motions recorded in them, and canonicalises each motion into a flat record with a stable `motion_id`. The published records are built from the step's canonical `export_motions/output.json` by `scripts/transform_motions.py`. Each motion's `public_body_id` is resolved against the Public Bodies data as described above. Motion text is published verbatim as recorded in the minutes.

proposer_councillor_id and seconder_councillor_id are derived from councillor names matched to contactyourtd.ie, an unofficial, independently maintained aggregator; treat as leads to confirm, not proof. The councillor roster itself is not published as a dataset.

## Usage

### JSON-LD Example

```json
{
  "@id": "https://data.publicinformation.ie/motion/meath/navan/2026-05-20/m001",
  "@type": "mot:Motion",
  "public_body": "https://data.publicinformation.ie/body/meath-county-council",
  "public_body_id": 1511,
  "motion_id": "meath/navan/2026-05-20/m001",
  "municipal_district": "Navan",
  "meeting_date": "2026-05-20",
  "meeting_type": "municipal_district",
  "source_file_url": "https://www.meath.ie/system/files/media/file-uploads/2026-06/05-2026%20Minutes%20Navan%20MD.pdf",
  "motion_text": "To ask the Executive to approve the construction of a pedestrian crossing on Abbey Road at the bus stop and car park behind the Town Hall.",
  "proposer": "Eddie Fennessy",
  "seconder": "Francis Deane",
  "status": "not_recorded"
}
```

### Accessing Data

```bash
curl -L https://data.publicinformation.ie/latest/motions/motions.jsonld
curl -L https://data.publicinformation.ie/latest/motions/motions.csv
```

## Known Limitations

- **Partial coverage.** The dataset covers the local authorities whose minutes the `minutes_pipeline` has ingested so far. As more authorities' minutes are added, new motions flow into this dataset.
- **As recorded, not as decided.** `motion_text` is the motion as recorded in the minutes; `status` reflects what the minutes record about the outcome. Where the minutes record no outcome, `status` is `not_recorded` — this is an absence in the source, not an implicit "carried".
- **Doubtful meeting dates are held back.** A document whose date is in the future, or whose year matches neither its link text nor its file name, is not published until reviewed.
- **`proposer`/`seconder` may be blank** when the minutes do not name them. `proposer_councillor_id`/`seconder_councillor_id` are deliberately absent unless the occurrence is linked to a current-term councillor; an absent ID means "not linked", not "not a councillor", and historical-term occurrences are left unlinked in this version.
- **No parliamentary detail.** A motion's eventual implementation, or debate around it, is out of scope for this dataset.

## Conformance

| Standard | Level | Notes |
|----------|-------|-------|
| 5-Star Linked Data | ★★★★ | JSON-LD with dereferenceable URIs; no SPARQL endpoint |
| DCAT-AP 3.0 | Full | Complete dataset metadata, related to Public Bodies via `dct:relation` |
| JSON Schema | Full | All properties defined; core fields required; `status` and `meeting_type` enumerated |

## License

Creative Commons Attribution 4.0 International (CC-BY 4.0). See [LICENSE](../../LICENSE).

## Contact

**Publisher:** [PublicInformation.ie](https://www.publicinformation.ie/)
**Email:** dave@publicinformation.ie
**Repository:** https://github.com/publicinformation-ie/publicinformation-data