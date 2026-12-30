# db_upload

Fills a local database from pipeline output. Runs near the end of the pipeline.

## Production is not updated here

`publicinformation-web` owns the production database. Each deploy there refills the six pipeline tables from the published CSVs, in one transaction. To update production, publish the data, then run this in `publicinformation-web`:

```bash
bash scripts/deploy-local.sh
```

`db_upload` checks the database before it writes anything:

| Database | Result |
|---|---|
| `foi_disclosures` has a `page_id` column (only the web repo adds it) | Exits non-zero. Nothing is written |
| The check fails, for example on a network or permission error | Exits non-zero. Nothing is written |
| `foi_disclosures` has no `page_id` column | Upload runs |
| No `foi_disclosures` table (a new database) | Upload runs |

`--force` does not bypass the check. It only means "run again although output exists".

## What it does

1. Checks that the web repo does not own the database (see above)
2. Initialises the schema (idempotent — uses `CREATE TABLE IF NOT EXISTS`)
3. Clears the six pipeline-data tables in dependency order
4. Re-populates them from upstream step outputs

Tables written (in order):

| Table | Source step |
|---|---|
| `public_bodies` | `export_status` |
| `disclosure_files` | `find_disclosure_files` |
| `foi_disclosures` | `extract_disclosures_canonicalize` |
| `topics` | `generate_topics` |
| `topic_keywords` | `generate_topics` |
| `topic_disclosures` | `generate_topics` |

Tables **not** touched: `outreach_requests`, `outreach_messages`, `message_classifications`.

`foi_disclosures.log_period` is the period a log names for itself, `NULL` unless the row has neither date. It is not a received or decision date. Existing databases get the column by migration.

## Input

Reads directly from sibling step directories (not via `--input`):
- `export_status/output.json`
- `find_disclosure_files/output.json`
- `extract_disclosures_canonicalize/output.json`
- `generate_topics/output.json`
- `public/schema.sql`

## Output

`output.json` — metadata and row counts per table:

```json
{
  "metadata": { "step": "db_upload", "completed_at": "..." },
  "counts": {
    "public_bodies": 120,
    "disclosure_files": 450,
    "foi_disclosures": 1200,
    "topics": 8
  }
}
```

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `local.db` (SQLite file at repo root) | `file:./local.db` for SQLite, `https://…` for libSQL HTTP |
| `DATABASE_AUTH_TOKEN` | *(empty)* | Bearer token for libSQL HTTP (not needed for local SQLite) |

Local use needs neither. Nothing loads `.env.admin` automatically: its values apply only if you export them in your shell.

The pipeline runner does not pass a remote `DATABASE_URL` to steps. A pipeline run therefore fills `local.db` even when your shell points at production. To fill a remote database that the web repo does not own, run this step directly.

## Local dev

```bash
DATABASE_URL=file:./local.db PYTHONPATH=pipelines/foi_pipeline:src \
  uv run python pipelines/foi_pipeline/steps/db_upload/process.py \
  --input pipelines/foi_pipeline/steps/generate_topics/output.json \
  --output pipelines/foi_pipeline/steps/db_upload/output.json \
  --force
```

Or run the full pipeline from `export_status` onward:

```bash
uv run python pipelines/foi_pipeline/process.py pipelines/foi_pipeline --from export_status --stop-on-error
```

## Notable files

- `process.py` — step entry point; also exports `upload_*` and `clear_pipeline_tables` functions used in tests
- `../../scripts/db_client.py` — sqlite3 / libSQL HTTP abstraction used by this step
- `../../public/schema.sql` — canonical schema; owned by this repo
