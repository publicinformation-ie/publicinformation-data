# Document Bundle Contract — publicinformation-data ↔ publicinformation-web

**Date:** 2026-08-10
**Status:** Authoritative. Both repos plan against this file. Current contract
version: **3.9.0** (2026-12-23). Earlier versions are in section 8.
**Producer:** `publicinformation-data`, `pipelines/document_pipeline/steps/publish_bundles/`
**Consumer:** `publicinformation-web`, a new `scripts/seed/documents.ts` stage

---

## 1. What this is

`publicinformation-data` gains a new pipeline that turns a large public-interest
PDF (transport strategies, statutory reviews, policy reports) into per-section
HTML plus extracted figures. `publicinformation-web` renders that HTML as a
browsable static site with one crawlable URL per section. Since 2.0.0 the section
format is a fixed, sanitised HTML subset (section 4); 1.x bundles carried
Markdown. A derived `full.md` is still published for LLMs and crawlers.

This document is the only thing the two sides need to agree on. Everything
upstream of the bundle is the data repo's business; everything downstream of
unpacking is the web repo's business.

**Derived from:** `../pdf2site/docs/superpowers/specs/2026-08-10-pdf2site-design.md`
(the original single-repo design), split across the two existing repos.

---

## 2. Transport

Bundles are published to `data.publicinformation.ie` from `public/` by the
Bunny deploy workflow (`.github/workflows/deploy-bunny.yml`, triggered by every push
to `main` and by manual dispatch). This is the same channel the CSV datasets already use, so the web repo's seed
pipeline reaches documents exactly the way it reaches `foi-disclosures`.

```
https://data.publicinformation.ie/documents/index.json
https://data.publicinformation.ie/documents/<doc-slug>/meta.json
https://data.publicinformation.ie/documents/<doc-slug>/bundle.tar.gz
https://data.publicinformation.ie/documents/<doc-slug>/llms.txt
https://data.publicinformation.ie/documents/<doc-slug>/full.md
https://data.publicinformation.ie/documents/<doc-slug>/full.html
https://data.publicinformation.ie/documents/<doc-slug>/toc.json
https://data.publicinformation.ie/documents/<doc-slug>/actions.json
https://data.publicinformation.ie/documents/<doc-slug>/coverage.json
https://data.publicinformation.ie/documents/<doc-slug>/targets.json
https://data.publicinformation.ie/documents/<doc-slug>/glossary.json
https://data.publicinformation.ie/documents/<doc-slug>/term-aliases.json
https://data.publicinformation.ie/documents/<doc-slug>/crosswalk.json
https://data.publicinformation.ie/documents/<doc-slug>/changelog.json
https://data.publicinformation.ie/documents/<doc-slug>/action-register.json
https://data.publicinformation.ie/documents/<doc-slug>/sections/<chapter-slug>/<section-slug>.md
```

`bundle.tar.gz` is a gzipped tar carrying all of a document's HTML sections and
images. One archive per document, rather than thousands of loose files, because:

- Static hosting serves no LFS content, and committing a 400-page
  document as ~1,100 individual objects under `public/` is hostile to both
  the repository and the build. (Originally decided for the previous host;
  the reasoning still holds.)
- The web build fetches one object per document instead of one per asset.
- `bundle_sha256` in `index.json` gives the seed a cheap skip-if-unchanged check.

`llms.txt`, `full.md`, `full.html`, `toc.json`, `coverage.json` and the optional
files (`actions.json`, `targets.json`, `glossary.json`, `term-aliases.json`,
`crosswalk.json`, `changelog.json`, `action-register.json`) are
published **both** inside the bundle and as loose files at the URLs above, so an
LLM or crawler can fetch them without unpacking. An optional file exists only
when the document qualifies for it (section 4); otherwise the loose URL returns
not found. `coverage.json` is published for every document from 3.7.0; a bundle
built before 3.7.0 lacks it and consumers treat it as no coverage published. `crosswalk.json`, `changelog.json` and `action-register.json` are published from 3.8.0 on the applicable newer/newest Plan edition; a missing file means the publish is older or the document is not a crosswalk's `to_doc`. The `full.md` URL is unchanged from 1.x. Per-section
Markdown (`.md`) is published **loose only** at the path named by the section's
`md_file` (`sections/<chapter-slug>/<section-slug>.md`); it is never inside the
bundle.

---

## 3. `index.json` — the library manifest

Fetched first by the web seed. Always valid JSON, even when individual documents
fail to build.

```json
{
  "version": "3.9.0",
  "generated_at": "2026-08-10T09:14:22Z",
  "documents": [
    {
      "doc_slug": "gda-transport-strategy-2022-2042",
      "title": "Greater Dublin Area Transport Strategy 2022–2042",
      "publisher": "National Transport Authority",
      "public_body_id": 1486,
      "source_url": "https://www.nationaltransport.ie/.../gda-strategy.pdf",
      "published_date": "2023-01-19",
      "page_count": 412,
      "chapter_count": 14,
      "section_count": 187,
      "figure_count": 96,
      "detection_method": "outline",
      "bundle": "gda-transport-strategy-2022-2042/bundle.tar.gz",
      "bundle_sha256": "e3b0c44298fc1c149afbf4c8996fb924...",
      "bundle_bytes": 18234112,
      "source_sha256": "a1d0c6e83f027327d8461063f4ac58a6",
      "built_at": "2026-08-10T09:12:07Z",
      "policy_id": "greater-dublin-area-transport-strategy",
      "policy_role": "primary",
      "role": null,
      "reports_on": null,
      "status_annex_url": null,
      "policy_area": "transport-strategy-and-funding",
      "doc_type": "strategy",
      "period": { "start_year": 2022, "end_year": 2042 },
      "reported_parts": null,
      "coverage_flags": [],
      "companions": [
        {
          "kind": "annex-of-actions",
          "title": "Greater Dublin Area Transport Strategy Annex of Actions",
          "landing_url": "https://www.nationaltransport.ie/.../gda-strategy/",
          "status": "pending",
          "doc_slug": null,
          "evidence": "(Actions in bold appear in the Annex)",
          "checked_on": "2026-12-17",
          "expected_fields": ["lead", "deadline", "output", "kpi"],
          "expected_action_count": null,
          "last_checked_at": "2026-12-17T09:00:00+00:00",
          "check_outcome": "unreachable"
        }
      ]
    }
  ],
  "failed": [
    {
      "doc_slug": "some-scanned-report",
      "reason": "no_text_layer",
      "message": "Document appears to be scanned and has no listed ocr_pages.",
      "coverage_flags": [],
      "companions": []
    }
  ],
  "policy_areas": [
    {
      "notation": "transport-strategy-and-funding",
      "label": "Transport strategy and funding",
      "uri": "https://data.publicinformation.ie/ns/policy-area#transport-strategy-and-funding",
      "cofog": [
        { "notation": "04.5", "label": "Transport", "uri": "https://data.publicinformation.ie/ns/cofog#04.5" }
      ]
    }
  ]
}
```

**Field notes**

