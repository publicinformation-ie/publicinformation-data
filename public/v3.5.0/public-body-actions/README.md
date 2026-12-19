# Public Body Actions Dataset

**Dataset URI:** `https://data.publicinformation.ie/dataset/public-body-actions`

The published commitments of Irish public bodies and how their reported status changed over time. Covers the Department of Transport's Sustainable Mobility Policy (SMP) corpus — the 2022-2025 action plan, its four progress reports, and the 2026-2030 plan — the Road Safety Strategy 2021-2030 Phase 2 Action Plan 2025-2027, and the Climate Action Plan: the 2023, 2024 and 2025 annexes of actions and the 2024, 2025 and 2026/2027 Plans (their Further Actions tables). Part of the PublicInformation.ie Open Data Publishing initiative.

**Base URI:** `https://data.publicinformation.ie/`

## What this dataset is and is not

This dataset records what a plan or progress report *stated* — the action as published, the deadline as published, the status as published. It is not an assessment of whether a commitment was actually met, and it does not adjudicate discrepancies between a plan's stated deadline and a report's restated one. That judgement is left to the consumer.

## Slippage is one subtraction away, deliberately not precomputed

`original_deadline_*` (on `actions.csv`) and `reported_deadline_*` (on `action-status-observations.csv`) are normalised through the same date parser, so they are directly comparable. The dataset does not bake in a definition of "slipped" — that would require a judgement call about which comparison counts (start vs. start, end vs. end, precision mismatches) that belongs with the analysis, not the publication.

## Data Model

### `actions.csv` — every action a plan declares

