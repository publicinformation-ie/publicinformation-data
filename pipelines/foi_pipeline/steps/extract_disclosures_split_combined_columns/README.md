# extract_disclosures_split_combined_columns

Splits a column that holds two values into two columns.

- **Two dates in one column** ("Date Received / Date Decision"): detected from the header.
- **Outcome and date** ("Decision & Response date"): the date is split off where the cell ends with one; no row is emptied.
- **Date and reference, or reference and requester type**: only in files given the header `Date and Reference` or `Reference and Requester Type` by `header_overrides.json` or `override.json` in `extract_disclosures_normalize_header`.

A row whose cell does not match the expected pattern is emptied and logged as `UnsplittableRow` in `errors.json`, unless it is a reprinted header. Row numbers do not change, so published ids stay stable.

## Web pages

Web page records (`file_type: "html"`) pass through unchanged: each cell sits under the column the page gave it.

## Dates printed as DDMMYY

The logs in `DDMMYY_DATE_LOGS` print dates as six digits under date headings. Real six-digit dates there are read as ISO dates, and no reference column is split out of their date columns.
