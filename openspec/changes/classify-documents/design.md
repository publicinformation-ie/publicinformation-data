# Design

## Context

See proposal.md for the motivation. Three facts shape the approach:

- Policies already have a `domain` (`transport` or `climate`), taken from their inventory file name. It decides which published dataset they appear in, so it cannot be reused for finer grouping.
- `documents.yml` already links every document to one `policy_id`, and its loader stops the run on any bad value.
- The research note "Irish policy domains pilot" maps COFOG to 66 proposed Irish domains. It is unreviewed research. The areas here are broader, and the note is the starting point when an area needs to be added or split.

## Goals / Non-Goals

**Goals:** a new subject should need only a vocabulary entry and an assignment, not a website release. Readers see plain words; machines can always reach COFOG.

**Non-Goals:** publishing the 66 domains, classifying documents automatically, and giving a document more than one area.

## Decisions

### 1. Areas are a vocabulary, not COFOG itself
By my first reading, COFOG divisions would put about 34 of 50 documents under "Economic affairs", and COFOG 1999 has no climate group. *Alternative:* show COFOG titles directly; rejected because readers would not look there for a cycling manual.

### 2. The area belongs to the policy
A plan and its progress reports must always sit together, and one assignment is easier to review than fifteen. Assignments live in `pipelines/document_pipeline/policy_areas.yml` (`policy_id: notation`). *Alternatives:* a column in the inventory files, whose tables are read by column position; or a field on each document, which could split a policy across areas.

### 3. `doc_type` is separate from `policy_role` and `role`
`policy_role` says where a document sits within its policy: 28 documents are the only one for their policy, so all are `primary`, whether manual or strategy. `role` drives the action pipelines. Neither can tell a reader what the document is. The type list is closed and starts at four; adding a type is a minor contract version.

### 4. Labels travel in `index.json`
The website already reads this file first. Carrying labels and COFOG codes there means rewording needs no website change and no second download.

### 5. COFOG links use the existing generator
Local schemes are built by `scripts/build_semantics.py`, which has no COFOG links today. Extend it with an optional COFOG mapping, published as a SKOS mapping property, and check codes against `cofog-1999`. *Alternative:* a separate generator, as the level 4 extension has; rejected as more to maintain for one field.

### 6. Starting areas

| Notation | Label | COFOG 1999 |
|---|---|---|
| `climate-action` | Climate action | 05.6 |
| `planning-and-regional-development` | Planning and regional development | 06.2 |
| `ports-boats-and-aviation` | Ports, boats and aviation | 04.5.2, 04.5.4 |
| `public-transport` | Public transport | 04.5.1, 04.5.3 |
| `roads-safety-and-freight` | Roads, safety and freight | 04.5.1 |
| `transport-strategy-and-funding` | Transport strategy and funding | 04.5 |
| `walking-and-cycling` | Walking and cycling | 04.5.1 |

A maintainer confirms each code against the COFOG definitions before release.

### 7. Starting classification
Start from `classification-agreed.csv`: one row for each of the 50 documents. It combines the draft with the independent review in `classification-review.md`, which holds the evidence for each document.

Definitions, tightened by the review:

- **Strategy:** says what outcome is wanted and why. Any actions are few, undated, or recommendations for others.
- **Plan:** sets out what will be delivered: actions, projects, networks, services or funding.
- **Progress report:** reports delivery of an earlier plan.
- **Guide:** tells practitioners how to carry out a task, whether or not it is binding.

For a mixed document, use its own statement of purpose. If progress reports report on its actions, it is a plan.

No fifth type yet. The rail review is the only study; add a type for reviews when a second arrives.

The Sustainable Mobility Policy reports overlap, because each repeats the status of all 91 actions. Each is given the newest year it reports, so the four read as a series. The fourth "year" is nine months, April to December 2025.

## Risks / Trade-offs

- [A document could fit two areas, such as the Rural Mobility Plan] → One area only; search and type filters on the site find the rest.
- [Areas multiply until they are not useful] → Split an area only when it is too long to scan, and record the reason in the vocabulary changelog.
- [Curated periods could be wrong] → Read them from the document, not the slug, and leave them null when unclear.
- [Overlap with `finish-documents-decoupling`] → Whichever lands second adds the new files to the ownership list.

## Migration Plan

1. Publish the vocabulary and the additive index fields. The current site ignores unknown fields.
2. The website change then reads them.
3. To roll back, republish the previous index. No bundle or slug changes.
