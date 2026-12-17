# publish_bundles

Packs each publishable document's sections and assets into a reproducible `.tar.gz` bundle, and (re)writes `public/documents/index.json` — the library manifest the web repo's seed fetches first. Final step in `document_pipeline`.

Shapes are fixed by **`pipelines/document_pipeline/document-bundle-contract.md`** §3 (`index.json`) and §4 (bundle interior). The web repo builds its content pipeline against this contract, not against this step's code.

## Reproducibility is the point

The web repo's skip-if-unchanged cache keys on `bundle_sha256` (contract §7: *"same PDF plus same overrides ⇒ same `bundle_sha256`"*). Two things would silently defeat that:

1. **A naive `tarfile.open(mode="w:gz")`** embeds the current wall-clock time in the gzip header on every run. `build_bundle_bytes()` avoids this by building the tar in memory, then wrapping it with `gzip.GzipFile(..., mtime=0, filename="")` by hand.
2. **A wall-clock timestamp inside the archive's own content.** Each document's `built_at` is therefore pinned to `fetch_pdfs`'s `fetched_at` rather than `datetime.now()` — `fetched_at` only changes when the PDF is actually re-fetched, so an unrelated rerun of `publish_bundles` alone reproduces byte-identical bundles. (`index.json`'s top-level `generated_at` is the one wall-clock timestamp in this step's output, and it is deliberately *not* inside any bundle.)

Every tar entry also gets fixed `mtime`, `uid`, `gid`, `uname`, `gname` and `mode`, and entries are written in sorted-path order.

## Input

A **three-way fan-in**, resolved by path — the shared runner passes exactly one `--input`:

| Source | Resolved via | Used for |
|---|---|---|
| `assemble_html/output.json` | `--input` (required) | Sections tree, `publishable`, `blocking_errors`, `coverage`, converter provenance, `bundle_dir` |
| `assemble_html/bundles/<slug>/` | `record.bundle_dir` | Section `.html` files and `assets/*.webp` copied into the bundle |
| `detect_structure/output.json` | sibling | `detection_method`, chapter `order` |
| `fetch_pdfs/output.json` | sibling | `title`, `url`, `public_body_id`, `publisher`, `published_date`, `source_sha256`, `built_at` (`fetched_at`), `hold`, policy fields |
| `documents.yml` | `load_documents()` | each document's curated `companions`, read directly so an edit takes effect without a forced re-fetch |
| `check_companions/output.json` | sibling | `last_checked_at`, `check_outcome` per pending companion, keyed by `(kind, landing_url)`; absent → null |
| `build_action_files/<doc_slug>/actions.json` | sibling (`ACTIONS_STEP`) | `in_annex` flags for `expected_action_count`; absent → null. The step does not exist yet (change `publish-climate-action-plan-chapter-actions`), so the count is null for every document today |

A document `assemble_html` marked `publishable: false` is skipped and listed under `index.json`'s `failed` (`reason: "not_publishable"`, the blocking error types and pages in `message`). A `hold` in `documents.yml` wins over it (`reason: "held"`). Any other per-document build failure (a missing asset, a `bundle_dir` outside `assemble_html/`) logs `PublishBundlesFailed` and skips just that document.

## Output

### `public/documents/index.json`

The library manifest, contract §3. Rewritten in full on every run from this step's *entire* accumulated `output.json` (not just documents touched this run), so `--doc` scoping keeps the other documents listed. A resumed run does not silently drop a document that has gone from `documents.yml`: it refuses with `PublishBundlesStaleResult` (see Guards). Clean up with `--force` and without `--doc`.

| Field | Source |
|---|---|
| `version` | `CONTRACT_VERSION` module constant |
| `generated_at` | Wall-clock time of this `index.json` write — not inside any bundle, so it is not part of the reproducibility guarantee |
| `documents[]` | One entry per publishable, successfully-bundled document, sorted by `doc_slug` |
| `failed[]` | `{doc_slug, reason, message, companions}` for every non-publishable or build-failed document, sorted by `doc_slug` |
| `companions` (each entry) | (3.2.0) The `meta.json` companions plus `last_checked_at` and `check_outcome`, overlaid at write time so the latest check shows even when no bundle was rebuilt. A published entry uses the companions its `meta.json` has; a failed entry (no bundle) takes them from `documents.yml`, so a held document still lists a pending annex |

### `public/documents/<doc_slug>/`

| File | Also inside the bundle? |
|---|---|
| `bundle.tar.gz` | — |
| `meta.json` | yes |
| `llms.txt` | yes |
| `full.html` | yes |
| `full.md` | yes |

### Bundle interior (contract 3.2.0 §4)

```
meta.json
llms.txt
full.html
full.md
style.css
sections/<chapter-slug>/<section-slug>.html
assets/<asset-id>.webp
```

