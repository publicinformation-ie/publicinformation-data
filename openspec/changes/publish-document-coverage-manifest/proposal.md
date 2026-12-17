# Proposal

## Why

Silent gaps misled analysts comparing Climate Action Plan editions (round-2 review #2; analysts 02, 04, 05, 11, 15, 17, 18). The site shows no sign that:
- Appendix 1 is absent from the source PDFs of all four 2025–2026 progress reports (it is the report's separately published status-annex XLSX, not a lost pipeline output);
- Appendix 2 of the Q4 2023 legacy report is not in its PDF;
- CAP24's Appendix 1 has no published section/count;
- CAP25 and CAP24 annexes "lose" action rows (the rows are Plan-only actions, not annex rows — the manifest records the actual expected-vs-extracted counts so this is visible);
- CAP25 annex tables end in image placeholders (a blank page and back cover — again, show the measured count rather than speculation).

A coverage manifest publishes, per document, what the source says it has against what was extracted, so gaps are visible and reviewable instead of hidden.

## What Changes

- New optional `documents.yml` key `expected_parts`: curated in-document parts the document says it has, each `{label, evidence, absent_from_pdf}`. `absent_from_pdf: true` records a curator-confirmed absence in the PDF with evidence (for example the progress reports' Appendix 1 sentence); other expected parts are matched by label against section titles/body headings. Validation is strict like every key.
- New per-bundle `coverage.json`, inside `bundle.tar.gz` and loose at `/documents/{doc_slug}/coverage.json`. Shape: `{doc_slug, contract_version, pages:{expected, extracted}, sections:{printed_toc, extracted}, actions:{expected, extracted, missing_ids}, parts:[{label, status, evidence}], image_placeholders}`.
  - `pages` = the source page count vs pages covered by the extracted section ranges (a page gap is visible).
  - `sections` = entries in the printed contents list vs matched/extracted top-level tree chapters.
  - `actions.expected` = curated `expected_action_count` when declared, else null; `actions.extracted` = action rows published for the document in the same run's release or `actions.json`; `actions.missing_ids` = action IDs found in the source action tables by the actions parser that are not published for that document in the release (empty on an exact match).
  - `parts[].status` ∈ `present | absent-in-source | missing-from-extraction | unverified`: a part whose label matches a published section/heading is `present`; a declared `absent_from_pdf: true` part not in the source is `absent-in-source`; an expected part not found and not declared absent is `missing-from-extraction`; a part not yet checked is `unverified`.
  - `image_placeholders` = count of image-only placeholder cells in the document's action/annex tables.
- `index.json` gets per-document `coverage_flags`, a sorted list of short codes derived from `coverage.json`: `pages_gap`, `sections_missing`, `actions_missing`, `part_missing`, `part_absent_in_source`, `part_unverified`, `image_placeholders`. Empty list when no gap or note applies. Overlaid at index write time from fresh step output, like companions.
- Curate the known round-2 cases: the four 2025–2026 progress reports' Appendix 1 (`absent_from_pdf: true` with evidence and status-annex URL context), the Q4 2023 report's Appendix 2, CAP24's Appendix 1 (curator checks source), and the CAP25/CAP24 annex/Plan action counts.
- Additive minor bump of the bundle contract (next minor, 3.2.0 if it lands first). Consumers ignore unknown fields.

Out of scope: the web display of coverage notices and badges (web change `2026-12-17-document-machine-access-and-status`), web rendering of `expected_parts`, automatic inference of missing appendices without curated evidence, and companion documents (change `track-pending-companion-documents`).

## Capabilities

### New Capabilities

- `document-coverage`: declaring expected in-document parts, measuring pages/sections/actions/image placeholders against extraction, and publishing `coverage.json` and `index.json` `coverage_flags`.

### Modified Capabilities

- `document-bundles`: the bundle layout gains optional `coverage.json`; `index.json` documents gain `coverage_flags`.

## Impact

- `pipelines/document_pipeline/documents.py` (allowed key `expected_parts`, validation), `documents.yml` (curated entries for the round-2 cases).
- New always-run/publish-time step logic (in `build_series_files`/`publish_bundles` or a `build_coverage` step) writing `coverage.json`, added to the bundle and loose; `publish_bundles` writes `index.json` `coverage_flags` overlay on cached entries.
- `document-bundle-contract.md` (§2 URL, §4 interior, schema, §3 `index.json` notes, §8 changelog and migration note).
- Web consumer: no change needed to keep building. The web change reads the new fields when present.
- No change to actions extraction, conversion or slugs.