| Field | Guarantee |
|---|---|
| `doc_slug` | Stable forever. Matches `^[a-z0-9]+(-[a-z0-9]+)*$`. Primary key. |
| `public_body_id` | Nullable. When set, it is a real id from the `public-bodies` dataset, so a document page can link to `/bodies/<slug>`. |
| `published_date` | Nullable ISO-8601 date. Publication date of the source document, not of the build. |
| `figure_count` | Counts `f` assets (figures) only. Rasterised graphic pages (`g`) and table images (`t`) are not figures and are not counted. |
| `detection_method` | One of `outline`, `toc`, `numbering`, `font`, `flat`. `flat` means low-confidence structure — the web side may want to badge it. |
| `bundle_sha256` | sha256 of the `.tar.gz` bytes. Changes iff content changed. |
| `source_sha256` | sha256 of the original PDF. Lets the site prove provenance. |
| `policy_id` | Optional, nullable string. Slug of the policy this document belongs to in the `transport-policies` dataset. |
| `policy_role` | Optional, nullable. One of `primary`, `action-plan`, `progress-report`: the document's capacity within its policy. |
| `role` | (3.8.0) Nullable. The curated series role, `plan` or `report`; null when the curated entry states no role. Copied from `documents.yml`; never inferred. |
| `reports_on` | (3.8.0) Nullable. On a report, a list of doc slugs of the Plans/annexes it reports on in curated order; a single curated slug is published as a one-item list. Null on a plan or when not declared. A listed held plan is still named here and is found in `failed[]`. |
| `status_annex_url` | (3.8.0) Nullable. The declared `status_annex` URL (the companion XLSX) of a progress report, or null when it has none. |
| `policy_area` | (3.9.0) On `documents[]` only. Notation of the area of the document's policy; join it to `policy_areas`. Never infer it from the label. |
| `doc_type` | (3.9.0) On `documents[]` only. One of `strategy` (says what outcome is wanted and why), `plan` (sets out what will be delivered), `progress-report` (reports delivery of an earlier plan; exactly the documents with `policy_role` `progress-report`) or `guide` (tells practitioners how to carry out a task). Unlike `policy_role` and `role`, it says what the document is. A new type is a minor version. |
| `period` | (3.9.0) On `documents[]` only. Nullable `{start_year, end_year}`: the years the document itself says it covers. `start_year` is null when only an end is stated. Never taken from a publication or edition year. A progress report's period is the span it reports on, not the span of its plan. |
| `reported_parts` | (3.9.0) On `documents[]` only. Nullable `{unit, covered, total}`: which quarters or years of its plan a progress report covers. `unit` is `quarter` or `year`, `covered` is an ascending list of part numbers from 1 to `total`. A part may be incomplete: year 4 of the Sustainable Mobility Policy action plan is nine months. |
| `policy_areas` | (3.9.0) Top level. One entry for each area used by a published document, ordered by `notation`: `notation`, `label`, `uri` and `cofog`, each COFOG 1999 code with its `notation`, official `label` and `uri`. The classification fields are in `index.json` only, never in `meta.json`, so changing them changes no `bundle_sha256`. Labels may be reworded at any time; the notation never changes. |
| `coverage_flags` | (3.7.0) Present on every `documents[]` and `failed[]` entry, sorted, possibly empty. Short codes derived from `coverage.json`: `actions_missing`, `image_placeholders`, `pages_gap`, `part_absent_in_source`, `part_missing`, `part_unverified`, `sections_missing` (§4 `coverage.json`). A failed entry or a document with no coverage result has `[]`. The index is overlaid from the latest coverage result even when the bundle was not rebuilt. |
| `companions` | (3.2.0) Present on every `documents[]` and `failed[]` entry, possibly empty. Documents that this document refers to but that are separate documents, such as an Annex of Actions its publisher has not released yet. Each object has the `meta.json` companion fields (§4) plus `last_checked_at` and `check_outcome`. A held document still lists its companions in `failed[]`. |
| companion `last_checked_at` | (3.2.0) Nullable ISO-8601 timestamp of the data side's latest automated check of `landing_url`, successful or not. Null when the companion was never checked or is `published`. Changes on most runs; it is **only** in `index.json`, never in `meta.json`, so it never changes `bundle_sha256`. |
| companion `check_outcome` | (3.2.0) Nullable. `unchanged` (the page's set of document links is as last seen), `changed` (it differs; a maintainer is alerted and will curate), `unreachable` (the check failed, for example HTTP 403; the curated `checked_on` still dates the last human check), or null when never checked or `published`. A check never changes `status`. |
| `failed` | Present but possibly empty. A document that fails is **omitted from `documents`**, never half-published. |

The web seed must treat `documents` as the complete library for that build: a
document that disappears from `index.json` should disappear from the site.

---

## 4. Bundle interior

```
meta.json
toc.json
actions.json        (only when the document prints actions)
coverage.json       (every published document from 3.7.0)
targets.json        (only when the document has extracted target rows)
glossary.json       (only when the document has a glossary section)
term-aliases.json   (newest Plan edition only)
crosswalk.json      (a crosswalk's newer Plan edition only, from 3.8.0)
changelog.json      (a crosswalk's newer Plan edition only, from 3.8.0)
action-register.json (the newest Plan edition only, from 3.8.0)
llms.txt
full.html
full.md
style.css
sections/<chapter-slug>/<section-slug>.html
assets/<asset-id>.webp
```

A bundle contains these files and nothing else. `coverage.json` is present on
every document published from 3.7.0; older bundles may lack it, which means no
coverage was published and is never an error. The conditional files
(`actions.json`, `targets.json`, `glossary.json`, `term-aliases.json`,
`crosswalk.json`, `changelog.json`, `action-register.json`) are optional
members; a missing optional file means "none published" and is never an error. In particular a 3.x bundle has
**no** `sections/**/*.md`; every section file listed in `meta.json` ends in
`.html` and exists in the bundle, and `style.css` exists at the bundle root.
Per-section Markdown is published loose beside the bundle only (section §2 and
`md_file` in §4 `meta.json`).

- `style.css` is the standard stylesheet for document HTML: one deterministic
  file giving every element of the section subset a consistent default
  presentation (spacing, table borders/margins, figure sizing). Since 3.1.0
  it is **sections-only**: every selector is a bare element name from the
  section subset (plus `h1`, `h5`, `h6` for `full.html`'s shifted hierarchy) —
  no `body`, `a` or `code` rules, no combinators, classes or pseudo-classes,
  because section fragments carry no classes and consumers scope these rules
  under their own container. The same rules are embedded in `full.html`,
  followed there by a separate page-frame `body` rule that is **not** in
  `style.css` (standalone-page chrome only). It is published inside the
  bundle only (not loose); loose `full.html` is standalone via the embedded
  copy.

- Paths inside the tar are **relative, with no leading `./` and no parent
  traversal**. The consumer must still reject any entry containing `..` or an
  absolute path before extraction (untrusted-archive hygiene).
- `<asset-id>` matches `^p\d{3,4}-[ftg]\d{2}$` — page number, then a kind letter,
  then a two-digit counter: `f` for a figure, `t` for a rasterised complex table
  image, `g` for a rasterised graphic page (`p012-g01`). Unique within a document.
- Every file is UTF-8 except the WebP assets.

### `meta.json`

The per-document record from `index.json`, plus the navigation tree. This is what
the web side builds chapter and document index pages from — it should never need
to glob the `sections/` directory to discover structure. Section files carry no
frontmatter and no title element, so `meta.json` is the only place a section's
title, order and pages live.

```json
{
  "doc_slug": "gda-transport-strategy-2022-2042",
  "title": "Greater Dublin Area Transport Strategy 2022–2042",
  "publisher": "National Transport Authority",
  "public_body_id": 1486,
  "source_url": "https://www.nationaltransport.ie/.../gda-strategy.pdf",
  "published_date": "2023-01-19",
  "page_count": 412,
  "detection_method": "outline",
  "source_sha256": "a1d0c6e83f027327d8461063f4ac58a6",
  "built_at": "2026-12-01T09:12:07Z",
  "converter": "marker",
  "converter_version": "1.10.2",
  "converter_config_sha256": "9f2c1a7e5b0d4c36...",
  "chapters": [
    {
      "slug": "10-walking-accessibility-and-public-realm",
      "title": "10 Walking, Accessibility and Public Realm",
      "title_source": "source",
      "title_confidence": "high",
      "order": 1000,
      "number": "10",
      "source_pages": [94, 118],
      "word_count": 812,
      "table_word_count": 120,
      "sections": [
        {
          "slug": "10-1-introduction",
          "title": "10.1 Introduction",
          "title_source": "source",
          "title_confidence": "high",
          "order": 1001,
          "file": "sections/10-walking-accessibility-and-public-realm/10-1-introduction.html",
          "md_file": "sections/10-walking-accessibility-and-public-realm/10-1-introduction.md",
          "source_pages": [94, 96],
          "word_count": 812,
          "table_word_count": 120,
          "assets": ["p094-f01.webp"],
          "ocr_pages": [95]
        }
      ]
    }
  ],
  "coverage": {
    "page_count": 412,
    "gaps": [],
    "overlaps": [],
    "furniture_pages": [],
    "accepted_text_loss": [],
    "accepted_image_loss": []
  },
  "companions": [
    {
      "kind": "annex-of-actions",
      "title": "Greater Dublin Area Transport Strategy Annex of Actions",
      "landing_url": "https://www.nationaltransport.ie/.../gda-strategy/",
      "status": "pending",
      "doc_slug": null,
      "evidence": "(Actions in bold appear in the Annex)",
      "checked_on": "2026-12-17",
      "expected_fields": ["lead", "deadline", "output", "kpi"],
      "expected_action_count": null
    }
  ]
}
```

`order` is `chapter_number * 100 + section_number`, giving a stable integer sort
across the whole document without parsing slugs. Chapters use `* 100 + 0`.

**New or changed in 2.0.0**

| Field | Meaning |
|---|---|
| `converter`, `converter_version`, `converter_config_sha256` | Document level. Which PDF-to-HTML converter produced the content (`marker`; `docling` is a per-document alternative), its version, and the sha256 of its configuration. Published as provenance; the web side shows or ignores them. |
| section `file` | Now ends in `.html`. |
| section `assets` | Unchanged 1.x form: asset **file names including the extension**, `<asset-id>.webp` (`p094-f01.webp`), never bare ids. Every asset a section references appears here; the `<asset-id>` is the name without `.webp`. |
| section `ocr_pages` | Present only when any of the section's pages were machine-read (OCR). Sorted 1-based page numbers. Omitted otherwise. |
| `coverage.furniture_pages` | Pages whose only converter blocks were running headers or footers, listed by the assembly override as furniture. |
| `coverage.accepted_text_loss` | Pages that failed the text recall guard, were reviewed, and were accepted by a curator in the assembly override. Empty for most documents. |
| `coverage.accepted_image_loss` | (3.0.0) Pages whose embedded/vector figure content failed the image-coverage guard, were reviewed, and were accepted by a curator in the assembly override (`{page, reason, xrefs, vector}`). Empty for most documents. |

Unchanged from 1.x: `slug`, `title`, `order`, `source_pages`, `word_count`, the
`chapters` tree and `coverage.page_count`/`gaps`/`overlaps`.

**New in 3.3.0**

| Field | Meaning |
|---|---|
| chapter `number` | Nullable string. The printed chapter number from the document's printed contents list (`"10"`), not its positional index (`order`). Null when the source prints none. |
| chapter/section `title_source` | `source` (tree or printed contents), `derived` (first non-artefact heading, page label, or the fixed `Front Matter` label) or `override` (curated `section_titles` in `documents.yml`, or an `override.json` title). |
| chapter/section `title_confidence` | `high` for `source`/`override` titles, the fixed front-matter label, and structured documents; `low` for derived titles and for dominant unstructured nodes (a section holding 90% or more of the document's words, or such a chapter with fewer than two `source`/`override` sections). |
| section `table_word_count` | Words inside `<table>` elements of the section's HTML (a subset of `word_count`). Chapter `table_word_count` is the sum of its sections. |
| section `md_file` | Relative path of the loose per-section Markdown, `sections/<chapter-slug>/<section-slug>.md`. |
| chapter `word_count` | The sum of its sections' `word_count`. |

**Word counts.** `word_count` is the number of visible words in the section body,
tables included. Every HTML tag boundary is a word separator, so
`<th>Action<br>Number</th><th>Actions</th>` yields `Action`, `Number`, `Actions`
(three words), not one joined token. `table_word_count` counts the words inside
`<table>` elements. `full.md` adds its own headings, page labels and Markdown
syntax, so its split differs. Values may change when the tokenisation was fixed
(changed in 3.3.0); the definition is the contract.

### `toc.json`

The compact per-document table of contents, built from `meta.json` so the two
cannot disagree, and published both inside the bundle and loose. Keys are fixed
and there are no timestamps, so builds are reproducible. It carries no assets.

```json
{
  "doc_slug": "gda-transport-strategy-2022-2042",
  "title": "Greater Dublin Area Transport Strategy 2022–2042",
  "page_count": 412,
  "contract_version": "3.8.0",
  "printed_contents": [
    {"title": "Foreword", "number": null, "level": 1, "source_page": 8},
    {"title": "The Critical Nature of the Challenge", "number": "1", "level": 1, "source_page": 23}
  ],
  "chapters": [
    {
      "slug": "10-walking-accessibility-and-public-realm",
      "title": "10 Walking, Accessibility and Public Realm",
      "title_source": "source",
      "title_confidence": "high",
      "number": "10",
      "source_pages": [94, 118],
      "word_count": 812,
      "table_word_count": 120,
      "action_count": 0,
      "action_count_by_theme": {},
      "sections": [
        {
          "slug": "10-1-introduction",
          "title": "10.1 Introduction",
          "title_source": "source",
          "title_confidence": "high",
          "source_pages": [94, 96],
          "word_count": 812,
          "table_word_count": 120,
          "action_count": 0,
          "action_count_by_theme": {},
          "md_file": "sections/10-walking-accessibility-and-public-realm/10-1-introduction.md"
        }
      ]
    }
  ]
}
```

| Field | Guarantee |
|---|---|
| `doc_slug`, `title`, `page_count` | Same as `meta.json` and `index.json`. |
| `contract_version` | The contract version at publish time (`3.8.0`). |
| `printed_contents` | The parsed printed contents list, in printed order: `title`, `number` (printed heading number or null), `level` (1-based printed level) and `source_page` (printed page number, roman or null when none). Empty when the document prints no parseable contents list. |
| chapter/section `slug`, `title`, `title_source`, `title_confidence`, `source_pages`, `word_count`, `table_word_count`, `md_file` | Equal to the same field in `meta.json`, in the same order. Chapters add `number`; sections add `md_file`; chapters also nest `sections`. |
| chapter and section `action_count`, `action_count_by_theme` | Null when the document has no `actions.json`. When it does, the section count is the number of rows whose `chapter_slug`/`section_slug` name it, and `action_count_by_theme` maps sector code (from `cap-sectors`) to count for the same rows (null sectors are not themed). A chapter sums its sections; rows with null slugs count in no chapter. |
| chapter `source_pages` | Span of its first section's first page to its last section's last page, with sections in source page order. |

**New in 3.2.0**

| Field | Meaning |
|---|---|
| `companions` | Document level, possibly empty. Present in every bundle built at 3.2.0 or later; a bundle built earlier and not rebuilt since lacks the key, which means the same as an empty list (`index.json` always carries the list). The curated list of separate documents this document refers to. These fields change only when a curator edits the registry, so they never make a bundle change on their own. Check results (`last_checked_at`, `check_outcome`) are in `index.json` only. |
| companion `kind` | `annex-of-actions`, `appendix` or `other`. |
| companion `title`, `landing_url` | The companion's title, and the http(s) page where its publisher has released it or will release it. |
| companion `status` | `pending`: the publisher has not released it (or the data side has not curated it yet). `published`: it is curated as its own document. |
| companion `doc_slug` | The companion's own `doc_slug` when `published`; null when `pending`. |
| companion `evidence` | A short quote from the source that names the companion. |
| companion `checked_on` | ISO-8601 date a curator last checked `landing_url` by hand. |
| companion `expected_fields` | The action details the companion is expected to supply, from `lead`, `deadline`, `output`, `kpi`, `steps`, `stakeholders`, in curated order. Empty when not declared. The consumer turns the codes into words. |
| companion `expected_action_count` | Nullable integer. For an `annex-of-actions` companion, the number of this document's actions recorded as appearing in the annex (`in_annex: true` in the document's `actions.json`). Null when the document has no `actions.json`, and for other kinds, whose membership no action records. Null means unknown, not zero. |

### `actions.json`

Published only for a document that is the source of at least one action, or that
prints rows joined to another document's actions. It sits at the root of the
bundle and loose beside it, with identical bytes. A progress report, a held
document and a document that prints no actions have no `actions.json`: a missing
file means the document has no actions, not that its actions are unknown. Rows are in source page
order, then printed order. Keys are in the order shown and the file uses a
two-space indent, so two builds give the same bytes. The example below is
illustrative.

```json
{
  "doc_slug": "climate-action-plan-2025",
  "contract_version": "3.8.0",
  "actions": [
    {
      "id": "AG/25/6",
      "id_printed": "AG/25/6",
      "id_variants": [],
      "action_id": "climate-action-plan-2025#AG/25/6",
      "text": "Publish the national agri-food research strategy.",
      "lead_body": null,
      "support": null,
      "timeline": null,
      "chapter_slug": "chapter-15-agriculture",
      "section_slug": "overview",
      "source_page": 122,
      "in_annex": false,
      "in_annex_source": "annex-document",
      "sector": "agriculture",
      "original_due": null,
      "stated_due": null,
      "due_raw": null,
      "recurring": false,
      "status": null,
      "status_as_of": null,
      "status_source_doc": null,
      "replaces": []
    }
  ]
}
```

| Field | Guarantee |
|---|---|
| `doc_slug`, `contract_version` | The document and the contract version at publish time. |
| `id` | The canonical reference. Flags (`(TF)`, `TF`, `(NR)`, `*`, `**`) and spaces are removed. A plain number such as `12` is an ordinal. |
| `id_printed` | The reference as the source printed it, flags included. |
| `id_variants` | Every distinct printed spelling of the reference across the corpus when more than one appears. Otherwise an empty list. |
| `action_id` | The dataset identity, `<plan_slug>#<id>`. A joined row carries the annex action's `action_id`. |
| `text` | The cleaned action text as this document prints it. |
| `lead_body`, `support`, `timeline` | The source table's columns. Null when the table prints no such column or the cell is empty. Never an empty string. A joined row takes them from the annex action. |
| `chapter_slug`, `section_slug` | The one section of this bundle that holds `source_page`. When two sections hold the page, the one whose text prints the reference. Both are null when that still leaves zero or several sections. |
| `source_page` | The PDF page that prints the row. |
| `in_annex`, `in_annex_source` | Annex membership, true, false or null, and its source: `annex-document`, `bold-marker` or `not-applicable`. |
| `sector` | A code from the `cap-sectors` vocabulary, or null. |
| `original_due` | `{start, end, precision}` of the due date the plan prints, normalised, or null. `precision` is `quarter`, `year`, `range`, `month`, `day`, `annual` or `ongoing`. |
| `due_raw` | The due date cell as printed, or null. |
| `stated_due` | `{start, end, precision}` of a later date that a progress report, or a legacy annex reprint, states for the action, only when it differs from `original_due`. Otherwise null. |
| `recurring` | True for a repeating schedule such as `Annual` or `Q2 and Q4 Annually`. |
| `status`, `status_as_of`, `status_source_doc` | The latest status observation: the status term, its as-of date and the report that holds it. Null when there is none. |
| `replaces` | The `action_id` of every action with a curated lineage edge to this one, sorted. Reference-family and structure-family edges never appear. Empty when none. |

A **joined row** is a plan row whose reference the plan's annex already
publishes. The plan lists it with the annex's `action_id`, the plan's own
printed text, chapter, section and page, and the annex action's lead body,
support and timeline. It does not create a second dataset action.

Every `action_id` is an action in the dataset release published in the same run.
Publication stops when it is not. For a row that is not joined, `text`, `in_annex`,
`in_annex_source`, `chapter_slug`, `section_slug`, `sector`, `original_due` and
`recurring` equal the dataset values.

### `coverage.json`

Published for every document at the bundle root and loose beside it, with
identical bytes. A missing file in a pre-3.7.0 bundle means no coverage was
published, not an error. It compares what the source says it contains with what
was extracted; nothing is guessed and there are no timestamps, so two builds
give the same bytes.

```json
{
  "doc_slug": "climate-action-plan-2025-q4-progress-report",
  "contract_version": "3.8.0",
  "pages": {"expected": 24, "extracted": 24},
  "sections": {"printed_toc": 8, "extracted": 8},
  "actions": {"expected": null, "extracted": 0, "missing_ids": []},
  "parts": [
    {
      "label": "Appendix 1",
      "status": "absent-in-source",
      "evidence": "Information on each reportable action from the CAP25 Annex of Actions is contained at Appendix 1."
    }
  ],
  "image_placeholders": 0
}
```

| Field | Guarantee |
|---|---|
| `doc_slug`, `contract_version` | The document and the contract version at publish time (`3.8.0`). |
| `pages.expected` | The document's source `page_count` from `meta.json`. |
| `pages.extracted` | Number of distinct pages in the union of every section's `source_pages` range. A lower value is a `pages_gap`. |
| `sections.printed_toc` | Number of level-1 entries in `toc.json` `printed_contents`, or null when the document has no parsed printed contents. |
| `sections.extracted` | Number of top-level chapters in `meta.json` whose normalised title matches a printed contents entry. A lower value (when `printed_toc` is not null) is `sections_missing`. |
| `actions.expected` | Curated `expected_action_count` when declared, else null. |
| `actions.extracted` | Number of rows in this run's `actions.json`, or 0 when the document has none. |
| `actions.missing_ids` | Sorted action IDs resolved from the source action tables (including plan-only rows) that are not published in this document's `actions.json`. Empty on an exact match. |
| `parts` | Curated `expected_parts` in curated order, each `{label, status, evidence}` with `evidence` copied from the curated entry. No undeclared parts are invented. |
| part `status` | `present` when the normalised label matches a published chapter/section title or an HTML heading (or is a leading phrase of one); `absent-in-source` when `absent_from_pdf: true` and no match; `missing-from-extraction` when not found and not declared absent; `unverified` when the document has no published chapter/section structure to check. |
| `image_placeholders` | Number of table cells whose content is only image(s) and no text. Standalone figures (including a blank page or back cover) are not cells and are not counted. A non-zero value is an `image_placeholders` note. |

`index.json` `coverage_flags` are derived from this file: `pages_gap` when
`pages.extracted < pages.expected`; `sections_missing` when `printed_toc` is
known and `sections.extracted < printed_toc`; `actions_missing` when
`actions.extracted < actions.expected` (when expected is known) or
`missing_ids` is non-empty; `part_missing`, `part_absent_in_source` and
`part_unverified` when a part has that status; `image_placeholders` when the
count is non-zero. The list is sorted and empty when none applies.

### `targets.json`

Published only when a Climate Action Plan edition has rows extracted from a
curated target/KPI table (`plan_targets.yml`). It sits at the bundle root and
loose beside the bundle with identical bytes. A missing file means the
document publishes no targets, not an error. Rows are in source page, table and
row order; keys are in the order shown; two builds give the same bytes.

```json
{
  "doc_slug": "climate-action-plan-2024",
  "contract_version": "3.8.0",
  "targets": [
    {
      "metric": "Up to 2.5 TWh of district heating",
      "metric_key": "district-heating-capacity",
      "sector": "built-environment",
      "year": 2030,
      "value": 0.6,
      "unit": "MtCO2 eq.",
      "baseline_year": 2018,
      "baseline_value": null,
      "source_cell": "Up to 2.5 TWh of district heating · 2030 abatement (vs 2018) MtCO eq. 2",
      "source_table": "Table 14.5",
      "source_page": 209,
      "confidence": "high"
    }
  ]
}
```

| Field | Guarantee |
|---|---|
| `doc_slug`, `contract_version` | The document and the contract version at publish time. |
| `metric` | The edition's own printed wording; never rewritten. |
| `metric_key` | A lowercase kebab identifier, canonicalised by curated `metric_aliases`; fallback keys are listed in the extraction audit. |
| `sector` | A `cap-sectors` code, or null when the section has no mapped heading. |
| `year`, `baseline_year` | Four-digit target/baseline year, or null when not printed or ambiguous. |
| `value`, `baseline_value` | JSON number, or null when the cell has no single unambiguous text-layer reading. |
| `unit` | Unit as printed (whitespace normalised), or null. |
| `source_cell`, `source_table`, `source_page` | Human-readable row label + column heading, nearest caption/heading (or curated table label), and 1-based PDF page. |
| `confidence` | `high` only for a clean text-layer reading or an evidence-backed curated override; `low` rows carry `value: null`. |

### `glossary.json`

Published only when a Climate Action Plan edition has a glossary or
defined-terms section. Shape: `{doc_slug, contract_version, terms:[{term,
definition, source_page}]}`. Terms keep the edition's wording and source order;
a missing file means the document publishes no glossary, not an error. Two
builds give the same bytes.

```json
{
  "doc_slug": "climate-action-plan-2024",
  "contract_version": "3.8.0",
  "terms": [
    {"term": "AA", "definition": "Appropriate Assessment", "source_page": 10}
  ]
}
```

### `term-aliases.json`

Published on the newest published Climate Action Plan edition only, in its
bundle and loose, with identical bytes. Shape: `{series, contract_version,
reviewed_on, aliases:[{key, kind, metric_key, terms:[{doc_slug, term, note}]}]}`.
Alias order is curated file order; each alias's `terms` are ordered oldest
first by edition `published_date`. `kind` is `term` or `metric`; `metric`
aliases carry a `metric_key` present in an edition's `targets.json` (or a
curated metric alias), `term` aliases carry null. Source wording is never
rewritten.

```json
{
  "series": "climate-action-plan",
  "contract_version": "3.8.0",
  "reviewed_on": "2026-12-17",
  "aliases": [
    {
      "key": "private-wires",
      "kind": "term",
      "metric_key": null,
      "terms": [
        {"doc_slug": "climate-action-plan-2024", "term": "Private Wires", "note": ""},
        {"doc_slug": "climate-action-plan-2026-2027", "term": "privately owned electricity wires", "note": ""}
      ]
    }
  ]
}
```

### `crosswalk.json`

Published on the newer edition of each crosswalk pair (`plan_crosswalks.yml`, first
pair `climate-action-plan-2025` -> `climate-action-plan-2026-2027`), in the bundle
and loose with identical bytes. A bundle with no incoming crosswalk has no
`crosswalk.json`. Every chapter slug of both editions' published `meta.json` appears at
least once; titles are copied from `meta.json` at build time, never curated. Mapping
order is curated order; `relation` is `carried`, `merged`, `split`, `dropped` or `new`.

```json
{
  "from_doc": "climate-action-plan-2025",
  "to_doc": "climate-action-plan-2026-2027",
  "contract_version": "3.8.0",
  "reviewed_on": "2026-12-18",
  "mappings": [
    {
      "from_chapter_slug": "chapter-15-agriculture",
      "from_title": "Agriculture",
      "to_chapter_slug": "chapter-9-agriculture-and-the-marine",
      "to_title": "Agriculture and the Marine",
      "chapter_key": "agriculture-and-marine",
      "relation": "merged",
      "reason": null,
      "note": "Merged with CAP25 chapter 17; CAP26/27 chapter 9 has no marine subheading."
    }
  ]
}
```

| Field | Guarantee |
|---|---|
| `from_doc`, `to_doc`, `reviewed_on` | The consecutive Plan pair and the date the curated map was reviewed (`YYYY-MM-DD`). |
| `from_chapter_slug`, `from_title` | Chapter slug and title in the older edition, or null for `new`. Titles come from published `meta.json`. |
| `to_chapter_slug`, `to_title` | Chapter slug and title in the newer edition, or null for `dropped`. |
| `chapter_key` | Stable lowercase-kebab topic key; one key never names different targets and a shared target uses one key. A carried pair uses one key for both sides. |
| `relation` | `carried` (one-to-one), `merged` (two or more older chapters into one target), `split` (one older chapter into two or more targets), `dropped` (no target, null `to_*`) or `new` (null `from_*`). |
| `reason` | For `dropped` only: `delivered`, `subsumed`, `deferred`, `discontinued` or `unknown`; otherwise null. |
| `note` | Curated evidence/explanation, including structural absences inside a chapter (for example the missing marine subheading); empty string when none. |

### `changelog.json`

Published on a crosswalk's newer edition, in the bundle and loose with identical
bytes. It is built only from published data files: chapters from `crosswalk.json`,
actions from both editions' `actions.json` (matched by lineage `replaces` or canonical
`id`+`sector`, plus reprint due-date changes), targets from `targets.json`, and terms
from `term-aliases.json` and glossaries. A missing source file makes that group empty,
never an error. Entries are ordered chapter, action, target, term, then
deterministically (crosswalk order / natural action ID / sector+metric_key+year /
newest-term A–Z, then field order). Equal published values produce no entry; `note`
is empty unless curated.

