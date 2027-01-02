# document_pipeline

Turns a curated list of large public-interest PDFs (transport strategies, statutory reviews, policy reports) into per-section HTML plus extracted figures, packaged as one reproducible bundle per document and published to `public/documents/`. The full data contract both this pipeline and the web repo build against is [`pipelines/document_pipeline/document-bundle-contract.md`](../../pipelines/document_pipeline/document-bundle-contract.md) — read that first for the frontmatter keys, slug rules, `index.json` shape and bundle layout; this file is about running and triaging the pipeline, not the shape of its output.

The authoritative step order is defined in [`pipeline.json`](pipeline.json). Steps run sequentially; each writes its output to `steps/<step>/output.json`.

## Step sequence

| # | Step | What it does |
|---|---|---|
| 1 | [`fetch_pdfs`](steps/fetch_pdfs/) | Downloads (or reuses a cached copy of) each document's source PDF from `documents.yml`, its only source. `documents.yml` is curated per policy; the `input_plans_<domain>.md` files (transport, climate) define the policies. |
| 2 | [`extract_pages`](steps/extract_pages/) | Extracts page-level text spans, drawings, images and tables from each PDF. |
| 3 | [`ocr_pages`](steps/ocr_pages/) | OCRs only the pages the curator lists under `ocr_pages` in `documents.yml` (full-page images with no text layer); every other page passes through untouched. |
| 4 | [`detect_structure`](steps/detect_structure/) | Detects each document's chapter/section tree — outline, numbering, font-hierarchy or flat fallback. |
| 5 | [`extract_figures`](steps/extract_figures/) | Clusters page geometry into figures, renders them to WebP, writes a contact sheet per document. |
| 6 | [`clean_text`](steps/clean_text/) | Reflows raw positioned spans into headings, paragraphs, lists and tables. |
| 7 | [`extract_actions`](steps/extract_actions/) | Classifies each document's action tables and extracts each action row plus its target date into reviewable metadata. |
| 8 | [`extract_action_status`](steps/extract_action_status/) | For each `role: report` document, reads its annex tables and turns every action row into one dated status observation (status, reported deadline, progress narrative). |
| 9 | [`fetch_status_annexes`](steps/fetch_status_annexes/) | Downloads each report's declared `status_annex` workbook (xlsx), validating the payload (zip + readable by openpyxl) rather than its content type. Always runs; annexes are a git-ignored download cache, declared by url + sha256 in `documents.yml` and verified before use. |
| 10 | [`extract_annex_status`](steps/extract_annex_status/) | Reads each annex workbook against a reviewed table of header layouts (fail-closed) and emits one status observation per row, dated from the report's `published_date`. |
| 11 | [`convert_pdfs`](steps/convert_pdfs/) | Converts each PDF into page-addressed content blocks (text, tables, figures) with the document's converter (Marker by default, Docling where declared); cached by source sha256. |
| 12 | [`detect_graphic_pages`](steps/detect_graphic_pages/) | Proposes infographic/vector-map pages from `extract_pages` geometry for curator review against `graphic_pages` in `documents.yml` (proposes only; never decides). |
| 13 | [`rasterise_graphic_pages`](steps/rasterise_graphic_pages/) | Renders each declared graphic page to one WebP with its text layer as long description. |
| 14 | [`assemble_sections`](steps/assemble_sections/) | Cuts cleaned blocks into per-section Markdown, interleaves figures, asserts page coverage. |
| 15 | [`assemble_html`](steps/assemble_html/) | Cuts converter blocks into per-section sanitised HTML, gates publication on coverage, text recall, image coverage and OCR labelling. |
| 16 | [`check_companions`](steps/check_companions/) | Always runs. Fetches the landing page of each pending companion document once and raises `CompanionLandingChanged` when its set of document links changes. Never adds a document. |
| 17 | [`build_action_files`](steps/build_action_files/) | Writes one `actions.json` per published action-source document, from the actions pipeline output: canonical reference, printed variants, text, chapter/section placement, annex membership, sector, due dates, latest status and curated lineage. Always runs; it refuses a stale `extract_actions` hash. |
| 18 | [`extract_targets_glossary`](steps/extract_targets_glossary/) | Writes curated-table `targets.json` and glossary-section `glossary.json` for published Climate Action Plan editions, plus `term-aliases.json` on the newest edition, from section HTML and the PDF text layer. Deterministic; unreadable or garbled cells stay `value: null` with `confidence: low`. |
| 19 | [`build_series_files`](steps/build_series_files/) | Writes `crosswalk.json` and `changelog.json` for a crosswalk's newer edition and `action-register.json` for the newest edition, from curated `plan_crosswalks.yml`, published data files and the actions pipeline release. Always runs; deterministic derived files, never dataset tables. |
| 20 | [`build_coverage`](steps/build_coverage/) | Writes deterministic `coverage.json` per published document (pages/sections/actions/parts/image placeholders) and derives the sorted `coverage_flags` that `publish_bundles` overlays on `index.json`. Always runs; reads curated `expected_parts`, structure, section HTML and action outputs. |
| 21 | [`publish_bundles`](steps/publish_bundles/) | Packs each publishable document into a `bundle.tar.gz` (contract 3.8.0, incl. `toc.json`, `coverage.json`, optional `actions.json`, `targets.json`, `glossary.json`, `term-aliases.json`, `crosswalk.json`, `changelog.json`, `action-register.json`, the sections-only `style.css` and document `companions`), writes the archive-only files to `pipelines/document_pipeline/bundle_assets/<doc_slug>/`, writes loose per-section Markdown and optional files, and writes `public/documents/index.json` with `coverage_flags`, `role`, `reports_on` and `status_annex_url`. |