| Property | Type | Description | Required |
|----------|------|--------------|----------|
| `action_id` | String | `{plan_slug}#{action_number}` — stable identity, derived from what the plan states, never from where text sits on a page | Yes |
| `public_body_id` | Integer | Canonical id of the body that published the plan | Yes |
| `plan_slug` | String | `doc_slug` of the plan declaring this action; also the provenance of its original deadline | Yes |
| `plan_title` | String | Title of the declaring plan | Yes |
| `source_url` | URI | Source URL of the declaring plan | Yes |
| `action_number` | String | The reference the plan itself gives the action (`12`, or coded such as `EL/23/6/A`); unique only within a plan. Text, not an integer, since v3.0.0 | Yes |
| `action_reference_printed` | String | The reference as printed, whitespace-normalised, including any flag marks (`*`, `**`, `(TF)`, bare `TF`, `(NR)`) | Yes |
| `action_flags` | String | Named flags for the marks printed against the reference (`*` and `(NR)` give `non_reportable`, `**` gives `duplicate`, `(TF)` and bare `TF` give `taskforce`), separated by `;`; empty when none | Yes |
| `action_text` | String | The action as published, with its leading ordinal and bullet artifacts stripped | Yes |
| `action_text_clean` | String | Action text with confirmed PDF-extraction artefacts repaired; the display field. `action_text` remains the untouched extraction | Yes |
| `original_deadline_raw` | String | The plan's deadline cell, verbatim | Yes |
| `original_deadline_start` | Date | Normalised deadline start | No |
| `original_deadline_end` | Date | Normalised deadline end | No |
| `original_deadline_precision` | String | `day`, `month`, `quarter`, `year`, `range`, `annual` or `ongoing` (the last two carry no start or end); null when the printed timeline cannot be parsed | No |
| `original_deadline_confidence` | String | `stated` (a single unambiguous deadline, transcribed, including Annual/Ongoing) or `interpreted` (derived by the latest-milestone rule); empty exactly when no precision was resolved | Yes |
| `original_deadline_label` | String | Short, display-ready final deadline (`2023`, `Q4 2027`, `Annual`, `Ongoing`). Where no date can be parsed it is the Timeline text as printed (`Q4`). Null where the plan prints no deadline | No |
| `original_deadline_milestones` | String | Milestone prose preserved from the plan's timeline or interim-milestones cell; empty for a single-date action | Yes |
| `original_timeline_raw` | String | The plan's full timeline cell verbatim, preserving milestone structure the single deadline collapses | Yes |
| `lead` | String | Lead organisation | Yes |
| `support` | String | Supporting organisation(s) | Yes |
| `output` | String | Proposed output | Yes |
| `source_page` | Integer | Page number in the source PDF | Yes |
| `source_ref` | String | Positional reference in the source PDF, for provenance only — never an identity | Yes |
| `in_annex` | Boolean | Whether the plan's Annex of Actions lists the action: `true` or `false`; empty when the plan has no annex. A Plan's value comes from its published annex, or from the declared bold reference font when no annex is published yet | No |
| `in_annex_source` | String | How `in_annex` was decided: `annex-document`, `bold-marker` or `not-applicable` | No |
| `chapter_slug` | String | Slug of the published document chapter that prints the action (for example `chapter-15-agriculture`); empty when the plan has no published bundle or the row cannot be placed | No |
| `section_slug` | String | Slug of the published document section that prints the action, inside `chapter_slug`; empty with `chapter_slug` | No |
| `sector` | String | A code from the [`cap-sectors`](https://data.publicinformation.ie/vocabularies/cap-sectors.csv) vocabulary for the Climate Action Plan sector of the action's reference prefix; empty for plans with ordinal references and no sector prefix | No |
| `recurring` | Boolean | `true` when the printed timeline repeats on a schedule (`Annual`, `Q1 and Q3`, `Q2 and Q4 Annually`); `false` for a single date or no schedule | No |

### `action-status-observations.csv` — one row per report per action it mentions

| Property | Type | Description | Required |
|----------|------|--------------|----------|
| `action_id` | String | Joins to `actions.csv.action_id` | Yes |
| `report_slug` | String | `doc_slug` of the progress report making this observation | Yes |
| `report_title` | String | Title of the progress report | Yes |
| `as_of` | Date | The report's own publication date; never inferred from document content | Yes |
| `status` | String | A notation from the [`action-status`](https://data.publicinformation.ie/vocabularies/action-status.csv) vocabulary | Yes |
| `reported_deadline_raw` | String | The report's restated deadline cell, verbatim | Yes |
| `reported_deadline_start` | Date | Normalised restated deadline start | No |
| `reported_deadline_end` | Date | Normalised restated deadline end | No |
| `reported_deadline_precision` | String | `day`, `month`, `quarter`, `year`, `range`, `annual` or `ongoing` | Yes |
| `progress_text` | String | Free-text progress narrative | Yes |
| `progress_text_clean` | String | Progress narrative with confirmed PDF-extraction artefacts repaired; the display field | Yes |
| `asi` | String | Avoid / Shift / Improve classification; published only by the Year One and Year Two reports, empty for the others | Yes |
| `source_page` | Integer | Page number in the source PDF | Yes |
| `source_ref` | String | Positional reference in the source PDF, for provenance only | Yes |
| `stated_deadline_start` | Date | Start of the delivery target the latest report states in its Text Update for this action; empty when the report states none | No |
| `stated_deadline_end` | Date | End of that stated delivery target | No |
| `stated_deadline_precision` | String | `day`, `month`, `quarter`, `year` or `range`, from the shared deadline parser | No |
| `stated_deadline_quote` | String | The report sentence the target was read from, verbatim — the evidence for the stated deadline | No |

A stated deadline is read from the latest progress report's Text Update for the action (not from the original plan). It is populated only on that latest observation of an open action. The `stated_deadline_quote` is the exact sentence the target came from. Precision over recall: ambiguous text yields no date, and no date is published unless the quote is a verbatim substring of the update and the label parses through the shared deadline parser.

A plan with zero observations is correct, not missing data — the 2026-2030 plan's first progress report does not exist yet.

### `action-relationships.csv` — how actions relate to one another

| Property | Type | Description | Required |
|----------|------|--------------|----------|
| `from_action_id` | String | Joins to `actions.csv.action_id` | Yes |
| `to_action_id` | String | Joins to `actions.csv.action_id`; empty when the target plan is not in the corpus — a first-class state, not an error | No |
| `to_plan_hint` | String | The target plan exactly as the source document names it | Yes |
| `to_action_number` | String | The target action number as written; empty for a plan-level edge, where the source document names a plan but no action number | No |
| `relationship` | String | A notation from the [`action-relationship`](https://data.publicinformation.ie/vocabularies/action-relationship.csv) vocabulary | Yes |
| `family` | String | `lineage`, `reference` or `structure`. Only `lineage` edges are valid for reconstructing an action's history across plan editions | Yes |
| `method` | String | `extracted`, `declared` or `curated` | Yes |
| `asserted_in` | String | `doc_slug` of the document making the assertion | Yes |
| `evidence` | String | Verbatim source text for the assertion | Yes |

`part_of` (family `structure`) links a sub-action such as `EL/23/6/A` to its parent `EL/23/6`; it records how a plan is organised, not history. `family` before traversal: only `lineage` edges (`renumbered_as`, `supersedes`, `split_into`, `merged_into`, `carried_forward_to`) reconstruct an action's history across plan editions, and they come only from curated entries in `action_relationships.yml`. `complements`, `references`, `shares_reference_with` and `reported_under` are `reference`-family — `shares_reference_with` records that two editions print the same reference without saying they are the same commitment, and `reported_under` records that the source document states the source action is reported or delivered under the target action; following any reference-family edge as if it were lineage would fabricate a history that was never asserted. `reported_under` is a cross-reference, not history: it does not imply that the target replaces or continues the source.

Every edge reads source (`from_action_id`) -> target (`to_action_id`). Note the wording of `supersedes`: it reads source -> target as "the target action replaces the source action" (old -> new), despite the English word order.

A null `to_action_id` means the target plan is not in the corpus. A null `to_action_number` means the source document named a plan but no numbered action within it (a plan-level edge).

### `action-milestones.csv` — one row per interim milestone

Splits each action's `original_deadline_milestones` prose, so an action with several dated milestones (for example SMP 2026-2030 action 4) is queryable per milestone. `original_deadline_milestones` is unchanged.

| Property | Type | Description | Required |
|----------|------|--------------|----------|
| `milestone_id` | String | `{action_id}/m{ordinal}` | Yes |
| `action_id` | String | Joins to `actions.csv.action_id` | Yes |
| `ordinal` | Integer | 1-based position in document order | Yes |
| `due_label` | String | Canonical date label (`Q1 2029`, `2027`; `2028 onwards` keeps its words); empty when undated | No |
| `due_start` | Date | Start of the quarter or year; empty when undated | No |
| `due_end` | Date | End of the quarter or year; empty when undated | No |
| `due_precision` | String | `quarter` or `year`; empty when undated | No |
| `milestone_text` | String | The milestone with its date removed; empty for the date-only Climate Action Plan lists | No |

A date appears only where the plan states one; text with no stated date is one undated milestone. Actions with no milestone text have no rows. The split is deterministic and lossless, but is a text split: one 2022-2025 row (action 20) has a year with no delimiter and stays inside the previous milestone.

## `original_deadline_confidence`

23 of the 2022-2025 plan's 91 baselines are `interpreted` — derived by a latest-milestone rule from a multi-milestone timeline cell — rather than transcribed as a single stated date. This is disclosed, not hidden: consult `original_timeline_raw` to audit any `interpreted` baseline against the source text directly, without re-fetching the PDF.

## Deadline labels and open-ended commitments

`original_deadline_label` is the final date in a multi-milestone cell, provided the cell has at least one year-labelled milestone; a separate DEADLINE column always wins. The earlier milestones are not lost: they stay in `original_deadline_milestones` and `original_timeline_raw`.

`annual` precision covers an open-ended annual commitment and a recurring multi-quarter schedule (`Q1 and Q3`, `Q2 and Q4 Annually`); `ongoing` is a continuing commitment. Both have no start or end, so sort them deliberately rather than treating them as missing; `recurring` is `true` for a repeating schedule. A `stated` confidence is valid for these rows (the plan stated the schedule, not a single date).

`original_deadline_label` may be null where a plan prints no deadline (a "-" or empty Timeline cell: 20 Climate Action Plan 2023 rows). A "-" Timeline is not inherited from the parent action. Where the Timeline is printed but cannot be parsed (for example `Q4`, a quarter with no year), the label holds the printed text and the precision, start and end are null.

## Climate Action Plan actions (annexes in 3.0.0; Plans in 3.4.0)

The Climate Action Plan 2023, 2024 and 2025 annexes of actions add 445, 126 and 82 actions respectively (653 in all). The CAP 2024 Plan adds the 109 references printed only in its chapter tables (its 227 rows include 118 joined rows that repeat annex actions in the Plan's `actions.json`, not in this dataset), the CAP 2025 Plan adds 85 plan-only references, and the CAP 2026/2027 Plan adds 107 actions (no annex has been released yet). The release has 954 Climate Action Plan actions. The CAP 2024 and CAP 2025 annexes hold only the new high-impact actions of that year, not each plan's full roadmap; do not read their counts as the size of the plan. Rows referring to earlier years' actions are excluded rather than republished; lineage across editions comes only from curated `carried_forward_to` edges, and `shares_reference_with` records a shared printed reference without implying continuity.

A Plan whose chapter tables print action references is an action source anchored on its edition's annex: a reference the annex already declares publishes only under the annex slug, and the Plan's other references publish under the Plan slug. Every action carries `in_annex` and `in_annex_source`; `sector` is a code from the 21-term `cap-sectors` vocabulary (mapping all 22 printed prefixes, including CAP 2023 `EN`, `CN` and `PD`, and printed section headings such as the CAP 2024 `TR │Transport`), and `recurring` marks repeating schedules.

Coded references repeat across sub-actions; where a table prints "-" in the action cell, the sub-action text is inherited from its parent row. One misprinted reference in the CAP 2023 annex (BE/23/38) is corrected by a curated entry, with `action_reference_printed` keeping the printed form. Attached and slashed sub-action forms share an action only when the plan declares one form: `EL/23/10/A` and `EL/23/10/B` each stay distinct, with `EL/23/10A` and `EL/23/10B` recorded as printed variants; their two status observations are now joined.

## Climate Action Plan status annexes (new in 3.1.0)

Ten Climate Action Plan progress reports (2023 Q1 to the Q1 and Q2 2026 legacy report) publish status in a companion XLSX annex. Each annex row is an observation dated from its report's publication date and attributed to the plan edition that declared the action (`reports_on` may list several plans; a reference declared by two editions goes to the one matching the code year). Status is read from the cell text only (`Complete`, `Delayed`, `On Schedule`); fill colours are ignored.

Not published, and logged for review: two `Discontinued` rows (`AG/23/10`, 2024 Q1&Q2; `JM/24/9`), which the status vocabulary cannot express. The Q2&Q3 2025 and Q4 2025 reports carry upper-bound curated publication dates (2026-01-31 and 2026-04-16). Where an annex timeline is not a strict quarter and year or the annotated `Q<n> <year> Delayed` form (for example, a comma-separated list of quarters), `reported_deadline_raw` keeps the printed text and the structured deadline fields are null; the word `Delayed` in a timeline cell is never read as the observation's status, which comes only from the status column. For 64 observations the annex wording of the action differs from the plan's published text; they are published against the plan's action and flagged for review.

## Reading `latest_status`

`latest_status`/`latest_as_of` are derived by joining observations on `action_id` and taking the greatest `as_of`; null means "not yet reported", not "unknown". In this release 582 of the 1,169 actions have no observation yet: all 301 Plan-only Climate Action Plan actions, 157 of the 653 Climate Action Plan annex actions, the 95 actions of the 2026–2030 plan and the 29 Road Safety Strategy actions.

## Known limitations

The current run has <!-- count:action_observations -->1,191<!-- /count --> observations: 279 from the four transport progress reports (Year One, Year Two, Year Three and Final) and 912 from the ten dated Climate Action Plan progress reports. Rows in a report whose status term is not in the published `action-status` vocabulary are omitted (`UnknownStatusValue`) rather than coerced to a nearest value; these are logged individually in the step's `errors.json`, so the gap is auditable rather than silent.

`parent_id` and `government_department_id` on the public body are different things: the first is the body's parent in the register hierarchy, the second the department that sponsors it. Do not use one as a substitute for the other.

## Text quality (spec §16.1)

The source PDFs contain ligature-reordering artifacts introduced by PDF text extraction — real examples from this corpus are `"staf.f"` (for "staff") and `"Please ofef r me a seat"` (for "Please offer me a seat"). The raw fields (`action_text`, `progress_text`, `original_deadline_raw`) remain as extracted. `action_text_clean`, `progress_text_clean` and `original_deadline_milestones` carry the repaired display text; transport text fields also carry the table ligature repairs; the audit report lists every repair and every remaining flag.

## Files

- **[actions.csv](https://data.publicinformation.ie/latest/public-body-actions/actions.csv)** — one row per published action
- **[action-status-observations.csv](https://data.publicinformation.ie/latest/public-body-actions/action-status-observations.csv)** — one row per report's observation of an action
- **[action-relationships.csv](https://data.publicinformation.ie/latest/public-body-actions/action-relationships.csv)** — one row per asserted relationship between actions
- **[action-milestones.csv](https://data.publicinformation.ie/latest/public-body-actions/action-milestones.csv)** — one row per interim milestone of an action
- **[public-body-actions.csv-metadata.json](https://data.publicinformation.ie/latest/public-body-actions/public-body-actions.csv-metadata.json)** — CSV on the Web (CSVW) `TableGroup` metadata covering all four CSVs and their foreign keys
- **[public-body-actions.jsonld](https://data.publicinformation.ie/latest/public-body-actions/public-body-actions.jsonld)** — JSON-LD, single `@context` + `@graph` of all records across all four tables
- **[../../schemas/public-body-actions.schema.json](https://data.publicinformation.ie/schemas/public-body-actions.schema.json)** — JSON Schema, one `$defs` entry per table
- **[../../catalog/dataset-public-body-actions.ttl](../../catalog/dataset-public-body-actions.ttl)** — DCAT-AP metadata (RDF/Turtle), related to the Public Bodies and Documents datasets via `dct:relation`
- **[../../vocabularies/action-status.csv](https://data.publicinformation.ie/vocabularies/action-status.csv)** — controlled vocabulary for `status`
- **[../../vocabularies/action-relationship.csv](https://data.publicinformation.ie/vocabularies/action-relationship.csv)** — controlled vocabulary for `relationship`
- **[../../vocabularies/cap-sectors.csv](https://data.publicinformation.ie/vocabularies/cap-sectors.csv)** — controlled vocabulary for `sector`

## Versioning

This directory (`v3.5.0/`) is an immutable, versioned release. `../../latest/public-body-actions/` always mirrors the newest version.

## Accessing Data

```bash
curl -L https://data.publicinformation.ie/latest/public-body-actions/actions.csv
curl -L https://data.publicinformation.ie/latest/public-body-actions/action-status-observations.csv
curl -L https://data.publicinformation.ie/latest/public-body-actions/action-relationships.csv
curl -L https://data.publicinformation.ie/latest/public-body-actions/action-milestones.csv
curl -L https://data.publicinformation.ie/latest/public-body-actions/public-body-actions.jsonld
```

## Conformance

| Standard | Level | Notes |
|----------|-------|-------|
| 5-Star Linked Data | ★★★★ | JSON-LD with dereferenceable URIs; no SPARQL endpoint |
| CSVW | Full | One `TableGroup` covering all four tables and their foreign keys |
| DCAT-AP | Full | Complete dataset metadata, related to Public Bodies and Documents via `dct:relation` |
| JSON Schema | Full | `$defs` entry per table, enums drawn from the published vocabularies |

## License

Creative Commons Attribution 4.0 International (CC-BY 4.0). See [LICENSE](../../LICENSE).

## Contact

**Publisher:** [PublicInformation.ie](https://www.publicinformation.ie/)
**Email:** dave@publicinformation.ie
**Repository:** https://github.com/publicinformation-ie/publicinformation-data
