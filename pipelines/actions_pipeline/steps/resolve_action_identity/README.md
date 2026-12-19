# resolve_action_identity

First step in `actions_pipeline`'s own step sequence (after the cross-pipeline `document_pipeline/steps/extract_actions` reference in `pipeline.json`). Unlike every step upstream, this one is corpus-shaped: it reads `document_pipeline`'s *entire* output at once — every plan's actions and every report's observations — rather than one document at a time, because minting a stable identity and joining a report onto its plan both require seeing the whole set together.

## Why

Upstream, an action is identified by where its text sat on a page (`p009-t01-r01`, from `extract_actions`). That is a fine provenance record and a terrible identity: it changes if the PDF is re-typeset, and it says nothing about which action the document itself calls "action 48". This step derives identity from what the document *states*:

```
action_id = {plan_slug}#{action_number}
```

The plan edition is deliberately part of the key. An action renumbered in a later plan is genuinely a different published row — a citation of "SMP action 48" means the 2022-2025 one — so continuity across editions is expressed as a relationship (`extract_relationships`, next step), never by collapsing two rows into one. Action numbers are unique only within a plan, which is exactly why the key is namespaced by `plan_slug`.

Two further jobs:

- **The original deadline comes from the plan that declares the action, never from a progress report.** A deadline in a report is a *reported* deadline. Sourcing the baseline from the earliest report instead was considered and rejected: it agrees with the plan on ~91% of the SMP corpus, which is what makes it dangerous rather than merely imprecise — it would look right almost everywhere while being wrong on exactly the actions whose first reported deadline differs from the plan's, whether earlier or later.
- **Observations join to actions via the report's explicit `reports_on`**, never inferred from content or filename. An observation whose number has no matching plan action is `UnresolvedActionNumber`: skipped and logged, never guessed onto a neighbouring action.

## What it does

1. For every plan record in `extract_actions/output.json`, strips the leading ordinal (`"1. \x07Develop…"` → `(1, "Develop…")`) off each action cell to recover its published number, and mints `{plan_slug}#{action_number}`. A cell with no leading ordinal has no stated number and is `UnresolvedActionNumber` — skipped, never assigned a synthetic one.
2. Resolves each action's **original deadline** (`resolve_deadline`; `resolve_original_deadline` remains as a `(parsed, confidence)` compatibility wrapper): a separate deadline column (`raw_date`) always wins over the plan's `TIMELINE & OUTPUT` cell; within that cell, a single unambiguous date is transcribed (`confidence: "stated"`), and a multi-milestone narrative is resolved by the **last-milestone rule** — once any year in the cell is introduced as a milestone (`Q<n> <year>` or `<year>:`), the latest candidate year is the deadline (`confidence: "interpreted"`), so an unlabelled final milestone still wins. A year that is part of a range or contract name (`IMMAC 2025-2030`) is never read as a deadline; several unlabelled years with no milestone marker among them are refused rather than guessed at. An open-ended cell (`Ongoing`, `Annual …`) parses with precision `ongoing`/`annual` and every date bound null. A non-empty timeline cell that yields no confident date is `DateParseError` — the raw text is kept, structured fields stay null.
3. Publishes a display **label** and the **milestones** prose alongside the structured deadline. `original_deadline_label` is the short display form — the normalised deadline text for a dated cell, `Annual`/`Ongoing` for an open-ended one, and `""` when nothing resolved (a missing deadline is reported as empty, never filled with a guessed date). `original_deadline_milestones` keeps the plan's interim-milestone prose: the separate `INTERIM MILESTONES` column when the plan publishes one, else the timeline cell itself whenever it carries more than the bare date, else `""`.
4. Reads `lead`/`support`/`output` off the plan's own table columns (`column_value`, case-insensitive alias lookup — `extract_actions` keys `columns` with `normalize_text`, not `normalize_header`, so keys keep source casing like `LEAD`/`OWNER`).
5. Joins every `role: report` document's observations (`extract_action_status/output.json`) onto their action via the report's own `reports_on` + the observation's `action_number`. An observation naming an unknown plan, or a number with no match in that plan, is `UnresolvedActionNumber` — skipped, never attached to a neighbour.
   - **Annex observations** (`extract_annex_status`, `report_format: annex-xlsx`) are attributed by the observation's own declared reference to a plan listed in the report's `reports_on` (a list or one slug). If several listed plans declare it, the plan whose edition year equals the reference's code year wins when exactly one does. There is no fallback to the observing report's own plan: no listed plan declares it → `UnattributableObservation`; an unbreakable tie, or a multi-plan report observing a bare ordinal → `AmbiguousAttribution`. Both are excluded and logged.
   - `ActionTextMismatch` is a non-blocking warning: the annex action text differs from the plan's text after ignoring punctuation, spacing and case (the shared comparison key NFKC-normalises, casefolds and keeps letters and digits only); the observation still publishes.