```json
{
  "from_doc": "climate-action-plan-2025",
  "to_doc": "climate-action-plan-2026-2027",
  "contract_version": "3.8.0",
  "entries": [
    {
      "item_type": "action",
      "item": "EL/24/3",
      "field": "original_due",
      "old_value": "Q3 2024",
      "new_value": "Q2 2024",
      "status": "changed",
      "note": ""
    }
  ]
}
```

| Field | Guarantee |
|---|---|
| `item_type` | `chapter`, `action`, `target` or `term`. |
| `item` | Chapter `chapter_key`; action printed `id`; target `"<metric_key>:<year>"`; term alias key or glossary term. |
| `field` | Changed field name: chapter `relation`; action `text`, `lead_body`, `timeline`, `original_due`, `stated_due`, `in_annex`, `sector`, `status`; target `metric`, `value`, `unit`, `baseline_year`, `baseline_value`; term `term` (alias wording) or `definition`. |
| `old_value`, `new_value` | Published values as strings, or null for an added/removed side. Never fabricated. |
| `status` | `changed`, `added` or `removed`. |
| `note` | Curated note copied from the crosswalk mapping or term alias; empty string when none. |

### `action-register.json`

Published on the newest Plan edition only (a crosswalk's `to_doc` with no newer
crosswalk entry), in the bundle and loose with identical bytes. It is a derived view
of the actions release built in the same run, never a dataset table or a new schema
version: no action, observation or relationship is created by it. It contains every
Climate Action Plan action across editions (annex and Plan-only), newest edition first,
natural ID order within an edition. `reconciliation` is evaluated in order: `complete`
(latest status Complete), `succeeded` (has a lineage successor),
`reviewed-no-successor` (curated `reviewed_without_successor` record),
`open` (has a status, no successor), `unreported` (no status). `counts` has one key per
value. The legacy-report subset is a view of this file (rows with an observation from
the legacy report), not a separate file.

