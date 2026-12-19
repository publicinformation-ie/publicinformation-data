# assemble_sections

Cuts each document's cleaned blocks into per-section Markdown, interleaves the extracted figures at their recorded positions, renders tables, and asserts that no content vanished on the way. Sixth step in `document_pipeline`. Reads only JSON — it never opens a PDF — which is what lets every function above the step shim be pure and tested against hand-written fixtures in milliseconds.

The Markdown files and the `chapters` tree this step writes are what `publish_bundles` packs, and their shape is fixed by **`pipelines/document_pipeline/document-bundle-contract.md` §4**, the producer/consumer contract with `publicinformation-web`. The web repo writes a strict content-collection schema against exactly the frontmatter keys below: adding, renaming or dropping one is a MAJOR contract change (contract §8), not a tweak.

## The ownership rule

Every text block and every figure belongs to the **last section boundary at or before its `(page, y)`**. A boundary's own heading block is excluded — it *is* the boundary, not content underneath it, and it lives in the section's frontmatter `title` rather than being repeated as a body heading.

Because ownership is otherwise total and exclusive, the coverage check that follows is meaningful:

- a page that contributed to **no** section is content that went nowhere — what a structure-detection miss looks like from downstream;
- a page claimed by **two** sections means the boundary set or the reading order is wrong.

Content sitting **before the first boundary** (a title page, a table of contents — every real PDF has some) has no boundary to own it, so it is assembled into a synthetic `front-matter` chapter and section (both slugged `front-matter`, `order: 0`) instead of surfacing as a `coverage.gaps` entry. This is real content, attributed to its real pages, so it is a legitimate section under the contract §5 slug rules rather than a paper-over — and it is the only way a real PDF, which always has a cover page, is ever publishable. A pre-boundary page that still ends up in `gaps` means it had no extractable blocks or figures at all (a genuinely blank page), not that it precedes the first heading.

### Furniture pages: `override.json`

A gap page with **zero raw blocks and zero figures** is indistinguishable, from inside this step, between two very different causes: a structure-detection miss (real content that vanished) and a chapter-divider design page (a page-number, a running header, a full-bleed background image already correctly rejected as furniture upstream) that never had extractable content to begin with. Coverage can't tell those apart automatically — that's why this is a human-verified override, not a heuristic.

`override.json` — `{doc_slug: [page, ...]}`, hand-maintained — names pages a human has confirmed are furniture-only for a given document. A page only moves from `gaps` to `coverage.furniture_pages` (and stops blocking `publishable`) when it satisfies **both**: listed in the override, *and* still produces zero raw blocks/figures for this build. If the override is stale — the page now has content — the gap is left in place (fail-safe) and a `StaleFurnitureOverride` error names it so the override can be re-verified.

### Chapter-divider pages: `title_only_pages`

A different gap shape needs no override at all: a dedicated chapter-divider page whose only raw item is the chapter's own boundary heading (`_is_own_heading`) — no preamble before it, no section content following it on that page. That heading is deliberately excluded from the section's body content because it becomes the section's frontmatter `title`, so the page has one raw block yet zero "content" by the ownership rule, and would otherwise fall straight into `gaps` with nothing to explain why. `coverage()` recognises this directly from ownership — no human-maintained list required — and reports the page under `coverage.title_only_pages` instead. The condition is narrow on purpose: a page counts only when **every** raw item on it is an excluded own-heading, so a page that also lost real content (a stray paragraph misattributed to the boundary, say) still surfaces as a real `gaps` entry. Reported separately from `furniture_pages` since the two causes are different — one is override-verified empty, the other is structurally-a-divider.

## What it does

For each document in `clean_text/output.json`:

