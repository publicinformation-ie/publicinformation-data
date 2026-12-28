# Government department units and their links to public bodies

The divisions and units that gov.ie lists for Ireland's 18 government departments,
and the links from those units to public bodies that we could support with a quote.

**Snapshot:** pages saved on 28 December 2026. Each row also carries the page's own
last-updated date. Departments reorganise often; this is not a history.

## Files

| File | What it holds |
|---|---|
| [units.csv](https://data.publicinformation.ie/latest/department-units/units.csv) | 942 units: name, department, division above it, link status, source |
| [unit-body-links.csv](https://data.publicinformation.ie/latest/department-units/unit-body-links.csv) | 30 links from a unit to a public body, each with a quote |
| [department-units.jsonld](https://data.publicinformation.ie/latest/department-units/department-units.jsonld) | Both tables as Linked Data |

Column definitions: [units](https://data.publicinformation.ie/latest/department-units/units.csv-metadata.json), [links](https://data.publicinformation.ie/latest/department-units/unit-body-links.csv-metadata.json).

In the JSON-LD, a unit is `org:unitOf` both its department and any division above it
(W3C Organization Ontology). The department is the one that is a public body.

## Three relationships that are not the same

| Relationship | Meaning | Where it is |
|---|---|---|
| A unit is part of a department or division | Internal structure. The unit has no separate existence | `department` and `parent_units` in `units.csv` |
| A child body is owned by a parent body | Corporate ownership, e.g. Bus Éireann and CIÉ | `parent_id` in the public-bodies dataset |
| A unit relates to a body | Oversight or contact across an organisational boundary | `unit-body-links.csv` |

**A link is not ownership.** It never means the unit owns or contains the body.

## Link types

| `link_type` | Meaning |
|---|---|
| `oversees` | The source says the unit governs, oversees or is responsible for the body |
| `names` | The source names the body but not the relationship |
| `same_as` | The listed unit is itself a record in public-bodies |

## Reading `body_link_status`

| Value | Meaning |
|---|---|
| `linked` | The unit has at least one row in `unit-body-links.csv` |
| `general_remit` | The source says the unit covers the department's State bodies in general. The quote is in `general_remit_evidence` |
| `none_found` | **The sources we checked show no link. It does not mean that no link exists** |

Most units are `none_found`. Do not count them as units without bodies.

## What was checked

- Each department's "Who Does What" page on gov.ie.
- Role pages for some units, mainly those whose name mentions governance, oversight
  or a public body.

Reviews, annual reports and oversight agreements were not searched.

## Known gaps in this release

- **Role pages are incomplete.** gov.ie refused further requests partway through, and
  we did not work around it. 40 role pages were not saved, mostly in Health, Housing,
  Justice, Public Expenditure and Transport, including Transport's Governance
  Division. A missing link for those departments tells you very little.
- Coverage stops at the level gov.ie lists, mostly Principal Officer.
- Posts that name no unit (for example "Assistant Chief Inspector") are left out.
- Four role titles that name no clear unit are left out, as are 10 listed people
  whose post has no title.
- Two units are listed under two divisions and may really be two different units:
  Legislation Division (Justice) and Pensions, Disability and Caring (Social Protection).
- Where two different units in a department had the same name, we added a label in
  brackets to tell them apart.
- The pages themselves have mistakes we have not corrected. For example, "Pesticides
  Control" is listed under both Agriculture and Justice with the same role page; the
  Justice listing looks like an error.
- Only the 18 departments are covered, not other offices with "Who Does What" pages.

No officials' names, photographs or biography links are published.

## Source and licence

Source pages are on [gov.ie](https://www.gov.ie/), published by each department.
Contains Irish Public Sector Information licensed under a
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
licence. Departments word their re-use notices differently and we have not checked all
18, so check the department's own notice before reusing quoted text.

Our structure and links are published under CC BY 4.0.

## Joining to public bodies

`department` and `public_body` are exactly the `@id` values in the
[Public Bodies dataset](https://data.publicinformation.ie/latest/public-bodies/public-bodies.jsonld).
