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
`openspec/changes/add-department-units-dataset/role-pages-not-saved.md`.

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
