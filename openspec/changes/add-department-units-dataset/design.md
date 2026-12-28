# Department units dataset: design

Status: draft, awaiting approval. Date: 2026-12-28.

## Intent

Government departments are made up of divisions and units. Some of these oversee
particular bodies under the department's aegis. The aim is to find out, for each
department, how its units relate to those bodies, **if at all**.

This first round aims for full coverage of units in all 18 departments. It adds
the unit-to-body links that can be evidenced cheaply. "No link found" is a valid,
published result.

## Decided by the user

- Cover all departments before pursuing depth of links.
- Publish a new dataset with a separate links table (approach 1 below).
- Keep the unit-to-body relationship distinct from child-body to parent-body.

## Three relationships that must not be mixed

| Relationship | Meaning | Where it lives |
|---|---|---|
| Unit is part of a department or division | Internal structure. The unit has no separate existence. | New units table: `department`, `parent_units` |
| Child body is owned by a parent body | Corporate ownership, e.g. Bus Éireann and CIÉ | Existing `parent_id` in public-bodies. Unchanged. |
| Unit relates to a body | Oversight or contact across an organisational boundary. Not ownership. | New links table |

Rules:

- `parent_id` and `government_department_id` in public-bodies are never read as,
  or written from, unit data.
- A unit-to-body link never implies that the unit owns or contains the body.
- In RDF, structure uses the W3C Organization Ontology (`org:unitOf`,
  `org:OrganizationalUnit`). Unit-to-body links use our own terms, not
  `org:subOrganizationOf`.
- `docs/body-hierarchy.md` gains a short section with this table.

## Goals

- Every unit named on the 18 departments' gov.ie "Who Does What" pages is
  published, or listed in `errors.json` with a reason.
- Every published link has a type, quoted evidence and a source URL.
- For each department, a reader can list its units, its aegis bodies, the links
  between them, and what has no link.

## Non-goals

- The nine other offices with "Who Does What" pages (Revenue, OPW and so on).
- Units below the level gov.ie lists (mostly Principal Officer level).
- Searching reviews, annual reports or oversight agreements for links. This is
  the expected second round.
- History of reorganisations. Each release is a snapshot.
- Any change to the public-bodies or who-does-what datasets.

## Anti-goals

- Links guessed from similar subject matter ("Airports Division" and daa).
- Publishing officials' names, photographs or biography links.
- Disguising requests to get past gov.ie's refusal of scripted downloads.

## What the sources look like

Checked on 2026-12-28:

- All 18 pages are HTML lists of roles, about 1,000 role links in total. A role
  is normally "Principal Officer, Airports Division", under an H2 heading for the
  division or its head.
- gov.ie returns 403 to plain scripted requests (curl and `fetch`). An agent's
  page-reading tool returns the full HTML.
- **Several roles can share one unit.** Finance lists "Principal Officer, Tax
  Division" ten times, under two different Assistant Secretaries.
- **Some H2 headings are roles, not divisions**, e.g. "Chief Veterinary Officer".
- **Some roles name no unit**, e.g. "Assistant Chief Inspector".
- **Some listed units are already public bodies**: Irish Prison Service, Forensic
  Science Ireland, Probation Service, Workplace Relations Commission, Office of
  Government Procurement, Office of the Government Chief Information Officer.
- **Some governance units have a general remit**, not a named body. Transport's
  Governance Division covers "agency corporate governance including State boards".
- Role pages are often empty of description, and there are about 1,000 of them.

## Approaches considered

1. **Units dataset plus links table (chosen).** Handles none, one or many links per
   unit, with evidence on each. Costs a join.
2. **Units dataset with a related-body column.** Simpler, but fails when a unit
   has several bodies or a body has several units.
3. **Units as rows in public-bodies.** Hundreds of non-bodies among 883 bodies;
   every consumer would need to filter, and units that are also bodies would
   appear twice.

Extending who-does-what was ruled out: it holds one link per body.

## Data model

One dataset, `department-units`, version 1.0.0, with two tables. Each is published
as CSV with CSVW metadata; both are combined in one JSON-LD file.

### `units.csv`

| Field | Meaning |
|---|---|
| `id` | `https://data.publicinformation.ie/department-unit/<department-slug>/<unit-slug>` |
| `name` | Unit name as published, with the grade removed |
| `department` | `@id` of the department in public-bodies |
| `parent_units` | `id`s of the divisions above it, separated by a vertical bar; empty for a top-level unit |
| `body_link_status` | `linked`, `general_remit` or `none_found` |
| `general_remit_evidence` | Quote supporting `general_remit`; otherwise empty |
| `general_remit_source_url` | Page holding that quote; otherwise empty |
| `source_url` | The "Who Does What" page |
| `source_updated` | The page's own last-updated date |
| `retrieved` | Date the page was captured |

`linked` takes priority over `general_remit`. `none_found` means the sources
checked in this release show no link. It does not mean that no link exists, and
the README must say so.

### `unit-body-links.csv`

