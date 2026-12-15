# Design: minutes-vocabulary-normalisation

## Intent

One display form per person per council in the motions dataset, reached by
deterministic rules where the source text allows it and by a human-reviewed
mapping table where it does not. Corpus evidence (2026-12-15 audit,
`.cache/motions-vocab-audit-2026-12-15/`):

| Field | Published distinct | After deterministic normalisation |
|---|---|---|
| `status` | 6 | 6 — already minimal; no change |
| `meeting_type` | 3 | 3 — no change |
| `municipal_district` | 20 | 20 — no change |
| `proposer` (per body) | 5,890 raw forms | 3,437 title/punctuation-normalised keys |
| `seconder` (per body) | (included above) | — |
| `committee` | 25 | out of scope (changes `motion_id` URIs) |

## Goals / non-goals

Goals:

- Every `proposer`/`seconder` value is the bare name (no `Cllr.`/`Councillor`/
  `Comhairleoir`/role prefix), with one spelling per (body, person).
- Unambiguous initial↔full-name and obvious misspelling variants merged, via a
  reviewed table — never by edit-distance or surname alone.
- Ambiguous forms left exactly as recorded (tidied only) and listed for review.
- Normalisation is a **separate pipeline step** (`normalize_person_names`)
  between `canonicalize_motions` and `export_motions`, with its own
  execution, outputs and registry — distinct from canonicalisation. It is
  applied to new motions in-pipeline and to the assembled publish file
  (published-verbatim + new) standalone for the backfill, idempotently.

Non-goals:

- No schema change (no person IDs/URIs, no splitting multi-proposer strings
  such as `Cllrs. A. Baker Bashua, M. Howard, …` — tidied, kept as one string).
- No committee/district renaming (URI impact; separate follow-up change).
- No resolving role-only values (`Mayor`, `Cathaoirleach` alone) to the person
  who held the role — that is inference from other records, not recorded text.
- No re-extraction of any file.

## Approach

### 1. `person_names.py` (new, in `steps/normalize_person_names/`)

Pure functions, unit-tested:

- `person_key(raw) -> str`: lowercase, strip accents, remove punctuation,
  collapse whitespace; drop title tokens anywhere in the string
  (`councillor(s)`, `councilor`, `cllr(s)`, `clr`, `comhairleoir`, `príomh
  comhairleoir`, `cathaoirleach`, `leas cathaoirleach`, `mayor`, `chair`,
  `mr/mrs/ms/dr`, `senator`, `td`); rejoin split surname prefixes
  (`o grady`→`ogrady`, `mac manus`→`macmanus`, `mc donald`→`mcdonald`) so
  spacing variants share a key. The key is for matching only, never published.
- `tidy_display(raw) -> str`: deterministic fallback display — title-strip,
  collapse whitespace, remove spaces around apostrophes/hyphens inside
  tokens, dotted initials (`D Bree`→`D. Bree`, `D.Bree`→`D. Bree`), preserve
  case and accents of the remaining name.
- `normalise_person(raw, body_slug, registry) -> str`: registry lookup by
  `(body_slug, person_key(raw))`; on hit return the registered display form
  (following Tier-1 merges); on miss return `tidy_display(raw)`. `None`/empty
  stays `None`. Idempotent: normalising a normalised value returns it unchanged.

### 2. `persons.json` registry (new, committed, in `steps/normalize_person_names/`)

List of entries, following the `resolve_meeting_date/override.json`
convention (`source_method`, `reason` on reviewed merges):

```json
{"public_body_slug": "sligo", "key": "d bree", "display": "D. Bree",
 "merged_from": [], "count": 1617}
```

- `display` = the bare name form chosen from the corpus (most frequent
  title-stripped form for that key in that body; reviewer may correct).
- `merged_from` = additional keys merged into this person (Tier 1, reviewed).
  Reverse-lookup at runtime. Every merge entry carries a `reason`.
- ~3,400 entries expected. Generated once by a new step-local tool
  (`generate_persons.py`, next to `status.py`-style helpers) from
  `extract_motions/output.json` + `public/motions/*.json`; regeneration
  preserves existing reviewed `display`/`merged_from` entries.

### 3. Tier-1 candidate generation and human review

The generator also emits a review file (gitignored, in `.cache/`) with
evidence per candidate — occurrence counts, first/last meeting dates, body:

- **Initial ↔ full name:** per body, an initial-form key with exactly one
  compatible full-form key (412 cases). The 60 ambiguous ones (multiple
  compatible full forms, e.g. `B. Connolly`) are listed but never merged
  unless the reviewer supplies specific evidence.
- **Surname-only → person:** only where the surname belongs to exactly one
  known person in that body **and** the surname-only occurrences fall inside
  that person's active date range. (1,464 of 6,997 occurrences meet the
  uniqueness test at corpus level; date-range evidence decides the rest.)
- **Surname spellings:** near-duplicate surnames listed with counts for the
  reviewer to confirm or reject individually (e.g. `McGuiness` 8 →
  `McGuinness`; `Kelliher`/`Kelleher` in Kerry stay separate unless the
  reviewer confirms from the minutes that they are one person).

The reviewer (maintainer) edits `persons.json` directly — approving a merge
means adding the losing key to `merged_from` with a reason. No merge lands
without that explicit entry. This follows the repo principle: never guess;
write the ruling down.

