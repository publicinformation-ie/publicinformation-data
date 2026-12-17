# Tasks

Retro-documented; all work shipped 2026-12-12 in commit `66711c5e`.

- [x] 1. Draft and approve the design (`3afbe36a`).
- [x] 2. Create the register `reference/consultation-feeds/feeds.csv` with 26 councils, each checked 2026-12-12.
- [x] 3. Write `scripts/transform_consultation_feeds.py` with fail-closed validation, JSON-LD, CSV, CSVW and OPML output.
- [x] 4. Write `scripts/check_consultation_feeds.py`, run by hand only.
- [x] 5. Add the JSON Schema, DCAT catalog entry, `status_datasets.yml` entry and `public/status.json`.
- [x] 6. Add tests for the transform and schema.
- [x] 7. Publish `public/v1.0.0/consultation-feeds/` and `public/latest/consultation-feeds/` with README stating the limits and the five councils left out.
- [x] 8. Update README counts, "Get the data" pages and `public/CHANGELOG.md`.