```json
{
  "series": "climate-action-plan",
  "newest_doc": "climate-action-plan-2026-2027",
  "contract_version": "3.8.0",
  "dataset_version": "3.4.0",
  "counts": {
    "complete": 376,
    "succeeded": 1,
    "reviewed-no-successor": 0,
    "open": 120,
    "unreported": 457
  },
  "unmatched_ids": [
    {"id": "AG/99/9", "printed_form": "AG/99/9", "report_slug": "climate-action-plan-2025-q4-progress-report"}
  ],
  "actions": [
    {
      "action_id": "climate-action-plan-2025-annex-of-actions#AG/25/1",
      "id": "AG/25/1",
      "plan_slug": "climate-action-plan-2025-annex-of-actions",
      "edition_year": 2025,
      "in_annex": true,
      "text": "Published action text.",
      "lead": "DECC",
      "chapter_slug": "ag-agriculture",
      "plan_chapter_slug": "chapter-15-agriculture",
      "original_due": {"start": "2025-10-01", "end": "2025-12-31", "precision": "quarter"},
      "stated_due": null,
      "latest_status": "Delayed",
      "latest_status_as_of": "2026-07-29",
      "latest_status_report": "climate-action-plan-2026-q1-q2-legacy-progress-report",
      "status_timeline": [
        {"as_of": "2026-01-31", "report_slug": "climate-action-plan-2025-q2-q3-progress-report", "status": "Delayed"},
        {"as_of": "2026-07-29", "report_slug": "climate-action-plan-2026-q1-q2-legacy-progress-report", "status": "Delayed"}
      ],
      "predecessors": [],
      "successors": [],
      "report_mentions": [
        {"report_slug": "climate-action-plan-2025-q4-progress-report", "printed_form": "AG/25/1"}
      ],
      "reconciliation": "open",
      "reviewed_without_successor": false
    }
  ]
}
```

