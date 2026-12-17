# Design

## Context

See proposal.md for the reasons and the round-2 review items (#6 text half, #9 table half, #11, #13 text half).

The current pipeline is HTML-first (bundle 2.0+, contract 3.1.0):

```
convert_pdfs (Marker 1.10.2 blocks, cached) ─┐
extract_pages (PDF text layer: spans with size, font, bbox) ─┤
detect_structure (section tree) ─┤
                                 └─> assemble_html: cut → render (sanitise.py) → coverage → recall → image coverage
                                       └─> publish_bundles: full.html = sections joined; full.md = markdownify(full.html)
```

`assemble_html` already runs conservative cleanup while it renders: empty artefacts, double-escaped inline markup, and caption binding. Each cleanup event is logged and counted in the record's `html_cleanup`. `compare_bundles.py` reports those counts. The recall guard (`recall.py`) compares the PDF text layer with the published HTML per page, as a multiset of words. Every repair here fits that pattern: it runs in `assemble_html`, it is counted, it reports through `compare_bundles.py`, and the recall guard checks it.

The one exception is `full.md`'s loss of `<sup>`/`<sub>`. That happens in `publish_bundles.html_to_markdown`. Repairing it upstream would not help.

`extract_actions` (including the owner's WIP `cap_further_actions.py`) reads the PDF directly. These HTML repairs do not change its input.

### Evidence

We measured the 15 published `public/documents/climate-action-plan-*` bundles on 2026-12-17 (data repo working tree, branch `feat/climate-action-plan-2026-2027`). Line numbers are in `full.md` unless marked `html`. The scripts were throwaway scans; task 1.1 turns them into a repeatable audit.

| Defect (review wording) | Count (CAP corpus) | Examples |
|---|---|---|
| Fused footnote markers ("`20301`") | 182 of 272 text-layer superscript markers are fused into the HTML text. The other 90 are correct `<sup>` in the HTML. | CAP25 `:2010` `202333` (p.120: span `33` at 6.41pt after 11pt `2023`, raised 0.6pt); CAP25 `:505` `equivalent1`, `:555` `233`; CAP26/27 `:341` `period1`, `report2`, `:1009` `2024-20307` (p.57: `7` at 6.96pt); CAP24 `:730` `19901`, `underway2` (112 in CAP24 alone) |
| Superscripts flattened in `full.md` | All 342 `<sup>` elements in CAP `full.html` (CAP24 198, CAP25 83, CAP26/27 25, …) | CAP25 html `9.89 MtCO2eq.<sup>25</sup>` → `:1424` `MtCO2eq.25`; `:1268` `*2024–2027*20` |
| Missing spaces ("`climaterelated`") | 63 joined words in 13 docs. The text layer prints the compound hyphenated mid-line and never joined. | CAP26/27 `:571` `climaterelated` (p.31 line ends `climate-`; p.34 prints `climate-related`), `:345` `alltime`, `:1107` `longerterm`, `:1572` `crosssectoral`, `:1743` `socioeconomic`; CAP25 `:298` `lowcarbon`, `:1474` `nonsynchronous`; CAP24 `:782` `preindustrial`, `:736` URL `epa.ie/ourservices/` (was `our-services`) |
| Stray `**` | 305 lines with adjacent bold runs (`** **`), 20 with empty or abutting bold (`****`), 6 with unbalanced `**` | CAP26/27 `:255`, `:603` `###### **4.2** **Strengthening** **delivery** …` (126 lines in CAP26/27); `:884`, `:1310` `**Table 7.4** **–****New Actions…`; `:1516` `*Carbon Budget 2 (2026**-2030)…*` from html `<em>…(2026</em><em>-2030)…</em>` |
| Skipped heading levels ("§4.3") | 53 jumps of more than one level | CAP26/27 `:593` `### Chapter 4` → `###### 4.1`; `:617`–`:652` OCR'd chart labels as `h4`/`h5`/`h6`; `:680` `##### 4.2.5` is shallower than `###### 4.1`; CAP25 `:278`, `:2360`, `:2542`. **§4.3 is not a pipeline bug.** The CAP26/27 PDF itself goes from 4.2.5 (p.37) to 4.4 (p.39). The only `4.3` in the text layer is the Mandate item on p.115. |
| Continuation rows from wrapped cells | 76 rows with an empty key in action-keyed tables | CAP26/27 `:1314`–`:1327` (BE/26/1–3), `:1132`–`:1145` (TR table), `:1473`; CAP24 annex `:617`, `:652`, `:865`, `:878`–`:886`; CAP25 `:2118` |
| Header repeated after a page break | 87 table pairs on consecutive pages have the same column count and only footnotes between them. 33 of these repeat the header row. | CAP24 `:1390`, `:1456`, `:1580`; CAP25 `:2841`, `:2849`, `:2857` (SDG table). The 29 "repeats" in the CAP25 annex are separate per-Measure tables with `**Measure:**` text between them, so they are correctly not joined. |
| Orphan `| | |` cells | 69 all-empty rows; 45 rows with more cells than the header (colspan overhang) | Empty rows: CAP26/27 `:1142`, `:1322`, `:1365`, `:1471`; CAP25 `:186`, `:221`, `:255`; CAP25 annex `:97`, `:441`. Overhang: CAP26/27 `:1314` (html `<td colspan="2">` in a 2-column table), `:1147`; CAP24 `:4047` |
| Footnotes detached from tables | 8 page-foot footnotes sit between the two parts of a split table | CAP25 `:2839` (`47 More information…` between SDG table parts); CAP24 `:1388` (`35 EPA (2023)…`), 7 in CAP24 |
| Action IDs with internal spaces | 1 | CAP26/27 `:1472` `IN/26/ 1`. The PDF prints the space (p.83 span `'IN/26/ 1'`). |
| Governance chart = 11 unnamed images (#9) | 1 page | CAP26/27 p.35 (`ocr_pages: [35]`, a full-page raster), assets `p035-f01`…`p035-f11`, `:615`–`:650`, all `alt=""`. The OCR'd labels are published as headings. |

Out of scope, seen in passing: the duplicated `## Chapter 4` / `### Chapter 4` (chapter heading plus "overview" section title) belongs to `document-toc-and-section-titles`. The lost bold annex flags in table cells (the converter emits no `<strong>` in `td`; the text layer shows `Arial-BoldMT`) belong to `publish-climate-action-plan-chapter-actions`.

## Goals / Non-Goals

**Goals:**
- Repair the defects above in `full.html`, the section HTML and `full.md` for every document, not only the CAP corpus.
- Every repair is deterministic, guided by evidence (text layer, table structure or curation), counted, and recall-neutral by construction. It is also checked against recall.
- Give image-only diagrams a curated, cited text alternative.

**Non-Goals:**
- Re-running or reconfiguring the converter.
- Prose-level action-ID normalisation. Only key cells are normalised.
- Inventing missing headings or numbering.
- Wording drift (DECC→DCEE, LACAP/CARO, year-relative dates).
- Per-action structured data.
- Joining a row split across a page break into one cell. Rows keep their own page.

## Decisions

### D1. Repairs live in `assemble_html`, with one exception for `full.md`
Each repair runs where the text-layer geometry and the structure tree are both loaded. That is `assemble_html`. Repairs that need only the HTML tree (inline merge, empty rows, colspan trim, heading-strong unwrap) go in `sanitise.py` beside the escaped-markup repair. Repairs that need the text layer (footnote markers, hyphens, continuation rows) go in a new `repair.py`. It takes the page's spans and the block HTML and returns the repaired HTML plus events. Cross-page table joins run in `process.py` on each section's ordered block list after cut and before render. Furniture is already out of the list by then, so only converter `Footnote` blocks can stand between the parts.

`full.md` super/subscripts: `_DocMarkdown` gains `convert_sup`/`convert_sub`, which return `<sup>…</sup>`/`<sub>…</sub>`.

*Alternatives:*
- Fix in `clean_text`. Rejected: that is the legacy Markdown path, not the publish path.
- Post-process `full.md` with regexes. Rejected: it would leave `full.html` and the sections wrong, and `full.md` must stay derived.
- Use Markdown footnote syntax `[^25]`. Rejected: the bundles have no footnote definitions to link to.

### D2. The text layer is the evidence, never a guess
- **Footnote markers.** A digit span (1–3 digits) counts when its size is at most 0.8 × the preceding span's size, its bottom is raised at least 1pt, and it follows a non-space character. The repair wraps the trailing digits of the published `token+digits` in `<sup>` only if that string occurs exactly once in the page's published text.
- **Hyphens.** We build a per-document index of mid-line hyphenated compounds, joined forms and line-end breaks. We restore a hyphen only when the compound is seen hyphenated mid-line and never seen joined. This rule matched all 63 corpus cases, including URLs, and left typesetting hyphens (`accessi-bility`) alone.
- **Continuation rows.** We locate the row's first text line in the page spans by prefix. The row is a continuation only if its left edge is within the non-key column (the same column-edge idea as `cap_further_actions.py`). A row that cannot be located is left as is.

### D3. "Keyed table" is narrow on purpose
A table is keyed when at least 3 non-empty first-column cells, and at least 80% of them, match `^[A-Z]{2,4}\s?/\s?\d{2}\s?/\s?\d+[A-Za-z]?$`. This covers the CAP sector codes (AG, EL, BE, LU, MA, IN, TR, …). Row merging and ID normalisation apply only to keyed tables. Glossary and other tables keep their rows. Widening the shape for transport or council corpora is a later, evidence-led change.

### D4. Joins across a page keep per-row pages
A joined table keeps the `data-page` of its first page. Each row from a later page gets its own `data-page`. That is the only new attribute, added to the subset. The recall parser (`_Pages`) honours the nearest `data-page`, so page 84's words still count for page 84. Without this, every join would move words to the wrong page and trip `TextLoss`.

Join signals:
- the second part repeats the header,
- the second part starts with an empty-key row, or
- both parts are keyed with the same prefix (e.g. `TR/26/`).

The same column count alone is not enough.

### D5. Recall is checked twice and hyphen-agnostic
`normalise_words` removes in-word hyphens before tokenising, on both sides. Without this, restoring `climate-related` would score as a loss against the reference's de-hyphenated `climaterelated`. Assembly renders each section twice, once with `repairs` disabled and once enabled, and compares per-page recall. Any drop logs blocking `RepairLowersRecall`. Rendering is cheap: it uses cached blocks and does not start a converter. Each repair can be switched off in `config.json` (`repairs: {footnote_markers, hyphens, inline_merge, heading_numbering, continuation_rows, page_joins, empty_rows, colspan_trim, key_ids}`) for bisection and rollback.

### D6. Repair order is fixed
Page joins run first, on the section's block list, before render (D1). During render, repairs run in this order: inline merge, footnote markers, hyphens, then the table repairs (empty rows, colspan trim, continuation rows, key IDs), and heading levels. A fixed order keeps `bundle_sha256` reproducible. Each repair is idempotent.

### D7. Heading levels from printed numbering
`heading_tags` reads a leading `^\d+(\.\d+)*\.?\s`. A heading's depth relative to the section's shallowest numbered heading sets its rank. An unnumbered heading ranks one below the last numbered heading, then by converter level as today. Gaps are kept. In CAP26/27, `4.4` follows `4.2.5` with no `4.3`, as the PDF prints it.

### D8. Curated text alternatives (#9)
New optional `documents.yml` key, validated in `documents.py` (added to `_OPTIONAL`):

```yaml
text_alternatives:
  - page: 35
    caption: "Climate governance structure (Figure, Chapter 4)"
    columns: [Body, Role, Chair, Composition, Reports to]
    rows:
      - [Government, "Sets overall policy, approves the Climate Action Plan and provides strategic direction", "", "", ""]
      - [Senior Officials Group and Cabinet Committee, "Provides cross-government leadership and oversight", "", "Cabinet Committee on Climate Action, Environment and Energy", ""]
      - [Climate Action Delivery Board, "Monitors progress and drives delivery across Government", "Minister for Climate, Energy and the Environment", "Relevant Secretaries General across Government", ""]
      - [Climate Action Plan Programme Board, "Provides senior level cross-Government support and drives implementation of the Climate Action Plan", "Department of Climate, Energy and the Environment", "Assistant Secretary taskforce chairs, Departmental and sectoral leads, Department of the Taoiseach", ""]
      - [Taskforces, "Develops and delivers sectoral actions and reports on progress", "", "Renewable electricity, offshore wind, heat and built environment, agriculture, land use, transport", "Climate Action Plan Programme Board (work programmes submitted annually)"]
      - [Delivery Agents, "", "", "State Agencies and permitting authorities, the wider Public Sector, Local Authorities and Communities, Private Sector/Industry", ""]
    source_pages: [34, 35, 36, 37]
```

The rows above are a **draft** taken from the p.35 OCR labels and §4.2.1–4.2.4 (pp.34–37). Each cell is the document's own wording. An empty cell means the document does not say. "Reports to" relations that only the chart's arrows show must be read off the PDF image by the curator (task 5.2).

Rendering:
- `<table data-page="35">` with `<caption>`, a `<thead>` of `th scope="col"`, and the rows. It goes right after the page's last image block, inside the same section.
- The first image on the page takes `alt` = caption. The other parts keep `alt=""`, because they are decorative pieces of one diagram.
- OCR'd headings on that page become `p`, so chart labels leave the outline.
- No new asset. Image coverage is unchanged, because the page is an OCR page and so already exempt.

*Alternatives:*
- Declare p.35 a graphic page with `long_description`. Rejected: the text would be hidden in `<details>` as lines, not a table.
- Write `alt` text only. Rejected: it cannot hold a 5-column structure.

### D9. Contract
This is an additive minor bump, "the next minor version (3.2.0 if it lands first)". It coordinates with `track-pending-companion-documents`, which already generalises "Bundle layout" to 3.x ≥ 3.2.0. The change does not modify that requirement.

`document-bundle-contract.md` gains:
- `data-page` on `tr` (§4 attribute table),
- inline `<sup>`/`<sub>` in `full.md` (§4 `full.html` and `full.md`),
- text-alternative tables (§4 figures),
- a version-history entry with consumer notes: ignore unknown attributes, and render inline HTML in Markdown.

### D10. Round 2 cases: evidence-led repairs

The corpus audit (task 1.1) also measures these round-2 cases on CAP24 and the progress reports and records before/after counts in `baseline.md`. Each repair runs only when the PDF text layer gives an unambiguous reading; otherwise it is logged and left unchanged.

- **CAP24 annex flattened Industry rows / unanchored IDs.** The audit counts rows whose first column is not line-anchored (review: line-start regex finds 97/125) and Industry rows that lost their row boundary. Repair splits/re-joins from the text-layer column geometry, the same way continuation rows are detected (D2/D3). Widen `keyed` detection to the CAP24 Annex layouts where evidence shows action rows.
- **Broken KPI cells.** CAP24 Table 15.5 KPI cells split across rows are joined; values such as "280,0006" are only written as a number when the text-layer geometry gives one token with no ambiguous split. If two readings are possible, log `KpiCellAmbiguous` and keep the published text (and `publish-plan-targets-and-glossary` marks its `confidence: low`).
- **Broken progress-report contents columns.** Contents pages whose converter output interleaves title and page columns are rebuilt as a `thead`/`tbody` table with one row per entry from text-layer line geometry (title left column, page right column). Do not invent entries; unmatched lines are logged. The structure step's `printed_contents` remains the authority for chapter mapping.
- **Status glyphs as text (#13).** New optional `documents.yml` key `status_glyphs`, a per-document map from glyph identifiers/aliases to status words (e.g. `tick: Delivered`, `cross: Delayed`, `clock: On schedule`, `circle: Not started`). The converter emits image/glyph placeholders; assembly replaces a glyph cell/image whose mapping exists with bracketed text (`[Delivered]`, `[Delayed]`). Inside table cells it becomes the cell text; in running text it becomes inline text. Unmapped glyphs are logged (`UnmappedStatusGlyph`) and left unchanged. The status words must match the closed vocabulary of `action-annex-ingestion` where an equivalent exists, and `documents.py` validates the map keys and non-empty words. No status is inferred from colour or position alone.
- **High-impact infographic subset (#13).** Where an infographic page is a high-impact subset of actions, `documents.yml` declares `infographic_subset: {page: N, statement: "<text from the document>", count: M}`. Assembly renders the statement as a caption after the image and gives the first image `alt` including the statement; the count is rendered as text. If the source does not state the subset/count, no declaration is made and the audit logs the candidate for the curator.
- **Named figures (#11).** `text_alternatives` entries are curated for CAP26/27 governance chart (p.35) and the review's named figures: Figs 5.1, 5.2, 15.1 and the "Gap to Target" chart. Each uses the same geometry as D8 and cites `source_pages`; where a figure's data is in an adjacent table the alternative points to that table rather than copying numbers. No wider sweep (owner decision).
- **Prose action IDs (owner decision).** Key-cell normalisation is extended to prose: a spaced action ID token (`IN/26/ 1`) outside tables is normalised to `IN/26/1` when it matches the action-ID grammar (`^[A-Z]{2,4}\s?/\s?\d{2}\s?/\s?\d+[A-Za-z]?$` after camel-free token boundaries), with no change to surrounding text. Counted separately as `prose_ids_normalised`. Keyed cells and prose use the same tokeniser; source evidence keeps the printed form.

## Risks / Trade-offs

- [Hyphen-agnostic recall changes recall values corpus-wide. For example, a published `park and ride` against a reference `park-and-ride` now mismatches.] → The corpus comparison lists every page whose recall moved. Review it before publishing. If any page drops below the threshold, narrow the rule to line-end breaks only.
- [Footnote heuristic misfires on a genuine superscript that is not a footnote, such as `m2` or `CO2`.] → It only wraps text the PDF itself sets raised and small. That is visually correct either way. Chemical subscripts are not raised, so they are not matched.
- [A page join links two different tables that share a header.] → A join needs nothing but furniture or footnotes between the parts, on consecutive pages. Section boundaries are never crossed. The compare report lists every join for spot checks.
- [Continuation merge folds a group-heading row into an action.] → The geometric left-edge test, plus the "leave if not located" rule. Fixture: the CAP26/27 TR table with `Embed systemic approach…`.
- [Curated text alternative drifts from the source.] → Every row is cited by `source_pages`. Validation keeps rows rectangular. Rows must use the document's wording, and curators may not paraphrase.
- [Sibling changes also modify `document-bundles`.] → This change modifies only the requirements listed in the proposal. If another change lands first with an edit to the same requirement, rebase this delta's MODIFIED block on the archived text. The finished but unarchived `adopt-marker-html-conversion` still ADDs five of the requirements this change MODIFIES. Archive it before this change.
- [Word counts per section change slightly (joined rows lose separators, empty rows go).] → Expected. The compare report shows them, and slugs are unchanged.

## Migration Plan

1. Implement behind the `config.json` `repairs` flags (all on by default in the PR).
2. Re-assemble the whole corpus from cached conversions (`assemble_html --force`), then run `compare_bundles.py` against `public/documents/`.
3. Review the report: zero `RepairLowersRecall`, zero new `TextLoss`, slug sets unchanged, and repair counts close to the evidence table.
4. Publish through the normal `publish_bundles`/`deploy` path. Rollback: switch off the offending flag and re-assemble, or republish the previous bundles.

## Open Questions

- Resolved by the owner: the key-cell ID normalisation is also applied in prose (D10).
- Resolved by the owner: no wider sweep of image-only diagrams beyond the review's named figures (D10); the mechanism remains for future curation.
- Resolved by the owner: the owner reviews the draft governance-chart table and the other curated figures/glyph maps before release.
- Resolved: `adopt-marker-html-conversion` is archived before this change (owner instruction).
