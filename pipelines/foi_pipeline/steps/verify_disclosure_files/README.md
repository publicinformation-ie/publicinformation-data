# verify_disclosure_files

Downloads each file found by `find_disclosure_files` and checks its content for FOI disclosure log signals. Only `verified` records are extracted by `transform_disclosure_files`.

## What it does

For each file:
1. A URL in `excluded_files.json` is `rejected` (`manual_exclusion`) without a download.
2. Otherwise the file is downloaded to `cache/`, its text is read, and known non-log documents are rejected (`non_foi_pattern`). A DOCX whose name, link text or title says "application form" or "request form" is one of them, because a form uses the same wording as a log.
3. The text is scored on FOI phrases; if that fails, the URL and link text are scored.

A download failure on a file with no previous record leaves no record, so the file is retried on the next run.

## Failed downloads

If a file cannot be downloaded, its previous record is kept unchanged (except a lifted manual exclusion) and the body stays in `find_disclosure_files/dirty_ids.json`, so the next ordinary run tries again. The download error is logged.

## Bodies listed in `html_logs.json`

For a body that `find_disclosure_files/html_logs.json` says to extract:

| Record | Status | Signal |
|---|---|---|
| Log page (`file_type` `html`) | `verified` | `html_listed` (no download) |
| Linked file, already rejected | `rejected` | unchanged |
| Linked file, otherwise | `unverified` | `html_log_listed`, with an `HtmlLogLinkedFile` error for review |

With `"linked_files": "extract"` in the body's entry, linked files are verified as usual. A page record of a body that is no longer listed is `unverified` (`html_log_not_listed`) with an error.

## Input

`find_disclosure_files/output.json`

## Output

`output.json` — the input records plus `verification_status` (`verified`, `rejected`, `unverified`) and `verification_signal`.

## Notable files

- `excluded_files.json` — files a reviewer has ruled out; see the pipeline `AGENTS.md`.
- `cache/` — downloaded files and saved log pages, shared with `transform_disclosure_files` (not committed).
- `errors.json` — extraction errors and linked files that need review.