| Field | Guarantee |
|---|---|
| `series`, `newest_doc`, `contract_version`, `dataset_version` | Series policy id, newest Plan edition slug, bundle contract version and the actions dataset version the register was built from. |
| `counts` | Counts per reconciliation value (`complete`, `succeeded`, `reviewed-no-successor`, `open`, `unreported`). |
| `unmatched_ids` | Sorted list of `{id, printed_form, report_slug}`: an action ID cited in a progress report that matches no register action. Never creates an action. |
| action row `action_id`, `id`, `plan_slug`, `edition_year` | Dataset identity, printed reference, source Plan/annex slug and edition year. |
| `in_annex`, `text`, `lead`, `chapter_slug` | Release values; `chapter_slug` is the placement in the action's own document (null for the held CAP23 annex). |
| `plan_chapter_slug` | The chapter in the Plan edition's `actions.json` row for this action (joined row for an annex action); null when there is none (CAP23). |
| `original_due`, `stated_due` | Published due objects `{start, end, precision}` or null; `stated_due` is a later stated/reprint date only when it differs. |
| `latest_status`, `latest_status_as_of`, `latest_status_report` | Latest observation by `as_of`; null fields and empty `status_timeline` when no observation. Two observations on the latest date fail the build. |
| `status_timeline` | All observations oldest first: `{as_of, report_slug, status}`. |
| `predecessors`, `successors` | Sorted lineage-family edges `{action_id, relationship}`; reference/structure edges never appear. |
| `report_mentions` | Sorted `{report_slug, printed_form}` for progress-report citations matched to this row. Citations never create observations or actions. |
| `reconciliation`, `reviewed_without_successor` | Reconciliation value and whether a curated review record exists. |

### Section HTML

A section file is an **HTML fragment** (no `<html>`, `<head>`, `<body>`, no
frontmatter, no title element). The section's own title is *not* repeated in the
body — a converter heading that matches the section title at its start is dropped
and the title lives in `meta.json`. The one exception: a section with nothing
under its heading keeps that heading as its only content. The web repo should write its renderer against
exactly this subset; everything else has been removed by an allowlist sanitiser
before writing. Two further rendering rules: a section contains no paragraph
with no text and no table with no cell text (such artefacts are dropped and
logged during assembly), and text that is the escaped form of allowed inline
markup (e.g. `&lt;sup&gt;`) is published as that markup. A `<caption>` appears
only as the first child of its `table`; a same-page paragraph beginning
`Table <number>` immediately before a table is bound as that caption.

```html
<p data-page="94">Walking is the most accessible and equitable mode of transport…</p>

<figure data-page="94">
  <img src="assets/p094-f01.webp" alt="Figure 10.1 Modal share by trip purpose">
  <figcaption>Figure 10.1 Modal share by trip purpose</figcaption>
</figure>

<table data-page="95">
  <thead><tr><th scope="col">Mode</th><th scope="col">Share</th></tr></thead>
  <tbody><tr><td>Walk</td><td>25%</td></tr></tbody>
</table>
```

**Allowed elements:** `h2`, `h3`, `h4`, `p`, `ul`, `ol`, `li`, `table`, `caption`, `thead`,
`tbody`, `tr`, `th`, `td`, `figure`, `img`, `figcaption`, `details`, `summary`,
`em`, `strong`, `sub`, `sup`, `br`.

**Allowed attributes — and only these:**

| Attribute | On | Meaning |
|---|---|---|
| `colspan`, `rowspan`, `scope` | `th`, `td` (`scope` on `th`) | Table structure. |
| `src`, `alt` | `img` | `src` is always bundle-relative `assets/<asset-id>.webp`. |
| `data-page` | top-level block elements, and `tr` | 1-based source page of the block. On a `tr` it appears only when the row comes from a different page than its table (a table that a page break split and that was joined). Absent means the row is on the table's page. |
| `data-ocr` | block elements | Exactly one form, `data-ocr="true"` (no bare attribute), on blocks whose text was machine-read (OCR). |

