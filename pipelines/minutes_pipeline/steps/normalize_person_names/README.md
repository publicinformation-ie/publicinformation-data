# normalize_person_names

Deterministic fan-in step that normalises motion `proposer`/`seconder` person names to one bare display form per person per council and emits optional canonical councillor identifiers for current-term occurrences. Runs between `canonicalize_motions` and `export_motions`; can also run standalone on an assembled publish file (`{results: [...]}`) for backfill. No network, free; rewrites `proposer`/`seconder` and adds `proposer_councillor_id`/`seconder_councillor_id`.

## What it does

1. **Registry lookup** (`person_names.normalize_person`): uses `persons.json`, keyed by `(public_body_slug, person_key(raw))`, where the key strips titles (`Cllr.`, `Councillor`, `Comhairleoir`, `Cathaoirleach`, `Mayor`, …), punctuation and accents (single-letter initials keep their accent), and rejoins split surname prefixes (`O’ Grady` / `O'Grady`).
   - Registered display form wins (`D. Pender`, `D. Bree`); merged keys listed in `merged_from` redirect to the same display.
   - Unregistered names fall back to a tidy display (titles dropped, whitespace collapsed, apostrophes joined, initials dotted); they are counted in `metadata.unregistered_keys` as the regeneration trigger, not errors.
2. **Guards**: a single shared `is_single_person_value` predicate keeps non-person values out of registry entries, merge candidates and lookup. Multi-person lists (comma/semicolon/ampersand/slash or an `and`/`agus` connector, e.g. `Cllrs. A. One, B. Two`) are tidied only, never registry-merged; role-only values (`Mayor`, `Cathaoirleach`, `An Leas Ardmhéara`, `Príomh Chomhairleoir`) and group/organisation strings (`The group: …`, `Sinn Féin Councillors`, plural-titled collective labels) are kept whitespace-collapsed verbatim because they are recorded text, not a single person's name. `None`/empty stay `None`.
3. **Backfill**: standalone `--input assembled.json --output assembled-normalised.json` on the publish path, then `export_motions` (applies hold-backs). Idempotent: normalising twice yields the same result.
4. **Councillor IDs**: every output record carries `proposer_councillor_id` and `seconder_councillor_id` (string or `null`). An ID is emitted only when the value is a single person whose registry entry carries a `councillor_id` (including merged keys) **and** the occurrence date is on/after `2024-06-07` (undated occurrences stay `null`; multi-person/role values stay `null`). Metadata counts these as `councillor_linked` / `councillor_unlinked` (scoped runs count only the scoped body).

## Registry (`persons.json`)

Generated once from the canonical corpus by `generate_persons.py --corpus <output.json> --registry persons.json --review <review.json>`, which also writes Tier-1 candidates (initial↔full, surname-only, spelling pairs) for human review. Approved merges are encoded by hand as `merged_from` + `reason` + `source_method: "manual"`; ambiguous candidates stay unmerged. Regeneration preserves reviewed display/merge fields and `councillor_id`, and lists removed keys. The apply script is the only writer that links entries from roster suggestions.

## Roster review pack (in-step)

Every unscoped `normalize_person_names` run reads the councillors pipeline roster as a side input at `pipelines/councillors_pipeline/steps/canonicalize_roster/output.json` (sibling repo path; run `councillors_pipeline` first) and writes, beside `output.json` in this step directory:

- `roster-review.json` — machine-readable suggestions, all `"approved": false`, plus `approve_links: false`, `unsettled`, `not_on_roster`, `stale_links`, caveat and `council_last_update`.
- `roster-review.md` — human digest grouped by council, with suggestion headline counts and a Stale links section.

Both files are gitignored scratch. Tier-1 candidates are computed in-process with `generate_persons.py`'s candidate functions (no `.cache` review file is read). Suggestions come in three kinds:

- `merge` — an ambiguous initial/surname-only/spelling key resolves to one roster councillor with an exact registry target.
- `display_change` — one roster councillor resolves the key but there is no exact full-name target.
- `link` — an exact-match registry key equals one roster councillor key in the same authority (no ambiguity; one suggestion per key). Multiple roster councillors with the same key are reported as `multiple_roster_matches`, never linked.

The current-term rule is exact: every corpus occurrence of the key in that council must be dated on/after 2024-06-07 (undated occurrences block it). Keys spanning earlier terms are reported as `spans_earlier_term`, never merged or linked. Already-settled (merged-away) keys and entries that already carry a `councillor_id` are never re-suggested or overwritten.

**Fail-soft**: the normal output is always written; roster problems become entries in `errors.json` only:

- `RosterMissing` — roster file absent or empty.
- `StaleRoster` — roster `provenance.fetched_at` (max) older than 30 days; the pack is still produced.
- `RosterSuggestFailed` — malformed roster or suggestion failure; output preserved, pack not written.
- `StaleCouncillorLink` — one entry per affected authority when a stored `councillor_id` in `persons.json` is no longer on the roster (`stale_links` lists the keys and stored IDs).

