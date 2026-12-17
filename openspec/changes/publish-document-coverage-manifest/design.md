# Design

## Context

See proposal.md. This change is independent of the others except for reading their outputs (`actions.json`/dataset release counts, `meta.json`, parsed printed contents, `expected_action_count`) and sharing the additive contract minor.

Measured/known cases from round 2 and the earlier checks:

- The four 2025–2026 progress reports (`climate-action-plan-2024-q3-q4-progress-report`, `climate-action-plan-2025-q1-progress-report`, `climate-action-plan-2025-q2-q3-progress-report`, `climate-action-plan-2025-q4-progress-report` — check the exact four against `documents.yml`/published bundles) each state "Information on each reportable action is contained at Appendix 1" while Appendix 1 is not in the PDF; the detail is the report's `status_annex` XLSX, already ingested as status observations.
- The Q4 2023 legacy report's Appendix 2 (the legacy 49/53 split exercise) is not in its PDF; its single-sheet XLSX does not obviously hold it. Curate as `absent_from_pdf: true` only if owner/curator confirms, else `expected_parts` with no absence flag will correctly show `missing-from-extraction` for review.
- CAP24 Appendix 1 "has no file or count" — task checks the CAP24 PDF text layer and published sections; if printed contents lists it and no heading was produced, the manifest flags `missing-from-extraction`; if the PDF has no such appendix, the curator records `absent_from_pdf: true`.
- CAP25/CAP24 annex "lost rows": the action parser's PDF probe proves the annexes print 82/126 references exactly published. The manifest computes from source action-table IDs vs published rows and should report zero `missing_ids` for the annexes after change 4; rows printed only in Plans are Plan-only actions under change 4, not missing annex rows.
- CAP25 annex "image placeholders": count placeholder cells whose cell content is only an image and no text; a blank page/back cover is not a cell, so the measured count (likely 0 or a small number) is reported honestly.

## Goals / Non-Goals

**Goals:**
- Make coverage, omissions and curated absences explicit in a small reproducible JSON file per document.
- Flag extraction gaps in `index.json` without rebuilding bundles.
- Never invent a part or an expected count: everything comes from curated `expected_parts`/`expected_action_count` or published structure.

**Non-Goals:**
- Hunting for or extracting missing appendices automatically.
- Treating the progress-report status-annex XLSX as an in-document part (it is a separate curated/status-annex input; `expected_parts` records the PDF absence).
- Showing the manifest on the web (web change `2026-12-17-document-machine-access-and-status`).
- Replacing the companion mechanism (change `track-pending-companion-documents`).

## Decisions

### D1. Curated `expected_parts` in `documents.yml`

Shape:

```yaml
expected_parts:
  - label: "Appendix 1"
    evidence: "Information on each reportable action is contained at Appendix 1"
    absent_from_pdf: true
```

- `label` non-empty; `evidence` non-empty quote/reference; `absent_from_pdf` bool default false.
- Add to `_OPTIONAL` and validate in `documents.py`, fatal on malformed entry naming document and part.
- A part matches a published document when its normalised label equals a chapter or section title, or appears as a heading in the HTML (case-insensitive, punctuation/whitespace-normalised; avoid matching incidental prose mentions of "Appendix 1" in the report's own sentence — only titles/headings count). If matched → `present`.
- Else if `absent_from_pdf: true` → `absent-in-source` (evidence copied).
- Else → `missing-from-extraction`.
- A curator may set a part status `unverified` by omitting both a match and `absent_from_pdf` when they have not checked the PDF: but the default computed status for an unmatched, non-absent part is `missing-from-extraction` per spec; `unverified` is emitted when a part is declared in a future state or when the check cannot run (e.g., no printed contents for the document? Keep simple: use `unverified` when the document has no bundle/section structure yet or the label's expected area is not detectable). Task defines exact trigger; tests cover all four statuses.

### D2. Metrics computed from published/current-run outputs

- `pages.expected`: `meta.json` `page_count`; `pages.extracted`: distinct union of pages covered by section `source_pages` ranges (compare to coverage gaps in `meta.coverage` as a cross-check).
- `sections.printed_toc`: length of `toc.json` `printed_contents` (provided by `document-toc-and-section-titles`; if absent, use `meta.json` printed contents or null). `sections.extracted`: number of top-level chapters in `meta.json` matched to a printed contents entry. Keep nulls if the source has no parsed contents list rather than guessing.
- `actions.expected`: curated `expected_action_count` when declared (`documents.yml`), else null. `actions.extracted`: number of action rows published for the document in the release this run (`actions.csv` + joined rows in its `actions.json`); for documents with no actions and no expectations, both null or 0 as appropriate. `actions.missing_ids`: sorted action IDs present in the source action-table extraction (the actions parser's raw rows for the document, including plan-only rows) that are not published in this run's release for that document. Empty list on exact match; joined plan rows are not "missing" because their identity is the annex's. If the actions parser did not run for a document without actions, `missing_ids` is `[]` and `expected` null.
- `image_placeholders`: count of table cells in section HTML that contain only an image and no text (on annex/action tables and anywhere else in the document, counted per cell), plus image-only blocks on converted pages that are not declared as a figure/text alternative. Report the count; tests assert the rounding and that a blank page/back cover is not counted.

### D3. Writing and caching

`coverage.json` is produced in a new step `build_coverage` (or inside `build_series_files` if that already exists; put it in its own step `build_coverage` after action files/series files, before `publish_bundles`, and add it to `always_run`/input steps as needed) from:
- curated `documents.yml` entries,
- `meta.json`/`toc.json`/section records for the document,
- the current release's action counts / actions parser output.

`publish_bundles` packs `coverage.json` and writes it loose. The record is deterministic: no timestamps. `publish_bundles` overlays `coverage_flags` into every `index.json` entry (published and failed) at `_write_index_json` time from fresh `build_coverage/output.json`, like companions; cached entries get the latest flags without a bundle rebuild. `coverage_flags` are derived from the same code as the spec.

No separate schema version beyond the contract minor.

### D4. Contract

Additive minor (next free, 3.2.0 if first). Contract §2 URL for `coverage.json`, §3 `index.json` notes for `coverage_flags`, §4 interior list and schema, §8 changelog + migration note: consumers ignore the file and unknown fields; a missing file means no coverage published. Several changes bump the same minor; the last archive merges the optional-file list.

## Risks / Trade-offs

- [The source has no parsed printed contents for some documents] → `sections.printed_toc` is null and no false gap is reported; document is noted in the task record.
- [Part label matching false-positives on prose mentions] → match titles/headings only, never body prose; normalised exact match.
- [Curated absences drift from source] → `evidence` is quoted and reviewed by the owner before release; evidence is copied into the manifest.
- [Image placeholder count is noisy] → count cells/blocks, not OCR labels; record a sample in the analysis notes for the owner.
- [Contract version overlap] → D4 and the union-file rule.

## Migration Plan

1. Land after or alongside the sibling changes that produce `actions.json`/`toc.json`; when absent, counts fall back to null and the build still succeeds.
2. Publish `coverage.json` and `index.json` `coverage_flags` under the next minor contract.
3. Curate the round-2 progress-report entries and any CAP24 finding the owner confirms. Re-run the pipeline; bundles rebuild for curated changes.
4. Rollback: remove the files/step from `pipeline.json` and revert the contract version; consumers ignore the missing file.

## Open Questions

- Resolved by the owner: the progress reports' Appendix 1 is a status-annex XLSX absent from the PDF; curate as absent-in-source with evidence. The owner reviews the curated manifest and flags (for example the CAP24 Appendix 1 result) before release.