| Field | Meaning |
|---|---|
| `id` | Persistent URI built from the unit, body and link type |
| `unit` | `id` in `units.csv` |
| `public_body` | `@id` in public-bodies |
| `link_type` | See below |
| `evidence` | Exact quote |
| `evidence_url` | Page holding the quote |
| `retrieved` | Date the quote was captured |

| `link_type` | Use when | Example |
|---|---|---|
| `oversees` | The source says the unit governs, oversees or is responsible for the body | Tusla Governance and Performance Oversight Unit → Tusla |
| `names` | The source names the body but not the relationship | Air, Noise and EPA Licencing → EPA |
| `same_as` | The listed unit is itself a record in public-bodies | Irish Prison Service |

A linked body need not be under the same department. A cross-department link is
reported for review before publication, not rejected.

## How it is built

New pipeline: `pipelines/departmentunits_pipeline`. No paid steps and no network
access.

1. **Capture (manual, outside the pipeline).** An agent or person saves each page
   as HTML in a gitignored folder. A helper script reduces it to a committed JSON
   file: headings, role titles, role URLs, page date, capture date and the SHA-256
   of the HTML. Names, photos and biography links are never written to it. From
   role pages it keeps only sentences that contain a governance term or a body's
   name. It uses the holder names on the page to check those sentences, and holds
   back any that name an official. This makes builds repeatable from a clean
   checkout without republishing personal data.
2. **`parse_unit_roles`** reads the JSON files. It splits each role title into
   grade and unit using a fixed, reviewed list of grades.
3. **`resolve_units`** merges roles that share a unit name within a department,
   assigns parents from the H2 headings, and applies `override.json`. See "Units and
   parents" below.
4. **`propose_body_links`** looks for the full names and reviewed short names
   (Tusla, EPA) of public bodies in unit names, and in saved role-page sentences.
   Matching is on whole words only, never fuzzy. It also proposes `general_remit`.
   It only proposes.
5. **`apply_links`** publishes proposals marked accepted in a committed review file,
   along with hand-added links that carry evidence. The builder fills in a
   recommended decision and reason for each. **The user confirms the list before
   anything is published.** Unconfirmed proposals stay out of the public files.
6. `scripts/transform_department_units.py` writes the public files.

**Role pages:** capture only those for units whose name contains a governance term
(governance, oversight, agencies, state bodies, shareholding) or a body's name.
That is roughly 50 to 100 pages rather than 1,000.

### Units and parents

- An H2 heading such as "Assistant Secretary, Banking Division" becomes the
  top-level unit "Banking Division", with the grade removed.
- The role directly under the H2, before "Direct reports", is the head of that
  unit. It resolves to the H2 unit whatever its wording ("with responsibility for
  Banking").
- Roles under "Direct reports" become units whose parent is the H2 unit.
- A unit is identified by department and name. Finance's Tax Division, listed under
  two Assistant Secretaries, is **one unit with two parents**. Each such case is
  reported, and an override can split it if the two are really different units.

### When `general_remit` applies

Only when the unit's name or a captured sentence says it covers the department's
agencies or State bodies in general, e.g. "State Body Oversight & Governance Unit".
A bare "Corporate Governance" unit does not qualify, because that may be internal.

### Cases that go to review, never guessed

- A role title with no unit, or with an unknown grade.
- A heading that still names no unit once the grade is removed ("Chief Veterinary
  Officer").
- The same unit name under more than one division, to confirm it is one unit.
- Two different names that produce the same slug.
- A body's short name that could mean more than one body.

Department-level roles (Secretary General) are excluded with a recorded reason. A
unit with the same name as its division is merged with it, not made its own parent.

## Checks

- **Nothing is lost.** For each department, role links in the capture must equal
  roles resolved to a unit + excluded + in `errors.json`. Otherwise the step fails.
- All 18 departments are present, each with at least one unit.
- Every `department`, `parent_units` entry, `unit` and `public_body` resolves. There are
  no parent cycles.
- `body_link_status` agrees with the links table.
- Published files contain no biography URL. The capture script is tested to show
  that it drops names.
- A summary script reports, per department: units, aegis bodies, links by type,
  units with no link, and aegis bodies with no linked unit. It counts bodies with
  their own `parent_id` separately, since their parent is overseen instead.

## Definition of done

- The 18 captures are committed and the dataset is built from them.
- Every entry in `errors.json` has been reviewed. Remaining ones are listed in the
  README as known gaps.
- Every proposed link and `general_remit` has been accepted or rejected in the review
  file and confirmed by the user.
- The dataset is registered everywhere the staff-numbers dataset is: catalogue,
  JSON schema, changelog, root and public READMEs, GET_THE_DATA, homepage,
  llms.txt, status register, semantic bindings, DATA_SOURCES and tests.
- Tests, `pyright` and generated-document checks pass. The `public/` diff is
  reviewed by the user before merging, since merging publishes.

## Left to the builder

- File layout inside steps, helper names and the format of the review file.
- The initial grade list, taken from the captured titles.
- Which existing shared helpers to reuse.