Anything else — `<script>`, `style` and `class` attributes, links (`<a>`),
inline images with `data:` URIs, event handlers — is removed before writing, and
the text content is preserved. Consumers need not sanitise against these, but a
defensive renderer should still treat the files as untrusted input.

**Source page.** Every top-level block element carries `data-page`, so a paragraph
that originates on page 94 is `<p data-page="94">`. This is what lets a section
page cite and link the original PDF page (section 6).

**Headings.** Converter headings inside a section are rendered as `h2`–`h4`. The
distinct converter levels used within one section are ranked and mapped to `h2`,
`h3`, `h4` in order (a section using only converter levels 1 and 4 renders them
as `h2` and `h3`); anything deeper than the third level is `h4`. There is no `h1`
in a section file.

**Cutting blocks along the tree.** Each converter block is assigned by position
to the last section whose start (page, y) is at or before the block's top edge.
Where a section's title matches a converter heading near its start, the cut is at
that heading and that heading block is dropped (the title lives in `meta.json`),
unless nothing else falls in the section, in which case it is kept.
A section whose title matches no converter heading within tolerance is cut by
position alone and logs `BoundaryUnmatched` on the data side; the document is not
published until that is reviewed.

**Structure comes only from the structure tree.** Chapter and section boundaries,
titles, slugs and order come only from the pipeline's `detect_structure` tree
(including curator overrides). Converter headings never create, remove or reorder
chapters or sections. Slugs of a document republished from 1.x to 2.0.0 with an
unchanged structure tree are identical.

**Tables.** Tables are real HTML tables. A table with merged cells keeps them:
a cell spanning two columns is `<td colspan="2">`. In 1.x such tables were demoted
to a `kind: "table"` image; in 2.0.0 they are not images. `t` assets are used only
where a table cannot be represented as a table.

**Joined tables.** A table that a page break split is published as one table. The
table's `data-page` is the page of its first part. A row from a later page carries
its own `<tr data-page="N">`, so a consumer can still cite the right PDF page for
each row. Footnotes that sat between the parts follow the joined table.

**Text alternatives.** A diagram that has no readable text can have a curated text
alternative: a `<table data-page="N">` with a `<caption>`, a `<thead>` of
`th scope="col"` and the rows, placed right after the page's last image. The first
image of the page has the caption as `alt`; the other image parts keep `alt=""`.
Cells use the document's own wording, and an empty cell means the document does not
say.

**Status as text.** Where a document declares a glyph map, a status glyph in a
table cell or in running text is published as bracketed text (for example
`[Delivered]`). A glyph with no mapping is left as it was.

**Infographic subset.** Where a document states that an infographic shows a subset
of actions, the statement (and its count) is published as a paragraph after the
image, and the image `alt` includes the statement.

**Images.** `src` is bundle-relative `assets/<asset-id>.webp`. The `assets` list
in `meta.json` is the authoritative index of what a section references; the web
unpack step rewrites these paths to whatever public path it chooses, and never
has to parse HTML to find images (but may, since the subset is fixed). A figure is
`<figure data-page="N"><img src alt><figcaption>…</figcaption></figure>`.

**Rasterised graphic pages.** Pages that no converter reads correctly
(infographics, vector maps) are listed by a curator under `graphic_pages` and
published as **one image of the whole page** that replaces every converter block
on that page. The nesting is fixed:

```html
<figure data-page="12">
  <img src="assets/p012-g01.webp" alt="Graphic from page 12">
  <figcaption>Graphic from page 12</figcaption>
  <details>
    <summary>Text description of the graphic</summary>
    <p>Words from the page's text layer, in reading order…</p>
  </details>
</figure>
```

- Exactly one `<figure>` for the page, carrying `data-page`.
- Its children are, in order: `img`, `figcaption`, then `details`.
- `figcaption` is the page's own title or caption when one is identifiable,
  otherwise `Graphic from page N`.
- `details` holds a `summary` followed by block content (`p`, `ul`, `ol`, …) and
  is the image's long description: the page's text-layer words in reading order,
  so the page stays searchable and accessible. It is present only when the page
  has a text layer. Content inside `details` does not carry `data-page`; the
  enclosing `figure` does.
- Label lists (e.g. map place names) appear only in the long description, never
  as body paragraphs.
- A rasterised graphic page counts as covered by its section.

**OCR.** Pages a curator lists under `ocr_pages` are machine-read by the
converter's OCR, and the text is published. Blocks from those pages carry
`data-ocr`, and the section's `ocr_pages` in `meta.json` lists them. The web side
should label such text as machine-read. A page the converter OCR'd that is not
listed does not publish: the document is withheld until a curator lists it. OCR
that returns no text does not count as covered. OCR therefore **is in scope** for
2.0.0, for curator-listed pages only (see section 7).

**Layout models.** Layout detection, table recognition and OCR models are part of
the converter, pinned by `converter_version` and `converter_config_sha256`. Same
PDF, `documents.yml` entry, overrides, converter pin and configuration produce
the same `bundle_sha256`.

### `full.html` and `full.md`

- `full.html` (inside the bundle and loose) is a **complete standalone HTML
  document**: doctype, `<head>` with charset, title, the bundle stylesheet
  embedded plus the separate page-frame rule, then the body. Its body is the
  document's sections, published in source page order within each chapter (each
  chapter's opening pages such as Key Messages come before its action tables)
  concatenated: an `<h1>` for the
  document, an `<h2>` per chapter, then each section's title as an `<h3>`, with
  the section's own headings shifted down by two levels (`h2`→`h4`, `h3`→`h5`,
  `h4`→`h6`) so the heading hierarchy stays valid. Its allowed subset is the
  section subset plus `h1`, `h5` and `h6`; section files stay `h2`–`h4`.
  `full.md` is still derived from the unwrapped fragment, so wrapping changes
  presentation only.
- `full.md` keeps its 1.x URL. It is **derived** from `full.html` by a pinned
  HTML-to-Markdown converter, not authored separately, and `llms.txt` says so.
  Since 3.4.0 it keeps `<sup>` and `<sub>` as inline HTML (for example
  `MtCO2eq.<sup>25</sup>`) because Markdown has no superscript. No other inline
  HTML appears in it.
  Its structure follows 1.x conventions (ATX headings, pipe tables where
  rectangular), but the HTML is the source of truth and a table that cannot be
  expressed in Markdown may degrade there.
- `llms.txt` links the section `.html` files and **credits the converter by name
  and version** (e.g. "Converted with Marker 1.10.2"), as the converter's model
  licence requires attribution. Producers must keep this line; consumers
  that republish the text should carry it.

---

## 5. Slug rules

The data side guarantees, and the web side may rely on:

1. Character class `^[a-z0-9]+(-[a-z0-9]+)*$`. No unicode, no underscores.
2. **Heading numbers are retained**, with `.` → `-`: `10.1 Introduction` becomes
   `10-1-introduction`. This keeps sort order stable and keeps URLs valid when a
   title is reworded.
3. Unique within their scope (chapter slugs within a document, section slugs
   within a chapter). Collisions get a `-2`, `-3` suffix.
4. Stable across re-runs of the same source PDF. A slug that has been published
   is never silently repointed.

## 6. URL scheme

Owned by the web repo, pinned here because the data side generates slugs to fit
it and `llms.txt` hard-codes it.

```
/documents/                                              library index
/documents/<doc-slug>/                                   document index
/documents/<doc-slug>/<chapter-slug>/                    chapter index
/documents/<doc-slug>/<chapter-slug>/<section-slug>/      section page
```

Each section page is expected to render a provenance line, since the whole point
is that the extraction is auditable against the original:

