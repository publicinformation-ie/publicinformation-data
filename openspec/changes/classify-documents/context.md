# Context for implementation

Written 23 December 2026. The full background, including the owner's decisions and the options turned down, is in `openspec/changes/redesign-documents-index/context.md` in `publicinformation-web`, branch `feat/documents-blocks`. This change ships first.

## This worktree

- `/Volumes/ext/dev/publicinformation/publicinformation-data-docclass`, branch `feat/document-classification`, from `origin/main` at `5cb87554`.
- It was created without downloading Git LFS files, so data files are small pointer files. Run `git lfs pull` before any build or test that reads them.
- The main data checkout has other work in progress on `feat/ted-links-dataset`. Do not switch or clean it.

## What the owner decided

- Plain-language areas on the site, anchored to COFOG underneath. The names will evolve as subjects are added.
- The library will soon hold documents outside climate and transport.
- Document types drive the colour of each document on the site, so a wrong type is visible to readers.

## Files

- `classification-agreed.csv`: **use this one.** One row per document, with final area notations.
- `classification-review.md`: an independent review of types and periods against the text of the documents, with quotes. Its quotes were checked by script against the published text. Known slips: it says six documents have no publication date (it is 18), and its period totals in section 1 do not match the draft (32 set, 18 not set). It treats the Sustainable Mobility Policy periods as running totals; the agreed file uses the newest year instead.
- `classification-draft.txt`: the first draft, from titles. Kept for reference only.

Short area keys in the draft: `climate` climate-action, `planning` planning-and-regional-development, `sea-air` ports-boats-and-aviation, `public` public-transport, `roads` roads-safety-and-freight, `strategy` transport-strategy-and-funding, `active` walking-and-cycling.

## Where things are

- `pipelines/document_pipeline/documents.py`: `_REQUIRED`, `_OPTIONAL` and the checks for `documents.yml`. Unknown keys stop the run.
- `pipelines/document_pipeline/policies.py`: reads the inventory tables by column position, and sets `domain` from the file name.
- `pipelines/document_pipeline/steps/publish_bundles/process.py`: writes `index.json`; contract 3.8.0 added `role` and `reports_on` to the index only, which is the pattern to follow.
- `pipelines/document_pipeline/document-bundle-contract.md`: authoritative for both repos.
- `reference/semantics/schemes/*.yml` and `scripts/build_semantics.py`: local vocabularies. A scheme without a review record is not published; `--allow-unreviewed` gives a draft preview.
- `public/vocabularies/cofog-1999.csv`: the codes to check against.
- `research_notes/Irish policy domains pilot/cofog_domain_skeleton.md` in the main data checkout: 66 proposed Irish domains mapped to COFOG. Unreviewed, but useful when adding areas.

## Tests

`uv run pytest pipelines/document_pipeline/tests -q`, `uv run pytest tests/ -q`, `uv run python scripts/build_semantics.py --check`.
