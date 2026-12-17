# Proposal

## Why

Climate Action Plan 2026/2027 refers to an Annex of Actions that its publisher has not released yet. The data gives no sign of this. Analysts comparing CAP25 with CAP26/27 thought the site had lost a document, not that the source had not published it (site-improvements review, recommendation #1: coordinator note 5, analysts 01–06 and 11–13). The review also asks the placeholder to say which fields the missing annex will supply for the bold-marked actions: lead, deadline, output and KPI. Today those fields exist for CAP25 actions and are blank for CAP26/27.

gov.ie says: "Once finalised, the Annex of Actions will be available for download here." The plan text says "(Actions in bold appear in the Annex)" in Tables 5.4, 6.3, 7.4, 8.3, 9.4 and 10.4. Today the only document status is `hold`, which withholds a document we have. Nothing describes a document we know about but cannot have yet, and nothing checks for it.

## What Changes

- New optional `documents.yml` key `companions`: a curated list of documents that a source document refers to. Each entry gives `kind` (`annex-of-actions`, `appendix` or `other`), `title`, `landing_url`, `status` (`pending` or `published`), `doc_slug` (only when published), `evidence` (a short quote from the source) and `checked_on` (the date a curator last checked the source).
- Each companion may also list `expected_fields`: the action fields it is expected to supply (`lead`, `deadline`, `output`, `kpi`, `steps`, `stakeholders`). At publish time each companion also reports `expected_action_count`: how many of the document's actions say they appear in the companion (for CAP26/27, the bold-marked actions, read from `actions.json` when it exists, otherwise null).
- Loud validation of `companions` in `documents.py`, like every other key. A malformed entry stops the run.
- `meta.json` gets a document-level `companions[]` with the curated fields. `index.json` gets `companions[]` per document with the curated fields plus `last_checked_at` and `check_outcome` (`unchanged`, `changed` or `unreachable`).
- New always-run step `check_companions`. It fetches each pending companion's `landing_url` and compares it with the last seen state. A change raises a named alert for a maintainer. A 403 or other failure is `unreachable` and keeps the curated `checked_on`. It never adds a document by itself, because the registry is curated.
- CAP 2026/2027 declares its pending Annex of Actions.
- Additive minor bump of the bundle contract: the next minor version (3.2.0 if it lands first). Consumers ignore unknown fields.

Out of scope: the web display of companion status (web change `2026-12-17-document-machine-access-and-status`), automatic ingestion of a new companion, and appendices inside a document such as the progress reports' "Appendix 1". Those are parts of a document, not separate documents, and change `publish-document-coverage-manifest` reports them (#2).

## Capabilities

### New Capabilities

- `companion-documents`: declaring, validating, publishing and watching documents that a source document refers to but that may not be published yet.

### Modified Capabilities

- `document-bundles`: the bundle contract version moves to the next 3.x minor, because `meta.json` and `index.json` gain companion fields.
- `climate-action-plan-corpus`: CAP 2026/2027 declares its pending Annex of Actions.

## Impact

- `pipelines/document_pipeline/documents.py` (allowed keys, validation), `documents.yml` (CAP 2026/2027 entry).
- `steps/fetch_pdfs` (carry `companions` into its record), new `steps/check_companions/`, `pipeline.json` (`steps`, `input_steps`, `always_run`).
- `steps/publish_bundles` (meta.json and index.json fields, `CONTRACT_VERSION`).
- `document-bundle-contract.md` (§3, §4, §8 changelog and migration notes).
- Web consumer: no change needed to keep working. The web change reads the new fields when present.