`ocr_pages`, `detect_structure` and `extract_figures` consume `extract_pages/output.json`; `clean_text` consumes `ocr_pages/output.json`; `extract_action_status` and `assemble_sections` both consume `clean_text/output.json`; `fetch_status_annexes` is triggered by `fetch_pdfs` (it reads only `documents.yml`) and `extract_annex_status` consumes `fetch_status_annexes/output.json`. An annex is an attachment of its report: the PDF steps never see it. Their explicit fan-in dependencies are recorded in `pipeline.json` under `input_steps`; the shared runner uses those paths both for staleness checks and for the `--input` argument. Keep that mapping in sync when changing the pipeline order.

## Running it

Run these from inside `pipelines/document_pipeline/` — the runner's pipeline directory defaults to the current working directory, not the script's location, so invoking `process.py` by its repo-root-relative path while `cwd` is the repo root fails with `FileNotFoundError: pipeline.json`. (If you must run from the repo root, pass the directory explicitly: `uv run python pipelines/document_pipeline/process.py pipelines/document_pipeline --force ...`.)

```bash
cd pipelines/document_pipeline

# Full pipeline
uv run python process.py --force --stop-on-error

# One document only (documents.yml's doc_slug)
uv run python process.py --force --stop-on-error --doc gda-transport-strategy-2022-2042
```

`--doc` pairs with `--force` in practice: the shared runner's mtime-based staleness check does not know about per-document freshness, so a scoped run without `--force` may decide the whole pipeline is already up to date and skip everything.

Run the test suite with `uv run pytest pipelines/document_pipeline/tests -q`.

## Adding a document

Add an entry to [`documents.yml`](documents.yml):

```yaml
documents:
  - doc_slug: gda-transport-strategy-2022-2042   # permanent — never change once published, see below
    title: "Greater Dublin Area Transport Strategy 2022–2042"
    url: "https://www.nationaltransport.ie/wp-content/uploads/2022/01/GDA-Transport-Strategy-2022-2042.pdf"
    policy_id: greater-dublin-area-transport-strategy   # a policy in an input_plans_<domain>.md
    policy_role: primary                          # primary, action-plan or progress-report
    doc_type: strategy                            # strategy, plan, progress-report or guide
    period: {start_year: 2022, end_year: 2042}    # optional — only what the document states
    publisher: "National Transport Authority"     # optional
    public_body_id: 1570                          # optional — verify by lookup, never type from memory
    published_date: "2023-01-19"                  # optional, YYYY-MM-DD
```

Converter and graphic-page fields, shown with the top-level default (this block is validated by `tests/test_documents.py`):

<!-- converter-example -->
```yaml
converter_default: marker                         # required, top level: marker or docling
documents:
  - doc_slug: example-plan-2026
    title: "Example Plan 2026"
    url: "https://example.org/example-plan-2026.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
    doc_type: plan
    converter: docling                            # optional — overrides converter_default for this document
    graphic_pages: [12, 31]                       # optional — 1-based pages to rasterise as images
```

