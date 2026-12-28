# departmentunits_pipeline

Builds the `department-units` dataset: the units of the 18 government departments and
their links to public bodies. No network access and no paid steps.

## Capture (by hand, outside the pipeline)

gov.ie refuses scripted downloads. Do not work around that. Save pages with a browser
or a page-reading tool into `data/html/` (gitignored, because pages name officials):

    data/html/departments/<department-slug>/page.html
    data/html/roles/<department-slug>/<role>.html

Then reduce them to the committed, name-free JSON:

    uv run python scripts/capture_department_units.py departments --retrieved YYYY-MM-DD
    uv run python scripts/capture_department_units.py roles --retrieved YYYY-MM-DD

Re-capturing `roles` rewrites a department's file from the pages present, so keep every
saved page for that department. Pages not yet saved are listed in
[role-pages-not-saved.md](role-pages-not-saved.md).

The saved pages exist only on the machine that saved them, so keep a copy outside any
temporary worktree. gov.ie answered HTTP 405 after about 40 role pages in one batch;
save the rest from a browser.

## Run

    uv run python pipelines/departmentunits_pipeline/process.py pipelines/departmentunits_pipeline --force --stop-on-error
    uv run python scripts/transform_department_units.py
    uv run python scripts/report_department_units.py --department department-of-transport

| Step | Does | Reviewed input |
|---|---|---|
| `parse_unit_roles` | Splits job titles into grade and unit | `grades.json` |
| `resolve_units` | Merges units and sets parents | `override.json` |
| `propose_body_links` | Proposes links; publishes nothing | `short_names.json` |
| `apply_links` | Publishes confirmed links only | `review.json` |

A new or changed proposal shows up as `undecided_proposal` in `apply_links/errors.json`.
A decision whose proposal has disappeared stops the run.

## Open items (after release 1.0.0, 2026-12-28)

- 40 role pages are not saved, so links are thin for Health, Housing, Justice, Public
  Expenditure and Transport.
- "Pesticides Control" is listed under both Agriculture and Justice. It is published as
  the pages show it; the publisher has been asked.
- Unsettled items are in `steps/resolve_units/errors.json` after a run: titles naming no
  clear unit, and two units listed under two divisions.
- Some similar names are kept as separate units because the pages do not settle them,
  e.g. "Legislation" and "Legislation Division" (Justice).
- A second round could search reviews and oversight agreements for links.

Design and plan: `openspec/changes/archive/2026-12-28-add-department-units-dataset/`.
