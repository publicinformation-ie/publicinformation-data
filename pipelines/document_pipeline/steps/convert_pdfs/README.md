# convert_pdfs

Converts each source PDF into page-addressed content blocks (text, tables, figures, OCR) with the document's selected layout-model converter, **Marker** by default or **Docling** where a document declares `converter: docling` in `documents.yml`. Later steps assemble published HTML from these blocks. The choice of converter, and why Marker was adopted, is recorded in the [PDF-to-HTML bake-off](../../experiments/2026-11-22-pdf-to-html-bakeoff/README.md).

The converter's built-in OCR (Marker uses Surya) is an existing exception to the [Tesseract rule](../../../../AGENTS.md#ocr-always-tesseract). Do not add further uses of it outside conversion.

This is **local compute with no paid call**, but a first run takes hours. See CLAUDE.md "Compute rule: `convert_pdfs` needs explicit permission": do not run the step over uncached documents without the user's permission for that run.

## Inputs

- `fetch_pdfs/output.json` (`--input`): the document list and each PDF's path. The PDF is the only upstream data read, and it is read twice: hashed for the cache key, and opened with PyMuPDF to read page sizes.
- `documents.yml` (via `load_documents()`): the effective converter per document (`converter_default`, overridden by a per-document `converter`), and any per-document `converter_options` that override that converter's `config.json` for that document. The selection never changes at run time.
- `config.json`: `min_free_gib` (default 20), `timeout_seconds` (default 10800, 3 h per document) and `workers` (default 1, see Concurrency).
- `converters/<name>/config.json`: the converter options. Its sha256 is part of the cache key. A document with `converter_options` is converted with a deterministic merged copy of that file; its sha256, not the committed file's, is its cache key.

No other step's output is read or modified.

## What it does

For each document (one worker per document; `--workers N` runs up to N at once, see Concurrency):

1. Computes the cache key: source sha256, converter, pinned converter version, config hash. The hash is of the committed `config.json` unless the document sets `converter_options`, in which case it is of the merged copy for that document alone.
2. If the entry exists (its `meta.json` is present), uses it. The converter is not started. `--force` does **not** bypass the cache; it only rebuilds `output.json` from it.
3. Otherwise checks free space, checks the converter environment (`common.check`), and runs `converters/<name>/worker.py` with the converter venv's interpreter as `python -I`, under the timeout.
4. Reads the worker's `blocks.json`, rescales bounding boxes into the PyMuPDF page frame that `extract_pages` uses (below), gzips it deterministically, writes `meta.json`, and renames the finished directory into place.

There is no failover. If the selected converter fails, the document gets a `ConversionFailed` error and no blocks; the other converter is never tried.

**Page frame.** Each page's `width` and `height` from the worker are compared with PyMuPDF's `page.rect`. If every page is within 2 pt in each dimension (Marker ceils the mediabox to whole points), bboxes are rescaled to the PyMuPDF frame and those sizes are stored. A larger difference (rotation or crop mismatch) is `ConversionUnpositioned` and nothing is cached.

**Peak memory.** The step records `peak_rss_bytes` per document from `os.wait4`, which returns the resource usage of exactly the reaped worker (and descendants it reaped). `getrusage(RUSAGE_CHILDREN)` is a running maximum across all children, so it cannot give a per-document figure. `ru_maxrss` is bytes on macOS and KiB on Linux; the step normalises to bytes.

## Concurrency

`--workers N` (default: `workers` in `config.json`, initially 1; must be at least 1) runs up to N worker subprocesses at once, one document each. Documents are started in sorted `doc_slug` order. Each worker keeps its own timeout, its own per-document peak RSS (`os.wait4`), its own temp directory, and the same atomic rename into the cache. There is still no failover.

