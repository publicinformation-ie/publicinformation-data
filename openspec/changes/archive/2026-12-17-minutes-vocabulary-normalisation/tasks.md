# Minutes Vocabulary Normalisation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One bare display form per person per council in the motions dataset, via a new deterministic `normalize_person_names` pipeline step plus a committed, human-reviewed `persons.json` registry for identity merges.

**Architecture:** A new step between `canonicalize_motions` and `export_motions` rewrites only `proposer`/`seconder`: pure functions in `person_names.py` (title/punctuation key + tidy display + registry lookup) driven by a committed registry generated from the current corpus. The step runs in-pipeline on canonical output and standalone on the assembled publish file for backfill; both `canonicalize_motions` and `export_motions` stay unchanged.

**Tech Stack:** Python 3 (repo `uv run`), existing `lib.cli_utils`/`lib.file_utils` step boilerplate (mirroring `dedupe_minutes_files`), pytest.

**Spec:** `openspec/changes/archive/2026-12-17-minutes-vocabulary-normalisation/design.md`

## Global Constraints

- Never guess an identity merge: Tier-1 merges exist only as reviewed `merged_from` entries with a `reason` in `persons.json`; ambiguous forms stay unmerged.
- No schema change, no motion-count change, no `motion_id` change, no status change. Only `proposer`/`seconder` values change.
- Committee/district names are out of scope (they are slugified into `motion_id` URIs).
- Display form is the bare name: all title/role prefixes dropped, not standardised to `Cllr.`.
- Multi-person strings (e.g. `Cllrs. X, Y and Z`) and role-only/group strings are tidied only — never split, never registry-merged.
- No file is re-extracted. Published corpus is backfilled through the assembled publish path, never by publishing canonicalize output directly (STATUS.md §2).
- The user merges; merging publishes. Nothing is merged or published by the implementer.

## Review Focus

1. **Same initial+surname, different people** (succession across terms, e.g. `B. Connolly` → Bernie *or* Bernadette): expected behaviour is *no merge* — ambiguous initial forms stay as recorded. Pinned by the candidate-split test in Task 2 (ambiguous list, never candidates).
2. **Accented initials distinguishing people** (`Á. Smith` vs `A. Smith` in one body): the key must *not* de-accent a single-letter first token, or Áine merges into Andrew. Pinned by a test in Task 1.
3. **Multi-person strings key-colliding with a single person** after punctuation removal: registry lookup must be skipped for raw values containing `,` (comma lists) so a list can never be rewritten to one person's display form. Pinned by tests in Tasks 1 and 3.
4. **Surname-only mapping to the wrong same-surname successor:** generator only proposes surname-only merges when the surname is unique in the body *and* occurrences fall inside that person's date range; anything else is listed as ambiguous, never auto-merged. Pinned in Task 2's candidate tests.
5. **Scoped `--public-body` runs corrupting other bodies:** the step runner must merge back with `merge_replacing_body` exactly like `dedupe_minutes_files`, so a single-body run cannot drop or denormalise other bodies. Pinned by a test in Task 3.

---

### Task 1: `person_names.py` pure functions

