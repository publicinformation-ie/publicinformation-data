# Proposal

## Why

Eight public bodies publish their FOI disclosure log as tables on a web page. The pipeline reads only linked PDF, XLSX and XLS files, so about 849 requests are missing from the dataset. See [scale-evidence.md](scale-evidence.md).

## What Changes

- Extract disclosure logs from HTML tables into the existing canonical records, for bodies on a reviewed list. The first list: Dublin City University, CCPC, Gas Networks Ireland, Data Protection Commission, Laois and Offaly ETB, Fiosrú, Commission for Railway Regulation, PHECC.
- Give HTML rows a `row_id` based on the request itself (its reference, or its date and description), not its position on the page. Ids of rows from PDF, XLSX and XLS files do not change.
- Detect changes to the tables on listed pages, so new requests are picked up.
- Keep a page's last accepted rows, and log an error, when an update would remove or re-identify a published request.
- Report log tables found on pages that are not listed, for review. They are not published.
- Remove requester names from HTML rows by default: a requester value that is not a known category is published only if a reviewer has allowed it.
- `file_type` in the published dataset gains the value `html`. Schema version goes from 1.0.0 to 1.1.0 (additive).

Not included:

- Tables rendered only by JavaScript, server-side pagination, logs published as text or lists. None were found.
- Merged cells in a log table. None were found; a page that has them is held for review.
- Longford County Council's HTML pages, which repeat its PDFs.
- Better discovery of linked files, and DOCX, ODS and CSV logs.
- The `success` status that `export_status` gives a fallback page with no files. It would change a published field for about 54 bodies.

## Capabilities

### New Capabilities

- `foi-html-log-extraction`: which web pages are read as disclosure logs, how their tables become rows, how rows keep their identity, and what happens when a page cannot be read safely.

### Modified Capabilities

- `foi-disclosures-dataset`: adds `html` as a file type, and states what `file_url` and `row_id` mean for a row that came from a web page.

## Impact

- **Base:** a new branch from `main`, after `data/foi-publication-scheme-logs` has merged.
- **New code:** `src/lib/html_log_tables.py`, `steps/find_disclosure_files/html_logs.json`, `scripts/find_html_logs.py`, `scripts/compare_foi_rows.py`.
- **Changed steps:** `find_disclosure_pages` (four override entries only), `fingerprint_disclosure_pages`, `find_disclosure_files`, `verify_disclosure_files`, `transform_disclosure_files`, `extract_disclosures_normalize_header`, `extract_disclosures_canonicalize`.
- **Published data:** eight new per-body files, new entries in `public/disclosure-files.json`, and the README, CSV metadata, catalogue record and changelog. Consumers that assume `file_type` is pdf, xlsx or xls need to accept `html`. The maintainer handles the website in the web repository.
- **Cost:** no paid calls and no new dependency.
- **Repository size:** `transform_disclosure_files/output.json` is 45.6 MB and a test fails above 47.2 MB. The new rows must fit in the remaining 1.6 MB.