6. For the *earliest* report mentioning each action, compares its reported deadline against the action's original deadline. A mismatch is `DeadlineDivergedAtFirstReport` — informational, not a fault: the first reported deadline can be earlier or later than the plan's, which is exactly the kind of row this dataset exists to surface.

## Anchors, annex membership and joined rows

A Plan chapter table and an annex can print the same action. A document names the other with `action_anchor` in `documents.yml`. The anchor's rows always mint, so a published identity never moves when an anchor is added later. A row of the anchored document whose reference the anchor already declares is a **joined row**. It mints no action and is published only in `output.json` `joined_rows` (and later in `actions.json`). The rows the anchor does not declare mint under the anchored document's own slug (`climate-action-plan-2025#AG/25/6`). A missing anchor is `AnchorNotPublished`. An anchor that has an anchor itself is `AnchorIsAnchored`. The wording of a joined row can differ from the anchor's: `JoinedRowTextMismatch` logs it when they differ after ignoring punctuation, spacing and case with the same comparison key as `ActionTextMismatch`. Both texts stay.

Every action carries `in_annex` and `in_annex_source`. The order of precedence is:

1. The action's own document is an annex (`-annex-of-actions`): `true`, `annex-document`.
2. A Plan whose anchor is published, or that a published annex anchors to: membership in that annex, `annex-document`. When `annex_marker_font` is also declared, every row is cross-checked. A row that the marker flags and the annex lacks, or the reverse, is a non-blocking `AnnexMembershipDisagreement`. Annex membership decides.
3. A Plan with only `annex_marker_font`: the reference cell's font (`columns["Reference Font"]`) equal to the declared font is `true`, anything else `false`, with `bold-marker`. A marker that flags every row or none of them is `AnnexMarkerUnusable`: `in_annex` is empty and the error names the document.
4. Anything else: empty, `not-applicable`.

A legacy reprint (an annex row whose delivery year is earlier than its edition) still mints nothing. Its stated date attaches to the action that declared the reference, in `output.json` `reprints`. If the dates differ, `DueDateDisagreement` lists both. Neither wins.

## Inputs

