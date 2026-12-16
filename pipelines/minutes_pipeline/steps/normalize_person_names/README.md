# normalize_person_names

Deterministic fan-in step that normalises motion `proposer`/`seconder` person names to one bare display form per person per council and emits optional canonical councillor identifiers for current-term occurrences. Runs between `canonicalize_motions` and `export_motions`; can also run standalone on an assembled publish file (`{results: [...]}`) for backfill. No network, free; rewrites `proposer`/`seconder` and adds `proposer_councillor_id`/`seconder_councillor_id`.

## What it does

1. **Registry lookup** (`person_names.normalize_person`): uses `persons.json`, keyed by `(public_body_slug, person_key(raw))`, where the key strips titles (`Cllr.`, `Councillor`, `Comhairleoir`, `Cathaoirleach`, `Mayor`, …), punctuation and accents (single-letter initials keep their accent), and rejoins split surname prefixes (`O’ Grady` / `O'Grady`).
   - Registered display form wins (`D. Pender`, `D. Bree`); merged keys listed in `merged_from` redirect to the same display.
   - Unregistered names fall back to a tidy display (titles dropped, whitespace collapsed, apostrophes joined, initials dotted); they are counted in `metadata.unregistered_keys` as the regeneration trigger, not errors.
2. **Guards**: a single shared `is_single_person_value` predicate keeps non-person values out of registry entries, merge candidates and lookup. Multi-person lists (comma/semicolon/ampersand/slash or an `and`/`agus` connector, e.g. `Cllrs. A. One, B. Two`) are tidied only, never registry-merged; role-only values (`Mayor`, `Cathaoirleach`, `An Leas Ardmhéara`, `Príomh Chomhairleoir`) and group/organisation strings (`The group: …`, `Sinn Féin Councillors`, plural-titled collective labels) are kept whitespace-collapsed verbatim because they are recorded text, not a single person's name. `None`/empty stay `None`.
3. **Backfill**: standalone `--input assembled.json --output assembled-normalised.json` on the publish path, then `export_motions` (applies hold-backs). Idempotent: normalising twice yields the same result.
4. **Councillor IDs**: every output record carries `proposer_councillor_id` and `seconder_councillor_id` (string or `null`). An ID is emitted only when the value is a single person whose registry entry carries a `councillor_id` (including merged keys) **and** the occurrence date is a valid ISO date on/after `2024-06-07` (undated, malformed-dated, multi-person and role values stay `null`; the date gate fails closed). Metadata counts these as `councillor_linked` / `councillor_unlinked`; scoped runs count only the scoped body and label the metadata `scope: "scoped"` (unscoped: `"all"`).

## Registry (`persons.json`)

Generated once from the canonical corpus by `generate_persons.py --corpus <output.json> --registry persons.json --review <review.json>`, which also writes Tier-1 candidates (initial↔full, surname-only, spelling pairs) for human review. Approved merges are encoded by hand as `merged_from` + `reason` + `source_method: "manual"`; ambiguous candidates stay unmerged. Regeneration preserves reviewed display/merge fields and `councillor_id`, and lists removed keys. The apply script is the only writer that links entries from roster suggestions.

## Roster review pack (in-step)

Every unscoped `normalize_person_names` run reads the councillors pipeline roster as a side input at `pipelines/councillors_pipeline/steps/canonicalize_roster/output.json` (sibling repo path; run `councillors_pipeline` first) and writes, beside `output.json` in this step directory:

- `roster-review.json` — machine-readable suggestions (new ones default `"approved": false`; individual approvals carried over from an existing pack keep their flag), plus `approve_links: false`, `unsettled`, `not_on_roster`, `stale_links`, caveat and `council_last_update`.
- `roster-review.md` — human digest grouped by council, with suggestion headline counts and a Stale links section.

Both files are gitignored scratch. Tier-1 candidates are computed in-process with `generate_persons.py`'s candidate functions (no `.cache` review file is read). Suggestions come in three kinds:

- `merge` — an ambiguous initial/surname-only/spelling key resolves to one roster councillor with an exact registry target. A roster-driven pass also resolves remaining wholly-current-term initial+surname and surname-only keys directly against roster full names (e.g. `p horgan` → Peter Horgan).
- `display_change` — one roster councillor resolves the key but there is no exact full-name target.
- Both merge and display-change resolution report `registry_name_differs` instead of suggesting when another compatible full-name registry entry shares the surname (for example a competing Michael vs Martin McDermott); the source key stays unsettled for review.
- `link` — an exact-match registry key equals one roster councillor key in the same authority (no ambiguity; one suggestion per key). Multiple roster councillors with the same key are reported as `multiple_roster_matches`, never linked. Exact links consider any registry key with at least one current-term occurrence, including keys that also span earlier terms; the suggestion carries `source_current_term_count` and `source_earlier_term_count` (shown in the digest), and the emission date gate keeps earlier/undated occurrences `null`.

The current-term rule is exact for key-level changes: for `merge` and `display_change`, every corpus occurrence of the key in that council must be a valid date on/after 2024-06-07 (undated or malformed occurrences block it). Keys spanning earlier terms are reported as `spans_earlier_term`, never merged or given display changes. `link` only stores an ID on the key, whose emission is already date-gated per occurrence, so a key spanning earlier terms can still receive an exact-match link; its earlier occurrences stay `null`. Every unlinked registry key with a current-term occurrence is accounted for in exactly one of `suggestions`, `unsettled` (including `spans_earlier_term`) or `not_on_roster` — never silently omitted. Already-settled (merged-away) keys and entries that already carry a `councillor_id` are never re-suggested or overwritten.

**Fail-soft**: the normal output is always written; roster problems become entries in `errors.json` only:

- `RosterMissing` — roster file absent or empty.
- `StaleRoster` — roster `provenance.fetched_at` (max) older than 30 days, or missing/unparseable (freshness cannot be confirmed); the pack is still produced and metadata reports `roster_stale: true`.
- `RosterSuggestFailed` — malformed roster (including a JSON object with no `results` list) or suggestion failure; output preserved, pack not written.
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

Approved merge/display suggestions write `councillor_id`, `source_method: "manual"` and a reason containing "unofficial" onto the affected entry. `approve_links: true` applies every `link` suggestion only when `--roster` is given, re-validating each against that roster (ID exists, authority slug matches the entry, roster name still hashes to the suggestion key); without `--roster`, links are skipped with a summary message. A `link` suggestion individually marked `"approved": true` while `approve_links` is false is skipped with a message naming the class flag. Entries that already carry a different `councillor_id` are never overwritten; prefix mismatches, missing roster records and name drift are reported and skipped. `--roster` must contain a `results` list (or be a JSON list); an object without `results` is rejected.

Regenerating the pack preserves individual `"approved": true` flags by suggestion identity (slug + kind + source/target keys + roster `councillor_id` + `display`) so a pipeline run between approving and applying does not lose pending decisions, while a changed roster ID/display invalidates the old approval. `approve_links` is **not** preserved: class approval resets to `false` on every regeneration and must be re-affirmed against the fresh pack.

After applying, rerun from `normalize_person_names` so `output.json`, the export and published motions pick up the IDs: `uv run python pipelines/minutes_pipeline/process.py pipelines/minutes_pipeline --from normalize_person_names --force --stop-on-error`.

A maintainer may also set `councillor_id` by hand in `persons.json` (for example a `registry_name_differs` case such as roster "Mike Bray" vs registry "Michael Bray"). Registry loading rejects any `councillor_id` whose prefix does not match the entry's `public_body_slug`, and conflicting IDs for one slot (through `merged_from`) are a hard error.

The standalone `suggest_from_roster.py` CLI keeps working for manual runs outside the pipeline; it takes `--roster`, `--corpus`, `--registry`, `--review` and `--out-dir`, and writes the same pack and digest (including `link`/`stale_links`/`approve_links`).

Councillor names come from contactyourtd.ie, an independent, manually maintained aggregator that is not an official source. Its list may lag resignations and co-options. Treat each suggestion as a lead to confirm, not as proof.

## Name-merge review page

Maintainer-driven review of remaining person-name variants (for example Meath first-name typos such as `Michaeal Gallagher` and truncations such as `Dillon Gallagher`). Candidate generation reads the committed registry and the published per-body CSV for counts/date ranges; it proposes `source_key -> target_key` merges (initials, surname-only, surname spellings, full-name typo/nickname/truncation rules) and never writes the registry. Conflicting `councillor_id` entries are skipped fail-closed.

