# extract_disclosures_normalize_header

**Step Number:** 14 (after `extract_disclosures_detect_header_row`, before `extract_disclosures_normalize_rows`)

## What This Step Does

Repairs null cells in the detected header row of each disclosure spreadsheet. Two repairs are applied in order:

1. **Continuation-row merge**: rows immediately after the header that are mostly null (> 50% null cells, up to 3 rows) are treated as header continuation rows. Their non-null cells are joined onto the corresponding header cell with a space, then the continuation rows are removed.
2. **Forward-fill**: remaining null cells in the header are replaced with the nearest preceding non-null value, repairing merged-cell spans common in PDF-extracted tables.

A row that holds a full date plus another value is a request, and is never merged into the header.

Files whose header is missing, wrong or unreadable are corrected from `header_overrides.json` instead (see below).

`header_row_idx` is preserved unchanged, except where an override inserts a header; only the header row content and row list change.

## Input

**File:** `steps/extract_disclosures_detect_header_row/output.json`

**Structure:**
```json
{
  "results": [
    {
      "public_body_id": 123,
      "file_url": "https://...",
      "file_type": "xlsx",
      "rows": [
        [null, "Date Received", null],
        ["Ref", null, "Decision"],
        ...
      ],
      "header_row_idx": 0
    }
  ]
}
```

## Output

**File:** `steps/extract_disclosures_normalize_header/output.json`

Same structure as input, with `rows` modified: the detected header row has null cells repaired and continuation rows merged in. All other rows are unchanged.

**Errors File:** `steps/extract_disclosures_normalize_header/errors.json` — `ExcludedFile` for each file excluded by an override, and `HeaderOverrideMismatch` when an override no longer fits its table.

## Notable Files

| File | Purpose |
|------|---------|
| `process.py` | Main processing script |
| `output.json` | Generated output with repaired headers |
| `errors.json` | Error log (excluded files and overrides that no longer fit) |
| `header_overrides.json` | Corrected headers per file, keyed by `file_url` |
| `override.json` | Manual overrides (never overwritten) |
| `pipeline-status.json` | Execution metadata |

A column headed only "Date" is renamed from its neighbours: it is the date received when it is the first column or the log also names a decision date, and the decision date when it follows the date received or the decision. If the log does not settle it, the column is left out and logged as `AmbiguousDateColumn`. A "Due Date" is never used as a decision date.

## Header Overrides

`header_overrides.json` holds one entry per file. Each has a `reason` and an `action`:

| `action` | Use when | Effect |
|---|---|---|
| `insert` | The table has no header | Puts `headers` above the first row |
| `replace` | The header is wrong or unreadable | Replaces it with `headers`. `assess_table_structure` uses the replaced headings too |
| `exclude` | The file is not a disclosure log | Drops the file and logs `ExcludedFile` |
| `keep_ids` | Rows were recovered from the header | Keeps the ids of requests already published |

`fragment_rows` (with `replace`) is the number of rows under the header that are the rest of a header printed over several lines; they are dropped. A row holding a digit is never dropped: the override is then not applied.

`recovered_rows` is the number of rows gained above the first published row. It keeps published ids stable: recovered rows get new ids. List every column in `headers`, using `""` for columns to ignore. Check the column order against the source file first.

## Running This Step

From the `foi_pipeline` directory:

```bash
# Run as part of full pipeline
python process.py --force

# Run this step only
PYTHONPATH=. python steps/extract_disclosures_normalize_header/process.py \
  --input steps/extract_disclosures_detect_header_row/output.json \
  --output steps/extract_disclosures_normalize_header/output.json \
  --force

# Run for a specific public body
python process.py --from extract_disclosures_normalize_header --public-body 1001 --force
```

## Tuning Parameters

The continuation-row logic lives in `src/lib/table_utils.py` (`normalize_header_row`); this step only calls it. Change the constants there, not in `process.py`.

| Parameter (in `src/lib/table_utils.py`) | Default | Description |
|-----------|---------|-------------|
| `_CONTINUATION_NULL_THRESHOLD` | 0.5 | A row is a continuation row if > 50% of its cells are null |
| `_MAX_CONTINUATION_ROWS` | 6 | Maximum number of rows after the header to consider as continuations |

## `recovered_rows.json`

Published `row_id`s depend on a row's position in its file. When a better extraction adds rows to a log that is already published, list the positions of the added rows here (positions in this step's output rows, by `file_url`). `extract_disclosures_canonicalize` then gives the added rows ids of their own and leaves every other row's id unchanged. This also protects `redactions.json`, which is keyed by `row_id`.

After re-extracting a log, compare ids with the published data before publishing.

## Web pages

Web page records (`file_type: "html"`) pass through unchanged: their header is already exact.
