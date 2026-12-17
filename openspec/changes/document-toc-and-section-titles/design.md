# Design

## Context

Measured against the published bundles (`public/documents`, contract 3.1.0; see proposal for the evidence):

- `detect_structure` builds the tree. The `outline` strategy wins when the PDF has a plausible outline. Titles become slugs. `override.json` can set `title`, `level`, `parent` and other node fields; retitling never changes a slug. The printed contents list is parsed by the existing TOC strategies, but the outline can override it, including nesting top-level printed entries and losing printed chapters.
- `assemble_sections` and `assemble_html` cut content along the tree. A chapter with no child nodes gets one synthetic `overview` section. Content before the first boundary becomes a synthetic `front-matter` chapter.
- `publish_bundles.contract_meta()` builds `meta.json` from the assembled record. Titles then flow into `full.html` (h2 and h3), `full.md` and `llms.txt`.
- `publish_bundles` refuses a document whose section slug set changed (`SlugSetChangedError`) unless the run passes the explicit opt-in (`allow_slug_changes`).
- The web seed unpacks only `meta.json`, `sections/`, `assets/` and `style.css` from the tar. It ignores other entries, so an extra `toc.json` is safe. The web changes read `toc.json`, `md_file` and per-section Markdown when present.

Five problems, each checked against the published bundles:

1. **Authoring-tool titles (#5).** `climate-action-plan-2026-q1-q2-legacy-progress-report` has chapters "260707 Front Cover v2" and "DRAFT 1" (99% of words). `climate-action-plan-2025-q2-q3-progress-report` has 15 chapters: 8 titled "251211 CAP25 Q2 Q3 Progress Report DRAFT_cór v2", 6 titled "251211 Q2Q3 Climate Action Plan Infographics v3", 1 titled "251103 Cross Cutting Infographic Q2Q3 v1"; the sector headings are one level down. Cause: the publisher merged separately authored files, and the PDF outline's top levels are the file names.
2. **Lost chapters (#6, #12).** `climate-action-plan-2025-q4-progress-report` prints 8 chapters but only 6 were matched (`toc_match_rate` 0.75): "4 Electricity" sits inside Transport and "7 Land Use, Land Use Change and Forestry (LULUCF)" inside Industry, as `####`/`#####` headings. A `##` splitter loses them.
3. **Reading order and numbering (#6).** In `climate-action-plan-2024` every chapter's Key Messages page (`overview` section) is published after that chapter's action tables. Chapter `order` counts position including the Foreword: Transport has `order` 1600 but printed number 15, so positional numbering is one higher than printed numbering for every chapter (files 16–19 = printed chapters 15–18).
4. **Wrong nesting (#6).** The CAP24 printed contents lists "Glossary of Acronyms", "Executive Summary" and "Appendix 1 Sectoral Emissions Graphics" at top level; the outline nests the first two under "Foreword" and the third under "Adaptation".
5. **Word counts nobody can reproduce.** `meta.json` gives CAP25 45,492 words and a `full.md` split gives 49,806; the CAP25 annex gives 7,859 against 15,192. Tables are not excluded. The counter joins text across tag boundaries, so `<th>Action<br>Number</th><th>Actions</th>` counts as one word. Counted with tags as spaces, the totals are 46,930 and 11,471. The rest of the gap is `full.md`'s own titles, page labels and Markdown syntax.

## Goals / Non-Goals

**Goals:**
- A cheap `toc.json` for planning reads, with title, words, table words, pages, printed number and action counts.
- Per-section Markdown files loose at stable paths, named by `md_file`.
- No published title that is an authoring-tool artefact unless clearly flagged; printed contents title/number/level wins.
- The structure tree reconciled with the printed contents, proven on the five cases above.
- Reproducible, stated word-count definitions.
- A curated escape hatch for titles in the curated registry.

**Non-Goals:**
- Automatic re-splitting of large unstructured nodes at publish time. Boundaries stay the tree's and the printed contents' job.
- Removing a derived heading from the section body.
- Filling `action_count` values themselves (change `publish-climate-action-plan-chapter-actions` writes `actions.json` and `cap-sectors`; `toc.json` reads counts from them when present).
- Web display, redirects and web seed changes (web change `2026-12-17-document-machine-access-and-status`).
- Moving content the source prints out of place: the Q3 2023 report's "Commercial Buildings" box is printed on page 28 of the Industry chapter and stays there.

## Decisions

### D1. Artefact detection is a pure function in `detect_structure`

`is_artefact_title(title, number) -> bool`, running on the whitespace-normalised title after the heading number is split off. A numbered heading is never an artefact. Patterns, all case-insensitive:

| Pattern | Regex (sketch) | Example |
|---|---|---|
| Date-code prefix | `^\d{6}(\d{2})?[\s_-]` | "260707 Front Cover v2", "20250716_RSS…" |
| Bare draft or placeholder | `^(draft\|final\|copy\|untitled\|document\|new document)\s*\d*$` | "DRAFT 1", "Untitled" |
| Version suffix | `[\s_-]v\d+(\.\d+)*$` or `[\s_-](final\|draft)(_cór)?\s*\d*$` | "… Infographics v3", "… DRAFT_cór v2" |
| File-name shape | `\w_\w`, `\.(pdf\|docx?\|indd\|pptx?\|xlsx?)$`, `\bfor (web\|website\|print)\b` | "Progress Report_for website" |

Fixed list, not a score, so every decision can be explained and tested. A corpus audit (task 2.6) lists every flagged title for owner review before publishing.

Alternative: a language-model confidence score. Rejected: not deterministic and not needed for these shapes.

### D2. Skip outline levels made only of artefacts

In outline preparation, before the plausibility check: if every entry at the shallowest level is an artefact, drop that level and move its children up. Repeat. The existing rule (at least two entries at the shallowest level) then decides whether the outline is used. A mixed level is kept and only the artefact entries are flagged.

For the legacy report this gives chapters "1 Executive Summary" to "8 Cross-cutting actions"; pages 1–2 become `front-matter`. For CAP25 Q2–Q3 the sector headings one level down become the chapters.

### D3. Reconciliation with the printed contents list

After the outline is prepared, reconcile the tree with the document's parsed printed contents list (`detect_structure` already parses it for the TOC strategies). Rules, in order:
1. Match printed entries to nodes by page and normalised title. A match copies the printed title, printed number and printed level onto the node. A printed title replaces an outline title; the printed number is published as `number`.
2. A printed top-level entry matched to a node nested under another chapter is promoted to top level, with its page range.
3. A printed numbered chapter with no node is added when a heading matching its title exists in the body (search the body pages in that range for the heading). If no heading is found, it is reported as unmatched and not invented.
4. Every printed entry left unmatched is written to the audit output with document, title and printed page.
5. The parsed list is kept for publishing as `printed_contents`.

The printed contents wins over the outline for titles, numbers and levels because it is what the document itself tells readers. Where the tree and contents disagree, the discrepancy is recorded in the audit.

Why re-split the legacy report rather than only retitle: the analysts' complaint is that the document has no usable chapter structure, while its own numbered headings are a complete structure. Retitling "DRAFT 1" would still leave 99% of the words in one chapter.

### D4. Reading order and chapter numbers

`assemble_sections` orders sections within a chapter by their first source page, so opening pages (Key Messages) come first. `order` stays as the tree assigned it (so positional IDs do not move). `number` is the printed chapter number from the printed contents, null when none. Slugs and files are not renamed for numbering; the CAP24 file/chapter mismatch is fixed because the chapter slugs already follow printed headings once reconciliation matches, and the web redirect map covers any slug change.

### D5. Title resolution happens in `publish_bundles`

`publish_bundles` has the section HTML (for the first heading), word counts (for dominance) and `documents.yml` (for curated titles). It resolves each title once, and `meta.json`, `toc.json`, `full.html`, `full.md` and `llms.txt` all use the result.

Order, first match wins:
1. `section_titles[slug]` from `documents.yml` → `override`.
2. Tree title with `artefact_title: false` (including a printed contents title) → the tree's `title_source` (`source`, or `override` when `override.json` set it).
3. First `h2`–`h4` in the node's HTML, 120 characters or fewer and not an artefact; for a chapter, its first section by page → `derived`.
4. "Page N" or "Pages N–M" from `source_pages` → `derived`.

A synthetic `overview` section takes its chapter's resolved title and source. The synthetic `front-matter` chapter keeps its fixed label as `derived` with `high` confidence because it is a known pipeline label, not a guess.

### D6. `section_titles` lives in `documents.yml`

Keyed by node slug: `section_titles: {260707-front-cover-v2: "Cover"}`. `documents.py` checks the shape and rejects artefact-shaped values, reusing `is_artefact_title`. It cannot check slugs because the tree does not exist yet. `publish_bundles` logs an unknown slug as `UnknownSectionTitleSlug`, like `UnknownOverrideSlug`.

`override.json` stays the place to fix structure (levels, parents, pages, drops). It can still set a title, which publishes as `override`. If both name the same slug, `section_titles` wins and `ConflictingTitleOverride` is logged. Moving title-only `override.json` entries into `section_titles` is optional and left to the owner.

### D7. Dominant unstructured nodes

Threshold 0.90 of the document's total `word_count`, a module constant. A node is dominant and unstructured when it is a section at or above the threshold, or a chapter at or above it with fewer than two sections whose `title_source` is `source` or `override`. Such a node and its sections get `title_confidence: low`. `DominantUnstructuredNode` lists the numbered headings (`^\d+(\.\d+)*\s`) found in its HTML as re-split candidates. A curator decides: add `override.json` entries or accept the flag. No automatic re-split at publish time.

Under today's tree "DRAFT 1" holds about 99% of the words but has eight `source` sections; its low confidence comes from its derived title. After D2 no node is dominant. A one-chapter letter or short note will be flagged, honestly.

### D8. `toc.json` shape and placement

Built from the finished `meta` dict, so the two cannot disagree. Published in the bundle and loose, like `llms.txt`. Keys fixed order, no timestamps, so bundles stay reproducible. Shape is in the spec delta: `printed_contents`; per chapter and section `number`, `word_count`, `table_word_count`, `title_source`, `title_confidence`; per section `md_file`; chapter and section `action_count` and `action_count_by_theme` (null until `actions.json` exists; then counted by `chapter_slug`/`section_slug` and sector code from `cap-sectors`).

### D9. Per-section Markdown

Each section's Markdown is derived from its HTML fragment in the same way as `full.md` is derived from `full.html`, with the section's resolved title as heading. Published loose only at `/documents/{slug}/sections/{chapter_slug}/{section_slug}.md`, and `md_file` on the section in `meta.json` and `toc.json` holds that relative path. Not inside the bundle, because the bundle contract forbids `sections/**/*.md` and keeps `full.md` as the single bundle Markdown copy.

### D10. Word counts are defined

`word_count` stays the count of visible words in the section body, tables included. Tokenisation is fixed so tag boundaries separate words; `table_word_count` counts those inside `<table>`. The contract states the definition, that `full.md` adds titles, page labels and Markdown syntax, and that values change under the new tokenisation (CAP25 annex about 7,859 → 11,471; CAP25 46,930; `full.md` splits differ). The web reference page quotes the same definition.

### D11. Contract: additive minor bump

`CONTRACT_VERSION` goes to the next minor (3.2.0 if this lands first). The contract gets §2 (`toc.json` URL, loose section Markdown pattern), §4 (bundle interior, `toc.json` schema, new `meta.json` fields, word-count definition), and §8 (changelog and migration note). The migration note says: accept the minor, ignore unknown files and fields, read `md_file` when present, and expect four documents' section URLs to change once. Each change that archives later rebases its "Bundle layout 3.1.0" delta.

## Risks / Trade-offs

- [A real title matches an artefact pattern, for example a title ending in "v2"] → Numbered headings are exempt, and the corpus audit (task 2.6) lists every flagged title for review. A curated `section_titles` entry restores the exact text as `override`.
- [The derived heading is poor, for example "Did you know?"] → Marked `derived` and `low`; a curator adds `section_titles`.
- [Four documents' old section URLs break on the web] → One-time opted-in slug changes; the data side writes old-to-new path lists and the web change's reviewed redirect map covers them (owner reviews the 26 legacy-report entries).
- [Reconciliation changes another document unexpectedly] → The slug guard refuses any other document whose slugs move; task 4.4 proves only the four expected documents need the opt-in.
- [Reconciliation adds a chapter the heading search guessed wrongly] → Only a printed numbered chapter with a matching body heading is added; the audit lists every added and unmatched entry for review before publishing.
- [Word-count values change] → Stated in the contract changelog and the web reference page; the old definition was not reproducible.
- [Several in-flight changes bump the same contract version] → D11.

## Migration Plan

1. Land D1–D3, D10 and word-count tokenisation with tests. Run `detect_structure` for the corpus. The audit shows the flagged titles, the printed-contents reconciliation changes, and the slug changes for the four expected documents only.
2. Land title resolution, confidence, `toc.json`, loose section Markdown, `number` and `md_file`. Publish the full corpus without the slug opt-in: every document except the four publishes; those four fail with `slug_changed`.
3. Republish the four alone with the slug opt-in, in order, writing an old-to-new path list each time for the web side. Confirm the old loose section `.md` files are removed.
4. Rollback: revert the commits and republish the four with the opt-in. `toc.json` and loose section Markdown disappear; the web ignores their absence.

## Open Questions

- Owner confirmed: old section URLs get reviewed web redirects (change 6, task 6.3); the owner reviews the redirect map.
- Owner confirmed: title-only `override.json` entries may stay; `section_titles` is optional. Revisit only if curation needs it.
- The legacy report's 26 old URLs are the only ones the owner reviews first; the other three documents' redirect entries get the same owner review before their deploy.
