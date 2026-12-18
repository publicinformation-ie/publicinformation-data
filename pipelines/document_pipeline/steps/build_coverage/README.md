# build_coverage

Writes one deterministic `coverage.json` per published document. It compares what the source says it contains with what was extracted, and derives the short `coverage_flags` list that `publish_bundles` overlays on `index.json`.

Always runs, after `build_action_files` and `extract_targets_glossary`, before `publish_bundles` (contract **3.7.0**). Its `assemble_html` input is the sections tree; curated fields come from `documents.yml`, structure from `detect_structure`, and action counts/IDs from `build_action_files` and the actions pipeline.

## Inputs

- `assemble_html/output.json` and `assemble_html/bundles/<slug>/sections/**/*.html` — section records, page counts and HTML headings/tables.
- `detect_structure/output.json` — printed contents (`printed_contents`) and chapter nodes.
- `fetch_pdfs/output.json` — `hold` and metadata for the in-memory `meta.json`/`toc.json` calculation.
- `documents.yml` — curated `expected_action_count`, `expected_parts`, `companions` and `section_titles`.
- `build_action_files/<slug>/actions.json` — published action rows.
- `actions_pipeline/steps/resolve_action_identity/output.json` — resolved source action IDs (`actions` + `joined_rows`), used for `actions.missing_ids`. Out-of-edition reprints in `reprints` are not actions of this document's edition and are therefore not missing IDs.

## Output

`<doc_slug>/coverage.json` (also packed inside the bundle and written loose by `publish_bundles`):

```json
{
  "doc_slug": "climate-action-plan-2025-q4-progress-report",
  "contract_version": "3.7.0",
  "pages": {"expected": 24, "extracted": 24},
  "sections": {"printed_toc": 8, "extracted": 8},
  "actions": {"expected": null, "extracted": 0, "missing_ids": []},
  "parts": [
    {"label": "Appendix 1",
     "status": "absent-in-source",
     "evidence": "Information on each reportable action from the CAP25 Annex of Actions is contained at Appendix 1."}
  ],
  "image_placeholders": 0
}
```

- `pages.expected` is the document's `page_count`; `pages.extracted` is the distinct union of pages covered by each section's `source_pages` range.
- `sections.printed_toc` is the number of level-1 entries in `printed_contents` (null when no contents list was parsed); `sections.extracted` is the number of top-level chapters whose normalised title matches a printed entry.
- `actions.expected` is the curated `expected_action_count` (or null); `actions.extracted` is the number of rows in this run's `actions.json` (0 without one); `actions.missing_ids` is the sorted set of resolved source action IDs not in `actions.json`.
- `parts[]` preserves curated order and copies `evidence`. Statuses: `present` (normalised label matches a chapter/section title or HTML heading, or is a leading phrase of one), `absent-in-source` (`absent_from_pdf: true` and no match), `missing-from-extraction` (no match, not declared absent), `unverified` (no published chapter/section structure to check).
- `image_placeholders` counts table cells whose content is only image(s) and no text. Standalone figures, including a blank page or back cover, are not cells and are not counted.
- No timestamps or wall-clock data: two builds from the same inputs give identical bytes.

## Flags (`index.json` `coverage_flags`)

| Code | Condition |
|---|---|
| `actions_missing` | `actions.extracted < actions.expected` (when expected is known) or `actions.missing_ids` is non-empty |
| `image_placeholders` | `image_placeholders > 0` |
| `pages_gap` | `pages.extracted < pages.expected` |
| `part_absent_in_source` | any part has status `absent-in-source` |
| `part_missing` | any part has status `missing-from-extraction` |
| `part_unverified` | any part has status `unverified` |
| `sections_missing` | `sections.printed_toc` is known and `sections.extracted < sections.printed_toc` |

The list is sorted; it is empty when no condition holds. `output.json` lists each document as `written` or `skipped` with its `coverage_flags`; `publish_bundles` reads it for the index overlay so cached bundles update flags without being rebuilt.

## Flags / options

- `--doc SLUG` — scope to one document.
- `--dry-run` — print counts and flags, write nothing.
- `--verbose` — print each document's counts and flags.
- `--force` — accepted for the shared runner; the step always rebuilds.