A document may also override individual options of its own converter's
`config.json`. The committed corpus uses this for two PDFs whose text layer is
unusable, where the only recoverable text is OCR of the page image: (This conversion OCR is the converter's own, not Tesseract; all other image OCR uses Tesseract, see [the rule](../../AGENTS.md#ocr-always-tesseract).)

```yaml
  - doc_slug: example-scanned-plan-2026
    # ... required fields ...
    converter_options:                            # optional — per-document converter config
      force_ocr: true                             # Marker: OCR every page instead of reading the text layer
```

`converter_default` is required (`marker` in the committed file); a document may override it with `converter: marker` or `converter: docling`. Any other value, or a missing default, is process-fatal. `converter_options` sets individual options from that converter's `config.json` for one document only — for example `force_ocr: true` on a PDF whose text layer is obfuscated or whose text extraction scrambles the columns. An unknown option, or one the pipeline manages (`output_format`, `page_range`), is process-fatal. The merged configuration is part of the cache key, but only for the document that sets it: every other document keeps its existing conversion. Marker documents may also set `disable_ocr: true`, which is not in `config.json`: it stops Marker re-reading text such as table cells by image recognition, for a PDF whose text layer is good but whose font is misread (for example `2024` published as `2O24`). Pages with no text layer then need `ocr_pages` and lose their content in the converter output, so do not set it on a document that has any. A document that declares `force_ocr` is treated as fully OCR'd — every page is recorded as an OCR page and exempt from the per-page `ocr_pages` declaration and the text-recall guard. There is no automatic failover: if the chosen converter fails on a document, that document fails. `graphic_pages` is opt-in: a non-empty list of unique positive page numbers, and only pages listed there are rasterised. The classifier's candidate list is a prompt for review, so confirm each page against the candidates before listing it. A page number beyond the PDF's page count is a runtime error in the rasterise step, not a validation error.

If the publisher refuses automated requests, add `supplied_file` and download the PDF by hand: see [Hand-supplied files](steps/fetch_pdfs/README.md#hand-supplied-files).

### What the document is (`doc_type`, `period`, `reported_parts`)

These are published in `index.json`, and `doc_type` sets the colour of the document on the website, so read the document before you choose.

`doc_type` (required):

- `strategy`: says what outcome is wanted and why. Any actions are few, undated, or recommendations for others.
- `plan`: sets out what will be delivered: actions, projects, networks, services or funding.
- `progress-report`: reports delivery of an earlier plan. Use it exactly when `policy_role` is `progress-report`.
- `guide`: tells practitioners how to carry out a task, whether or not it is binding.

For a mixed document, use its own statement of purpose. If progress reports report on its actions, it is a plan.

`period` is `{start_year, end_year}`: the years the document says it covers, including its printed title. Give only `end_year` when it states only an end. Leave it out when it states none; do not take it from a publication or edition year. A progress report's period is the span it reports on, not the span of its plan.

`reported_parts` (progress reports only) is `{unit, covered, total}`: which quarters or years of the plan the report covers, for example `{unit: quarter, covered: [2, 3], total: 4}`.

### Policy area

A document takes its area from its policy. When you add the first document of a policy, add one line to [`policy_areas.yml`](policy_areas.yml): `<policy_id>: <area>`. The areas are the concepts of [`reference/semantics/schemes/policy-area.yml`](../../reference/semantics/schemes/policy-area.yml); add or reword one there and run `scripts/build_semantics.py`. A policy without an area stops the run.

After changing only an area, `doc_type`, `period`, `reported_parts` or a label, refresh the index without rebuilding any bundle:

```bash
cd pipelines/document_pipeline && PYTHONPATH=".:../../src" uv run python steps/publish_bundles/process.py --index-only
```

`doc_slug` must match `^[a-z0-9]+(-[a-z0-9]+)*$` and is a permanent public identifier — once a document is published, the web repo's URLs and any external links are built from it, so it is never changed. `documents.yml` is the pipeline's only hand-authored input and is validated strictly: a malformed entry is the one condition in this pipeline that is process-fatal (see `documents.py`), because every downstream step is keyed on `doc_slug`.

**`title`, if not confirmed from the source, must be read off the actual PDF — not guessed from the URL filename.** `assets.gov.ie`-style filenames (e.g. `20250716_RSS_Phase_2_Action_Plan.pdf`) are abbreviations, not titles, and the filename date is an upload date, not necessarily the `published_date`. `WebFetch` cannot read PDF text (it only sees the raw binary and reports failure) but it does save the fetched file locally, so extract the cover page directly:

```bash
uv run python3 -c "
import fitz
doc = fitz.open('<path to the WebFetch-saved .pdf>')
print(doc.metadata)          # creationDate is a decent published_date fallback
print(doc[0].get_text())     # cover page usually has the real title + publisher
"
```

**`public_body_id`, if set, must be a real id from the Public Bodies dataset.** Look it up — don't type it from memory. Use `pipelines/foi_pipeline/steps/find_public_bodies/output.json` (`public_bodies` array, 883 entries) — it has the small integer id (e.g. `1213`) that `documents.yml` requires:

```bash
python3 -c "
import json
bodies = json.load(open('pipelines/foi_pipeline/steps/find_public_bodies/output.json'))['public_bodies']
print([b for b in bodies if b['name'] == '<publisher name>'])
"
```

Don't use `public/latest/public-bodies/public-bodies.csv` for this lookup — its `id` column is a slug URL (`https://data.publicinformation.ie/body/...`), not the integer `documents.py` validates against, so a value copied from there will fail validation. A wrong id here has caused real data-integrity bugs elsewhere in this repo (`orphan` errors in `export_status`) — the same care applies here even though `document_pipeline` doesn't share that guard.

**`role`, `reports_on`, `expected_action_count` and `expected_status_counts`** distinguish a plan from a progress report and pin down what its extraction should produce, so a regression in `extract_actions` or `extract_action_status` fails loudly instead of silently shipping a smaller number:

- `role` — `"plan"` (the default when omitted) or `"report"`. `extract_actions` only scopes to `plan` documents; `extract_action_status` only processes `report` documents.
- `reports_on` — required when `role: report`, forbidden otherwise (process-fatal violation either way, see `documents.py`). The `doc_slug` of the plan this report is reporting progress against. It must resolve to a real entry in `documents.yml` with `role: plan` — an unresolvable `reports_on` is process-fatal too.
- `expected_action_count` — optional, plan documents only. The number of action rows `extract_actions` should find; used as an invariant check, not a target to extract towards.
- `expected_status_counts` — optional, report documents only. A `{status: count}` mapping (`Complete`, `OnSchedule`, `Delayed`, `Ongoing`, `Modified`) that `extract_action_status`'s tally is expected to match exactly.

- `status_source` — optional, report documents only (rejected on a plan; the only valid value is `"annex"`). Declares that the report's machine-readable status detail is published in a companion spreadsheet, not in the PDF. `extract_action_status` then skips the report by declaration — no status record, no `UnknownReportFormat` error — while the PDF still publishes as a normal document bundle. A report *without* the marker whose layout is unrecognised still errors. The Climate Action Plan progress reports use it.

- `hold` — optional, any document. A non-empty string giving the human reason the document is deliberately withheld. `publish_bundles` lists a held document under `index.json` `failed` with `reason: "held"` and this string as `message`, writes no bundle, and removes any stale one — whether or not `assemble_sections` says it is publishable (hold wins over `not_publishable`). Keep the entry if other documents `reports_on` it; remove `hold` to publish.

- `companions` — optional, any document. A non-empty list of documents that this document refers to but that are separate documents, for example an Annex of Actions. Use it when the source says a companion exists or is coming but the publisher has not released it yet. It differs from `hold`: `hold` withholds a document **we have**, and puts it in `index.json` `failed`; `companions` describes a document **we do not have** (or have curated as its own entry), and changes nothing about whether this document publishes. A held document still lists its companions in `failed[]`. Each companion has:
  - `kind`: `annex-of-actions`, `appendix` or `other`;
  - `title`;
  - `landing_url`: the http(s) page where the publisher will release it;
  - `status`: `pending` (not released) or `published` (released and curated as its own `documents.yml` entry);
  - `doc_slug`: required when `published`, and must be another entry in this file; forbidden when `pending`;
  - `evidence`: a short quote from the source that names the companion;
  - `checked_on`: the ISO date a curator last checked `landing_url` by hand;
  - `expected_fields` (optional): the action details the companion will supply, a non-empty list of unique values from `lead`, `deadline`, `output`, `kpi`, `steps`, `stakeholders`.

  Any violation is process-fatal. A companion is not the document-level `expected_action_count`: at publish time `publish_bundles` gives each companion its own `expected_action_count`, the number of actions in the document's `actions.json` with `in_annex: true` (null when there is no `actions.json`). The `check_companions` step fetches each pending companion's `landing_url` on every run and raises `CompanionLandingChanged` when the page's set of document links changes. It never adds a document or edits this file: when the annex appears, a curator adds its own entry and changes the companion to `status: published` with that `doc_slug`, in the same edit. Parts of a document, such as a progress report's "Appendix 1" published in its status spreadsheet, are not companions. This block is validated by `tests/test_documents.py`:

<!-- companions-example -->
```yaml
documents:
  - doc_slug: example-plan-2026
    title: "Example Plan 2026"
    url: "https://example.org/example-plan-2026.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: action-plan
    companions:
      - kind: annex-of-actions
        title: "Example Plan 2026 Annex of Actions"
        landing_url: "https://example.org/publications/example-plan-2026/"
        status: pending
        evidence: "(Actions in bold appear in the Annex)"
        checked_on: 2026-12-17
        expected_fields: [lead, deadline, output, kpi]
```

- `section_titles` — optional, any document. A curated map from a node slug (as detected by `detect_structure`) to a replacement title. It wins over the detected or printed title and publishes the title with `title_source: override` in `meta.json` and `toc.json`; the slug never changes. Slugs must match the slug pattern and titles must be non-empty and not authoring-tool artefacts (for example `DRAFT 2`), or loading fails. A slug that matches no node is logged as `UnknownSectionTitleSlug` and the document still publishes. Use `override.json` for structure corrections (levels, parents, pages, drops); it can still set a title, but if both name the same slug `section_titles` wins and `ConflictingTitleOverride` is logged. This block is validated by `tests/test_documents.py`:

<!-- section-titles-example -->
```yaml
documents:
  - doc_slug: example-plan-2026
    title: "Example Plan 2026"
    url: "https://example.org/example-plan-2026.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: action-plan
    section_titles:
      260707-front-cover-v2: Cover
      draft-1: Progress report
```

- `text_alternatives`, `status_glyphs`, `infographic_subset` — optional, any document. Curated text for content that the converter publishes only as an image. Use the document's own wording and never paraphrase. `text_alternatives` is a list of `{page, caption, columns, rows, source_pages}`: a table that stands in for a diagram on `page`. Every row must have one cell per column, and an empty cell means the document does not say. `assemble_html` renders it as `<table data-page="N">` with a `<caption>` right after the page's last image, gives the first image the caption as `alt`, and turns OCR'd headings on that page into paragraphs. A page with no image, or beyond the page count, is the blocking error `TextAlternativeUnmatched`. `status_glyphs` maps a glyph name to a status word (for example `tick: Delivered`). `assemble_html` replaces a mapped glyph cell with bracketed text such as `[Delivered]`, and logs `UnmappedStatusGlyph` for a glyph with no mapping. `infographic_subset` is `{page, statement, count}` for a page that shows a subset of actions. The statement must be text that the document states. `assemble_html` renders it as a caption after the image and in the image `alt`. Do not declare it when the source does not state the subset. A curator must review each entry against the PDF. This block is validated by `tests/test_documents.py`:

<!-- text-alternatives-example -->
```yaml
documents:
  - doc_slug: example-plan-2026
    title: "Example Plan 2026"
    url: "https://example.org/example-plan-2026.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: action-plan
    text_alternatives:
      - page: 35
        caption: "Governance structure (Figure, Chapter 4)"
        columns: [Body, Role]
        rows:
          - [Government, "Sets overall policy"]
          - [Delivery Board, "Monitors progress"]
        source_pages: [34, 35, 36]
    status_glyphs:
      tick: Delivered
      cross: Delayed
    infographic_subset:
      page: 12
      statement: "24 high impact actions"
      count: 24
```

**`policy_id` and the policy inventory.** `policy_id` must resolve against the merged policy inventory: every `input_plans_<domain>.md` file in this directory (`input_plans_transport.md`, `input_plans_climate.md`) is parsed by `policies.py` and merged into one namespace, each record carrying its `domain`. A `policy_id` defined by two files is process-fatal, and `number` is row order *within its own file* — never an identifier across domains. Datasets built from the inventory filter to their own domain (`scripts/transform_transport_policies.py` publishes `domain == "transport"` only), so adding a domain does not change another domain's published dataset. Annual plans are editions of one policy: the single `climate-action-plan` policy holds the CAP23–CAP25 plan PDFs and their progress reports.

**A `primary` plan document is not an action source.** Only `policy_role: action-plan` documents are read by `extract_actions`; a `primary` plan (such as each Climate Action Plan PDF) is bundled and published as a document but skipped with "not an action plan", so it contributes nothing to the actions dataset. Declaring a document `action-plan` is a deliberate, separate curation decision.

Then run the pipeline scoped to the new doc, from inside `pipelines/document_pipeline/` (see "Running it" above for why cwd matters here):

```bash
uv run python pipelines/document_pipeline/process.py pipelines/document_pipeline --force --stop-on-error --doc <the-new-slug>
```

After it finishes, check `steps/*/errors.json` for entries tagged with the new `doc_slug` and confirm the doc appears in `public/documents/index.json` with an empty `failed` list — see the `errors.json` triage table below for which error types are informational versus which mean the document was skipped.

## Correcting a misread document

`detect_structure` sometimes gets a document's chapter/section tree wrong — a heading missed, a wrong parent, a mistitled node. Rather than hand-editing generated output, add a correction to `steps/detect_structure/override.json` (absent by default; create it when needed), keyed by `doc_slug`:

```json
{"gda-transport-strategy-2022-2042": [
  {"slug": "10-walking-accessibility-and-public-realm", "title": "10 Walking, Accessibility and Public Realm"}
]}
```

Any node field except `slug` may be set (`level`, `number`, `title`, `start_page`, `start_y`, `end_page`, `confidence`, `parent`, `order`) — the slug is the node's identity and is never itself rewritten by an override, so a retitle cannot break a published URL. Re-run `detect_structure` (and everything after it) with `--force --doc <slug>` to apply it. See [`steps/detect_structure/README.md`](steps/detect_structure/README.md) for the full override semantics, including how derived fields (`parent`, `order`, `end_page`) are recomputed around a hand-set value.

This is a *node-level* override, distinct from `IncrementalWriter`'s record-level `override_path` mechanism used elsewhere in this repo (e.g. `foi_pipeline`), which replaces whole output records rather than patching individual fields of one.

## Reading a contact sheet to tune figure thresholds

Every threshold `extract_figures` uses (cluster gap, minimum area, prose-rejection ratio, caption search band, and so on) is an empirical module-level constant in `steps/extract_figures/process.py` — see that step's README for the full table. They are carried over from the source design and are expected to need tuning against the first real document a document goes through: a 4-page fixture and a 400-page transport strategy do not share a figure-density profile.

After a run, open `steps/extract_figures/contact-sheets/<doc_slug>.html` in a browser. It shows every rendered region — figure and rasterised table — with its id, kind, page, bbox and pixel size, plus the exact threshold values the run used (printed in the sheet's header, so you always know what produced what you're looking at). Look for:

- **Missed figures** — a chart or map visible in the source PDF but absent from the sheet. Usually `MIN_AREA_FRACTION` or `MIN_DIMENSION` is too aggressive, or the region was rejected as prose (`PROSE_RATIO`/`PROSE_MIN_LINES`) because it has dense text labels.
- **Merged figures** — two unrelated graphics fused into one region. Usually `CLUSTER_GAP` is too generous.
- **Furniture captured as a figure** — a background panel or rule line in the sheet. Usually `FULL_PAGE_FRACTION` or `RULE_THICKNESS` needs tightening.
- **Missing or wrong captions** — check `CAPTION_BAND`; a caption more than that distance from its figure will not be matched, and the figure falls back to `Figure from page N` (logged as `MissingCaption`, not fatal).

Tune the constant, re-run `extract_figures --force --doc <slug>`, and reload the contact sheet — a number whose effect you can see is worth more than a number you can justify from first principles.

## `errors.json` triage

Every step writes `errors.json` with per-figure, per-page or per-document entries tagged by `error_type`; see each step's own README for its full list and which entries are merely informational (e.g. `SuspectReadingOrder`, `TableDemoted`) versus which skip a document outright. On a non-forced resumable rerun, `errors.json` keeps the previous entries of documents the run skips because they were already processed (or are outside `--doc` scope), replaces the entries of documents it processes, drops entries for documents that are not eligible this run or are no longer in its input, and recomputes run-level entries (no document in `context`); `--force` without `--doc` starts clean. The four types most likely to need a human decision are `fetch_pdfs`'s document-acquisition failures — its own module docstring calls them out as "four failure conditions", each non-fatal to the run but fatal to that one document until someone looks:

| `error_type` | Cause | Typical fix |
|---|---|---|
| `FetchFailed` | The URL in `documents.yml` returned an error, timed out, or is unreachable | Check the URL still resolves; the publisher may have moved or removed the PDF |
| `NotAPdf` | The server responded, but the payload is not a PDF (wrong `Content-Type`, or a login/redirect page) | The URL may need updating to a direct download link |
| `EncryptedPdf` | The PDF opens but is password-protected | Out of scope — this pipeline does not attempt to remove PDF passwords; find an unprotected copy or drop the document |
| `UnreadablePdf` | PyMuPDF cannot open the downloaded file at all (corrupt download, malformed PDF) | Re-download manually and compare; if the source file is genuinely broken, this document cannot be processed |

A document skipped by any of the four is **not** marked processed, so the next run retries it automatically once `documents.yml` or the source URL is fixed — no `--force` needed for that one document.

The HTML-conversion steps add these. Each step's README has the full table.

| Step | `error_type` | Blocking? | Typical fix |
|---|---|---|---|
| `convert_pdfs` | `ConversionFailed` | Yes (no blocks, retried) | Read the message; run `setup_env.py` if the environment is missing; raise `timeout_seconds` for timeouts |
| `convert_pdfs` | `ConversionUnpositioned` | Yes (nothing cached) | Inspect the named page; a rotated or cropped page may need another converter |
| `convert_pdfs` | `ConverterVersionMismatch` | Yes (converter skipped) | Re-run `setup_env.py` for that converter |
| `convert_pdfs` | `InsufficientDiskSpace` | Yes (run stops) | Free space or move `DOCUMENT_PIPELINE_STORE` |
| `detect_graphic_pages` | `GraphicPageOutOfRange` | Yes | Fix `graphic_pages` in `documents.yml` |
| `detect_graphic_pages` | `GraphicDetectionFailed` | Yes (no record) | Fix the upstream page data and re-run |
| `detect_graphic_pages` | `UndeclaredGraphicPage`, `GraphicPageNotCandidate` | No | Add or review the `graphic_pages` declaration |
| `rasterise_graphic_pages` | `SourcePdfMissing`, `GraphicPageRenderFailed`, `DocumentRasterisationFailed` | Yes (no record, retried) | Run `fetch_pdfs`; check the page against the PDF; re-fetch a bad PDF |
| `assemble_html` | `CoverageGap`, `TextLoss`, `ImageLoss`, `UndeclaredOcrPage`, `PageCountMismatch`, `ImageMissing`, `AssembleHtmlFailed` | Yes (`publishable: false`) | Review the page; `override.json` (`furniture_pages`, `accepted_text_loss`, `accepted_image_loss`) or `ocr_pages` in `documents.yml` |
| `assemble_html` | `ConversionMissing`, `StructureMissing`, `StructureUnpublishable`, `GraphicPagesUnpublishable`, `GraphicPagesMissing` | Yes (upstream; retried each run) | Fix the named upstream step |
| `assemble_html` | `BoundaryUnmatched`, `EmptySection`, `HeadingOnlySection`, `StaleFurnitureOverride`, `StaleAcceptedTextLoss`, `StaleAcceptedImageLoss`, `EmptyArtefactRemoved`, `EscapedMarkupRepaired`, `CaptionBound`, `DeclaredOcrPageNotOcred`, `OcrPageNotScanned` | No | Informational; see [`steps/assemble_html/README.md`](steps/assemble_html/README.md) |

## Measuring chapter-split accuracy

`detect_structure`'s tree is checked by `validate_split` (shape only) and `eval/compare.py` (change
only). Neither says whether the split is *right*. `steps/detect_structure/eval/score.py` scores the
detected chapters against committed hand-authored gold lists transcribed from each document's printed
table of contents, and diffs the result against a committed baseline, so a detector change is a
per-document diff rather than a guess.

```bash
cd pipelines/document_pipeline
PYTHONPATH=".:../../src" python steps/detect_structure/eval/score.py
```

Read [`steps/detect_structure/eval/gold/GUIDELINE.md`](steps/detect_structure/eval/gold/GUIDELINE.md)
before adding a gold document; the report's flags and the annotation workflow are documented in
[`steps/detect_structure/README.md`](steps/detect_structure/README.md#accuracy-evaluation-gold-chapters).
The report is read-only and offline, and is not part of CI: run it before and after changing
detection.

## Common files in each step directory

| File | Purpose |
|---|---|
| `process.py` | Entry point for the step |
| `output.json` | Step output, consumed downstream (gitignored) |
| `errors.json` | Per-figure/page/document errors — informational or actionable, see each step's README (gitignored) |
| `pipeline-status.json` | Execution metadata written by the process script (gitignored) |
| `override.json` | Hand-authored corrections that are never overwritten by automation (only `detect_structure` uses this today) |

See the parent [`AGENTS.md`](../../AGENTS.md) for repository-wide conventions, the Dataset Version Bumps process, and where `document_pipeline` fits alongside the other pipelines in this repo.

## Learnings from adding a corpus (Climate Action Plan, 2026-11)

- **Scoped publishes are destructive.** A `--doc` run of `publish_bundles` deletes every other document's bundle and its `pipelines/document_pipeline/bundle_assets/<slug>/` folder, and rewrites `index.json`. Use scoped runs only to experiment, then `git checkout -- public/documents pipelines/document_pipeline/bundle_assets && git clean -fdq public/documents pipelines/document_pipeline/bundle_assets && rm -f public/documents/*/bundle.tar.gz` and run `uv run python scripts/build_document_bundles.py` to rebuild the gitignored archives. For the real publish run the full pipeline; a scoped run still replaces `steps/*/errors.json` entries for the document it processes (other documents' entries are kept), so snapshot it between scoped runs.
- **Published bundles can lag the code.** Bundles are only rebuilt on a publish, so a full run after pipeline commits (e.g. TOC-name detection, text repair) changes *existing* documents too. When adding documents, don't let that ride along: restore the existing bundle dirs from git and splice the old `index.json` entries (rebuild `index.html` with `publish_bundles.build_index_html`). Republish stale documents in their own reviewed commit.
- **Publishing a few documents without a full run.** Build each with a scoped run and copy out its `public/documents/<slug>/` dir, its `pipelines/document_pipeline/bundle_assets/<slug>/` dir and its `index.json` entry, then restore both roots with the restore command repeated for each root:

  ```bash
  git checkout -- public/documents && git clean -fdq public/documents
  git checkout -- pipelines/document_pipeline/bundle_assets && git clean -fdq pipelines/document_pipeline/bundle_assets
  rm -f public/documents/*/bundle.tar.gz
  ```

  Remove the restored `public/documents/<slug>/` and `pipelines/document_pipeline/bundle_assets/<slug>/` target folders in both roots before copying the new ones back, because leftovers make `scripts/build_document_bundles.py` fail. Then copy both dirs back and insert the entries into HEAD's `index.json` (sorted by slug, removed from `failed`) and rebuild `index.html`. Never keep the scoped run's own `index.json`: it lists only documents in the step's accumulated `output.json` and can drop entries such as `held` ones. `bundle_assets/<slug>/` must be restored or copied together with `public/documents/<slug>/`; the archives themselves are no longer committed (rebuild them with `uv run python scripts/build_document_bundles.py`, which fails unless they match `index.json`). `index.json` and the files under `bundle_assets/` are Git LFS files; compare their content, not the pointer diff.
- **Image-only pages** (coverage gap on a full-page raster) are fixed by listing them under `ocr_pages` in `documents.yml` so the `ocr_pages` step reads them, never by marking them furniture. Check the gap list against the PDF: a scanned page that carries a printed page number is not a gap page but still needs listing.
- **Withholding a document** is done with `hold: "<reason>"` in `documents.yml`, not a coverage gap (a gap is fragile: a well-meaning furniture fix silently publishes it). It lands under `index.json` `failed` with `reason: "held"`. Keep the entry if other documents `reports_on` it.
- **Furniture overrides are for blank or running-header-only pages only.** Before adding a gap page to `assemble_sections/override.json`, OCR it (tesseract is available). Full-page raster pages with real content must not be marked furniture; list such pages under `ocr_pages` in `documents.yml` instead so the `ocr_pages` step reads them (see `steps/ocr_pages/README.md`).
- **Policies are multi-domain.** `input_plans_<domain>.md` files each define a domain; `load_policies()` merges them, records carry `domain`, and the transport dataset filters on `DOMAIN = "transport"`. New corpus = new `input_plans_*.md` plus a policy per plan family.
- **`status_source: annex`** on a report in `documents.yml` makes `extract_action_status` skip it (status lives in companion spreadsheets); it still bundles. Plans use `policy_role: primary` so no action records are extracted.
- **Dating:** `published_date` only from a source that agrees with the cover (listing page, or PDF creation date matching the cover month); otherwise omit it.
- **Utilities:** `orphans.py` needs `PYTHONPATH=../../src` and a command (`manifest`/`apply`); curl to gov.ie is 403 (use a fetch tool), `assets.gov.ie` PDFs download with a browser User-Agent.
- **Worktrees** don't carry gitignored pipeline state or untracked OpenSpec dirs; copy the change dir in. Pushing a fast-forward `HEAD:main` from a worktree publishes without touching a dirty main checkout.