- `--input`: `document_pipeline/steps/extract_actions/output.json` (wired via `pipeline.json`'s `input_steps` — the runner asserts it exists and is non-empty, exiting with "run document_pipeline first" otherwise).
- `document_pipeline/steps/extract_action_status/output.json` — located as a sibling of `--input`'s parent step directory; missing it is fatal (`sys.exit`), since this step's join is meaningless without it.
- `documents.yml`, via `document_pipeline.documents.load_documents()` — plan `doc_title`/`url`/`public_body_id` provenance, keyed by `doc_slug`.
- `pipelines/actions_pipeline/action_text_reviews.yml`, via `text_reviews.load_text_reviews()` — owner-reviewed dispositions for accepted `JoinedRowTextMismatch` / `ActionTextMismatch` differences. Each entry is keyed to error type, action, source slug and both exact texts; a matching difference is not logged. Malformed, duplicate, unknown-action or stale entries (no current mismatch for that error type/action/source) are process-fatal (`InvalidTextReviewFile`); if either text changes or a new report raises a difference it is logged again.

## Output

`output.json` — `{ metadata, actions: [...], observations: [...], joined_rows: [...], reprints: [...] }`. `metadata.extract_actions_sha256` is the hash of the `extract_actions` input. `build_action_files` refuses a different input.

| `actions[]` field | Description |
|---|---|
| `action_id` | `{plan_slug}#{action_number}` — this step's minted identity |
| `public_body_id` / `plan_slug` / `plan_title` / `source_url` | Plan provenance, from `documents.yml` |
| `action_number` | Text. An ordinal (`"12"`) recovered from the leading ordinal, or a coded reference (`EL/23/6/A`) read from a reference column, flags removed. Rows whose code year is earlier than the edition year are logged (`OutOfEditionReference`) and excluded; an unreadable or off-charset reference is `UnresolvedActionNumber` / `InvalidActionReference`; a repeat is `DuplicateActionReference` |
| `action_reference_printed` / `action_flags` | The reference as printed, and the flags (`*`, `**`, `(TF)`) stripped from identity as `non_reportable`, `duplicate`, `taskforce` |
| `action_text` | Stripped of BEL artifacts |
| `action_text_clean` | `action_text` with confirmed PDF artefacts repaired (`repair_text`) for display; the raw `action_text` remains the audit trail |
| `original_deadline_raw` / `original_deadline_start` / `original_deadline_end` / `original_deadline_precision` | Structured baseline deadline, or all null if unresolved; an open-ended cell carries precision `annual`/`ongoing` with null bounds |
| `original_deadline_confidence` | `"stated"` / `"interpreted"` / `None` — never guessed silently |
| `original_deadline_label` | Short display form of the deadline — the normalised deadline text, `Annual`/`Ongoing` for open-ended cells, `""` when nothing resolved |
| `original_deadline_milestones` | The plan's interim-milestone prose — the separate `INTERIM MILESTONES` column when the plan publishes one, else the timeline cell when it carries more than the bare date, else `""`; published repaired (`repair_text`), with `original_deadline_raw` keeping the verbatim cell as the audit trail where milestones derive from the timeline cell; where a separate milestone column supplies the prose, it is published only in repaired form — its verbatim source remains in the upstream `extract_actions` output |
| `original_timeline_raw` | The plan's own timeline cell text, preserved verbatim regardless of parse outcome |
| `lead` / `support` / `output` | Read off the plan table's own columns |
| `delivery_steps` | The plan table's `Steps necessary for delivery` cell verbatim, carried through internally for `extract_relationships`' `reported_under` extraction; never published in the dataset |
| `in_annex` / `in_annex_source` | Annex membership (see above): `true`/`false`/null, and `annex-document`, `bold-marker` or `not-applicable` |
| `sector` | A code from `cap_sectors.yml` by the reference prefix, or null. An unknown prefix is `UnmappedSectorPrefix` |
| `recurring` | `true` for a repeating schedule (`Annual`, `Q1 and Q3`, `Q2 and Q4 Annually`) |
| `id_variants` | Every distinct printed spelling of the reference seen across the corpus when more than one appears, else `[]` |
| `source_page` / `source_ref` | Positional provenance only — never identity |

| `observations[]` field | Description |
|---|---|
| `action_id` | The action this observation was joined to |
| `report_slug` / `report_title` / `as_of` | Report provenance |
| `status` / `progress_text` / `asi` | Carried through from `extract_action_status` |
| `progress_text_clean` | `progress_text` with confirmed PDF artefacts repaired (`repair_text`) for display; the raw `progress_text` remains the audit trail |
| `reported_deadline_raw` / `reported_deadline_start` / `reported_deadline_end` / `reported_deadline_precision` | The report's own re-stated deadline — never merged into the action's original deadline |
| `source_page` / `source_ref` | Positional provenance |

## Errors

| `error_type` | Scope | Cause |
|---|---|---|
| `UnresolvedActionNumber` | plan action / observation | No leading ordinal on a plan action cell, or an observation's `action_number` (under its report's `reports_on`) matches no plan action; skipped, never guessed onto a neighbour |
| `DateParseError` | plan action | A non-empty timeline cell yielded no confident deadline; raw text kept, structured fields null |
| `AnchorNotPublished` / `AnchorIsAnchored` | document | The `action_anchor` names no published document, or one with an anchor of its own; no row is joined |
| `JoinedRowTextMismatch` | joined row | The anchored document words the action differently after ignoring punctuation, spacing and case; non-blocking; suppressed when `action_text_reviews.yml` has an exact-text entry |
| `AnnexMembershipDisagreement` | plan action | Marker font and anchor disagree; non-blocking, the anchor decides |
| `AnnexMarkerUnusable` | document | `annex_marker_font` marks every row or none; `in_annex` stays empty |
| `UnmappedSectorPrefix` | plan action | The reference prefix is not in `cap_sectors.yml`; `sector` is null |
| `DueDateDisagreement` | reprint | A legacy reprint states a different due date than the original edition; both are kept |
| `OutOfEditionReference` | plan action | A row prints a reference from an earlier edition; excluded from this edition and handed to the reprint path |
| `ActionTextMismatch` | annex observation | The report annex action text differs from the plan's published text after ignoring punctuation, spacing and case; non-blocking, the observation still publishes; suppressed when `action_text_reviews.yml` has an exact-text entry |
| `UnresolvedReprintTarget` | legacy reprint | The reprint's reference matches no published action; no reprint recorded |
| `AmbiguousReprintTarget` | legacy reprint | The reference matches several actions and the reference year does not name exactly one; no reprint recorded |
| `DeadlineDivergedAtFirstReport` | observation | Informational only — the earliest report's deadline for an action differs from the plan's original deadline, i.e. the first reported deadline was earlier or later than the plan's |

## Running it

```bash
cd pipelines/actions_pipeline
uv run python process.py --force --stop-on-error --verbose
```

This step always recomputes in full regardless of `--force` — it is a whole-corpus join, not an incrementally-resumable per-record step, so there is no meaningful "already up to date" state for it to skip.
