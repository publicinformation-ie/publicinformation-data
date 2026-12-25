# dedupe_minutes_files

Drops repeated copies of the same minutes document within one public body. The step is free and deterministic: it makes no model calls.

## Why

A council page can link one file twice, and a council can upload the same minutes again at a new URL. Before this step, each copy went through extraction, and two extraction runs of one document word the motions differently. The motion-text dedupe in `canonicalize_motions` then missed them, so the same meeting was published twice.

## What it does

Two records of one body are the same document if one of these is true:

1. They have the same `file_url`.
2. Their whitespace-normalized text is identical and at least 200 characters long.
3. They have the same file name and near-identical text. The step removes the extension and a Drupal re-upload suffix (`_0`, `_1`, ...) before it compares names. Near-identical means a Jaccard overlap of at least 0.6 on 5-word shingles of the first 3,000 words. A real re-upload with OCR noise scores about 0.8. Two meetings of one committee score about 0.03.

The rule does not use the meeting date. Councils often hold two different meetings on the same day.

The step joins linked records into groups (so A=B and B=C put A, B and C in one group). Of each group it keeps one record, chosen by this order:

1. The later upload month in the URL path (`/2026-09/` after `/2026-07/`).
2. The higher Drupal suffix (no suffix, then `_0`, then `_1`).
3. More extracted motions.
4. The URL, then the input position.

Kept records keep their input order and are passed through unchanged.

## Output

- `output.json`: `{ metadata, results }`. `metadata.duplicates_dropped` counts the dropped records. `metadata.duplicates` has one `DuplicateDocument` note per dropped record, with `file_url`, `kept_file_url` and `motions_dropped`.
- `errors.json`: always empty. A dropped duplicate is intended behavior, so the step does not report it as an error, and status reports do not count it.

## Scope

`--public-body` dedupes one body and merges its records and `metadata.duplicates` notes back into the existing output. With `--force` the output holds only that body's records and notes.
