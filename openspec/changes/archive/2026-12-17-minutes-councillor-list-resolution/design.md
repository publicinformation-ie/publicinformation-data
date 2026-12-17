# Design: minutes-councillor-list-resolution

Status: draft for maintainer approval (2026-12-15). Follows
`openspec/changes/archive/2026-12-17-minutes-vocabulary-normalisation/followups.md` (on branch
`feat/minutes-vocabulary-normalisation`).

## Intent

The motions dataset names each proposer and seconder. The
`normalize_person_names` step (branch `feat/minutes-vocabulary-normalisation`,
almost merged) coalesces name variants per council using corpus evidence
only. The Tier-1 review on 2026-12-15 left these deliberately unresolved:

- 63 ambiguous initial forms (`C. Kelly` fits two full names in one council),
- 30 surname-spelling pairs (`McGuiness`/`McGuinness`: typo or two people?),
- 499 ambiguous surname-only keys (`Brady` alone, several Bradys known).

Corpus statistics cannot settle these. An external list of who sits on each
council can. This change adds that list and uses it to **suggest** merges
for a human to approve. It does not merge anything automatically.

## Goals

1. A new `councillors_pipeline` that builds a list of the **current**
   councillors of all 31 local authorities (elected June 2024, plus any
   co-options since), one record per councillor, with provenance.
2. A review tool that reads that list together with the person registry
   (`persons.json`) and the motions corpus, and writes **suggested merges**
   plus the reason each case could not be settled.
3. The maintainer approves suggestions in a batch and applies them to
   `persons.json` as manual merges, exactly as with the Tier-1 review.

## Non-goals

- **Earlier terms (2014–19, 2019–24).** Settling names from those terms needs
  historical sources (election results, co-option records) and is a separate
  task.
- **Scraping council websites.** The maintainer will build an official
  per-council source separately and in parallel. This change must make that
  source easy to swap in later (see D2), but does not build it.
- **Publishing the list as a dataset.** Nothing goes to `public/`, and no
  catalogue entry is created. The source is unofficial and its reuse terms
  are unknown.
- **Changing the `persons.json` schema** (for example, merges that apply
  only to a date range). Merges stay key-level (see D6).
- **Junk artifacts** in the spelling pairs (Limerick single-letter
  "surnames", `c 6 conchuir`). These remain review items for the existing
  step.

## Anti-goals (failure even if it "works")

- Any merge reaching `persons.json` without the maintainer approving it.
- A suggestion that applies a current-term identity to an occurrence from an
  earlier term.
- Hiding that the source is unofficial anywhere a suggestion or record is
  read.
- Touching files on `feat/minutes-vocabulary-normalisation` before that
  branch merges.

## Constraints

- The project's data principle applies: if a value cannot be matched with
  confidence, write an error and leave it for a human. Don't guess.
- No paid steps (no LLM, no Apify).
- Councillor IDs use the existing form `<council_slug>/<name-slug>`, with the
  slug rule in `pipelines/minutes_pipeline/reference/build_councillor_reference.py:57`
  applied to the normalised name. These IDs are already used in
  `pipelines/minutes_pipeline/reference/councillors.csv` (Meath) and
  `pipelines/spc_pipeline/reference/councillors.json` (Kildare, Westmeath).
- The work must proceed in parallel with the normalisation branch without
  conflicts.

## Source: contactyourtd.ie (unofficial)

Checked on 2026-12-15:

- `https://www.contactyourtd.ie/councillors` lists all 31 councils and 947
  councillors. The statutory total is 949 seats.
- Each council page (`/councillors/council/<council-slug>`) links to its
  local electoral area (LEA) pages (`/councillors/district/lea/<lea-slug>`).
  The council page states a "Last update" date (Cavan: 3rd September, 2026)
  and the note: *"We manually update this list of councillors … because
  there is no official central database, sudden changes like resignations or
  new appointments can be difficult to track immediately, meaning occasional
  inaccuracies may occur."*
- Each LEA page embeds a CSV (`first_name,last_name,email`) and one card per
  councillor carrying a party code attribute (`party="FG"`). Names are
  printed carefully (`Winston J.`, `TP O'Reilly`, `Shane P O’Reilly`), with
  HTML entities and mixed apostrophes.
- The site says it is *"an independent service, not officially affiliated
  with the Government of Ireland."* It has no robots.txt and no stated reuse
  terms.