1. Flattens every page's blocks and every `kind: "figure"` figure into one list ordered by `(page, y)`. `kind: "table"` figures are held back — they are the demotion target for a complex table, not standalone illustrations, and are placed by the table block itself.
2. Assigns each item to its owning boundary. A level-1 node that owns content directly (a chapter preamble, before its first section heading) becomes that chapter's `overview` section — so `overview` is **reserved** for the preamble. A section node that happens to be slugged `overview` in the same chapter would otherwise claim the same `chapter/overview` key and both boundaries would render one shared content list twice, into one file; instead the first boundary in document order keeps the slug (the convention `detect_structure`'s `dedupe_slugs` already applies) and the later one is suffixed `-2`, `-3`…, with a `SectionSlugCollision` error naming both. Items before the *first* boundary (nothing owns them) become the synthetic `front-matter` chapter and section, `order: 0` — omitted entirely when there is no such content.
3. Renders each section's items, in order, into the contract's Markdown subset: ATX `##`–`####` headings, paragraphs, `-` and `1.` lists, GFM pipe tables, and images each followed by an italic caption line. No raw HTML, no blockquotes, no code fences, and **no H1 repeating the section's own title**.
4. Demotes a table it cannot honestly render — merged cells arrive here as ragged rows — to the rasterised `kind: "table"` image `extract_figures` made of the same region, joined on `table_figure_id(page, index)` (`p004-t01`), plus its caption.
5. Drops a paragraph that duplicates a caption already emitted under its image on the same page. `clean_text` has no knowledge of figures, so a caption line reaches this step as ordinary prose as well; this is the first place both facts are known, so it is where the duplicate is removed.
6. Asserts coverage, sets `publishable`, and writes a `CoverageGap` / `CoverageOverlap` error naming every affected page.

Supports **incremental resumption** via `IncrementalWriter` (`key_field="doc_slug"`) and `--doc` scoping (`add_doc_arg`).

## Coverage is a gate, not an abort

A document that fails the check still gets its Markdown and its output record — marked `publishable: false`. Nothing here is process-fatal. `publish_bundles` is what actually withholds it, listing it under `index.json`'s `failed`. The contract's guarantee (§7) is that a document is never *half* published, not that a bad document stops the batch.

| Field | Meaning |
|---|---|
| `covered` | Every page that contributed content to some section |
| `gaps` | Pages `1..page_count` that contributed to none — content that vanished |
| `overlaps` | Pages claimed by two or more sections; the contract requires exactly one |
| `empty_sections` | Section headings that own no text or figures. **Informational** — an empty section does not by itself block publication |
| `furniture_pages` | Gap pages named in `override.json` and verified (zero raw blocks/figures) as design-only. **Informational** — removed from `gaps`, does not block publication |
| `title_only_pages` | Gap pages whose only raw item is a boundary's own excluded heading (a chapter-divider page). **Informational** — removed from `gaps`, does not block publication |

`publishable` is `false` iff `gaps` or `overlaps` is non-empty.

## Input

A **three-way fan-in**, plus provenance:

| Source | Resolved via | Used for |
|---|---|---|
| `clean_text/output.json` | `--input` (required) | The blocks to cut |
| `detect_structure/output.json` | sibling: `Path(--input).parents[1] / "detect_structure"` | Section boundaries, `detection_method`, `page_count` |
| `extract_figures/output.json` | sibling | Figures to interleave, and the rasterised copies of complex tables |
| `fetch_pdfs/output.json` | sibling | `doc_title`, `source_url`, `public_body_id` — three contract frontmatter keys that exist nowhere else upstream |

The shared runner passes exactly one `--input`, so further upstreams are resolved by path, the way `export_status` does in `foi_pipeline`.

## Output

`output.json` — `{ metadata, results: [...] }`, mirroring the contract's `meta.json` shape. Each record:

| Field | Description |
|---|---|
| `doc_slug` | Natural key |
| `doc_title`, `source_url`, `public_body_id` | Provenance, carried from `fetch_pdfs` |
| `page_count`, `detection_method` | Carried from `detect_structure` |
| `sections_dir` | `sections/<doc_slug>`, relative to this step directory |
| `chapters` | `[{slug, title, order, source_pages, sections: [{slug, title, order, file, source_pages, word_count, assets}]}]` |
| `coverage` | `{page_count, covered, gaps, overlaps, empty_sections, furniture_pages, title_only_pages}` |
| `publishable` | `false` when `gaps` or `overlaps` is non-empty |

