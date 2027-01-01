# PublicInformation.ie Open Data

Open data on Irish public bodies and how they handle Freedom of Information
requests, extracted from thousands of public bodies' own published records.

The same files are served programmatically at
`https://data.publicinformation.ie/…` — every relative link below works both
there and in the GitHub repository.

## Datasets

| Dataset | Contents |
|---|---|
| [Public Bodies](latest/public-bodies/README.md) | Every public body in Ireland: its name, whether it handles FOI requests, and its FOI contact email. |
| [FOI Disclosures](latest/foi-disclosures/README.md) | Records of information already released under FOI: what was asked, who asked, when, and the outcome. |
| [FOI Request Files](latest/foi-request-files/README.md) | The original source documents each disclosure record came from. |
| [Who Does What](latest/who-does-what/README.md) | Links from each public body to its page on the Government's "Who Does What" directory. |
| [data.gov.ie Links](latest/data-gov-ie-links/README.md) | Links from each public body to its organisation page on data.gov.ie, Ireland's open data portal. |
| [datacatalogue.gov.ie Links](latest/datacatalogue-gov-ie-links/README.md) | Links from each public body to its organisation page on datacatalogue.gov.ie, the Public Service Data Catalogue of the data public sector bodies hold. |
| [lobbying.ie Links](latest/lobbying-ie-links/README.md) | Links from each public body to its page on lobbying.ie, Ireland's Register of Lobbying. |
| [Consultation Feeds](latest/consultation-feeds/README.md) | Links from each local authority to its RSS feed of open and upcoming public consultations, where it publishes one. |
| [Department Units](latest/department-units/README.md) | The divisions and units of the 18 government departments, with evidenced links from units to public bodies. A unit with no link means none was found in the sources checked. |
| [Staff Numbers](latest/staff-numbers/README.md) | Full-time-equivalent staff numbers for public bodies in the latest reported quarter, from the Department of Public Expenditure's public service numbers file. |
| [Public Body Actions](latest/public-body-actions/README.md) | The published commitments ("actions") of public bodies, taken from their strategy and action-plan documents, with status updates from later progress reports. |
| [Motions](latest/motions/README.md) | Motions moved at meetings of Irish local authorities, from the authorities' published meeting minutes. |
| [SPC Meetings](latest/spc-meetings/README.md) | Strategic Policy Committee meetings of three county councils, February 2025 to May 2026: Meath County Council (Transportation and Urban Regeneration), Kildare County Council (Transport, Mobility and Open Spaces) and Westmeath County Council (Planning, Regeneration & Transportation): attendance, agenda items with COFOG 1999 topics, official decisions as verbatim quotes, and the minutes rendered verbatim as Markdown. |
| [Transport Policies](latest/transport-policies/README.md) | The 32 transport policies, strategies and codes of practice that define the transport document corpus, with links to their curated PDFs (see the Documents dataset's `index.json` for which are published). |
| [Transport RACI](latest/transport-raci/README.md) | Frozen dataset. This is the last open version, 0.17.0. It was frozen on 1 January 2027 and is no longer updated. We still fix serious errors and remove personal data. Who is Responsible, Accountable, Consulted and Informed for local transport activities and lifecycle stages, analysed for Meath County Council. Includes the [transport stage](vocabularies/transport-stage.md), [transport activity](vocabularies/transport-activity.md), [party](vocabularies/transport-raci-party.md) and [evidence level](vocabularies/raci-evidence-level.md) vocabularies, the [management function](vocabularies/management-function.md) vocabulary that places each stage, and a [stage crosswalk](latest/transport-raci/stage-crosswalk.md) from other frameworks' terms. |
| [Active Travel Allocations](latest/active-travel-allocations/README.md) | Every project the National Transport Authority allocated Active Travel Investment Grant money to between 2022 and 2026: the recipient, the project's code and name, and the amount in euro. |
| [Documents](https://data.publicinformation.ie/documents/index.json) | HTML bundles for the curated policy PDFs that convert fully; documents that do not, or are held back, are listed under `failed` in `index.json`. Each document is linked to its policy by `policy_id` and `policy_role`. |

## Guides

- [Get the Data](GET_THE_DATA.md) — spreadsheet-ready downloads, no technical background needed.
- [Developer Quickstart](QUICKSTART.md) — a runnable code example to fetch and use the data programmatically.
- [Data Quality](DATA_QUALITY.md) — how extraction quality is tracked, and how to report or fix an issue.

## Raw pipeline outputs

Machine-readable dumps of the pipeline's working state, for debugging and
provenance rather than everyday use:

- [pipeline-data.json](https://data.publicinformation.ie/pipeline-data.json) — per-body processing status.
- [foi-disclosures.json](https://data.publicinformation.ie/foi-disclosures.json) — disclosure records (built from the per-body files under `latest/foi-disclosures/bodies/`, not committed; see the [dataset README](latest/foi-disclosures/README.md)).
- [disclosure-files.json](https://data.publicinformation.ie/disclosure-files.json) — source documents discovered and processed.
- [topics.json](https://data.publicinformation.ie/topics.json) — generated disclosure topics.

## Technical reference

- [catalog/](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/catalog) — DCAT dataset descriptions.
- [schemas/](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/schemas) — JSON schemas for the datasets.
- [vocabularies/](https://data.publicinformation.ie/vocabularies/registry.json) — controlled vocabularies and term URIs:
  - [COFOG 1999](vocabularies/cofog-1999.md) — the UN's Classification of the Functions of Government (1999 edition), used for SPC agenda-item topics. Published as JSON, CSV and SKOS Turtle, with terms resolvable under `https://data.publicinformation.ie/ns/cofog#<code>`.
  - [COFOG 1999 level 4 extension: transport](vocabularies/cofog-1999-x-transport.md) — project-defined terms beneath COFOG classes, carrying the transport RACI's level 4 groupings. Not official COFOG; the official vocabulary above is unchanged.
- [CHANGELOG.md](CHANGELOG.md) — release history.
- [LICENSE](LICENSE) — licence terms.

## `latest/` vs versioned snapshots

`latest/<dataset>/` always points at the newest release — use it for a stable
URL that never breaks. A versioned path like `v2.1.0/public-bodies/` is a
pinned reference — use it when you need to guarantee you're always reading
exactly the same bytes, regardless of future releases.