**Files:**
- Create: `pipelines/minutes_pipeline/steps/normalize_person_names/person_names.py`
- Create: `pipelines/minutes_pipeline/steps/normalize_person_names/__init__.py` (empty, mirroring sibling steps)
- Test: `pipelines/minutes_pipeline/tests/test_normalize_person_names.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `person_key(raw: str | None) -> str` — matching key only, never published: lowercase; de-accent tokens of length > 1 (single-letter initials keep their accent, Review Focus 2); strip punctuation; collapse whitespace; drop title tokens anywhere (`councillor`, `councillors`, `councilor`, `cllr`, `cllrs`, `clr`, `comhairleoir`, `cathaoirleach`, `leas`, `mayor`, `chair`, `mr`, `mrs`, `ms`, `dr`, `senator`, `td`); rejoin split surname prefixes (`o`, `mc`, `mac`) onto the following token. Returns `""` for `None`/empty/all-title input.
  - `tidy_display(raw: str | None) -> str | None` — deterministic fallback display: drop the same title tokens (case-insensitive, punctuation-tolerant: `Cllr.`, `Cllr`, `Councillor`, `Comhairleoir`, `An Cathaoirleach,` prefixes), collapse whitespace, remove spaces around apostrophes/hyphens inside tokens, dot single-letter tokens (`D Bree` → `D. Bree`, `D.Bree` → `D. Bree`, `S.P. O’Reilly` → `S.P. O’Reilly`), preserve case/accents of what remains. `None`/empty → `None`.
  - `build_lookup(entries: list[dict]) -> dict[tuple[str, str], str]` — from registry entries (Task 2 shape) build `{(slug, key): display}` including every `merged_from` key redirected to the entry's display. Malformed entries (missing slug/key/display, duplicate key for same slug) raise `ValueError`.
  - `normalize_person(raw: str | None, body_slug: str, lookup: dict) -> str | None` — `None`/empty → `None`; raw containing `,` → `tidy_display(raw)` only (Review Focus 3); else registry hit on `(body_slug, person_key(raw))` → registered display; miss → `tidy_display(raw)`. Idempotent.

Each step below is one test-work cycle; write the named test, run it red, implement, run green. Run command (from repo root):
`PYTHONPATH=pipelines/minutes_pipeline:src uv run pytest pipelines/minutes_pipeline/tests/test_normalize_person_names.py -q`

- [x] **Step 1: Key coalesces title/punctuation variants.** Tests assert all of `Councillor D. Bree`, `Cllr D. Bree`, `Cllr. D.Bree`, `D Bree`, `Comhairleoir D. Bree` → key `d bree`; `Councillor R. O’Grady`, `R. O'Grady`, `Cllr R. O’ Grady` → `r ogrady`; `S. MacManus` and `S. Mac Manus` → `s macmanus`. **Step 2:** run, expect FAIL (`person_key` missing). **Step 3:** implement `person_key`. **Step 4:** run, PASS. **Step 5:** commit `feat(minutes): person-name matching key for normalisation step`.
- [x] **Step 6: Accented initial is not de-accented.** Test: `person_key("Councillor Á. Smith") != person_key("Councillor A. Smith")`, while `person_key("Cllr. Breandán Fitzgerald") == person_key("Breandan Fitzgerald")`. Implement the length>1 de-accent rule. Commit.
- [x] **Step 7: Tidy display.** Tests: `tidy_display("Councillor D Bree") == "D. Bree"`; `tidy_display("Cllr.  D.Bree") == "D. Bree"`; `tidy_display("Comhairleoir K. O’Flynn") == "K. O’Flynn"`; `tidy_display("Cathaoirleach Breandán Fitzgerald") == "Breandán Fitzgerald"`; `tidy_display(None) is None`; `tidy_display("Mayor") is None` (all-title → empty → `None`... note: published role-only `Mayor` must survive backfill — see Step 9 guard). Commit.
- [x] **Step 8: Registry lookup + Tier-1 redirect + idempotency.** Tests with a hand-built lookup from entries including a `merged_from`: `normalize_person("Cllr. Daniel Pender", "carlow", lookup) == "D. Pender"` (registered display wins); `normalize_person("Daniel Pender", "carlow", lookup) == "D. Pender"` (merged key redirects); unknown person falls back to tidy; `normalize_person(normalize_person(x)) == normalize_person(x)` for every case above; duplicate-key registry raises `ValueError`. Commit.
- [x] **Step 9: Guards.** Tests: comma strings never registry-merged — `normalize_person("Cllrs. A. Baker Bashua, M. Howard", "clare", lookup_with_d_bree) == "A. Baker Bashua, M. Howard"` (tidied only); role-only values pass through unchanged when tidy would empty them — `normalize_person("Mayor", "x", {}) == "Mayor"`, `normalize_person("Cathaoirleach", "x", {}) == "Cathaoirleach"` (decided: role-only strings are recorded text, not names; tidying must not delete them). Implement guards: if `tidy_display` returns `None` for non-empty raw, return the whitespace-collapsed raw. Commit.

### Task 2: Registry generator + candidate review file, then human review gate

