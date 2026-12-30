# assess_table_structure

Pass-through gate placed directly after `transform_disclosure_files`. Scores each
record's `rows` with `lib.table_structure.score_table` and adds
`table_structure` (the score as a dict).

Fail closed: a `file_type == "pdf"` record that fails `DEFAULT_THRESHOLDS` gets
`rows: []` and `table_structure_unreliable: true`, so downstream steps emit no
data rows for it. xlsx/xls records are scored but never emptied. Records with
`rows: null` or `rows: []` pass through untouched and unscored.

## What gates and what only records

Only **structural** checks reject a file (`failed_checks`): `min_rows`,
`width_uniformity`, `fragment_share`, `column_type_purity` and
`split_word_rate`. The last one measures `cross_cell_split_rate`: a word broken
by a column boundary, counted only when one side is a word stub of 3 letters or
fewer that is not a common word (`S` | `ummary` counts; `Journalist` | `all
records` does not). `split_word_rate` on a score is a deprecated alias for it.

Two signals are recorded in every score but never reject:

- `run_together_rate`: run-together tokens inside a cell (`informaQon`,
  `andThe`). A text defect; repair belongs in `normalize_disclosure_cells`. Use it
  to find accepted files with poor text.
- `repeated_header_share`: share of rows equal to the header (header repeated on
  each page), measured before those rows are removed. They are removed before the
  structural checks run, as `extract_disclosures_canonicalize` does anyway.
  `Thresholds.max_repeated_header_share` is kept so stored threshold reports parse
  but `failed_checks` ignores it.

Both still feed `composite`, so candidate selection prefers cleaner text. Files
with a manual column mapping are gated like any other, scored with that
mapping as the role map (instead of the header row).

## Nil logs

A PDF that fails the gate only because it lists no requests gets `rows: []` and
`nil_log: true`, with no error. It must be one page, with a log header over
nothing but a "there were no requests" statement or cells filled with `N/A`
(or `Nil`, `None`). The statement must be the whole cell. It is positive
evidence that the period had no requests.

`errors.json` holds exactly one `TableStructureUnreliable` entry per excluded
file (context: `public_body_id`, `file_url`, `pdf_extractor`, `failed_checks`,
`score`). It is rebuilt from the final `output.json` on every run, so reruns,
resumes and scoped runs cannot duplicate entries.

## Role checks

Two further checks gate alongside the shape thresholds, using the header-derived column roles:

- `role_contamination`: worst single-column share of foreign-kind cells > `max_role_contamination` (0.2).
- `anchored_row_share`: share of rows with a date/reference anchor < `min_anchored_row_share` (0.8).

Neither applies when `roles_unmapped` (headerless table, or a stored score predating the fields). When roles are mapped but no column had enough cells to measure contamination, only the anchored check can fire; candidate selection ranks that case as contamination 1.0. Values come from `results/role_calibration.md`.

## Hand-checked records

An `override.json` record of `transform_disclosure_files` that also sets `"structure_checked_by_hand": true` is scored but never emptied: on a table of a few rows one false match can fail a share-based check. Set it only after comparing every row with the source.