- **Disk** is checked before each document starts. If free space is under `min_free_gib`, one `InsufficientDiskSpace` error is logged, no further document starts, and workers already running finish normally.
- **Version mismatch** reported by a worker (exit 3) stops further starts for that converter; workers already running finish and report.
- **A failure in one document** (error, timeout, unpositioned) never stops the others.
- **Identical PDFs** (same bytes under different slugs) share one cache entry; the second waits for the first, then is a cache hit.
- **Determinism**: records and errors are committed in sorted `doc_slug` order whatever the completion order, so `output.json` and `errors.json` do not depend on N (apart from the measured `seconds` and `peak_rss_bytes`). Cache contents are byte-identical for any N.
- **Not part of the cache key**: changing N never invalidates or rebuilds cache entries, and changing one document's `converter_options` does not invalidate any other document's entry.
- **Memory sizing**: each Marker worker peaked at 4.1 to 5.1 GB RSS in the pilot (5.9 GB on a 96-page document). Keep N x peak under about 16 GB on a 24 GB machine, so N = 2 or 3 for Marker; check `peak_rss_bytes` in `output.json` after a run. Workers also share CPU and GPU, so wall-clock gains are smaller than N.

## Store layout

The root is `$DOCUMENT_PIPELINE_STORE`, default `<repo>/.cache/document_pipeline/` (gitignored).

```
envs/<converter>/                                         pinned venvs
models/                                                   HF_HOME, TORCH_HOME, datalab, DOCLING_ARTIFACTS_PATH
conversions/<source sha256>/<converter>-<version>-<cfg8>/
    blocks.json.gz        deterministic gzip (mtime 0, no filename)
    images/               converter-native image files
    meta.json             converter, converter_version, converter_config_sha256,
                          source_sha256, page_count, seconds, peak_rss_bytes
conversions/.tmp/                                         work area; emptied at the start of each run
```

`<cfg8>` is the first 8 hex digits of the config hash. A directory containing `meta.json` is a complete entry. Entries are never overwritten; a changed PDF, converter version or config gets a new directory, and old ones can be deleted by hand.

## Setup

Create each converter environment once, without running the step: `python converters/marker/setup_env.py` (and `converters/docling/setup_env.py` if a document selects it). Add `--check` to report status only. The step never installs anything itself. Models are downloaded on first use by the worker into `models/`.

## Output

`output.json`, keyed by `doc_slug`. This is the provenance record:

```json
{
  "doc_slug": "gda-transport-strategy-2022-2042",
  "converter": "marker",
  "converter_version": "1.10.2",
  "converter_config_sha256": "<64 hex>",
  "source_sha256": "<64 hex>",
  "cache_dir": "conversions/<source sha256>/marker-1.10.2-<cfg8>",
  "page_count": 244,
  "cached": false,
  "seconds": 1234.5,
  "peak_rss_bytes": 5900000000
}
```

`cached` is true when the blocks came from the cache this run. `cache_dir` is relative to the store root. A document that failed has no record, so the next run retries it.

## Errors

Logged to `errors.json`. On a non-forced rerun, entries for skipped documents (already converted or outside `--doc`) are kept; processed documents' entries are replaced, entries for documents no longer in the input are dropped, and run-level entries are recomputed. `--force` without `--doc` starts clean. Errors are written as each document commits, so a successful conversion clears its old entry immediately; `ConverterVersionMismatch` and `InsufficientDiskSpace` are run-level (no `doc_slug`) and are not carried to the next run.

| Type | Meaning | Action |
|---|---|---|
| `ConversionFailed` | The selected converter exited non-zero, timed out, wrote no readable `blocks.json`, or its environment is missing. The message gives converter, version, exit code or `timeout`, and the last stderr line. | Read the message. If the environment is missing, run `setup_env.py`. For a timeout or memory failure, raise `timeout_seconds` or chunk by `page_range` in the worker. To switch converter for the document, set `converter:` in `documents.yml` (never automatic). |
| `ConversionUnpositioned` | A block lacks a page or bbox (worker exit 4), or a page frame differs from the PDF's by more than 2 pt. No blocks are emitted. | Inspect the named page. A rotated or cropped page may need a converter change for that document. |
| `ConverterVersionMismatch` | The installed converter differs from its pin (logged once per converter). Every document selecting that converter is skipped. | Re-run `setup_env.py` for that converter. |
| `InsufficientDiskSpace` | Free space under the store is below `min_free_gib`, at start or before a document. Nothing further is converted. | Free space or move the store (`DOCUMENT_PIPELINE_STORE`), then re-run. |

## Runtime and disk use