### 4. A separate step: `normalize_person_names`

Normalisation is its own pipeline step, inserted between
`canonicalize_motions` and `export_motions` in `pipeline.json` (13 steps).
Separate execution and treatment from canonicalisation: its own
`process.py`, `output.json`, `errors.json`, registry and tests; it can be
re-run or backfilled without re-running canonicalisation, and canonicalisation
keeps its current meaning (IDs, status, dedupe).

- **In-pipeline:** default input is `canonicalize_motions/output.json`
  (`{metadata, results}`); output is the same shape with proposer/seconder
  normalised and `metadata` notes (counts: records changed, registry hits,
  Tier-1 merges applied, unregistered keys). `canonicalize_motions` output
  stays raw, so its existing tests and behaviour are untouched.
- **Backfill (standalone):** the publish path assembles previously published
  motions verbatim (`public/motions/*.json`) plus new motions
  (`assembled.json`, also `{results}`) — verbatim records never passed through
  canonicalisation. The same step is run standalone on that file
  (`--input assembled.json --output assembled-normalised.json`) before
  `export_motions`, so both populations pass through one normalisation point.
  Idempotency makes re-running it on already-normalised input harmless.
- `export_motions` and `scripts/transform_motions.py`: unchanged. Export
  keeps only its hold-back role; transform keeps reading export output.
- Registry loaded from the step dir like `resolve_meeting_date` loads
  `override.json`. Scoped `--public-body` runs use the same committed registry.
- Pipeline docs regenerated (`scripts/generate_pipeline_docs.py`) and the
  minutes pipeline README step table updated for the new step.

### 5. Committees — explicitly deferred

Kilkenny LCDC has 5 name forms over 140 motions (including filename junk
`minutes-of-kilkenny-lcdc Committee`); Cavan SPCs differ by `&`/`and`/comma.
Renaming changes the slug segment of `motion_id` and therefore published
URIs (`id` in the CSV/JSON-LD). That needs a dataset-version decision and ID
migration, so it becomes a separate follow-up change
(`minutes-committee-vocabulary`) rather than being smuggled into this one.
Recorded here so the deferral is a decision, not an oversight.

## Acceptance tests

1. **Motion-by-motion diff** of new export vs current published baseline:
   identical `motion_id` set, identical counts per body/status, and the *only*
   changed fields anywhere are `proposer`/`seconder`. Every distinct
   `(old → new)` person mapping is listed in the PR description and is either
   title/punctuation tidying or a reviewed registry merge.
2. **Vocabulary counts:** per-body distinct proposer forms in the new dataset
   equal the registry/fallback expectation (≈3,437 keys before Tier-1 merges;
   final number reported in the PR).
3. **Unit tests** in a new `tests/test_normalize_person_names.py` (pure
   functions + step runner): each title prefix stripped (incl. `Comhairleoir`,
   `Cllr` without dot, mid-string titles), apostrophe/spacing variants
   coalesce, dotted-initial tidying, registry display wins, Tier-1 merge
   redirects, ambiguous and multi-person strings tidied but not merged/split,
   `None` preserved, idempotency (`normalise(normalise(x)) == normalise(x)`),
   and scoped `--public-body` filtering.
4. **Regression:** existing canonicalize/export tests pass unchanged (their
   steps are not modified); `pipeline_status.py`
   reports minutes `up_to_date` after the run; `transform_motions.py` runs
   clean and `public/` diff touches only proposer/seconder values plus
   `dct:modified`.

## Versioning and publication

Person-name tidying is a content fix to existing fields: no
`owl:versionInfo` bump (`public/catalog/dataset-motions.ttl` untouched except
the auto-stamped `dct:modified`), one `public/CHANGELOG.md` entry. Publish
via the normal path on merge (user merges; PR description carries the full
old→new mapping list for review before merging).

## Risks and mitigations

- **False merge of two people** (same initial+surname, successive terms):
  Tier-1 merges require reviewed entries with date evidence; ambiguous cases
  stay unmerged. Registry is diffable JSON in git — every merge is auditable.
- **Display form worse than source** (frequency picks `Mac Manus` over
  `MacManus`): reviewer can correct any `display` entry; the PR lists the
  chosen form per key for the changed population.
- **Registry drift** as new files are extracted: fallback `tidy_display`
  keeps new names sane; regenerate+review is a documented, repeatable step
  (and unregistered-key counts are a visible review trigger).
- **Published-corpus regression:** acceptance test 1 diffs against the live
  baseline before anything is merged; `public/motions/*.json` rewrite must
  show proposer/seconder-only changes.

## My calls (correct me at approval)

- **Separate step** `normalize_person_names` between `canonicalize_motions`
  and `export_motions`, rather than wiring into either (maintainer-decided,
  2026-12-15). Canonicalisation output stays raw; backfill runs the step
  standalone on the assembled publish file.
- Display form is the **bare name** — titles dropped, not standardised to
  `Cllr.`. `proposer` is documented as "Councillor who proposed"; the column
  semantics do not require the honorific.
- **Committees deferred** to their own change (above).
- **Multi-person and role-only strings tidied, not split or resolved.**
- Surname-only merges allowed only as reviewed Tier-1 entries with
  date-range evidence.