> Pages 94–96 · [View in original PDF](https://…/gda-strategy.pdf#page=94)

---

## 7. Guarantees and non-guarantees

**The data side guarantees**

- `index.json` is always valid and internally consistent.
- Every page `1..page_count` of a document is covered by exactly one section
  (`coverage.gaps` and `coverage.overlaps` both empty). A page is covered when it
  contributes at least one non-furniture block or is a rasterised graphic page;
  a page with only running headers and footers is recorded in
  `coverage.furniture_pages`, not as covered. A document that fails this check is
  not published.
- Every page with a text layer (other than a rasterised graphic page) has passed
  the text recall guard: the share of its text-layer words present in the
  published blocks met the configured threshold, or the page is listed in
  `coverage.accepted_text_loss` after curator review. A document with unreviewed
  text loss is not published.
- Every page's image content is accounted for: embedded raster placements and
  captioned vector figures are covered by a published figure asset, a declared
  graphic page, converter text/table content, or listed in
  `coverage.accepted_image_loss` after curator review. Decorative repeats and
  full-page scans do not count as loss. A document with unreviewed image loss
  is not published.
- Every path in a section's `assets` list exists in the bundle, and every image
  `src` in a section is `assets/<asset-id>.webp` for a file in that section's
  `assets`.
- Every `file` in `meta.json` exists in the bundle, every `.html` section in the
  bundle is listed in `meta.json`, and the bundle contains no `.md` section.
- Section HTML uses only the allowed elements and attributes of section 4, and
  every top-level block carries `data-page`.
- Chapter and section slugs, titles and order come only from the structure tree.
- Machine-read (OCR) text is marked: `data-ocr` on its blocks and the pages in
  the section's `ocr_pages`. OCR happens only for pages a curator listed.
- `meta.json` records `converter`, `converter_version` and
  `converter_config_sha256` for every document.
- Bundles are reproducible: same PDF, `documents.yml` entry, overrides, converter
  pin and configuration ⇒ same `bundle_sha256`.

**The data side does not guarantee**

- Faithful reproduction of the PDF's page design. Fidelity target is *readable
  text plus figures*; graphic pages are the exception and are published as an
  image of the page.
- Perfect reading order in complex multi-column or magazine layouts.
- That every figure has a real caption. The fallback is `Figure from page N`
  (`Graphic from page N` for rasterised graphic pages).
- Perfect OCR accuracy. OCR text is machine-read and marked as such; the
  recall guard does not apply to OCR pages beyond the empty-page check.
- That a heading in a section is the converter's own heading level; levels are
  re-ranked per section.
- Table cell content fidelity. Tables keep their structure including merged
  cells, but cell text is only as good as the converter's recognition.

**Explicitly out of scope on both sides:** OCR of documents or pages a curator
has not listed (blanket OCR of scanned documents), LLM or vision-model
involvement in the published text, and JSON-LD structured data (cheap to add
later if crawler behaviour disappoints). The converter's own layout, table and
OCR models are in scope: they are pinned and recorded in `meta.json` (section 4).

---

## 8. Versioning

`index.json`'s `version` is SemVer over *this contract*, not over the content.

- **MAJOR** — a removed or retyped field, a changed slug rule, a changed bundle
  layout or section format. Requires coordinated releases.
- **MINOR** — a new optional field, a new `detection_method` value.
- Content freshness is signalled by `built_at` and `bundle_sha256`, never by
  `version`.

Version history:

- 3.9.0 (2026-12-23) — **non-breaking.** `index.json` `documents[]` entries gain
  `policy_area`, `doc_type`, `period` and `reported_parts`, and the index gains
  a top-level `policy_areas` list. `index.json` `version` is `"3.9.0"`. No
  bundle, loose file, `bundle_sha256`, existing field or slug changes; bundle
  files keep the `contract_version` they were built with.
- 3.8.0 (2026-12-18) — **non-breaking.** A crosswalk's newer Plan edition gains optional `crosswalk.json` and `changelog.json`, and the newest Plan edition gains `action-register.json`, each in the bundle and loose with identical bytes. `index.json` `documents[]` entries gain `role`, `reports_on` and `status_annex_url`. Layout, section format and slugs are otherwise unchanged. `index.json` `version` is `"3.8.0"`; bundles that gain a series file get a new `bundle_sha256`, and every `index.json` entry carries the three new fields. The `legacy-register.json` name is not published.
- 3.7.0 (2026-12-18) — **non-breaking.** Every published document gains
  `coverage.json` at the bundle root and loose at
  `documents/<doc-slug>/coverage.json`; `index.json` `documents[]` and
  `failed[]` entries gain sorted `coverage_flags`. Layout, section format and
  slugs are otherwise unchanged. `index.json` `version` is `"3.7.0"`; every
  document's bundle gets a new `bundle_sha256`.
- 3.6.0 (2026-12-17) — **non-breaking.** Optional `targets.json` and
  `glossary.json` join a Climate Action Plan edition's bundle and loose files
  when extraction finds rows/terms; `term-aliases.json` joins the newest
  published Plan edition only. Layout, section format and slugs are unchanged.
  `index.json` `version` is `"3.6.0"`; bundles that gain a file get a new
  `bundle_sha256`, while documents without these files keep their bundle bytes.
- 3.5.0 (2026-12-17) — **non-breaking.** A document that prints actions gains
  `actions.json`, in the bundle and loose at
  `documents/<doc-slug>/actions.json`. `toc.json` `action_count` and
  `action_count_by_theme` are filled from it. `meta.json` `companions`
  `expected_action_count` is filled for `annex-of-actions` companions. Layout,
  section format and slugs are unchanged. A document without actions has no
  `actions.json`, which a consumer must treat as "no actions". `index.json`
  `version` is `"3.5.0"`; every `bundle_sha256` changes for a document with an
  `actions.json`, and for any other document only through the `toc.json`
  `contract_version`.
- 3.4.0 (2026-12-17) — **non-breaking.** Text and table repairs in the section
  HTML. `<tr>` may carry `data-page` when a joined table has rows from a later
  page. Footnote markers are `<sup>` (including those fused to words in 3.3.0
  bundles), hyphens broken at line ends are restored, empty table rows and
  overhanging cells are removed, tables split by a page break are joined, wrapped
  action rows are merged, and heading levels follow the printed numbering.
  Curated text-alternative tables, status text and infographic subset
  captions can appear where a document declares them. `full.md` keeps `<sup>` and
  `<sub>` as inline HTML. Layout, members, section format and slugs are unchanged.
  `index.json` `version` is `"3.4.0"`; `bundle_sha256` changes for every bundle
  whose text changed.
- 3.3.0 (2026-12-17) — **non-breaking.** `toc.json` joins the bundle and loose
  files; loose per-section Markdown is published at `md_file`; `meta.json`
  gains chapter `number`/`title_source`/`title_confidence`/`word_count`/
  `table_word_count` and section `title_source`/`title_confidence`/
  `table_word_count`/`md_file`; the word-count definition is fixed (tag
  boundaries separate words, so counts change); section order within a chapter
  follows source pages. Layout, section format and slugs change only for the
  four documents named in the migration notes. `index.json` `version` is
  `"3.3.0"`; every `bundle_sha256` changes because `toc.json` and metadata
  change.
- 3.2.0 (2026-12-17) — **non-breaking.** `meta.json` gains a document-level
  `companions` list (curated fields plus `expected_action_count`), and every
  `index.json` `documents[]` and `failed[]` entry gains `companions` with the
  same fields plus `last_checked_at` and `check_outcome`. Layout, members,
  section format and slugs are unchanged. `index.json` `version` is
  `"3.2.0"`. A bundle gains `companions` in `meta.json` (and a new
  `bundle_sha256`) when it is next rebuilt; bundles built before 3.2.0 are
  not repacked just to add the key, so their `meta.json` lacks it until then.
  `index.json` lists `companions` on every entry from 3.2.0.
- 3.1.0 (2026-12-11) — **non-breaking.** `style.css` becomes sections-only:
  page-chrome rules (`body`, `body > p`, `a`, `code`) leave the bundle
  stylesheet; the standalone `body` frame rule is embedded only in
  `full.html`, after the bundle rules. Layout, members, section format and
  slugs are unchanged, so consumers accepting any 3.x need no change (their
  existing scoping transforms keep working). Data-side cleanups ride along:
  split escaped inline markup is repaired across element boundaries, empty
  artefacts are removed recursively, caption binding requires a separator
  after the table number, and image coverage matches converter images to
  placements per image. `index.json` `version` is `"3.1.0"`; every
  `bundle_sha256` changes.
- 3.0.0 (2026-12-11) — **breaking.** The bundle gains `style.css` (the closed
  layout changes, so consumers enumerating members must accept it) and
  `full.html` becomes a complete standalone document with the stylesheet
  embedded. Section HTML may carry `<caption>` (first child of its `table`
  only); empty paragraphs/text-less tables are no longer published (removals
  logged), and double-escaped inline markup is repaired. `meta.json` coverage
  gains `accepted_image_loss` (image-coverage guard alongside text recall).
  `index.json` `version` is `"3.0.0"`. Slugs, URLs and heading-shift rules are
  unchanged; every `bundle_sha256` changes.
- 2.0.0 (2026-12-01) — **breaking.** Sections are HTML, not Markdown:
  `sections/<chapter>/<section>.html` replaces `.md`; frontmatter is removed
  (section metadata lives only in `meta.json`); section content is a fixed,
  sanitised subset of HTML (section 4) with `data-page` on every top-level block
  and `data-ocr` on machine-read blocks. Asset ids gain kind `g` (rasterised
  graphic page): `^p\d{3,4}-[ftg]\d{2}$`. Tables with merged cells are published as HTML
  tables with `colspan`/`rowspan` instead of being demoted to images.
  `full.html` is new; `full.md` is now derived from it. `meta.json` gains
  `converter`, `converter_version`, `converter_config_sha256`, per-section
  `ocr_pages`, `coverage.furniture_pages` and `coverage.accepted_text_loss`.
  Curator-listed OCR pages are in scope (previously out of scope). `index.json`
  `version` is `"2.0.0"`. Chapter and section slugs are unchanged for an
  unchanged structure tree. `llms.txt` credits the converter name and version.
- 1.2.0 — added `detection_method` value `toc`
- 1.1.0 — added `policy_id`, `policy_role`
- 1.0.0 — initial contract

The web seed should read `version`, and hard-fail its validate stage on an
unexpected MAJOR rather than silently rendering a mangled site — the same posture
`scripts/seed/validate.ts` already takes on the CSV datasets.

**Corpus comparison before publishing.** Before a converter, contract or assembly
change is published, the data side runs a read-only report comparing candidate
bundles with the published ones for every `documents.yml` entry, held and failed
documents included: publishability, coverage gaps, recall per page, image
coverage per page, empty-artefact removals per document, section and
word counts, figure and graphic-page counts, slug changes and errors by type.
Documents whose slug set changed are listed separately. The report writes no step
output, bundle or `public/` file.

**Migration notes for consumers (1.x to 2.0.0)**

- Section files are `.html` fragments with no frontmatter; take title, order,
  pages and assets from `meta.json`.
- Links (`<a>`) and any markup outside the allowed subset are stripped.
- Images are no longer followed by an italic caption line; captions are
  `<figcaption>`, and graphic pages add a `<details>` long description.
- `full.md` is derived from `full.html` and may lose table fidelity.
- OCR'd text now appears, marked `data-ocr="true"` and listed in `ocr_pages`.

**Release order for 2.0.0** (a MAJOR change, so coordinated):

1. `publicinformation-web` ships a seed that accepts **both 1.x and 2.x**
   (Markdown sections for 1.x, HTML sections for 2.x).
2. Only after that is confirmed, the data side publishes 2.0.0 bundles to
   `public/documents`. Until then the published library stays at 1.x.
3. The web side drops 1.x support later, once nothing published is 1.x.

Rollback while the web accepts both majors is a revert of the data side's
publish commit.

**Migration notes for consumers (2.x to 3.0.0)**

- Accept `version` `"3.0.0"`; expect `style.css` in every bundle and
  `<caption>` elements in section files.
- Apply the bundle `style.css` to document sections (site CSS layered after
  it), or rely on the embedded copy in loose `full.html`.
- `full.html` is now a complete document; treat everything after `<body>` as
  the previous fragment. `full.md` is unchanged in kind (still derived from
  the fragment).

**Migration notes for consumers (3.0.0 to 3.1.0)**

- Accept `version` `"3.1.0"` (any 3.x check already passes). Bundle layout
  and section format are unchanged; only `style.css` bytes change.
- The shipped stylesheet no longer contains `body`/`a`/`code` or combinator
  rules, so a consumer scoping it under its document container needs no
  special cases for page chrome. Transforms written for 3.0.0 (drop or
  rewrite `body`-targeted rules) keep working unchanged.
- In loose/bundled `full.html` the embedded CSS is now `style.css` plus one
  trailing page-frame `body` rule; treat the first rules as the bundle
  stylesheet.

**Migration notes for consumers (3.8.0 to 3.9.0)**

- Accept `version` `"3.9.0"` (any 3.x check already passes). Nothing was removed or retyped; ignore fields you do not use.
- Group documents by `policy_area` and take the label from `policy_areas`; do not hard-code the list of areas or their labels, because both change without a contract version.
- Expect a new `doc_type` value only with a minor version, and show an unknown one without a type.
- `period` and `reported_parts` are often null. Do not fill them from `published_date` or the slug.

**Migration notes for consumers (3.7.0 to 3.8.0)**

- Accept `version` `"3.8.0"` (any 3.x check already passes). Nothing was removed or retyped; ignore files and fields you do not use.
- Read `crosswalk.json` and `changelog.json` (in the bundle or loose) when present; a missing file means the edition is older or has no crosswalk.
- Read `action-register.json` (in the bundle or loose) from the newest Plan edition; filter rows to the legacy-report subset by checking `status_timeline` for the legacy report slug rather than expecting a separate `legacy-register.json`.
- Read `role`, `reports_on` and `status_annex_url` on `index.json` entries; `reports_on` is null or a list, and a single curated slug is a one-item list.
- `chapter_key` is a stable topic key across editions; `relation` values are `carried`, `merged`, `split`, `dropped`, `new`; a dropped mapping always names a `reason` from `deferred`, `delivered`, `subsumed`, `discontinued`, `unknown`.
- `reconciliation` values are `complete`, `succeeded`, `reviewed-no-successor`, `open`, `unreported`; `unmatched_ids` never creates an action. Display wording for `reviewed-no-successor` is the web's choice.

**Migration notes for consumers (3.6.0 to 3.7.0)**

- Accept `version` `"3.7.0"` (any 3.x check already passes). Nothing was removed
  or retyped; ignore fields you do not use.
- Read `coverage.json` (in the bundle or loose) when present. A missing file in
  an older bundle means no coverage was published, not an error.
- Read `coverage_flags` from every `index.json` `documents[]` and `failed[]`
  entry; an empty list means no flags. Treat unknown flag codes as future
  additions, not errors.
- A part with `status: "missing-from-extraction"` or `"absent-in-source"` is a
  visible coverage note; do not infer a missing appendix from body prose.

**Migration notes for consumers (3.5.0 to 3.6.0)**

- Accept `version` `"3.6.0"` (any 3.x check already passes). Nothing was removed
  or retyped; ignore files and fields you do not use.
- Read `targets.json` and `glossary.json` (in the bundle or loose) when present.
  A missing file means the document publishes none, not an error.
- Read `term-aliases.json` from the newest Plan edition only; ignore it if a
  bundle does not carry it.
- `metric_key` matches metrics across editions; `metric` and glossary `term`
  preserve each edition's own wording. A low-confidence target row carries
  `value: null`; do not infer a number from `metric` or layout.

**Migration notes for consumers (3.4.0 to 3.5.0)**

- Accept `version` `"3.5.0"` (any 3.x check already passes). Nothing was removed
  or retyped.
- Read `actions.json` (in the bundle or loose) for the actions a document prints.
  A missing file means the document has no actions. Ignore any field you do not
  use: later minor versions can add fields.
- `toc.json` `action_count` and `action_count_by_theme` are no longer always null.
  Null still means the document has no `actions.json`.
- A joined row repeats an annex action under the plan, so count actions by
  `action_id`, not by row, when you combine documents.

**Migration notes for consumers (3.3.0 to 3.4.0)**

- Accept `version` `"3.4.0"` (any 3.x check already passes). Ignore a `data-page`
  attribute on `tr` if you do not use it; when you do, a row without it is on the
  table's page.
- Render inline `<sup>` and `<sub>` in `full.md`, or strip them if your Markdown
  renderer cannot show raw HTML.
- A table can now stand in for a diagram (first image `alt` equals its caption),
  and a cell can hold bracketed status text such as `[Delivered]`. Both are
  ordinary HTML: no new element or attribute.
- Word counts change slightly (joined rows lose separators and empty rows go).
  Section slugs do not change.

**Migration notes for consumers (3.2.0 to 3.3.0)**

- Accept `version` `"3.3.0"` (any 3.x check already passes) and ignore files
  and fields you do not use; nothing was removed or retyped. A missing
  `toc.json` or `md_file` file means the consumer is reading an older bundle.
- Read `toc.json` (in the bundle or loose) for a compact table of contents;
  read each section's Markdown from the loose path in `md_file` when present.
  `sections/**/*.md` is never inside the bundle.
- Word counts changed under the fixed tokenisation; do not compare old and new
  `word_count` values as if the definition had not changed.
- Four documents were re-cut once and have new section URLs:
  `climate-action-plan-2026-q1-q2-legacy-progress-report` (the 26 legacy-report
  entries get reviewed web redirects), `climate-action-plan-2025-q2-q3-progress-report`,
  `climate-action-plan-2025-q4-progress-report` and `climate-action-plan-2024`.
  Every other document keeps its slugs. Each re-cut publishes an old-to-new
  path list for the web redirect map.

**Migration notes for consumers (3.1.0 to 3.2.0)**

- Accept `version` `"3.2.0"` (any 3.x check already passes) and ignore fields
  you do not use; nothing was removed or retyped.
- To show a pending companion, read `companions` from `index.json` (present
  on every entry) or `meta.json` (treat a missing key as `[]`: bundles built
  before 3.2.0 lack it until they are rebuilt). Read `last_checked_at` and `check_outcome` from `index.json`
  only: they are never in `meta.json`, so that checks do not change bundles.
- Treat `expected_action_count: null` as unknown, never as zero.

**Release order for 3.0.0** (coordinated, as for 2.0.0):

1. `publicinformation-web` accepts 3.0.0, links the shipped stylesheet and
   re-seeds.
2. Only then does the data side publish 3.0.0 bundles to `public/documents`.
3. Rollback is a revert of the data publish commit plus the web seed revert.