**Caveat (must appear verbatim or in substance in the pipeline README, in
every record's provenance, and at the top of every review file):**

> Councillor names come from contactyourtd.ie, an independent, manually
> maintained aggregator that is not an official source. Its list may lag
> resignations and co-options. Treat each suggestion as a lead to confirm,
> not as proof.

## Approaches considered

| Approach | Trade-off | Outcome |
|---|---|---|
| A. New `councillors_pipeline` (fetch → canonicalise → overrides) | Re-runnable, reviewable, independent of the minutes branch; becomes a dataset later | **Chosen** |
| B. One-off hand-curated committed list | Fastest; goes stale, can't be refreshed, weak as a dataset | Rejected |
| C. A new step inside `minutes_pipeline` | Collides with the in-flight normalisation branch; the list is useful beyond minutes | Rejected |
| Source: official council pages, aggregator as cross-check | Official provenance; 31 different site layouts, slow and error-prone | Deferred: the maintainer does this in parallel |
| Source: contactyourtd.ie only | One uniform format, fast; unofficial, possibly stale | **Chosen for now**, with the caveat |

Merges are **suggested** for review, not applied automatically. An entry on
the current list proves only that someone sits on the council today, not who
spoke at a given meeting. A councillor who resigned in 2025 would be missing
from the list, and an automatic merge would then be confidently wrong.

## Design

### Part 1: `pipelines/councillors_pipeline/` (branch `feat/councillor-roster`, off `main`; can start now)

`pipeline.json`:

```json
{
  "refresh_target_days": 30,
  "steps": [
    "/pipelines/minutes_pipeline/steps/find_local_authorities",
    "fetch_councillor_roster",
    "canonicalize_roster"
  ]
}
```

No `paid_steps`. Run with the shared runner, like every other pipeline.

**D1. `fetch_councillor_roster`**
- Fetches the index page, then the 31 council pages, then each LEA page
  (about 200 requests). It uses `src/lib/http_utils.fetch` with that file's
  default user agent and per-domain rate limit; the builder may raise the
  delay to be polite.
- It takes an injectable `fetcher`, following the pattern in
  `spc_pipeline/steps/find_spc_minutes_files/process.py:49`, so tests run
  against saved HTML.
- Council → authority mapping is a committed `council_map.json`: 31 entries
  mapping the contactyourtd council slug to our authority `slug` from
  `find_local_authorities`. The step exits fatally if any of our 31
  authorities is unmapped, or if the site lists a council not in the map.
  This is deterministic and reviewable; no fuzzy name matching.
- One raw record per councillor: `{authority_slug, public_body_id,
  lea_name, lea_slug, first_name, last_name, party_code, source_url (LEA
  page), council_last_update (ISO date parsed from the council page),
  fetched_at}`.
- **Emails are not stored.** They aren't needed, so we don't keep them
  (data minimisation).
- Checks; a failure writes to `errors.json` and the record or LEA is skipped,
  never guessed:
  - The CSV row count must equal the card count on the LEA page and the
    "N councillors" count shown for that LEA on the council page.
  - Each CSV row must pair with a card. Party codes are attached by position
    only if the counts agree; otherwise `party_code` is null and an error is
    logged.
  - A missing or unparseable "Last update" date, or an empty CSV, is an
    error.
- HTML entities are decoded. Names are otherwise kept exactly as printed.

**D2. `canonicalize_roster`**
- Output: one record per councillor:
  ```json
  {"councillor_id": "cavan/philip-brady", "name": "Philip Brady",
   "first_name": "Philip", "last_name": "Brady",
   "authority_slug": "cavan", "public_body_id": 0,
   "lea_name": "Ballyjamesduff", "party_code": "FG",
   "provenance": {"source": "contactyourtd.ie", "official": false,
                  "source_url": "...", "council_last_update": "2026-09-03",
                  "fetched_at": "...", "caveat": "<caveat text>"}}
  ```
  (`public_body_id` is shown as a placeholder.) The `provenance` block is
  source-shaped so that an official council-page source can later produce the
  same record with `official: true`. That swap is the maintainer's parallel
  work.
- `councillor_id` = `<authority_slug>/` + the slug rule
  (`build_councillor_reference.py:57`) applied to a **generic** normalisation
  of the printed name: lowercase, de-accent, drop apostrophes, rejoin
  `O`/`Mc`/`Mac` prefixes. It does **not** reuse that script's `key()`,
  because `key()` carries a Meath-specific nickname table (`mike→michael`)
  and typo list (`KEY_FIX`) that must not rewrite names in other councils.
  *(Decided during the builder check.)* As a result, existing Meath IDs
  such as `meath/michael-bray` (printed "Mike Bray") show up as consistency
  disagreements (below) and are pinned with overrides. Roster IDs are
  **provisional** until the list is published as a dataset; the existing
  published IDs in `councillors.csv`/`councillors.json` always win.
- Two councillors in one council with the same ID is an error; the builder
  does not disambiguate them. A manual override must settle it.
- **Consistency with existing IDs:**
  - Compare against `minutes_pipeline/reference/councillors.csv` rows with
    `site_status=current`, and against `spc_pipeline/reference/councillors.json`.
  - Disagreements are written to `errors.json` as review items, not fatal:
    an ID present there but absent here, or a different name under the same
    ID (`Mike Bray` vs `Michael Bray`). The list is unofficial, so a
    disagreement is something to check, not a contradiction to fail on.
- `override.json` (committed, `source_method: "manual"`) can:
  - pin a councillor's ID and name (for example, to keep the existing
    `meath/michael-bray` for printed "Mike Bray"),
  - add a councillor the site is missing (co-option), with its own
    `source_url`,
  - remove a councillor the site lists wrongly.
  Override entries are never overwritten by a re-run.