`file` paths are relative to **this step directory** (`sections/<doc_slug>/<chapter-slug>/<section-slug>.md`) and so carry a `<doc_slug>` segment the contract's `meta.json` does not — a bundle is per-document, so `publish_bundles` strips it when it writes `meta.json`.

`order` is `chapter_number * 100 + section_number`, computed by `detect_structure`; chapters use `* 100 + 0`. It gives a stable integer sort across the whole document without parsing slugs.

### `sections/<doc_slug>/<chapter-slug>/<section-slug>.md`

YAML frontmatter carrying **exactly** these eleven keys, in this order, then the body:

```yaml
title: "10.1 Introduction"
doc: gda-transport-strategy-2022-2042
doc_title: "Greater Dublin Area Transport Strategy 2022–2042"
chapter: 10-walking-accessibility-and-public-realm
chapter_title: "10 Walking, Accessibility and Public Realm"
section: 10-1-introduction
order: 1001
source_pages: [94, 96]
source_url: "https://…/gda-strategy.pdf"
public_body_id: 1486
assets: ["p094-f01.webp"]
```

`frontmatter()` raises on a missing or surplus key rather than silently shipping a payload the web repo's schema will reject.

Image references in the body are **bundle-relative** `assets/<figure-id>.webp` — no leading slash, no `..`. The consumer rewrites them to whatever public path it chooses, and the `assets` frontmatter list (bare filenames) is the authoritative index of what a section references, so the rewrite never has to parse Markdown to find images.

`source_pages` is `[first, last]`, inclusive, over the pages a section actually owns content on.

A document's `sections/<doc_slug>/` directory is deleted and rewritten on every run of that document, so a renamed or removed section never leaves a stale `.md` behind.

## Notable files

- `errors.json` — entries for skipped documents (already processed or outside `--doc`) are kept; processed documents' entries are replaced, entries for documents no longer in the input are dropped, and run-level entries are recomputed. `--force` without `--doc` starts clean. Nothing here is process-fatal.

  | `error_type` | Scope | Cause |
  |---|---|---|
  | `CoverageGap` | document, blocking | A page contributed no content to any section. Sets `publishable: false` |
  | `CoverageOverlap` | document, blocking | A page is claimed by two or more sections. Sets `publishable: false` |
  | `EmptySection` | section, informational | A section heading owns no text or figures. Does not block publication |
  | `SectionSlugCollision` | section, informational | A section node's slug claims the same `chapter/slug` key as an earlier boundary — typically the chapter's reserved `overview` preamble slug. The later boundary is suffixed `-2`, `-3`… instead of sharing one file. Does not block publication |
  | `TableDemoted` | table, informational | Merged or ragged cells; rendered as its rasterised image plus caption instead of a pipe table |
  | `TableDemotionFailed` | table | Too complex for a pipe table *and* no rasterised copy exists, so the table is omitted from the section |
  | `AssembleSectionsFailed` | document | Missing or stale upstream records, or a document shaped in a way the assembly does not expect. The document is skipped and the rest of the batch still runs |

  A document skipped by `AssembleSectionsFailed` is **not** marked processed, so a later run retries it without `--force`.

- `sections/` — generated, gitignored.

## Thresholds

| Constant | Default | Meaning |
|---|---|---|
| `MAX_TABLE_COLUMNS` | 12 | Wider than this is a layout grid, not a table — demote it |
| `MIN_HEADING_LEVEL` / `MAX_HEADING_LEVEL` | 2 / 4 | Body headings are clamped to the contract's `##`–`####` |

## Flags

- `--doc SLUG` — scope processing to one document.
- `--force` — re-assemble every document instead of skipping already-processed ones.
- `--verbose` — print each document's section count and whether it is publishable.