- `meta.json` is written with sorted keys. Document-level `converter`, `converter_version`, `converter_config_sha256` come from `assemble_html`; `coverage` is `{page_count, gaps, overlaps, furniture_pages, accepted_text_loss, accepted_image_loss}`. `companions` (3.2.0) is the curated list from `documents.yml` plus `expected_action_count`, with no check results, so a check never changes `bundle_sha256`. A resumed run rebuilds any document whose companions differ from its cached `output.json` entry. Section files carry no frontmatter.
- `style.css` is the sections-only bundle stylesheet (`STYLESHEET` in `process.py`: bare element selectors from the section subset plus `h1`/`h5`/`h6` — no `body`/`a`/`code`, combinators, classes or pseudo-classes since 3.1.0), also embedded in `full.html`, followed there by the separate `FULL_PAGE_CSS` page-frame rule. The library `index.html` uses its own `INDEX_CSS` (document rules plus page chrome). Bundles carry `style.css`; loose files do not (the embedded copy makes loose `full.html` standalone).
- `full.html` is a complete standalone document (doctype, head with charset/title, the embedded bundle stylesheet and the separate frame rule) whose body is the sections concatenated: `h1` document, `h2` chapter, `h3` section title, section headings shifted down two levels (`h2`->`h4`, `h3`->`h5`, `h4`->`h6`). The wrapping happens at write time only; `full.md` is derived from the unwrapped fragment.
- `full.md` is **derived** from `full.html` by the pinned `markdownify` (`requirements.txt`; its output is part of `bundle_sha256`, so bumping it changes every bundle). ATX headings, `-` bullets, pipe tables; a `colspan=N` cell keeps its text in the first column and is padded with N-1 empty cells, `rowspan` is not expressed, a literal `|` in a cell is escaped.
- `llms.txt` links the section `.html` files and credits the converter by name and version ("Converted with Marker 1.10.2").
- `figure_count` counts distinct `f` assets only. Only assets referenced by some section's `assets` list are copied.
- `full.html`, `full.md`, `llms.txt` and `meta.json` are also written loose beside `bundle.tar.gz`.
- Tar-entry names and `doc_slug` are validated against `..` and leading `/` before use.

## Guards

The step refuses, with exit code 1 and the reasons on stderr, when carrying on could damage what is already published. There are two checks.

The input preflight runs before any document is processed and collects every problem into `errors.json`. Neither `public/documents/` nor `output.json` is touched. Fix the input (usually by rerunning the upstream step), then rerun with `--force`.

| `error_type` | Refuses when |
|---|---|
| `PublishBundlesInputMissing` | `assemble_html` output has no results, or `fetch_pdfs/output.json` or `detect_structure/output.json` is missing or has no results |
| `PublishBundlesInputMismatch` | A document in scope has no `fetch_pdfs` record; or a publishable, un-held one has no `detect_structure` record or its `bundle_dir` is not a directory |

With `--doc`, only that document is checked per record; the whole-input checks still apply. A `--doc` slug with no `assemble_html` record is refused (`PublishBundlesInputMismatch`).

The index check covers every result carried in from `output.json`, including those a resumed run would skip. It runs before any document is processed, and again before `index.json` is written. It adds each problem to `errors.json`:

| `error_type` | Refuses when |
|---|---|
| `PublishBundlesStaleResult` | A `published` or `failed` result is for a document that is no longer in the `assemble_html` output |
| `PublishBundlesIndexMismatch` | A `published` result's bundle is missing under `public_root`, or its size or sha256 differs from `bundle_bytes` / `bundle_sha256`, or the result lacks one of those fields |

A refusal by the first run of the check changes neither `public/documents/` nor `output.json`. The second run is a backstop for bundles written by this run: if it refuses, those documents have already been written (or withdrawn) and recorded in `output.json`, but `index.json` and `index.html` are not rewritten and orphaned directories are not pruned. In both cases, rerun with `--force` and without `--doc`, which rebuilds the results from scratch. `--doc` does not narrow this check.

## Notable files

- `errors.json` — truncated to `[]` at the start of every run.

  | `error_type` | Scope | Cause |
  |---|---|---|
  | `PublishBundlesFailed` | document | Missing referenced asset, or any other per-document build failure. The document is skipped and the rest of the batch still runs; not marked processed, so a later run retries it |
  | `PublishBundlesSlugChanged` | document | The candidate section slug set differs from the currently published bundle's (design D8). That document fails with reason `slug_changed`, its existing published directory is left untouched, and other documents still publish. Pass `--allow-slug-changes` only for an intentional restructure |

- `public/documents/` — generated, gitignored, local-only (not published).

## Flags

- `--doc SLUG` — scope processing to one document.
- `--force` — re-publish every document instead of skipping already-processed ones.
- `--public-root PATH` — override `public/documents/` (defaults to the repo root's, resolved from this file's location). Mainly for local testing; the shared runner never passes it.
- `--verbose` — print each document's publish outcome.
- `--allow-slug-changes` — publish documents whose section slug set changed vs the published bundle (echoed as a warning on stderr). Slugs are permanent public identifiers; the slug-set guard refuses such documents otherwise.