- Output and errors follow the existing convention: generated `output.json`
  and `errors.json` are gitignored, while `override.json` and
  `council_map.json` are committed.

**D3. Tests** (`pipelines/councillors_pipeline/tests/`)
- Committed HTML fixtures:
  - the index page,
  - one council page,
  - two LEA pages, including Ballyjamesduff (`TP O'Reilly`/`Shane P O’Reilly`, HTML entity),
  - a doctored LEA page whose count doesn't match.
- Tests cover: the council-map completeness failure; count mismatch → error,
  not a record; entity decoding; ID slugging including the `O'`/`Mac`
  forms; the duplicate-ID error; override pin/add/remove; and a consistency
  disagreement → error.
- Add the suite to the AGENTS.md test table and to CI alongside the other
  pipeline suites.
- Run `uv run python scripts/generate_pipeline_docs.py`. The new pipeline is
  picked up by `scripts/pipeline_status.py` automatically.

**D4. README** for the pipeline: purpose, the caveat, how to run it, what
the overrides do, and that the source is temporary pending the official
per-council source.

### Part 2: roster-backed suggestions (after `feat/minutes-vocabulary-normalisation` merges)

This part depends on `persons.json`, `person_names.person_key` and
`generate_persons.py`, which exist only on the normalisation branch. Start it
by rebasing `feat/councillor-roster` onto `main` once that branch has merged.

**D5. `suggest_from_roster.py`**
- A review tool, not a pipeline step. It lives next to `generate_persons.py`
  in `pipelines/minutes_pipeline/steps/normalize_person_names/` and is run by
  hand like that tool.
- Inputs:
  - `--roster` (`canonicalize_roster/output.json`),
  - `--corpus` (the same corpus file `generate_persons.py` reads; it has
    `public_body_slug` and `meeting_date` per record),
  - `--registry` (`persons.json`),
  - `--review` (the existing review-candidates file, for its ambiguous lists).
- Output:
  - `roster-review.json`: a machine-readable list of suggestions plus the
    unsettled cases and their reasons.
  - A short markdown digest grouped by council, for the maintainer to read.
  - Both start with the caveat and the roster's `council_last_update` per
    council.
- Roster names are keyed with the same `person_key` as the registry. Joins
  are by `(authority slug, key)`; the councillors pipeline's `authority_slug`
  is the same slug the corpus uses as `public_body_slug`.

**D6. Current-term rule.**
- The term start is **2024-06-07** (local elections). A registry key is
  eligible for a suggestion only if **every** corpus occurrence of that key
  in that council has `meeting_date ≥ 2024-06-07`.
- Keys with any earlier occurrence are reported as `spans_earlier_term` and
  not suggested. Merges are key-level, so merging one would also rewrite the
  earlier-term occurrences.
- Corpus counts from 2026-12-15: about 1,700 surname-only and 120
  initial-form ambiguous occurrences are wholly in the current term. Most
  ambiguous occurrences span earlier terms, so this change settles a
  minority of cases by design.

**D7. Matching rules (deterministic, all within one council):**

