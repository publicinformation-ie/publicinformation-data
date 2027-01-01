# Get the Data

Downloadable spreadsheet files, one per dataset. Every file is a plain CSV
you can open in Excel, Google Sheets, or Numbers — no software beyond a
spreadsheet program is needed.

## [Public bodies](https://data.publicinformation.ie/latest/public-bodies/public-bodies.csv)

Every public body in Ireland: its name, whether it handles Freedom of Information (FOI) requests, and its FOI contact email.

| Column | What it means |
|---|---|
| `name` | The public body's name |
| `foi_subject` | Whether this body handles FOI requests |
| `foi_email_email` | Their FOI contact email address |

## [FOI disclosures](https://data.publicinformation.ie/latest/foi-disclosures/foi-disclosures.csv)

Records of information already released under FOI: what was asked, who asked (e.g. journalist, member of the public), when, and the outcome.

For one public body at a time, use the per-body files listed in the [manifest](https://data.publicinformation.ie/latest/foi-disclosures/bodies/manifest.json). Cloning the repository? Some files are built, not committed: run `python scripts/build_foi_combined.py` for the combined FOI files, `python scripts/build_motions_combined.py` for the combined motions files, and `python scripts/build_document_bundles.py` for the document archives (that archive build needs the Git LFS files present). Dated, immutable copies with checksums: `https://releases.publicinformation.ie/foi-disclosures/`.

## [FOI request files](https://data.publicinformation.ie/latest/foi-request-files/foi-request-files.csv)

The original source documents each disclosure record came from.

## [Who does what](https://data.publicinformation.ie/latest/who-does-what/who-does-what.csv)

Links from each public body to its page on the Government's "Who Does What" directory.

## [data.gov.ie links](https://data.publicinformation.ie/latest/data-gov-ie-links/data-gov-ie-links.csv)

Links from each public body to its organisation page on data.gov.ie, Ireland's open data portal.

## [datacatalogue.gov.ie links](https://data.publicinformation.ie/latest/datacatalogue-gov-ie-links/datacatalogue-gov-ie-links.csv)

Links from each public body to its organisation page on datacatalogue.gov.ie, the Public Service Data Catalogue where public sector bodies list the data they hold, including "protected data" holdings under the EU Data Governance Act. A different catalogue from data.gov.ie, and a separate dataset.

## [lobbying.ie links](https://data.publicinformation.ie/latest/lobbying-ie-links/lobbying-ie-links.csv)

Links from each public body to its page on lobbying.ie, Ireland's Register of Lobbying, with a point-in-time count of lobbying returns filed against it.

## [Consultation feeds](https://data.publicinformation.ie/latest/consultation-feeds/consultation-feeds.csv)

Links from each local authority to its RSS feed of open and upcoming public consultations, where it publishes one: subscribe to a single council with its `feed_url`, or import the [OPML file](latest/consultation-feeds/consultation-feeds.opml) into a feed reader to follow all 26 at once. Five councils (Clare, Cork County, Dún Laoghaire-Rathdown, Leitrim and Wicklow) do not publish a usable feed and are not listed yet.

## [Department units](https://data.publicinformation.ie/latest/department-units/units.csv)

The divisions and units gov.ie lists for each of the 18 government departments, and the public bodies a few of them oversee or name. Most units have no link: that means none was found in the pages checked, not that none exists. The links are in a separate file. See also [the links](https://data.publicinformation.ie/latest/department-units/unit-body-links.csv).

## [Staff numbers](https://data.publicinformation.ie/latest/staff-numbers/staff-numbers.csv)

Full-time-equivalent (FTE) staff numbers for the latest reported quarter, from the Department of Public Expenditure's public service numbers file. Each row is linked to a public body where its name could be matched; aggregates such as Second Level Education are kept as unmatched rows so the totals still add up.

## [Public body actions](https://data.publicinformation.ie/latest/public-body-actions/actions.csv)

The published commitments ("actions") of public bodies, taken from their strategy and action-plan documents, together with how each action's reported status changed in later progress reports.

| Column | What it means |
|---|---|
| `action_text` | The action as published |
| `plan_title` | The plan that declared the action |
| `original_deadline_start` | The plan's deadline, as a normalised date |
| `lead` | The organisation leading the action |

This dataset has four tables: [actions](https://data.publicinformation.ie/latest/public-body-actions/actions.csv) (one row per published action), [status observations](https://data.publicinformation.ie/latest/public-body-actions/action-status-observations.csv) (one row per progress report's update on an action), and [relationships](https://data.publicinformation.ie/latest/public-body-actions/action-relationships.csv) (how actions relate to one another), and [milestones](https://data.publicinformation.ie/latest/public-body-actions/action-milestones.csv) (one row per dated interim milestone of an action).

## [Motions](https://data.publicinformation.ie/latest/motions/motions.csv)

Motions moved at meetings of Irish local authorities, from the authorities' published meeting minutes: who proposed and seconded each motion, the meeting date and type, and the outcome.

## [SPC meetings](https://data.publicinformation.ie/latest/spc-meetings/meetings.csv)

Strategic Policy Committee meetings of three county councils, February 2025 to May 2026: Meath County Council (Transportation and Urban Regeneration), Kildare County Council (Transport, Mobility and Open Spaces) and Westmeath County Council (Planning, Regeneration & Transportation): who attended, their attendance, agenda items with COFOG 1999 topics, official decisions as verbatim quotes, and the minutes themselves rendered verbatim as Markdown. Five tables — [meetings](https://data.publicinformation.ie/latest/spc-meetings/meetings.csv), [people](https://data.publicinformation.ie/latest/spc-meetings/people.csv), [attendance](https://data.publicinformation.ie/latest/spc-meetings/attendance.csv), [items](https://data.publicinformation.ie/latest/spc-meetings/items.csv) and [decisions](https://data.publicinformation.ie/latest/spc-meetings/decisions.csv) — join on `meeting_id` and `person_id`. Topic codes come from the [COFOG 1999 vocabulary](vocabularies/cofog-1999.md) (JSON, CSV and SKOS Turtle), and transport items carry [transport-activity](vocabularies/transport-activity.md) groupings. The earlier `transport-subdomain` tags are retired and are mapped to those coarser groupings.

## [Transport policies](https://data.publicinformation.ie/latest/transport-policies/transport-policies.csv)

The 32 transport policies, strategies and codes of practice that define the transport document corpus: who issued each, the period it covers, its scope, and links to its official pages and its curated PDFs (curated in the documents pipeline; see [documents/index.json](https://data.publicinformation.ie/documents/index.json) for whether each is published or listed under `failed`).

## [Active Travel allocations](https://data.publicinformation.ie/latest/active-travel-allocations/active-travel-allocations.csv)

Every project the National Transport Authority gave Active Travel Investment Grant money to between 2022 and 2027: which local authority received it, the project's code and name, how much was allocated, and which page of which PDF it came from. Amounts are in euro.

Each row is one grant allocation for one project in one year, so the same project appears once for every year it was funded — filter the `project_code` column to follow one scheme across the six years. Rows marked `project_code_provisional` (`True`) carry a placeholder code that the NTA had not yet assigned, so use the project name for those. The `funding_stream` column separates the authority's Active Travel grant (`active_travel`) from money allocated through other NTA funding streams such as bus priority (`other_nta_streams`).

## [Transport RACI](https://data.publicinformation.ie/latest/transport-raci/assignments.csv)

> **Frozen dataset.** This is the last open version, 0.17.0. It was frozen on 1 January 2027 and is no longer updated. We still fix serious errors and remove personal data.

Who is Responsible, Accountable, Consulted and Informed for local transport activities and lifecycle stages. This is analysis compiled by PublicInformation.ie, not official data: the assignments have been analysed for Meath County Council only, and they may differ for other councils. Meath is in the Greater Dublin Area.

Each row is one activity × lifecycle stage. The main tables are:

- [assignments.csv](https://data.publicinformation.ie/latest/transport-raci/assignments.csv) — one line per assessed assignment, with the activity, stage, evidence and public note.
- [assignment-roles.csv](https://data.publicinformation.ie/latest/transport-raci/assignment-roles.csv) — one line per role (R, A, C or I) and party URI.
- [assignment-sources.csv](https://data.publicinformation.ie/latest/transport-raci/assignment-sources.csv) — the source IDs behind each assignment.
- [rows.csv](https://data.publicinformation.ie/latest/transport-raci/rows.csv) — every activity × stage row and whether it has been assessed.
- [raci-wide.csv](https://data.publicinformation.ie/latest/transport-raci/raci-wide.csv) — the same assignments in a readable view, one line per assignment.
- [variants.csv](https://data.publicinformation.ie/latest/transport-raci/variants.csv) — the variant labels used on assignments.
- [sources.csv](https://data.publicinformation.ie/latest/transport-raci/sources.csv) — the citation and URL for every source.
- [boundary-rules.csv](https://data.publicinformation.ie/latest/transport-raci/boundary-rules.csv) — the rules used to decide which stage a decision belongs to.
- [stage-crosswalk.csv](https://data.publicinformation.ie/latest/transport-raci/stage-crosswalk.csv) — terms from other frameworks matched to our lifecycle stages ([readable page](latest/transport-raci/stage-crosswalk.md)).

The [README](latest/transport-raci/README.md) explains how to read a RACI line, what the evidence levels mean and which roles are not published. The activity, stage, party and evidence-level terms are published as [vocabularies](vocabularies/transport-activity.md), and the full nested data is in [transport-raci.json](https://data.publicinformation.ie/latest/transport-raci/transport-raci.json). The level 4 groupings are also published as a [COFOG 1999 level 4 extension](vocabularies/cofog-1999-x-transport.md), so the classification the RACI hangs from can be traversed from the official COFOG class down.

**Smaller files for Google Sheets.** Rather than the whole 6,122-row file, pull in just the part you need:

- One file per recipient, all years: [by-recipient/index.csv](https://data.publicinformation.ie/latest/active-travel-allocations/by-recipient/index.csv) lists every recipient and its file, e.g. `latest/active-travel-allocations/by-recipient/carlow-county-council.csv`.
- One file per year, in the order the NTA's own table prints it: [by-year/index.csv](https://data.publicinformation.ie/latest/active-travel-allocations/by-year/index.csv), e.g. `latest/active-travel-allocations/by-year/2025.csv`.

In Google Sheets, use `=IMPORTDATA("https://data.publicinformation.ie/latest/active-travel-allocations/by-recipient/carlow-county-council.csv")` (`IMPORTRANGE` only reads other Google Sheets, so `IMPORTDATA` is the one for these files). Sheets refreshes the data on its own schedule, roughly hourly.

## Data status

[status.json](https://data.publicinformation.ie/status.json) reports, for each dataset, how current it is. `data_as_of` is when the pipeline that produces it last completed. `newest_record_date` is the newest date in the records themselves. `refresh_target_days` is the intended maximum age, and `null` means it is refreshed on demand. The file states dates only; whether a dataset is overdue is for the reader to work out. `pipeline_state` and `errors` (total, counts by step and counts by category: `fault`, `finding` or `review`) describe the last run.

## Worked example: find a body's FOI contact email

1. Open [public-bodies.csv](https://data.publicinformation.ie/latest/public-bodies/public-bodies.csv) in a spreadsheet program.
2. Search or filter the `name` column for the body you're interested in.
3. Read the `foi_email_email` column on that row — that's their FOI contact address.

---

Want the full technical details behind each file (every column, how the data was collected, what to watch out for)? See the [Public Bodies](latest/public-bodies/README.md), [FOI Disclosures](latest/foi-disclosures/README.md), [FOI Request Files](latest/foi-request-files/README.md), [Who Does What](latest/who-does-what/README.md), [data.gov.ie Links](latest/data-gov-ie-links/README.md), [datacatalogue.gov.ie Links](latest/datacatalogue-gov-ie-links/README.md), [lobbying.ie Links](latest/lobbying-ie-links/README.md), [Consultation Feeds](latest/consultation-feeds/README.md), [Staff Numbers](latest/staff-numbers/README.md), [Public Body Actions](latest/public-body-actions/README.md), [Motions](latest/motions/README.md), [SPC Meetings](latest/spc-meetings/README.md), [Transport Policies](latest/transport-policies/README.md) and [Transport RACI](latest/transport-raci/README.md) reference pages.

Wondering how complete this data is, or found something that looks wrong? See [Data quality & reporting a problem](DATA_QUALITY.md).