```bash
# 1. Generate candidates (Meath example; outputs under untracked .cache/)
uv run python pipelines/minutes_pipeline/steps/normalize_person_names/name_merge_candidates.py \
  --council meath \
  --registry pipelines/minutes_pipeline/steps/normalize_person_names/persons.json \
  --published-csv public/latest/motions/bodies/meath-county-council.csv \
  --out .cache/name-merge-review/meath-candidates.json

# 2. Serve the local review page (binds 127.0.0.1 only)
uv run python pipelines/minutes_pipeline/steps/normalize_person_names/name_merge_review_server.py \
  --candidates .cache/name-merge-review/meath-candidates.json \
  --decisions .cache/name-merge-review/meath-decisions.json --port 8765
```

Page controls: `Y`/Enter confirm, `N` reject, `U` undo, left/right arrows navigate. Decisions are saved immediately and atomically to `.cache/name-merge-review/meath-decisions.json`; rejects stay in the file and are not re-proposed. For remote access, use an ngrok traffic policy with a random credential (never commit it):

```yaml
on_http_request:
  - actions:
      - type: basic-auth
        config:
          realm: name-merge-review
          credentials:
            - "<random-user>:<random-password>"
          enforce: true
```

Apply only *confirmed* decisions as a manual maintainer write to `persons.json` (rejects are ignored; any skip writes nothing and exits nonzero):

```bash
uv run python pipelines/minutes_pipeline/steps/normalize_person_names/apply_name_merge_decisions.py \
  --decisions .cache/name-merge-review/meath-decisions.json \
  --registry pipelines/minutes_pipeline/steps/normalize_person_names/persons.json \
  --review-label "name-merge review 2026-12-16"
```

## Fail-closed policy

- Missing `persons.json` is fatal — the step does not silently fall back to tidy-only for the whole corpus.
- Duplicate or malformed registry entries raise `ValueError` in `build_lookup`; a registry key or display that does not pass `is_single_person_value` (a multi-person list, group string or role-only value) is also rejected. `build_id_lookup` additionally rejects a `councillor_id` whose `<public_body_slug>/` prefix does not match its entry, and conflicting IDs for one slot.
- Regeneration (`generate_persons.py`) preserves reviewed merges without re-emitting merged-away keys as standalone entries, folds their occurrence counts into the target, keeps only manually reviewed displays, preserves `councillor_id`, and lists removed keys in the review file.
- `errors.json` holds only roster-level entries (`RosterMissing`, `StaleRoster`, `RosterSuggestFailed`, `StaleCouncillorLink`); the registry/roster is never guessed or auto-applied.

## Input / Output

- Input: `canonicalize_motions/output.json` (or an assembled `{results}` file for backfill), `persons.json`, and the councillors roster side input.
- Output: same shape with `metadata.step`, `completed_at`, `scope` (`"all"` or `"scoped"`; the notes counts below cover the scoped body only when scoped), `total_records_output`, `changed`, `registry_hits`, `tier1_merges_applied`, `councillor_linked`, `councillor_unlinked`, `unregistered_keys`, and `roster` (pack counts/scope/fetched_at/stale); `results` with `proposer`/`seconder` normalised and `proposer_councillor_id`/`seconder_councillor_id` added.

## Notable files

- `person_names.py` — pure key/tidy/lookup/normalise functions and `build_id_lookup`.
- `generate_persons.py` — registry + review generator (not part of the pipeline step order); its candidate functions are reused in-process by the step.
- `roster_suggest.py` — suggestion core (`build_suggestions`, current-term date gate, exact links, roster-driven initial/surname pass, pack accounting, stale handling).
- `suggest_from_roster.py` — standalone CLI and shared `render_digest`.
- `apply_roster_suggestions.py` — maintainer-run apply script (individual approvals + validated bulk links).
- `name_merge_candidates.py` — proposed name-merge candidates with published counts/date ranges.
- `name_merge_review_server.py` — localhost review page and atomic decisions persistence.
- `apply_name_merge_decisions.py` — fail-closed apply script for confirmed review decisions.
- `persons.json` — committed reviewed registry.
- `--public-body` scoping uses `merge_replacing_body` (shape-b merge-back).