- First run over the corpus: about **5 hours** with `workers = 1`, re-estimated from the pilot (task 7.2, 2026-12-01: about 3 s/page on text pages and 21 s/page on image-only pages, which go through OCR, on MPS; the corpus has 4,692 pages, 173 of them nearly textless). The GPU is the bottleneck, so `--workers 2` gained only about 5% in the pilot; see design.md Open Questions for the grid. Marker peaked at 5.9 GB RSS on a 96-page document; a 284-page document is larger.
- Disk: about 0.5 to 1 GB for the conversion cache, about 2.2 GB for the two environments, about 4 to 5 GB for models. The step refuses to start with under 20 GiB free.
- Measured at setup (task 7.1, 2026-12-01, M4 / 24 GB): Marker env 1.1 GB (built in ~25 s), Docling env 1.1 GB (~13 s), uv package cache 1.0 GB (`UV_CACHE_DIR` pointed into the store), Marker models 3.2 GB in `models/datalab` (download ~6 min). No Docling models downloaded. `df -h /` free space was 29 GiB before and 29 GiB after; `~/Library/Caches/datalab` stayed at 0 bytes and `~/.cache/huggingface` and `~/.cache/torch` were never created. `/Volumes/ext` went from 985 GiB to 981 GiB free.

## Resuming

Re-run the step. Cached documents are skipped, so only documents not yet converted take time. An interrupted conversion leaves no cache entry (the worker writes into `conversions/.tmp/` and the directory is renamed into place only when complete), and leftover temp directories are deleted at the start of the next run. Use `--doc <slug>` to scope a run to one document. Run only one instance of the step per store, since each run empties `.tmp/`.

## Licences

Facts as recorded in the design (D12) and the bake-off README; none of this is legal advice.

- **Marker code licence: unresolved.** GPL-3.0-or-later per the installed 1.10.2 package metadata; Apache-2.0 per the current vendor repository README. Source: package metadata of `marker-pdf` 1.10.2 and `surya-ocr` 0.17.1, and the vendor README, read 2026-12-01.
- **Marker weights licence.** A modified AI Pubs Open Rail-M. The installed 1.10.2 metadata says free for research, personal use and startups under **$2M** funding or revenue; the current vendor text says free unless prior-year revenue exceeded **$5M** or more than $5M of funding was raised. Which text governs the 1.10.2 weights is unresolved. Source: installed metadata and vendor licence text, read 2026-12-01.
- **Open question: is published HTML "Output"?** The vendor licence has a share-alike clause on "the Output" and an attribution requirement. It does not say whether converted HTML published by this project is "Output". Source: vendor licence text, 2026-12-01.
- **Maintainer acceptance.** Marker is accepted for now on the basis that the project is non-commercial and company revenue is under EUR 2M; to be revisited if that changes. Source: maintainer decision recorded in the bake-off README, 2026-12-01.
- **Docling.** Code is MIT. The licences of its layout, table and OCR model weights for 2.151.1 have **not been checked**. Checked 2026-12-02: no document in `documents.yml` declares `converter: docling` (0 of 40) and no Docling weights have been downloaded (`$DOCUMENT_PIPELINE_STORE/models/docling` is empty), so the check is **not applicable in this change**.

**Docling weights-licence gate.** A check of the Docling weights licences (layout, table and OCR models, version 2.151.1) must pass before any document with `converter: docling` is published. It does not gate conversion runs. The gate is currently a documented precondition, not a code check: no document can select Docling without downloading its weights, and no such document exists. Implement the check in code before adding the first `converter: docling` entry.

## Rollback

To return the published library to 1.x, revert the publish commit and let Pages redeploy:

1. `git revert <publish commit>`: the single commit that changed `public/documents`, the catalog entry and the changelog together. Revert that commit, not the branch merge, which would also remove code fixes. Merge the branch with a merge commit (not squash) so it stays separate. Run `git lfs pull` first so the restored files are present.
2. Merge to `main`. The change under `public/**` deploys by itself.
3. Rebuild the web site (`publicinformation-web`), which accepts both 1.x and 2.x.

Do not run `publish_bundles` afterwards: it would publish 2.0.0 again. It reads only `assemble_html`, so it cannot regenerate 1.x Markdown bundles. `assemble_sections` is still present, but rebuilding 1.x from source also needs the old `publish_bundles` (before commit `1e5ec53c`).

The per-document `converter: docling` rollback has not been exercised.
