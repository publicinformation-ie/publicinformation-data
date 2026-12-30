# db_upload - Agent Documentation

Writes all pipeline data to a local SQLite database (or a remote libSQL database that the web repo does not own).

## Never Production

`publicinformation-web` owns the production database. This step exits non-zero, having written nothing, if `foi_disclosures` has a `page_id` column or if that check fails. `--force` does not bypass it.

- To update production: publish the data, then run `bash scripts/deploy-local.sh` in `publicinformation-web`.
- Do not work around the refusal, and do not add `page_id` here. The rule for it lives only in `assignPageIds` in the web repo's `scripts/seed/map.ts`.
- `refuse_web_managed_database()` must stay the first database call in `main()`, before the schema script, migrations and deletes.

## Database Configuration

| Variable | Local (default) | Other remote libSQL database |
|----------|-----------|------------|
| `DATABASE_URL` | unset, or `file:./local.db` | `https://...` or `libsql://...` |
| `DATABASE_AUTH_TOKEN` | *(unset)* | Bearer token |

`src/lib/pipeline_runner.py` removes a remote `DATABASE_URL` and its token from the step environment, so pipeline runs always use a local database. Only a direct run of this step can reach a remote one.

## Implementation Details

`../../scripts/db_client.py` abstracts sqlite3 (local) and libSQL HTTP v2 (remote) behind a single `DbClient` interface.

The canonical schema lives at `../../public/schema.sql`.

## Database Tables

The step clears and re-populates six pipeline-data tables:
- `public_bodies`
- `disclosure_files`
- `foi_disclosures`
- `topics`
- Plus supporting tables for relationships

## Running with Local SQLite

To populate a local SQLite database from existing pipeline output:

```bash
uv run python process.py --from export_status --stop-on-error
```

## Running This Step

```bash
# From the foi_pipeline directory
PYTHONPATH=.:../../src uv run python steps/db_upload/process.py \
  --input steps/generate_topics/output.json \
  --output steps/db_upload/output.json \
  --force
```

> **Note:** Without `DATABASE_URL`, this step fills `local.db` at the repo root.
