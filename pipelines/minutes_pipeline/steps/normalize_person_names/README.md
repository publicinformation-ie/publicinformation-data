# normalize_person_names

Deterministic fan-in step that normalises motion `proposer`/`seconder` person names to one bare display form per person per council. Runs between `canonicalize_motions` and `export_motions`; can also run standalone on an assembled publish file (`{results: [...]}`) for backfill. No network, free, only touches `proposer` and `seconder`.

## What it does

1. **Registry lookup** (`person_names.normalize_person`): uses `persons.json`, keyed by `(public_body_slug, person_key(raw))`, where the key strips titles (`Cllr.`, `Councillor`, `Comhairleoir`, `Cathaoirleach`, `Mayor`, …), punctuation and accents (single-letter initials keep their accent), and rejoins split surname prefixes (`O’ Grady` / `O'Grady`).
   - Registered display form wins (`D. Pender`, `D. Bree`); merged keys listed in `merged_from` redirect to the same display.
   - Unregistered names fall back to a tidy display (titles dropped, whitespace collapsed, apostrophes joined, initials dotted); they are counted in `metadata.unregistered_keys` as the regeneration trigger, not errors.
2. **Guards**: a single shared `is_single_person_value` predicate keeps non-person values out of registry entries, merge candidates and lookup. Multi-person lists (comma/semicolon/ampersand/slash or an `and`/`agus` connector, e.g. `Cllrs. A. One, B. Two`) are tidied only, never registry-merged; role-only values (`Mayor`, `Cathaoirleach`, `An Leas Ardmhéara`, `Príomh Chomhairleoir`) and group/organisation strings (`The group: …`, `Sinn Féin Councillors`, plural-titled collective labels) are kept whitespace-collapsed verbatim because they are recorded text, not a single person's name. `None`/empty stay `None`.
3. **Backfill**: standalone `--input assembled.json --output assembled-normalised.json` on the publish path, then `export_motions` (applies hold-backs). Idempotent: normalising twice yields the same result.

## Registry (`persons.json`)

Generated once from the canonical corpus by `generate_persons.py --corpus <output.json> --registry persons.json --review <review.json>`, which also writes Tier-1 candidates (initial↔full, surname-only, spelling pairs) for human review. Approved merges are encoded by hand as `merged_from` + `reason` + `source_method: "manual"`; ambiguous candidates stay unmerged. Remaining research (councillor lists) is noted in `openspec/changes/minutes-vocabulary-normalisation/followups.md`. Regeneration preserves reviewed display/merge fields and lists removed keys.

## Roster-backed suggestions

`suggest_from_roster.py` uses the councillors pipeline roster
(`pipelines/councillors_pipeline/`) to suggest merges/displays for the
Tier-1 ambiguous cases (initial forms, surname-only keys, spelling pairs).
It only ever **suggests** — a maintainer approves each suggestion in
`roster-review.json` (`"approved": true`) and
`apply_roster_suggestions.py` applies the approved ones to `persons.json`
as manual merges. Unapproved suggestions and stale ones are left alone.

```bash
python suggest_from_roster.py --roster <canonicalize_roster/output.json> \
  --corpus <canonicalize_motions/output.json> --registry persons.json \
  --review <review-candidates.json> --out-dir <dir>   # writes roster-review.json/.md
# review the digest, set "approved": true on suggestions to accept, then:
python apply_roster_suggestions.py --review-file <dir>/roster-review.json --registry persons.json
```

Current-term rule: a key is only suggested if **every** corpus occurrence
in that council is dated on/after 2024-06-07 (local elections); keys
spanning earlier terms are reported as `spans_earlier_term`, never merged.
The tool never creates registry entries (regeneration would drop them);
with no exact full-name target it suggests a display change instead, and
when the registry name differs from the roster (e.g. "Mike" vs
"Michael Bray") it reports `registry_name_differs` rather than guessing.

Councillor names come from contactyourtd.ie, an independent, manually maintained aggregator that is not an official source. Its list may lag resignations and co-options. Treat each suggestion as a lead to confirm, not as proof.

## Fail-closed policy

- Missing `persons.json` is fatal — the step does not silently fall back to tidy-only for the whole corpus.
- Duplicate or malformed registry entries raise `ValueError` in `build_lookup`; a registry key or display that does not pass `is_single_person_value` (a multi-person list, group string or role-only value) is also rejected.
- Regeneration (`generate_persons.py`) preserves reviewed merges without re-emitting merged-away keys as standalone entries, folds their occurrence counts into the target, keeps only manually reviewed displays, and lists removed keys in the review file.
- `errors.json` is written as `[]`; the step records counts, not errors.

## Input / Output

- Input: `canonicalize_motions/output.json` (or an assembled `{results}` file for backfill).
- Output: same shape with `metadata.step`, `completed_at`, `total_records_output`, `changed`, `registry_hits`, `tier1_merges_applied`, `unregistered_keys`, and `results` with only `proposer`/`seconder` rewritten.

## Notable files

- `person_names.py` — pure key/tidy/lookup/normalise functions.
- `generate_persons.py` — registry + review generator (not part of the pipeline step order).
- `persons.json` — committed reviewed registry.
- `--public-body` scoping uses `merge_replacing_body` (shape-b merge-back).
