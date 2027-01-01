# fetch_pdfs

Downloads (or reuses a cached copy of) each document's source PDF and writes one metadata record per document.

## What it does

For each document in `documents.yml` (via `documents.load_documents()`):

1. If `pdfs/<doc_slug>.pdf` already exists, its sha256 matches the previous run's `source_sha256`, and a conditional `HEAD` request confirms the remote is unchanged, reuses the cached file and record as-is instead of re-downloading. Any ambiguity in that check (no prior record, hash mismatch, failed/inconclusive `HEAD`) re-downloads — correctness over cleverness.
2. Otherwise fetches the PDF via `lib.http_utils.fetch` (UA string, SSRF guard, rate limiting, and bot-challenge detection already applied) and streams it to `pdfs/<doc_slug>.pdf`.
3. Validates the downloaded content actually is a PDF (magic-bytes check), then opens it with `pymupdf` to record `page_count` and `encrypted`, closing the document immediately — this step does not interpret PDF content beyond that.

## Hand-supplied files

Some publishers refuse automated requests. A `documents.yml` entry may then name a PDF that a curator downloaded in a browser:

```yaml
    url: "https://example.gov.ie/report.pdf"    # the original source, still published as source_url
    supplied_file:
      filename: "Report.pdf"                    # bare file name in pipelines/document_pipeline/supplied_pdfs/
      sha256: "<64 hex digits>"
      retrieved_on: "2027-01-01"
```

The step makes no request for such a document. It copies the file only if its sha256 matches, and records `supplied_by_hand: true` and `retrieved_on` (`fetched_at` is that date, so rebuilds are identical). `supplied_pdfs/` is git-ignored: on a fresh clone, open each entry's `url` in a browser, save the file there under `filename`, and run the pipeline. If the publisher has since changed the file, the hash will not match; review the new file before updating the entry.

None of the failure conditions below is fatal: each logs to `errors.json` and skips that one document, and the step's overall exit code is 0 even if every document fails.

| `error_type` | Cause |
|---|---|
| `FetchFailed` | Network/transport failure, non-2xx, or a non-PDF `Content-Type` header |
| `NotAPdf` | Downloaded bytes do not start with `%PDF-` |
| `EncryptedPdf` | PDF opens but is password-protected |
| `UnreadablePdf` | `pymupdf` cannot open the downloaded file |
| `SuppliedFileMissing` | A `supplied_file` is not in `supplied_pdfs/` |
| `SuppliedFileMismatch` | A `supplied_file` does not have the declared sha256 |

Supports **incremental resumption** via `IncrementalWriter` (`key_field="doc_slug"`) and `--doc` scoping (`add_doc_arg`).

## Input

`documents.yml`, via `documents.load_documents()` — this pipeline's hand-curated source list.
This step reads only `documents.yml`. `--input` is accepted but ignored (the shared runner passes the step directory).

## Output

`output.json` — `{ metadata, results: [...] }`. Each record:

| Field | Description |
|---|---|
| `doc_slug` | Natural key, from `documents.yml` |
| `title`, `url`, `publisher`, `public_body_id`, `published_date` | Carried through from `documents.yml` |
| `pdf_path` | Path to the cached PDF, relative to this step's directory (resolve downstream as `Path(fetch_pdfs_dir) / record["pdf_path"]`) |
| `source_sha256` | sha256 of the downloaded bytes |
| `bytes` | Size of the downloaded file |
| `page_count` | From `pymupdf` |
| `encrypted` | From `pymupdf` (`needs_pass` or `is_encrypted`) |
| `fetched_at` | UTC ISO timestamp of the download (unchanged on a cache hit) |

Also produces `pdfs/<doc_slug>.pdf` for each successfully-fetched document.

## Notable files

- `errors.json` — one entry per skipped document; see the `error_type` table above. Entries for skipped documents (already processed or outside `--doc`) are kept; processed documents' entries are replaced, entries for documents no longer in the input are dropped, and run-level entries are recomputed. `--force` without `--doc` starts clean.
- `pdfs/` — cached source PDFs, one per successfully-fetched `doc_slug`.

## Flags

- `--local-pdf SLUG=PATH` — repeatable; substitutes a local file for `SLUG`'s download instead of fetching its `url`. Test-only escape hatch so end-to-end tests never touch the network. Works because `download()` also accepts `file://` URLs, which `documents.load_documents()` itself rejects in `documents.yml` — this is the sanctioned way in.