| Case | Suggest when | Otherwise report |
|---|---|---|
| Ambiguous initial (`c kelly`) | Exactly one roster councillor with the same surname key and a first name starting with that initial (multi-initial forms like `t p` must match the roster's printed initials) | `no_roster_match` / `multiple_roster_matches` |
| Surname-only (`brady`) | Exactly one roster councillor with that surname key | same |
| Spelling pair (`mcguiness`/`mcguinness`) | Exactly one spelling matches a roster surname, the other spelling's keys are all current-term, and their initials are compatible with that councillor → suggest merging the misspelling into the roster spelling | both spellings on the roster → `confirmed_distinct`; neither → `no_roster_match` |

- **Initials in roster names** *(decided during the builder check)*: for
  matching only, never for IDs, an all-caps first-name token of 2–3 letters
  printed by the roster (`TP O'Reilly`) is read as initials (`t p`). Any
  suggestion that relies on this is flagged `roster_initials_split` in the
  review file so the maintainer can see it.
- **Choosing the target** *(decided during the builder check)*. There are
  three cases:
  1. A registry entry in the council has key == the roster councillor's key.
     It becomes the merge target (`merged_from` += the source key).
  2. No such entry exists, but the council has other full-name registry
     entries with the same surname key and a compatible first initial (for
     example, the roster prints "Mike Bray" and the registry has
     `michael bray`). This is reported as `registry_name_differs`, listing
     those entries, and **not** suggested, because `person_key` has no
     nickname mapping and guessing one is out of bounds.
  3. No full-name entry with that surname and initial exists. The suggestion
     is a **display change**: keep the source key (it occurs in the corpus,
     so it survives regeneration) and set its `display` to the roster name.
  The tool never creates a new registry entry. `merge_with_existing`
  (`generate_persons.py:221`) drops any key with no corpus occurrences, so a
  created entry would vanish on the next regeneration.
- Each suggestion records:
  - the source key, its occurrence count and date range,
  - the target key, its count and date range,
  - the roster record's `councillor_id`, `name`, `lea_name` and
    `provenance.source_url`.
- **Extra check:** registry keys in each council whose occurrences are all
  current-term but which match no roster councillor are listed as
  `not_on_roster`. They may be officials, guests, people who resigned, or
  extraction errors. These are information only; there is no action.

**D8. Applying approved suggestions.**
- The maintainer marks suggestions approved. The tool, or a small apply
  script in the style of `.cache/…/apply_rulings.py` but committed alongside
  the tool, then writes them to `persons.json` as:
  - `merged_from`,
  - `source_method: "manual"`,
  - a `reason` that names the roster as evidence and says it is unofficial,
    e.g. `"roster (contactyourtd.ie, unofficial, list dated 2026-09-03): sole
    current Cavan councillor matching 'c kelly' is Clifford Kelly"`.
- Display changes (D7 case 3) set `display` and `source_method: "manual"`
  with the same kind of `reason`.
- `generate_persons.py` regeneration preserves `merged_from`, `reason`,
  `source_method` and manual displays on keys that still occur in the corpus.
  That is why the tool never creates entries (D7).
- Re-running the normalisation backfill then updates the motions output
  through the existing path. No new publishing path is needed.

**D9. Tests** for Part 2, in `pipelines/minutes_pipeline/tests/`:
- a synthetic registry, corpus and roster covering each row of the D7 table,
- the current-term exclusion (one 2023 occurrence → `spans_earlier_term`),
- each target case: exact key, `registry_name_differs` (Mike vs Michael),
  and display change,
- the `TP` initials split and its flag,
- an approved merge and display change surviving a `generate_persons.py`
  regeneration,
- `not_on_roster`,
- the caveat present in the output header.

## Sequencing and isolation

1. Part 1 on `feat/councillor-roster` (worktree created from `main`). It
   touches only `pipelines/councillors_pipeline/`, the new openspec change,
   AGENTS.md (the generated section and the test table) and the CI workflow.
   There is no overlap with the normalisation branch. If that branch merges
   first and also touches AGENTS.md, expect a trivial conflict in the
   generated section; regenerate to resolve it.
2. Part 2 after the normalisation branch merges: rebase, then add D5–D9.
3. A maintainer review round on `roster-review.json`, then apply.

## Left to the builder

- HTML parsing approach (stdlib `html.parser` or an existing repo
  dependency), and the exact request delay.
- Whether `fetch_councillor_roster` caches raw HTML in its (gitignored) step
  directory for debugging.
- Markdown digest layout.
- Exact error type names, following existing `errors.json` conventions.
