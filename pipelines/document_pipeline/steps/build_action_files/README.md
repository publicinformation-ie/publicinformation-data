# build_action_files

Writes one `actions.json` for each published action-source document. `publish_bundles` packs it into the bundle and publishes it beside the bundle (contract 3.8.0, section 4 `actions.json`).

## Run order

The actions pipeline reads this pipeline's `extract_actions/output.json`. This step reads the actions pipeline output. The two pipelines call each other, so a full run has three parts:

1. Run the document pipeline up to `extract_actions`: `process.py pipelines/document_pipeline --to extract_actions`.
2. Run the actions pipeline: `process.py pipelines/actions_pipeline`. `extract_stated_deadlines` makes paid model calls, so it needs permission for each run.
3. Run the document pipeline from `convert_pdfs` on. This step runs after `check_companions` and before `publish_bundles`.

The step lists itself in `always_run`, because the actions pipeline is an input outside this pipeline's step tree. Its input step is `assemble_html`, as for `publish_bundles`.

## Inputs

- `assemble_html/output.json`, for the documents and their `publishable` flag.
- `fetch_pdfs/output.json`, for `hold`.
- `assemble_sections/output.json`, for the chapters, sections, source pages and Markdown text.
- The actions pipeline: `resolve_action_identity` (actions, joined rows, observations, reprints), `extract_stated_deadlines` and `extract_relationships`.

## Freshness check

`resolve_action_identity` records the sha256 of the `extract_actions/output.json` it read. This step compares it with the sha256 of the current file. If they differ, or the actions output is missing, the step exits 1 with the message "run the actions pipeline first". It writes nothing.

## Output

`<doc_slug>/actions.json` for every document that is an action source, has rows, is publishable and is not held. The step removes the file of a document that no longer qualifies. `output.json` lists each document as `written` or `skipped` with a reason.

An own row is a row the document prints as its own action. A joined row is a Plan row that the annex of the same Plan edition also publishes. A joined row keeps the Plan's text, page, chapter and section. It takes the lead, support, timeline, annex membership, sector, due date and recurrence from the annex action, and uses the annex `action_id`.

Rows are in source page order, then printed order.

## Placement

`placement.py` gives each row its `chapter_slug` and `section_slug`. The section that holds the row's source page wins. If several sections hold the page, the one whose text prints the reference wins. If that leaves none or several, both slugs are null and the step appends an error to `errors.json`. On a rerun, entries for out-of-scope (`--doc`) eligible documents are kept; entries for built documents and for documents not eligible this run (not an action source, no actions, held or not publishable) are dropped/replaced, entries for documents no longer in the input are dropped, and `--force` without `--doc` starts clean. The dataset transform reads the slugs of own rows from this step.

## Fields

| Field | Source |
|---|---|
| `status`, `status_as_of`, `status_source_doc` | The latest observation of the action. |
| `stated_due` | The latest stated deadline from `extract_stated_deadlines`. Otherwise the latest annex reprint date that differs from the original. |
| `replaces` | The sorted `from_action_id` of curated lineage edges that target the action. Automatic edges never count. |

## Options

`--dry-run` lists each document and its row and unplaced counts, and writes nothing. `--doc` limits the run to one document.
