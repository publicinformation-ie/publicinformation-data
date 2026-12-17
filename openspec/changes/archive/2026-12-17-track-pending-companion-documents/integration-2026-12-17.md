# Integration check, 2026-12-17

Branch `feat/track-pending-companion-documents`, off `origin/main` at `d47e2d6f` (PR #81 merged).

## Publication scope (owner decision)

A first run of `check_companions` and `publish_bundles` for **all** documents (`--from check_companions --force`) rebuilt 49 bundles. 24 of them changed beyond `meta.json` `companions`, in section HTML, `full.html`/`full.md`, `g` assets and `figure_count`. The local `assemble_html` outputs are newer than the published bundles, most likely with the effects of `190f7334 fix(extract_pages): ignore fully transparent images`, which so far has been published only for CAP 2026/2027. That run was reverted (`public/documents` restored from git, the `publish_bundles` cache rebuilt from the committed `index.json`).

The owner chose a **scoped** publish: rebuild only `climate-action-plan-2026-2027`. The other 48 bundles keep their bytes, and their `meta.json` lacks `companions` until they are next rebuilt. `index.json` carries `companions` on every entry. The contract (§4 table, §8 history and migration notes) says that a missing key in `meta.json` means `[]`. The republish of the 24 changed documents is a separate decision.

Command, run twice (5.1, 5.2):

```bash
uv run python pipelines/document_pipeline/process.py pipelines/document_pipeline \
  --from check_companions --force --stop-on-error --doc climate-action-plan-2026-2027
```

## 5.1 Results

| Check | Result |
|---|---|
| `index.json` `version` | `3.1.0` → `3.2.0` |
| `documents[]` / `failed[]` counts | 49 / 2 before and after; same slugs |
| CAP 2026/2027 companions in `index.json` | exactly 1: `status: "pending"`, `doc_slug: null`, `expected_fields: ["lead","deadline","output","kpi"]`, `expected_action_count: null` (no `actions.json` exists yet), `check_outcome: "unreachable"` (gov.ie HTTP 403) |
| CAP 2026/2027 `meta.json` | the same companion, no `last_checked_at`/`check_outcome`; loose copy equals the bundled copy |
| CAP 2026/2027 bundle vs published | only `meta.json` changed, and only by `companions` |
| Every other entry (48 documents + 2 failed) | `companions: []`; no other field changed |
| Public files touched | `climate-action-plan-2026-2027/bundle.tar.gz`, its `meta.json`, `index.json` |

gov.ie answered every automated check with HTTP 403. The curated `checked_on: 2026-12-17` is the owner's check by hand on that date.

## 5.2 Results

| Run | CAP 2026/2027 `bundle_sha256` | `last_checked_at` |
|---|---|---|
| 1 | `9fd276679fd80a9a7b33a6bb924e7299f5107efbec572113e22899c8e9561d8c` | `2026-12-17T15:13:43+00:00` |
| 2 | `9fd276679fd80a9a7b33a6bb924e7299f5107efbec572113e22899c8e9561d8c` | `2026-12-17T15:14:04+00:00` |

An unforced scoped run (`--doc climate-action-plan-2026-2027`, no `--force`) ran `check_companions` ("Checked 1 pending companion(s): unreachable 1") and skipped `publish_bundles` as up to date. `scripts/pipeline_status.py` now lists the step as `always` (task 2.4).

## 5.3 Results

The web seed stage (`publicinformation-web` `scripts/seed/documents/index.ts` `main()`; `scripts/seed/documents/` is identical on the local checkout and `origin/main`) ran against a local HTTP server for `public/documents/`, with temporary write roots and cache:

- `validateIndex` / `validateDocumentEntry`: no failures for `3.2.0` (any 3.x is accepted).
- All 49 bundles passed the sha256 check, extracted and were written; exit code 0. "Documents seed complete: 49 documents, 2 failed upstream."
- The CAP 2026/2027 meta it wrote contains `companions`. The `documentsMeta` collection in `src/content.config.ts` (origin/main) is a non-strict `z.object`, so the new key is dropped at build, as the `converter*` fields already are.

## Facts found during apply

- "(Actions in bold appear in the Annex)" appears under six tables, not five: 5.4, 6.3, 7.4, 8.3, 9.4 and 10.4 (pages 51, 65, 76, 83, 93, 106). The proposal and the `documents.yml` comment were corrected.
- `publish_bundles` reads `actions.json` from `steps/build_action_files/<doc_slug>/actions.json` (`ACTIONS_STEP`). That step belongs to change `publish-climate-action-plan-chapter-actions` and does not exist yet. That change should write its file there, or update `ACTIONS_STEP`.
- `expected_action_count` is computed only for `annex-of-actions` companions, because `in_annex` records annex membership only. For `appendix` and `other` it is null (unknown).
