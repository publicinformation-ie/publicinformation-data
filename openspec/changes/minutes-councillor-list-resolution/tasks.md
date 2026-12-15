# Councillor roster and roster-backed name suggestions: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a `councillors_pipeline` that lists the current councillors of all 31 local authorities from contactyourtd.ie (Part 1). Then add a hand-run tool that uses that list to suggest proposer/seconder merges for maintainer approval (Part 2).

**Architecture:** Part 1 is a new three-step pipeline run by the shared runner. The steps are `find_local_authorities` (reused from minutes) → `fetch_councillor_roster` → `canonicalize_roster`. Parsing and canonicalisation are pure functions in their own modules, tested against committed, redacted HTML fixtures through an injectable fetcher. Part 2 adds `roster_suggest.py` (pure), plus a CLI and an apply script next to `generate_persons.py`.

**Tech Stack:** Python 3.14, BeautifulSoup (`bs4`, already a dependency), `lib.http_utils.fetch`, `lib.file_utils`, `lib.cli_utils`, pytest.

**Spec:** `openspec/changes/minutes-councillor-list-resolution/design.md`. Read it before starting any task.

## Global Constraints

- Work only in the worktree `/Users/gingertechie/.local/share/opencode/worktree/06273e/councillor-roster` (branch `feat/councillor-roster`). Never edit `/Volumes/ext/dev/publicinformation/publicinformation-data`; reading from it is fine.
- **Part 2 (Tasks 6–8) must not start until PR #77 (`feat/minutes-vocabulary-normalisation`) has merged to `main`.** Then run `git rebase main` and re-check every PR #77 name this plan cites (`person_key`, `_per_body_key_stats`, `merge_with_existing`, `build_entries`, the review-file shape) before writing code.
- No paid steps: no LLM and no Apify. `pipeline.json` has no `paid_steps`.
- Nothing is written to `public/`, and no catalogue entry is created.
- **Emails and phone numbers are never stored**, in outputs or in committed fixtures.
- Caveat text, used verbatim wherever the caveat appears (README, every record's `provenance.caveat`, the top of every review file):
  > Councillor names come from contactyourtd.ie, an independent, manually maintained aggregator that is not an official source. Its list may lag resignations and co-options. Treat each suggestion as a lead to confirm, not as proof.
- Never guess. A count or name mismatch writes an error and skips that LEA. Errors use the shape `{step, timestamp, error_type, error_message, context}` (as `find_spc_minutes_files/discovery.py:208`).
- Generated `output.json`, `errors.json` and `pipeline-status.json` are gitignored. `council_map.json`, `override.json` and fixtures are committed.
- Term start: `2024-06-07`.

## Review Focus

1. **The site changes its layout.** If the index yields 0 councils, or a council page yields 0 LEAs, a "successful" empty roster must not appear. Expect a fatal `RosterLayoutChanged` for the index and an error for the council. Tested in Task 2.
2. **One page fails to fetch** (HTTP error or `BotChallengeError`). That LEA or council gets a `PageFetchFailed` error and the rest still process. Tested in Task 3.
3. **Scoped re-run** (`--public-body`). It must replace only that council's records in the existing output and leave the others in place. Tested in Task 3.
4. **Personal contact data leaking.** No output value and no committed fixture may contain an email address or phone number. Tested in Tasks 1 and 3.
5. **A key already settled by an earlier merge** (Part 2). A source key already in some entry's `merged_from` must not be suggested again. Tested in Task 6.

---

## Part 1 (can start now)

### Task 1: Pipeline skeleton and redacted fixtures

**Files:**
- Create: `pipelines/councillors_pipeline/pipeline.json`, `pipelines/councillors_pipeline/process.py` (copy of `pipelines/wdw_pipeline/process.py`)
- Create: `pipelines/councillors_pipeline/steps/__init__.py`, `pipelines/councillors_pipeline/tests/__init__.py` only if sibling pipelines have them (check `spc_pipeline`)
- Create: `pipelines/councillors_pipeline/tests/conftest.py` (sys.path setup as in `spc_pipeline/tests/conftest.py:1-21`, plus `FIXTURES = _HERE / "fixtures"`)
- Create: `pipelines/councillors_pipeline/tests/fixtures/{index.html, cavan-county-council.html, ballyjamesduff.html, cavan-belturbet.html, bailieborough-cootehill.html, ballyjamesduff-mismatch.html, README.md}`
- Test: `pipelines/councillors_pipeline/tests/test_fixtures.py`

`pipeline.json`:
```json
{
  "refresh_target_days": 30,
  "body_list_step": "/pipelines/minutes_pipeline/steps/find_local_authorities",
  "steps": [
    "/pipelines/minutes_pipeline/steps/find_local_authorities",
    "fetch_councillor_roster",
    "canonicalize_roster"
  ]
}
```

- [ ] **Step 1: Capture fixtures.** Fetch `https://www.contactyourtd.ie/councillors`, `/councillors/council/cavan-county-council` and the three Cavan LEA pages (`/councillors/district/lea/<slug>`) into a scratch dir. Redact them with a small scratch script (not committed) that rewrites:
  - every `mailto:…` to `mailto:redacted@example.invalid`,
  - every `tel:…` to `tel:0000000000`,
  - phone numbers in visible text (`on 086-2458490`) to `on 000-0000000`,
  - the email column of the `textarea#csvData` CSV to `redacted@example.invalid`.

  Copy `ballyjamesduff.html` to `ballyjamesduff-mismatch.html` and delete the `Trevor,Smith,…` CSV row only, so the CSV has 5 rows and there are 6 cards. `fixtures/README.md` records the fetch date, the source URLs, the redaction rule and the doctoring.

- [ ] **Step 2: Write the redaction test**

```python
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\b0\d{1,2}[- ]?\d{6,7}\b")

def test_fixtures_are_redacted():
    for path in FIXTURES.glob("*.html"):
        text = path.read_text()
        assert {m for m in EMAIL.findall(text)} <= {"redacted@example.invalid"}, path.name
        assert PHONE.findall(text) == [], path.name
```

- [ ] **Step 3: Run it.** `uv run pytest pipelines/councillors_pipeline/tests -q`. Expected: PASS. If it fails, fix the redaction, not the test.

- [ ] **Step 4: Commit.** `git commit -m "feat(councillors): pipeline skeleton and redacted contactyourtd fixtures"`

### Task 2: Page parsers

**Files:**
- Create: `pipelines/councillors_pipeline/steps/fetch_councillor_roster/__init__.py`, `parsing.py`
- Test: `pipelines/councillors_pipeline/tests/test_parsing.py`

**Interfaces:**
- Produces (in `steps.fetch_councillor_roster.parsing`):
  - `class RosterLayoutChanged(Exception)`
  - `parse_index(html: str) -> list[str]`: unique council slugs from `href="/councillors/council/<slug>"`, in page order. Raises `RosterLayoutChanged` if there are none.
  - `parse_last_update(text: str) -> str | None`: `"… Last update: 3rd September, 2026."` gives `"2026-09-03"`. Returns None if absent or unparseable. Regex `Last update:\s*(\d{1,2})(?:st|nd|rd|th)\s+([A-Za-z]+),?\s+(\d{4})`.
  - `parse_council_page(html: str) -> dict`, returning `{"last_update": str | None, "leas": [{"lea_slug": str, "lea_name": str, "count": int}]}`. LEAs come from `a[href^="/councillors/district/lea/"]` cards. The name is the `span.text-xl`, and the count comes from the `"N councillors"` span.
  - `parse_lea_page(html: str) -> dict`, returning `{"csv_rows": [{"first_name": str, "last_name": str}], "cards": [{"name": str, "party_code": str | None}]}`. CSV rows come from `textarea#csvData` (read with `csv.DictReader`, with HTML entities decoded; the email column is discarded here). Each card is an `h2.text-2xl.text-gov-blue` with its `<small>Cllr.</small>` removed. `party_code` is the text of the first inner `span` of the card's `span.rounded-full` badge, or None.

- [ ] **Step 1: Write the failing tests**

```python
def test_index_lists_31_councils():
    slugs = parse_index(_page("index.html"))
    assert len(slugs) == 31 and "cavan-county-council" in slugs

def test_index_without_councils_is_layout_change():
    with pytest.raises(RosterLayoutChanged):
        parse_index("<html><body>nothing</body></html>")

def test_last_update_parsed():
    assert parse_last_update("x Last update: 3rd September, 2026.") == "2026-09-03"
    assert parse_last_update("Last update: 21st Jan 2026") is None   # unknown month form

def test_council_page():
    page = parse_council_page(_page("cavan-county-council.html"))
    assert page["last_update"] == "2026-09-03"
    assert {l["lea_slug"]: l["count"] for l in page["leas"]} == {
        "bailieborough-cootehill": 6, "ballyjamesduff": 6, "cavan-belturbet": 6}
    assert any(l["lea_name"] == "Ballyjamesduff" for l in page["leas"])

def test_council_page_without_leas():
    assert parse_council_page("<html></html>")["leas"] == []

def test_lea_page_decodes_entities_and_keeps_printed_names():
    page = parse_lea_page(_page("ballyjamesduff.html"))
    names = [f'{r["first_name"]} {r["last_name"]}' for r in page["csv_rows"]]
    assert names == ["Winston J. Bennett", "Philip Brady", "Noel Connell",
                     "TP O'Reilly", "Shane P O’Reilly", "Trevor Smith"]
    assert [c["name"] for c in page["cards"]] == names
    assert page["cards"][0]["party_code"] == "FG"
    assert all("email" not in r for r in page["csv_rows"])
```

(Correct the expected names, counts and party code if the captured fixture differs: the fixture is the ground truth, and these values were read from the site on 2026-12-15.)

- [ ] **Step 2: Run.** `uv run pytest pipelines/councillors_pipeline/tests/test_parsing.py -q`. Expected: FAIL (import error).
- [ ] **Step 3: Implement `parsing.py`** to the interfaces above. Use `html.parser` with BeautifulSoup; `html.unescape` is implicit in bs4 text and must be explicit for the textarea CSV.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `feat(councillors): contactyourtd page parsers`

### Task 3: `fetch_councillor_roster` step

**Files:**
- Create: `pipelines/councillors_pipeline/steps/fetch_councillor_roster/process.py`, `council_map.json`, `README.md`
- Test: `pipelines/councillors_pipeline/tests/test_fetch_councillor_roster.py`

**Interfaces:**
- Consumes: Task 2's parsers; `find_local_authorities` output `results[]` with `{public_body_id, slug, name}`.
- Produces:
  - `STEP_NAME = "fetch_councillor_roster"`, `BASE = "https://www.contactyourtd.ie"`
  - `class CouncilMapError(Exception)`
  - `load_council_map(path: Path) -> dict[str, str]`: contactyourtd council slug → our authority slug (31 entries, e.g. `"cavan-county-council": "cavan"`, `"limerick-city-and-county-council": "limerick"`).
  - `check_council_map(council_map, index_slugs: list[str], authority_slugs: set[str]) -> None`: raises `CouncilMapError` naming every index council missing from the map and every authority with no map entry.
  - `run(input_data: dict, council_map: dict[str, str], fetcher=fetch_html, public_body: int | None = None) -> tuple[list[dict], list[dict]]`. It never writes files. `CouncilMapError` and `RosterLayoutChanged` propagate, and `main()` exits 1 on them.
  - Raw record: `{authority_slug, public_body_id, council_slug, lea_name, lea_slug, first_name, last_name, party_code, source_url, council_last_update, fetched_at}`. `source_url` is the LEA page URL and `fetched_at` is ISO UTC.
- `fetch_html(url) -> str` uses `lib.http_utils.fetch("GET", url)` and `raise_for_status()`. Any exception (including `BotChallengeError`) becomes a `PageFetchFailed` error for that page.

Per-LEA checks, in order (each failure is one error, and the LEA produces no records):
- `LeaCountMismatch`: CSV rows, cards and the council page's count must all be equal. `context` carries all three numbers.
- `CsvCardNameMismatch`: at each position, `f"{first} {last}"` must equal the card name.
- `EmptyRoster`: no CSV rows at all.

Per-council: `LastUpdateMissing` when `last_update` is None (records are still emitted with `council_last_update: null`); `NoLeasFound` when the council page lists no LEAs. Per-record: `PartyCodeMissing` when a card has no badge (the record is kept with `party_code: null`).

`main()` follows `find_spc_minutes_files/process.py:102` (`add_common_args`, reset `errors.json`, `append_error`, `write_status`). Output is `{"metadata": {"step", "completed_at", "source": "contactyourtd.ie", "official": false}, "results": [...]}`. On a scoped run (`--public-body`), replace that body's records in the existing output with `lib.cli_utils.merge_replacing_body`.

- [ ] **Step 1: Write the failing tests.** A fake fetcher maps `BASE + path` to fixture HTML and raises `requests.HTTPError` for anything else. Authorities are built from `minutes_pipeline/steps/find_local_authorities/local_authorities.json` slugs with fake ids (cavan = 1). All tests use `public_body=1` unless stated.

```python
def test_cavan_roster(): records, errors = run(...); assert len(records) == 18 and errors == []
    # every record: authority_slug == "cavan", public_body_id == 1, council_last_update == "2026-09-03"
def test_no_contact_data_in_records():  # Review Focus 4
    assert not any("@" in str(v) or "tel:" in str(v) for r in records for v in r.values())
def test_count_mismatch_skips_lea():   # fetcher serves ballyjamesduff-mismatch.html
    assert {r["lea_slug"] for r in records} == {"bailieborough-cootehill", "cavan-belturbet"}
    assert [e["error_type"] for e in errors] == ["LeaCountMismatch"]
def test_failed_lea_fetch_is_error_not_fatal():  # Review Focus 2: drop one LEA from fetcher
    assert len(records) == 12 and errors[0]["error_type"] == "PageFetchFailed"
def test_council_page_without_leas_is_error():  # Review Focus 1: fetcher serves "<html></html>" for Cavan
    assert records == [] and [e["error_type"] for e in errors] == ["NoLeasFound"]
def test_map_missing_authority_is_fatal():
    with pytest.raises(CouncilMapError, match="cavan"): run(..., council_map=map_without_cavan)
def test_index_council_not_in_map_is_fatal(): ...  # extra slug on a doctored index string
def test_committed_map_covers_all_authorities():
    assert set(load_council_map(MAP).values()) == {a["slug"] for a in AUTHORITIES} and len(load_council_map(MAP)) == 31
def test_scoped_run_preserves_other_councils(tmp_path):  # Review Focus 3, via main() or the merge helper
```

- [ ] **Step 2: Run.** `uv run pytest pipelines/councillors_pipeline/tests/test_fetch_councillor_roster.py -q`. Expected: FAIL.
- [ ] **Step 3: Write `council_map.json`** from the 31 index slugs and `local_authorities.json`, by hand and in full. Then implement `process.py` to the interfaces. Fetch order: index, then each mapped council (only the scoped one if `public_body` is set), then its LEAs.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Write the step `README.md`:** inputs, outputs, error types, and the caveat verbatim.
- [ ] **Step 6: Commit.** `feat(councillors): fetch_councillor_roster step`

### Task 4: `canonicalize_roster` step

**Files:**
- Create: `pipelines/councillors_pipeline/steps/canonicalize_roster/__init__.py`, `canonical.py`, `process.py`, `override.json`, `README.md`
- Test: `pipelines/councillors_pipeline/tests/test_canonicalize_roster.py`

**Interfaces:**
- Consumes: Task 3 raw records.
- Produces (in `steps.canonicalize_roster.canonical`):
  - `CAVEAT: str` (the Global Constraints text, on one line)
  - `name_key(printed: str) -> str`: NFKD and strip combining marks, lowercase, remove `’‘\`'` together with any following whitespace, turn `-`, `.` and U+2010–2015 into spaces, collapse whitespace, then join a non-first token in `{"o", "mc", "mac"}` to the following token. It uses no nickname table and no `KEY_FIX`.
  - `councillor_id(authority_slug: str, printed: str) -> str`: `f"{authority_slug}/" + re.sub(r"[^a-z0-9]+", "-", name_key(printed)).strip("-")`.
  - `load_existing(csv_path: Path, json_path: Path) -> dict[str, str]`: `councillor_id → name`. Taken from `minutes_pipeline/reference/councillors.csv` rows with `site_status == "current"` (`canonical_name`) and from all of `spc_pipeline/reference/councillors.json` (`name`).
  - `canonicalize(raw: list[dict], overrides: dict, existing: dict[str, str]) -> tuple[list[dict], list[dict]]`.
- Output record: exactly the design D2 shape. `name = f"{first_name} {last_name}"`. `provenance = {source: "contactyourtd.ie", official: false, source_url, council_last_update, fetched_at, caveat: CAVEAT}`. Overridden records add `"overridden": true, "source_method": "manual"`.
- `override.json` shape (committed; starts as the three empty lists):
  ```json
  {"pin":    [{"authority_slug", "printed_name", "councillor_id", "name", "reason"}],
   "add":    [{"authority_slug", "public_body_id", "first_name", "last_name", "lea_name", "party_code", "source_url", "reason"}],
   "remove": [{"authority_slug", "printed_name", "reason"}]}
  ```
- Errors: `DuplicateCouncillorId` (both records dropped until an override settles them), `ExistingIdMissing` (an existing id whose council appears in the roster but which matches no roster id), `ExistingNameDiffers` (same id, different `name`), `OverrideTargetMissing` (a pin or remove whose `printed_name` isn't in the roster).

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("printed,key", [
    ("Shane P O’Reilly", "shane p oreilly"), ("TP O'Reilly", "tp oreilly"),
    ("Winston J. Bennett", "winston j bennett"), ("Seán Ó Fearghaíl", "sean ofearghail"),
    ("Pádraig Mac Lochlainn", "padraig maclochlainn"), ("Aisling O' Neill", "aisling oneill"),
    (unicodedata.normalize("NFD", "Seán Ó Fearghaíl"), "sean ofearghail"),
])
def test_name_key(printed, key): assert name_key(printed) == key

def test_id(): assert councillor_id("cavan", "Shane P O’Reilly") == "cavan/shane-p-oreilly"
def test_mike_bray_not_rewritten(): assert councillor_id("meath", "Mike Bray") == "meath/mike-bray"
def test_record_shape_and_caveat(): ...      # provenance.official is False, caveat == CAVEAT
def test_duplicate_id_is_error(): ...        # two raw "John Kelly" in one council → 0 records, 1 error
def test_existing_id_missing_reported(): ... # existing {"meath/michael-bray": "Michael Bray"}, roster "Mike Bray"
def test_existing_name_differs_reported(): ...
def test_pin_add_remove(): ...               # pin Mike Bray → id meath/michael-bray, overridden True; add; remove
def test_override_target_missing(): ...
def test_existing_ignored_for_councils_absent_from_roster(): ...  # scoped run: no Meath records → no ExistingIdMissing
```

- [ ] **Step 2: Run.** `uv run pytest pipelines/councillors_pipeline/tests/test_canonicalize_roster.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `canonical.py` and `process.py` (the same `main()` pattern as Task 3; output metadata carries `source`, `official: false` and `caveat`). Overrides apply first (remove, then pin, then add), then the duplicate check, then the existing-id comparison.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Step README** (overrides and their shape, error types, caveat). **Commit:** `feat(councillors): canonicalize_roster step`

### Task 5: Wire-up, docs, CI and the first live run

**Files:**
- Create: `pipelines/councillors_pipeline/README.md`
- Modify: `AGENTS.md` (the Tests table: add `| Councillors pipeline | uv run pytest pipelines/councillors_pipeline/tests -q |`; the Repository Structure block; then regenerate the generated section), `.github/workflows/ci.yml` (add a "Councillors pipeline tests" step after "Actions pipeline tests")

- [ ] **Step 1: Pipeline README:** purpose (settling proposer/seconder names, current term only), the caveat verbatim, the run command with `--stop-on-error`, overrides, "nothing is published", and "temporary source pending the official per-council source".
- [ ] **Step 2:** `uv run python scripts/generate_pipeline_docs.py` then `uv run python scripts/generate_pipeline_docs.py --check`. Expected: the check exits 0 and AGENTS.md shows a `councillors_pipeline (3 steps)` table.
- [ ] **Step 3: All suites green:** `uv run pytest pipelines/councillors_pipeline/tests -q && uv run pytest tests -q && uv run pyright`. Expected: PASS and 0 errors.
- [ ] **Step 4: Live run (network, about 200 polite requests, free).** `find_local_authorities` needs CSO output that is gitignored, so copy `pipelines/minutes_pipeline/steps/find_local_authorities/output.json` from the main checkout into the worktree (a read-only copy). Then run `uv run python pipelines/councillors_pipeline/process.py pipelines/councillors_pipeline --from fetch_councillor_roster --force --stop-on-error`. Expected: about 947 records and a short `errors.json`. Report the error counts by type and the Meath `ExistingIdMissing` list to the maintainer. **Do not** write override entries without their go-ahead.
- [ ] **Step 5: Commit** (code and docs only; outputs are gitignored): `docs(councillors): README, AGENTS wiring and CI suite`

---

## Part 2 (after PR #77 merges and the rebase)

All files are in `pipelines/minutes_pipeline/steps/normalize_person_names/`. Tests go in `pipelines/minutes_pipeline/tests/test_roster_suggest.py`.

### Task 6: `roster_suggest.py` (pure matching core)

**Interfaces:**
- Consumes: `person_names.person_key`; `generate_persons._per_body_key_stats(records) -> {(slug, key): {"count", "range"}}`; the Part 1 roster `results[]`; the `persons.json` list; the review file (`initial_full.ambiguous[]` with `initial_key`, `surname_only.ambiguous[]` with `surname_key`, `surname_spelling[]` with `surname_a`/`surname_b`/`keys_a`/`keys_b`).
- Produces:
  - `TERM_START = "2024-06-07"`
  - `roster_key(first_name: str, last_name: str) -> tuple[str, bool]`: `person_key(f"{first} {last}")`, except that a first-name token of 2–3 letters that is all upper case is first split into single letters (`"TP"` → `"T P"`). Returns `(key, initials_split)`.
  - `build_suggestions(roster: list[dict], records: list[dict], registry: list[dict], review: dict) -> dict`, the document written to `roster-review.json`:
    ```
    {"caveat": CAVEAT_from_roster_provenance, "term_start": "2024-06-07",
     "council_last_update": {slug: date},
     "suggestions": [{"suggestion_id": "<slug>/<source_key>", "kind": "merge"|"display_change",
                      "case": "initial"|"surname_only"|"spelling", "public_body_slug",
                      "source_key", "source_count", "source_range",
                      "target_key" (merge only), "target_count", "target_range", "display" (display_change only),
                      "roster": {"councillor_id", "name", "lea_name", "source_url"},
                      "flags": ["roster_initials_split"]?, "approved": false}],
     "unsettled": [{"public_body_slug", "source_key", "case", "reason", "detail"}],
     "not_on_roster": [{"public_body_slug", "key", "count", "range"}]}
    ```
- Rules: design D6, D7 and the three target cases. The `reason` values are exactly `spans_earlier_term`, `no_roster_match`, `multiple_roster_matches`, `registry_name_differs` and `confirmed_distinct`. A source key already in any registry entry's `merged_from` is skipped (Review Focus 5). The "initial compatible" test reuses `generate_persons._compatible_full` against the roster key.

- [ ] **Step 1: Write the failing tests.** Use a synthetic corpus, registry, review and roster for one council `"x"`, one test per row:
  - `c kelly` with one roster Kelly whose first name starts with C, plus registry `clifford kelly` → a merge to `clifford kelly`.
  - Two roster C. Kellys → `multiple_roster_matches`.
  - `brady` with one roster Brady → a suggestion. With no roster Brady → `no_roster_match`.
  - Spelling `mcguiness`/`mcguinness` with the roster spelling `McGuinness` → merges of `s mcguiness` into `sean mcguinness`. Both spellings on the roster → `confirmed_distinct`.
  - A key with one 2023-05-01 occurrence → `spans_earlier_term`.
  - Roster "Mike Bray" with registry `michael bray` → `registry_name_differs`, whose detail lists `michael bray`.
  - No full-name entry → a `display_change` with `display == "Clifford Kelly"`.
  - Roster "TP O'Reilly" against `t p oreilly` → a suggestion flagged `roster_initials_split`.
  - A current-term registry key absent from the roster → `not_on_roster`.
  - A key already in `merged_from` → absent from suggestions and from unsettled.
  - `doc["caveat"]` equals the roster's `provenance.caveat`.
- [ ] **Step 2: Run.** `uv run pytest pipelines/minutes_pipeline/tests/test_roster_suggest.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** to the interfaces.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `feat(minutes): roster-backed merge suggestions (core)`

### Task 7: CLI, digest and apply script

**Interfaces:**
- `suggest_from_roster.py` CLI: `--roster --corpus --registry --review --out-dir`. It writes `roster-review.json` and `roster-review.md`. The digest starts with the caveat and a table of `council_last_update` per council, then lists suggestions and unsettled cases grouped by council.
- `apply_roster_suggestions.py` CLI: `--review-file --registry`. For each suggestion with `"approved": true`:
  - **merge:** append `source_key` to the target entry's `merged_from`, add the source entry's `count` to the target, remove the source entry, and set `source_method: "manual"` and `reason`.
  - **display_change:** set `display`, `source_method: "manual"` and `reason`.

  `reason` = `f"roster (contactyourtd.ie, unofficial, list dated {council_last_update}): sole current {council name or slug} councillor matching '{source_key}' is {roster name}"`. Write `persons.json` in its existing order and format. A suggestion whose source or target is no longer in the registry is reported and skipped, never forced.

- [ ] **Step 1: Write the failing tests.** Apply a merge and a display change to a synthetic registry and check the resulting entries, including the `reason` text and the unofficial wording. Unapproved suggestions are untouched, and a stale suggestion is reported.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `feat(minutes): roster suggestion CLI and apply script`

### Task 8: Regeneration survival, docs and the first review round

- [ ] **Step 1: Write the failing test.** Build a synthetic corpus and run `build_entries`. Apply one approved merge and one display change, then call `merge_with_existing(build_entries(records), applied)`. Assert that both changes survive and that `removed_keys` is empty.
- [ ] **Step 2: Run it.** If it fails, stop and report: the design assumes PR #77's regeneration preserves these fields.
- [ ] **Step 3: Add a "Roster-backed suggestions" section** to `normalize_person_names/README.md`: the commands, the approval workflow, the current-term rule and the caveat.
- [ ] **Step 4: Run** `uv run pytest pipelines/minutes_pipeline/tests -q` and `uv run pyright`. Expected: PASS.
- [ ] **Step 5: Commit.** Then generate `roster-review.json` and `roster-review.md` against the real roster, corpus and registry into `.cache/` (gitignored), and hand the digest to the maintainer. Applying waits for their approval.