Stored stale IDs are still emitted as stored (never silently changed). Clearing a stale link is a manual edit of `councillor_id` in `persons.json`; fix the entry and rerun from `normalize_person_names`. With `--public-body` the pack is not generated or overwritten (metadata reports `roster.scope: "scoped"` and `pack_written: false`), so a partial run cannot clobber a full-corpus pack; ID emission for that body is unaffected.

### Approval loop

Read `roster-review.md` / `roster-review.json` in this step directory, then:

1. For `merge` and `display_change` suggestions you accept, set `"approved": true` on the chosen suggestions in `roster-review.json` (individual approval).
2. For the exact-match class, set the top-level `"approve_links": true` in `roster-review.json` (class approval; re-affirm on each fresh pack). Exact-match links still require the apply-time roster check below.
3. Run the apply script against the roster:

```bash
python apply_roster_suggestions.py \
  --review-file pipelines/minutes_pipeline/steps/normalize_person_names/roster-review.json \
  --registry pipelines/minutes_pipeline/steps/normalize_person_names/persons.json \
  --roster pipelines/councillors_pipeline/steps/canonicalize_roster/output.json
```

Approved merge/display suggestions write `councillor_id`, `source_method: "manual"` and a reason containing "unofficial" onto the affected entry. `approve_links: true` applies every `link` suggestion only when `--roster` is given, re-validating each against that roster (ID exists, authority slug matches the entry, roster name still hashes to the suggestion key); without `--roster`, links are skipped with a summary message. Entries that already carry a different `councillor_id` are never overwritten; prefix mismatches, missing roster records and name drift are reported and skipped.

Regenerating the pack preserves individual `"approved": true` flags by suggestion identity (slug + kind + source/target keys) so a pipeline run between approving and applying does not lose pending decisions. `approve_links` is **not** preserved: class approval resets to `false` on every regeneration and must be re-affirmed against the fresh pack.

After applying, rerun from `normalize_person_names` so `output.json`, the export and published motions pick up the IDs: `uv run python pipelines/minutes_pipeline/process.py pipelines/minutes_pipeline --from normalize_person_names --force --stop-on-error`.

A maintainer may also set `councillor_id` by hand in `persons.json` (for example a `registry_name_differs` case such as roster "Mike Bray" vs registry "Michael Bray"). Registry loading rejects any `councillor_id` whose prefix does not match the entry's `public_body_slug`, and conflicting IDs for one slot (through `merged_from`) are a hard error.

The standalone `suggest_from_roster.py` CLI keeps working for manual runs outside the pipeline; it takes `--roster`, `--corpus`, `--registry`, `--review` and `--out-dir`, and writes the same pack and digest (including `link`/`stale_links`/`approve_links`).

Councillor names come from contactyourtd.ie, an independent, manually maintained aggregator that is not an official source. Its list may lag resignations and co-options. Treat each suggestion as a lead to confirm, not as proof.

## Fail-closed policy

- Missing `persons.json` is fatal — the step does not silently fall back to tidy-only for the whole corpus.
- Duplicate or malformed registry entries raise `ValueError` in `build_lookup`; a registry key or display that does not pass `is_single_person_value` (a multi-person list, group string or role-only value) is also rejected. `build_id_lookup` additionally rejects a `councillor_id` whose `<public_body_slug>/` prefix does not match its entry, and conflicting IDs for one slot.
- Regeneration (`generate_persons.py`) preserves reviewed merges without re-emitting merged-away keys as standalone entries, folds their occurrence counts into the target, keeps only manually reviewed displays, preserves `councillor_id`, and lists removed keys in the review file.
- `errors.json` holds only roster-level entries (`RosterMissing`, `StaleRoster`, `RosterSuggestFailed`, `StaleCouncillorLink`); the registry/roster is never guessed or auto-applied.

## Input / Output

- Input: `canonicalize_motions/output.json` (or an assembled `{results}` file for backfill), `persons.json`, and the councillors roster side input.
- Output: same shape with `metadata.step`, `completed_at`, `total_records_output`, `changed`, `registry_hits`, `tier1_merges_applied`, `councillor_linked`, `councillor_unlinked`, `unregistered_keys`, and `roster` (pack counts/scope/fetched_at/stale); `results` with `proposer`/`seconder` normalised and `proposer_councillor_id`/`seconder_councillor_id` added.

## Notable files

- `person_names.py` — pure key/tidy/lookup/normalise functions and `build_id_lookup`.
- `generate_persons.py` — registry + review generator (not part of the pipeline step order); its candidate functions are reused in-process by the step.
- `roster_suggest.py` — suggestion core (`build_suggestions`, current-term rule, link/stale handling).
- `suggest_from_roster.py` — standalone CLI and shared `render_digest`.
- `apply_roster_suggestions.py` — maintainer-run apply script (individual approvals + validated bulk links).
- `persons.json` — committed reviewed registry.
- `--public-body` scoping uses `merge_replacing_body` (shape-b merge-back).