**Files:**
- Create: `pipelines/minutes_pipeline/steps/normalize_person_names/generate_persons.py`
- Create (committed output): `pipelines/minutes_pipeline/steps/normalize_person_names/persons.json`
- Test: extend `pipelines/minutes_pipeline/tests/test_normalize_person_names.py` (candidate functions only; generation over real files is Task 4's run)

**Interfaces:**
- Consumes: `person_key`, `tidy_display` (Task 1); corpus records shaped like canonical output (`{results: [{public_body_slug, meeting_date, proposer, seconder, ...}]}`).
- Produces:
  - `build_entries(records) -> list[dict]` — per `(slug, person_key)` over non-comma proposer/seconder values: `{"public_body_slug", "key", "display", "merged_from": [], "count"}` where `display` is the most frequent `tidy_display` form for that key (ties → shortest, then lexicographic, deterministic), `count` = total occurrences. Comma/role-only values produce no entries.
  - `initial_full_candidates(records) -> list[dict]` — per body: initial-form keys with exactly one compatible full-form key → `{"slug", "initial_key", "full_key", "initial_count", "full_count", "initial_range", "full_range"}`; keys with >1 compatible full form go to a separate `ambiguous` list, never candidates.
  - `surname_only_candidates(records) -> list[dict]` — surname-only values mapping to exactly one person key in the body with all occurrences inside that person's `[first_date, last_date]` → candidate; unique-surname but out-of-range, and multi-person surnames, listed as ambiguous with counts.
  - `surname_spelling_candidates(records) -> list[dict]` — same-body surname pairs at edit distance 1 (both count ≥ 3) sharing a compatible initial, with counts and date ranges (evidence for the reviewer; includes `McGuiness/McGuinness` and `Kelleher/Kelliher` — inclusion is *not* a recommendation to merge).
  - CLI: `generate_persons.py --corpus <canonical output.json> --registry <persons.json> --review <out.json>`; preserves existing reviewed `display`/`merged_from`/`reason` fields when the registry already exists (keyed by slug+key), refreshes counts, adds new keys, drops nothing silently (removed keys listed in review output).

- [x] **Step 1: Failing tests** for `build_entries` display choice (frequency, tie-break), `initial_full_candidates` unambiguous vs ambiguous split (fixture: one body with `d pender`+`daniel pender` → candidate; `b connolly`+`bernie connolly`+`bernadette connolly` → ambiguous), `surname_only_candidates` date-range gate (fixture: surname-only inside range → candidate; outside → ambiguous). **Step 2:** run red. **Step 3:** implement the three candidate functions + `build_entries`. **Step 4:** run green. **Step 5:** commit `feat(minutes): person registry generator and merge candidates`.
- [x] **Step 6: Generate** from the local canonical corpus (`pipelines/minutes_pipeline/steps/canonicalize_motions/output.json`; if absent, run the downstream window from STATUS.md §7 first — free steps only, no extraction):
  `uv run python pipelines/minutes_pipeline/steps/normalize_person_names/generate_persons.py --corpus pipelines/minutes_pipeline/steps/canonicalize_motions/output.json --registry pipelines/minutes_pipeline/steps/normalize_person_names/persons.json --review .cache/motions-vocabulary-normalisation/review-candidates.json`
  Expected: ~3,400 registry entries; review file with candidate counts near the audit figures (412 unambiguous initial forms before date-evidence filtering; surname-only unique subset ≈1,464 occurrences).
- [x] **Step 7: HUMAN REVIEW GATE — stop here.** The maintainer reviews `.cache/motions-vocabulary-normalisation/review-candidates.json`, approves/rejects each Tier-1 candidate, and records approved merges in `persons.json` (`merged_from` + `reason` per entry; `source_method: "manual"` on merged entries), and corrects any `display` the frequency rule chose badly. The implementer does not proceed to Task 3's backfill run until the maintainer confirms the reviewed registry. Commit the reviewed `persons.json`: `chore(minutes): reviewed person-name registry`.

### Task 3: `normalize_person_names` step + pipeline wiring

**Files:**
- Create: `pipelines/minutes_pipeline/steps/normalize_person_names/process.py`
- Create: `pipelines/minutes_pipeline/steps/normalize_person_names/README.md` (mirror sibling step READMEs: what it does, input/output, registry, fail-closed notes)
- Modify: `pipelines/minutes_pipeline/pipeline.json` (insert `"normalize_person_names"` between `"canonicalize_motions"` and `"export_motions"`)
- Modify: `pipelines/minutes_pipeline/README.md` (step table row) and generated sections via `uv run python scripts/generate_pipeline_docs.py`
- Test: extend `pipelines/minutes_pipeline/tests/test_normalize_person_names.py`

**Interfaces:**
- Consumes: `build_lookup`, `normalize_person` (Task 1); registry entries from `persons.json` (Task 2, reviewed).
- Produces:
  - `normalize_records(records, lookup, body_id=None) -> (records, notes)` — returns copies with `proposer`/`seconder` normalised using each record's `public_body_slug`; skips records whose `public_body_id` ≠ `body_id` when scoped. `notes = {"changed": int, "registry_hits": int, "tier1_merges_applied": int, "unregistered_keys": {slug: {key: count}}}` — unregistered keys counted, not errors (new names appear as collection grows; the count is the regeneration trigger).
  - `run(input_path, output_path, step_dir, public_body=None, force=False)` mirroring `dedupe_minutes_files.run`: `filter_by_public_body`, `merge_replacing_body` on scoped non-force runs (Review Focus 5), writes `{metadata: {step, completed_at, total_records_output, ...notes summary}, results}`, `errors.json` = `[]`, `write_status(step_dir, len(results))`. Registry path = `step_dir / "persons.json"`; missing registry → fatal (a step run without the reviewed registry must not silently fall back for the whole corpus... decided: missing file = empty lookup is *wrong* for backfill but right for a brand-new body; keep it simple — missing registry file is fatal, empty-but-present registry is allowed).
  - CLI via `add_common_args` (so `--input`/`--output`/`--public-body`/`--force` work for the standalone backfill run on an assembled `{results}` file).

- [x] **Step 1: Failing runner tests:** `normalize_records` over fixture records (registered person rewritten, Tier-1 merge applied, unregistered tidied + counted, comma string tidied only, `None` preserved, other fields byte-identical); scoped run keeps other bodies' records untouched via merge-back (fixture output file with two bodies, run scoped to one, assert both present and only scoped body changed). **Step 2:** run red. **Step 3:** implement `process.py`. **Step 4:** run green. **Step 5:** commit `feat(minutes): normalize_person_names pipeline step`.
- [x] **Step 6:** insert the step into `pipeline.json`, add the README step-table row, run `uv run python scripts/generate_pipeline_docs.py`, commit `docs(minutes): wire normalize_person_names into pipeline`.

### Task 4: In-pipeline verification (no publication)

**Files:** none committed except possibly generated step outputs (gitignored).

- [x] **Step 1:** run the step in-pipeline:
  `uv run python pipelines/minutes_pipeline/process.py pipelines/minutes_pipeline --from normalize_person_names --to normalize_person_names --force --stop-on-error`
  Expected: completes; `output.json` metadata shows changed/hits/merges/unregistered counts.
- [x] **Step 2:** verify with a throwaway script (`.cache/`, not committed): compare step output vs `canonicalize_motions/output.json` by `motion_id` — same ID set, same counts, differences only in `proposer`/`seconder`; every distinct `(old → new)` pair is title/punctuation tidying or a registry entry. Print the distinct-mapping list to `.cache/motions-vocabulary-normalisation/mapping-inpipeline.txt` for the PR description.
- [x] **Step 3:** regression: `PYTHONPATH=pipelines/minutes_pipeline:src uv run pytest pipelines/minutes_pipeline/tests -q` → all pass (canonicalize/export tests untouched and green). Commit nothing (outputs gitignored); report counts to the maintainer.

### Task 5: Backfill the published corpus (PR only — maintainer merges)

**Files:**
- Create: `.cache/motions-vocabulary-normalisation/assemble_publish.py` — *adapted from* `.cache/motions-extract-2026-12-13/assemble_round2.py` (read STATUS.md §2 for the method: published-verbatim + canonical-under-hold-rules, BASE branch piece removed). Not committed as pipeline code; it is a one-off publish tool run for this backfill.
- Modify (generated, committed by the PR): `public/motions/*.json`, `public/latest/motions/**`, `public/v3.0.0/motions/**` (via transform), `public/catalog/dataset-motions.ttl` (`dct:modified` only), `public/CHANGELOG.md`.

- [x] **Step 1:** build the assembled publish file from current `public/motions/*.json` baseline + current canonical new-file motions under the existing hold rules (STATUS.md §2 method), then run the new step standalone:
  `PYTHONPATH=pipelines/minutes_pipeline:src uv run python pipelines/minutes_pipeline/steps/normalize_person_names/process.py --input .cache/motions-vocabulary-normalisation/assembled.json --output .cache/motions-vocabulary-normalisation/assembled-normalised.json`
  (confirm exact flag names from `add_common_args` when implementing Task 3.)
- [x] **Step 2: Acceptance diff (blocking).** Diff the normalised assembled records directly against the current published baseline (`public/motions/*.json`) by `motion_id` — *before* running export, which would rewrite the baseline. Required: identical ID set and counts; changed fields ⊆ {`proposer`, `seconder`}; write `.cache/motions-vocabulary-normalisation/mapping-publish.txt` listing every distinct `(body, old → new)` pair. Any other difference = stop, report, do not proceed.
- [x] **Step 3:** run `export_motions` on the normalised assembled file (rewrites `public/motions/*.json`), then `uv run python scripts/transform_motions.py`. Add the CHANGELOG entry (content fix: person-name normalisation, counts unchanged). Verify `git diff --stat -- public/`: only proposer/seconder cell changes in CSVs/JSON plus `dct:modified` stamps; spot-check that `git diff` on a sample body file shows name-only changes.
- [x] **Step 4:** run the root test suite (`uv run pytest tests/ -q`) and minutes tests; run `uv run python scripts/pipeline_status.py --pipeline minutes_pipeline` (expect `up_to_date`). Push the branch and open the PR with the full mapping list and before/after distinct-person counts in the description. **STOP — maintainer reviews and merges.** Follow-up (separate change, already noted in design §5): `minutes-committee-vocabulary` for Kilkenny LCDC / Cavan SPC renaming with its URI/versioning decision.
