# fetch_listings

Fetch official listing pages and cache them, recording per-source errors.

Reads its predecessor step output via `--input` and writes `output.json`, `errors.json` (when applicable) and `pipeline-status.json`.
