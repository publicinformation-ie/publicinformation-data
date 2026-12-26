# apply_exclusion_rules

Tags `match_status: "new"` candidates that a reviewer-agreed rule excludes.
Every row stays in the output and gains `auto_exclusion`: `null`, or
`{"rule", "reason"}`. `export_inventory` removes tagged rows from the
promotion queue unless a reviewer marked them `OK`.

| Rule | Applies to | Excludes |
|---|---|---|
| `appropriate_assessment` | every source | titles with "Appropriate Assessment" plus "determination" or "screening", except guidance, guidelines, practice notes and circulars |
| `gov_ie_no_pdf` | pages on `gov.ie` / `www.gov.ie` only | pages with no PDF link in `<main>`; other file types do not count |

- Reads: predecessor output (`--input`), and fetches each candidate page on
  `www.gov.ie` (network, no paid calls).
- Writes: `output.json`, `errors.json`, `pipeline-status.json`.
- Errors: `DocumentCheckFailed` when a page cannot be fetched or has no
  `<main>`. The candidate is kept for a reviewer, not excluded.
