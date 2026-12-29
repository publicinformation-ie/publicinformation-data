# fill_foi_emails

Gives an FOI email to FOI-subject bodies that have none, from foi.gov.ie (the Government's official FOI directory) or a hand-checked override. No network, no cost.

## What it does

For each FOI-subject body, in order:

1. An `override.json` record is used. It wins over scraped emails.
2. A body whose scraped email `export_status` would publish gets nothing.
3. Otherwise the directory address is used, only if the body's entries hold exactly one distinct address (ignoring case), and it is a full valid address, not withdrawn and not a named person's. Nothing is repaired; the published case is kept.

A named person's address is one whose local part contains a name token (3+ letters, accents ignored) from the officer name, unless `foi` or `freedom` is a label of the local part (`murphy.foi@`).

## Input

Read by path (the `--input` argument is not used):

- `find_public_bodies_subject_to_foi/output.json`
- `get_foi_emails/output.json`, `find_foi_email_pages/output.json`
- `export_status/withdrawn.json`
- `pipelines/foigovie_pipeline/steps/apply_overrides/output.json` (required)

The step is in `always_run`, because the runner can only compare one input's mtime.

## Output

`output.json` — `{ metadata, results: [...] }`. Each record: `public_body_id`, `name`, `foi_email`, `email_status` (`found`), `source` (`override` or `foi.gov.ie`), `source_url`, and `overridden: true` for overrides. `export_status` merges it last; `source_url` appears in `pipeline-data.json` but not in the public-bodies CSV/JSON.

## Errors

`errors.json` is rewritten each run: `NoDirectoryEntry`, `InvalidDirectoryEmail`, `ConflictingDirectoryEmails`, `NamedPersonDirectoryEmail`, `WithdrawnDirectoryEmail`, `OverrideNotApplied` (override for a body not subject to FOI).

## Overrides

Every entry in `override.json` needs `public_body_id`, `name`, `foi_email`, `source_url` and `reason`. A missing field, an invalid address or URL, or a second entry for a body stops the step.
