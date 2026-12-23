# Proposal

## Why

The website lists all 50 published documents in one A–Z list. The index says who published a document and which policy it belongs to, but not what it is about, what kind of document it is, or which period it covers. The website cannot group or label documents without those facts, and the library will soon hold documents outside climate and transport.

## What Changes

- Publish a **policy area** vocabulary: plain-language areas such as "Walking and cycling", each mapped to one or more COFOG 1999 codes. It starts with seven areas and is expected to grow and be reworded.
- Give every policy that has a curated document exactly one policy area.
- Give every curated document a **document type**: strategy, plan, progress report or guide.
- Record the **period a document covers** and, for a progress report, **which quarters or years of its plan it covers**, where the document states them.
- Publish these in `documents/index.json` as an additive minor version of the bundle contract. Bundles, their hashes and existing fields do not change.

**Not in this change:** filling the 18 missing publication dates, checking the CycleConnects title (its cover reads "Draft Ireland's Cycle Network Main Report"), assigning areas to policies that have no document, and the website redesign (`redesign-documents-index` in `publicinformation-web`).

## Capabilities

### New Capabilities
- `policy-areas`: the reader-facing policy area vocabulary, its COFOG mapping, how it evolves, and which area each policy belongs to.

### Modified Capabilities
- `document-bundles`: `index.json` also carries each document's policy area, type, period and reported parts, and the list of areas in use.

## Impact

- `reference/semantics/schemes/`, `reference/semantics/registry.yml` and `scripts/build_semantics.py`, which needs to support links to COFOG.
- `pipelines/document_pipeline/`: `documents.yml`, its loader, the bundle publisher and `document-bundle-contract.md`.
- `public/vocabularies/`, `public/ns/`, `public/documents/index.json`.
- `finish-documents-decoupling` is in progress and records which side owns each file. The new files belong to the documents side, except the vocabulary, which sits with the other vocabularies.
- `publicinformation-web` can ignore the new fields until its redesign ships.
