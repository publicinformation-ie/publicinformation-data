# Department Units Dataset Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish every unit gov.ie lists for the 18 government departments, plus evidenced links from units to public bodies.

**Architecture:** A capture script reduces saved gov.ie HTML to committed, name-free JSON. Four pipeline steps and a transform script turn it into two CSV tables and one JSON-LD file. Machine steps only propose links; a committed review file decides what is published.

**Tech Stack:** Python via `uv`, BeautifulSoup, pytest, existing `src/lib` helpers. No new dependencies.

**Spec:** `openspec/changes/add-department-units-dataset/design.md`

## Global Constraints

- Work only in the `feat/department-units` worktree. Do not push or merge.
- No paid steps and no network access in the pipeline.
- Never use browser impersonation, proxies or altered headers to get past gov.ie's 403.
- Officials' names, photos and biography links never reach a committed file.
- Never guess: unclear input goes to `errors.json` with a reason.
- Matching is whole-word and case-sensitive for short names, never fuzzy.
- `parent_id` and `government_department_id` are never written from unit data.
- `link_type` is one of `oversees`, `names`, `same_as`.
- `body_link_status` is one of `linked`, `general_remit`, `none_found`; `linked` wins.
- Every file in `public/` is written by a script except READMEs, schema, CSVW and `.ttl`.
- Steps follow the CLI contract in `pipelines/staffnumbers_pipeline/steps/apply_overrides/process.py` (`--input`, `--output`, `--force`, `--verbose`, `--public-body`; `write_status`; clear then write `errors.json`).

## Review Focus

- A page saved as gov.ie's 403 error or with no role links: capture must fail, not write an empty department. (Task 1)
- An official's name inside a role title or a kept sentence: it must be held back and reported. (Task 1)
- `&` against `and`, and `/`, in unit names: "Finance & Facilities" and "Finance and Facilities" must be caught as a slug collision or merged knowingly, never published as twins. (Task 3)
- Short names inside other words or in ordinary English ("EPA" in "SEPARATE", "Housing Agency" vs "housing"): no proposal. (Task 4)
- A re-captured page that drops a unit with an accepted review decision: the build must fail naming the stale decision. (Task 5)

## File Structure

| Path | Responsibility |
|---|---|
| `pipelines/departmentunits_pipeline/data/departments.json` | The 18 departments: body id and page URL |
| `pipelines/departmentunits_pipeline/data/html/` | Saved pages; gitignored |
| `pipelines/departmentunits_pipeline/data/captures/<department-slug>.json` | Committed name-free page structure |
| `pipelines/departmentunits_pipeline/data/role_pages/<department-slug>.json` | Committed relevant sentences from role pages |
| `src/lib/govie_capture.py` | HTML to capture JSON |
| `scripts/capture_department_units.py` | CLI over the above |
| `pipelines/departmentunits_pipeline/steps/{parse_unit_roles,resolve_units,propose_body_links,apply_links}/` | Pipeline steps |
| `scripts/transform_department_units.py` | Writes public files |
| `scripts/report_department_units.py` | Per-department summary |

---

### Task 1: Capture

**Files:** Create `src/lib/govie_capture.py`, `scripts/capture_department_units.py`, `pipelines/departmentunits_pipeline/data/departments.json`, `tests/test_govie_capture.py`. Modify `.gitignore` (add `pipelines/departmentunits_pipeline/data/html/`).

**Interfaces – Produces:**

- `capture_department_page(html: str, page_url: str, retrieved: str) -> dict`
- `capture_role_page(html: str, role_url: str, retrieved: str, terms: list[str]) -> dict`
- `CaptureError(ValueError)`
- Department capture shape:

```json
{"page_url": "...", "source_updated": "2026-11-26", "retrieved": "2026-12-28", "html_sha256": "...",
 "blocks": [{"kind": "heading", "level": 2, "text": "Assistant Secretary, Banking Division"},
            {"kind": "direct_reports"},
            {"kind": "role", "title": "Principal Officer, Banking Division", "role_url": "https://www.gov.ie/en/..."}],
 "held_back": [{"reason": "names_official", "role_url": "..."}]}
```

- Role capture shape: `{"role_url", "title", "source_updated", "retrieved", "html_sha256", "sentences": [str], "held_back": [{"reason": "names_official"}]}`
- `departments.json`: `[{"public_body_id": int, "slug": str, "page_url": str}]`, 18 rows. Take URLs from `public/latest/who-does-what/who-does-what.csv`, joined on `public_body`; keep rows whose body name starts "Department of".

Behaviour: `direct_reports` is any heading or bold/paragraph text equal to "direct reports" ignoring case and a trailing colon. `source_updated` comes from "Last updated on". Blocks come only from the content after the H1 and before the feedback form. Role order and repeats are preserved.

- [ ] **Step 1: Write failing tests** using a small inline HTML fixture with invented officials ("Test Person"):

```python
def test_blocks_keep_order_and_repeats():
    c = capture_department_page(PAGE, URL, "2026-12-28")
    assert [b["kind"] for b in c["blocks"]] == ["heading", "role", "direct_reports", "role", "role"]
    assert c["blocks"][3] == c["blocks"][4]
    assert c["source_updated"] == "2026-11-26"

def test_no_personal_data_survives():
    text = json.dumps(capture_department_page(PAGE, URL, "2026-12-28"))
    assert "Test Person" not in text and "/biographies/" not in text and "assets.gov.ie" not in text

def test_title_naming_an_official_is_held_back():
    c = capture_department_page(PAGE_WITH_NAME_IN_TITLE, URL, "2026-12-28")
    assert c["held_back"] == [{"reason": "names_official", "role_url": ROLE_URL}]

@pytest.mark.parametrize("html", [ERROR_403_HTML, PAGE_WITHOUT_ROLES, PAGE_WITHOUT_DATE])
def test_unusable_page_fails(html):
    with pytest.raises(CaptureError):
        capture_department_page(html, URL, "2026-12-28")

def test_role_page_keeps_only_relevant_sentences():
    r = capture_role_page(ROLE_PAGE, ROLE_URL, "2026-12-28", ["corporate governance"])
    assert r["sentences"] == ["The Division has responsibility for agency corporate governance including State boards and CEO appointments."]

def test_role_sentence_naming_holder_is_held_back():
    r = capture_role_page(ROLE_PAGE_NAMING_HOLDER, ROLE_URL, "2026-12-28", ["governance"])
    assert r["sentences"] == [] and r["held_back"] == [{"reason": "names_official"}]

def test_departments_register_is_complete():
    rows = json.loads(DEPARTMENTS_PATH.read_text())
    assert len(rows) == 18 and len({r["public_body_id"] for r in rows}) == 18
```

- [ ] **Step 2:** Run `uv run pytest tests/test_govie_capture.py -q`. Expected: import failure.
- [ ] **Step 3:** Implement the two functions, `departments.json` and the CLI. CLI: `capture_department_units.py departments` and `... roles`, each reading every file in `data/html/{departments,roles}/<department-slug>/`, taking the URL from the page's canonical link and the capture date from `--retrieved`. A canonical URL not in `departments.json` (or not under that department) is fatal.
- [ ] **Step 4:** Run the tests again. Expected: all pass.
- [ ] **Step 5:** Commit `feat(department-units): capture gov.ie unit pages without personal data`.

### Task 2: `parse_unit_roles`

**Files:** Create the pipeline skeleton (`process.py` and `tests/conftest.py` copied from `staffnumbers_pipeline`, `pipeline.json` with the four steps and `"refresh_target_days": 90`, `steps/__init__.py`), `steps/parse_unit_roles/{__init__,process}.py`, `steps/parse_unit_roles/grades.json`, `tests/test_parse_unit_roles.py`.

**Interfaces – Produces:**

- `split_title(title: str, grades: list[str]) -> tuple[str | None, str | None]` returning `(grade, unit)`; `(None, None)` for an unknown grade.
- `parse_department(capture: dict, department_id: int, grades: list[str]) -> tuple[list[dict], list[dict]]` returning `(roles, errors)`.
- Role record: `{"department_id", "role_key", "title", "grade", "unit_name", "section", "position": "head"|"report"|"department", "role_url", "source_url", "source_updated", "retrieved"}`. `section` is the H2 unit name. `role_key` is `"<department_id>:<block index>"`.
- Section record, in output key `sections`: `{"department_id", "name", "heading"}`.

Rules:

- `grades.json` is a list, matched longest first. Allowed joins between grade and unit: `, `, ` - `, ` – `, `: `, ` for `, ` for the `, ` of `, ` of the `, ` with responsibility for `, ` with responsibility for the `, or a single space.
- "Acting", "A/", "(Acting)" and "(temporary)" are stripped first.
- An H2 with no known grade is itself a unit name ("Social Housing Division").
- Roles before `direct_reports` have position `head`; later ones `report`. Without a marker, the first role is `head` and the rest become error `no_direct_reports_marker`.
- H3/H4 headings other than the marker do not change the section. If one is not a bare grade, its roles become error `nested_heading`.
- Secretary General and Deputy or Second Secretary General sections have position `department`: excluded with a reason, not errors.
- Other error types: `no_unit_in_title`, `unknown_grade`, `heading_names_no_unit`, `names_official`.

- [ ] **Step 1: Write failing tests:**

```python
@pytest.mark.parametrize("title,expected", [
    ("Principal Officer, Airports Division", ("Principal Officer", "Airports Division")),
    ("A/Principal Officer - International", ("Principal Officer", "International")),
    ("Principal Officer: Horse and Greyhound Racing", ("Principal Officer", "Horse and Greyhound Racing")),
    ("Principal Officer for Child Benefit", ("Principal Officer", "Child Benefit")),
    ("Principal Officer Animal Welfare Division", ("Principal Officer", "Animal Welfare Division")),
    ("Assistant Secretary with responsibility for the Culture Division", ("Assistant Secretary", "Culture Division")),
    ("Head of Legal Unit", ("Head", "Legal Unit")),
    ("Director General of the Irish Prison Service", ("Director General", "Irish Prison Service")),
    ("Assistant Chief Inspector", ("Assistant Chief Inspector", None)),
    ("NPT/NICC", (None, None)),
])
def test_split_title(title, expected):
    assert split_title(title, GRADES) == expected

def test_head_takes_section_name_whatever_its_wording():
    roles, errors = parse_department(BANKING, 1, GRADES)
    assert roles[0]["position"] == "head" and roles[0]["section"] == "Banking Division" and errors == []

def test_every_role_is_accounted_for():
    roles, errors = parse_department(MIXED, 1, GRADES)
    assert len(roles) + len(errors) == sum(b["kind"] == "role" for b in MIXED["blocks"])
```

Add one test per error type, asserting the type and the role title in `context`.

- [ ] **Step 2:** Run `uv run pytest pipelines/departmentunits_pipeline/tests -q`. Expected: import failure.
- [ ] **Step 3:** Implement. `main()` fails if any of the 18 captures is missing, or if the accounting test above fails for a real department (including `held_back` roles).
- [ ] **Step 4:** Re-run. Expected: pass.
- [ ] **Step 5:** Commit `feat(department-units): parse roles into grades and units`.

### Task 3: `resolve_units`

**Files:** Create `steps/resolve_units/{__init__,process}.py`, `steps/resolve_units/override.json` (`{"roles": {}, "units": {}}`), `tests/test_resolve_units.py`.

**Interfaces:**

- Consumes: Task 2's `roles`, `sections` and error list (carried in output key `unresolved`).
- Produces: `resolve(roles, sections, unresolved, overrides) -> tuple[list[dict], list[dict]]` returning `(units, errors)`.
- `unit_slug(name: str) -> str`: replace `/` with a space, `&` with `and`, then `lib.body_refs.slugify`.
- Unit record: `{"unit_key": "<department_id>/<unit_slug>", "department_id", "name", "parent_keys": [str], "role_titles": [str], "role_urls": [str], "source_url", "source_updated", "retrieved"}`.
- `override.json` `roles`, keyed by role URL plus title (`"<url>|<title>"`): `{"unit_name": str, "parent": str | null}` or `{"exclude": "<reason>"}`. `units`, keyed by `unit_key`: `{"multi_parent_confirmed": true}`, `{"merge_into": "<unit_key>"}` or `{"rename": str}`.

Rules: same department and same slug merge; a report whose name equals its section merges into the section; two different names giving one slug are error `slug_collision` unless an override merges them; several parents are kept, with error `multiple_parents` until confirmed; parent cycles are fatal; stale override keys are fatal.

- [ ] **Step 1: Write failing tests:**

```python
def test_repeated_roles_make_one_unit():
    units, _ = resolve(*ten_tax_roles(), {"roles": {}, "units": {}})
    tax = [u for u in units if u["name"] == "Tax Division"]
    assert len(tax) == 1 and len(tax[0]["parent_keys"]) == 2

def test_two_parents_reported_until_confirmed():
    _, errors = resolve(*ten_tax_roles(), EMPTY)
    assert [e["error_type"] for e in errors] == ["multiple_parents"]
    _, errors = resolve(*ten_tax_roles(), {"roles": {}, "units": {"1/tax-division": {"multi_parent_confirmed": True}}})
    assert errors == []

def test_unit_named_as_its_section_is_not_its_own_parent():
    units, _ = resolve(*banking_roles(), EMPTY)
    assert [(u["name"], u["parent_keys"]) for u in units] == [("Banking Division", [])]

def test_ampersand_and_and_collide():
    units, errors = resolve(*roles_named("Finance & Facilities", "Finance and Facilities"), EMPTY)
    assert errors[0]["error_type"] == "slug_collision"
    assert not any("Facilities" in u["name"] for u in units)

def test_stale_override_is_fatal():
    with pytest.raises(ValueError, match="not in the source"):
        resolve([], [], [], {"roles": {"gone|x": {"exclude": "r"}}, "units": {}})
```

Also test: a role override names a unit; an exclusion removes the error; a parent cycle raises.

- [ ] **Step 2:** Run the pipeline tests. Expected: the new ones fail.
- [ ] **Step 3:** Implement. Unresolved Task 2 errors that no override settles are written to this step's `errors.json`.
- [ ] **Step 4:** Re-run. Expected: pass.
- [ ] **Step 5:** Commit `feat(department-units): resolve units and parents`.

### Task 4: `propose_body_links`

**Files:** Create `steps/propose_body_links/{__init__,process}.py`, `steps/propose_body_links/short_names.json`, `tests/test_propose_body_links.py`.

**Interfaces:**

- Consumes: Task 3 units; `find_public_bodies/output.json` (`public_bodies[].public_body_id`, `name`); role-page captures.
- Produces: `propose(units, bodies, short_names, role_pages) -> tuple[list[dict], list[dict]]` returning `(proposals, errors)`.
- Proposal: `{"proposal_key", "unit_key", "kind": "link"|"general_remit", "public_body_id": int | null, "link_type": str | null, "evidence", "evidence_url", "retrieved", "cross_department": bool}`. `proposal_key` is `"<unit_key>|<public_body_id>|<link_type>"` or `"<unit_key>|general_remit"`.
- Output carries `units` through unchanged beside `proposals`.
- `short_names.json`: `{"Tusla": <id>, "EPA": <id>}`; extended in Task 8 by hand. A value that is a list of ids means ambiguous and gives error `ambiguous_short_name`.

Rules: a unit name equal to a body name, ignoring case, a leading "The" and trailing parentheses, is `same_as`. A body named together with governance, oversight or "responsible for" in the same unit name or sentence is `oversees`. Any other whole-word mention is `names`. The strongest type wins per unit and body. A department's own name, and local authorities named only as a group, are ignored. `general_remit` is proposed when the text matches `state bod(y|ies)`, `state boards?`, `agenc(y|ies)` or `aegis` within a governance or oversight phrase and names no particular body.

- [ ] **Step 1: Write failing tests:**

```python
@pytest.mark.parametrize("name,body,link_type", [
    ("Tusla Governance and Performance Oversight Unit", TUSLA, "oversees"),
    ("Air, Noise and EPA Licencing", EPA, "names"),
    ("Irish Prison Service", PRISON, "same_as"),
])
def test_link_types(name, body, link_type):
    p, _ = propose([unit(name)], BODIES, SHORT, {})
    assert [(x["public_body_id"], x["link_type"]) for x in p] == [(body, link_type)]

@pytest.mark.parametrize("name", ["Airports Division", "SEPARATE Payments", "Social Housing", "Corporate Governance"])
def test_no_proposal(name):
    assert propose([unit(name)], BODIES, SHORT, {})[0] == []

def test_general_remit_from_name():
    p, _ = propose([unit("State Body Oversight & Governance Unit")], BODIES, SHORT, {})
    assert [x["kind"] for x in p] == ["general_remit"]
```

Also test: general remit from the Transport sentence in Task 1; `cross_department` set when departments differ; ambiguous short name gives the error and no proposal.

- [ ] **Step 2:** Run. Expected: new tests fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Re-run. Expected: pass.
- [ ] **Step 5:** Commit `feat(department-units): propose unit-to-body links`.

### Task 5: `apply_links`

**Files:** Create `steps/apply_links/{__init__,process}.py`, `steps/apply_links/review.json`, `tests/test_apply_links.py`.

**Interfaces:**

- Consumes: Task 4 `units` and `proposals`.
- Produces: `apply_review(units, proposals, review, valid_ids) -> tuple[list[dict], list[dict], list[dict]]` returning `(units, links, errors)`. Units gain `body_link_status`, `general_remit_evidence`, `general_remit_source_url`. Links are `{"unit_key", "public_body_id", "link_type", "evidence", "evidence_url", "retrieved"}`.
- `review.json`: `{"decisions": {"<proposal_key>": {"decision": "accept"|"reject", "reason": str, "confirmed_by_user": bool, "link_type": str (optional correction)}}, "manual_links": [link + "reason" + "confirmed_by_user"]}`.

- [ ] **Step 1: Write failing tests:**

```python
def test_unconfirmed_accept_is_not_published():
    units, links, errors = apply_review([U], [P], decisions(confirmed=False), {TUSLA})
    assert links == [] and units[0]["body_link_status"] == "none_found"
    assert errors[0]["error_type"] == "awaiting_user_confirmation"

def test_confirmed_accept_is_published():
    units, links, errors = apply_review([U], [P], decisions(confirmed=True), {TUSLA})
    assert len(links) == 1 and units[0]["body_link_status"] == "linked" and errors == []

def test_link_beats_general_remit():
    units, _, _ = apply_review([U], [P, REMIT], decisions_for_both(confirmed=True), {TUSLA})
    assert units[0]["body_link_status"] == "linked"

def test_stale_decision_is_fatal():
    with pytest.raises(ValueError, match="stale decision"):
        apply_review([], [], decisions(confirmed=True), {TUSLA})
```

Also test: undecided proposal gives error `undecided_proposal`; rejected and confirmed gives no link and no error; a manual link with no evidence, an unknown body or an unknown unit is fatal.

- [ ] **Step 2:** Run. Expected: new tests fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Re-run. Expected: pass.
- [ ] **Step 5:** Commit `feat(department-units): publish only confirmed links`.

### Task 6: Transform and schema

**Files:** Create `scripts/transform_department_units.py`, `public/schemas/department-units.schema.json`, `public/v1.0.0/department-units/{units,unit-body-links}.csv-metadata.json`, `public/catalog/dataset-department-units.ttl`, `tests/test_transform_department_units.py`. Follow `scripts/transform_staff_numbers.py` throughout.

**Interfaces – Produces:** `build_units(units, body_slug_lookup) -> list[dict]`, `build_links(links, units, body_slug_lookup) -> list[dict]`, `UNIT_FIELDS`, `LINK_FIELDS` (field names and order exactly as in the design's two tables), `main()`. Files: `units.csv`, `unit-body-links.csv`, `department-units.jsonld`.

- Unit URI: `{BASE_URI}/department-unit/<department body slug>/<unit_slug>`.
- Link URI: `{BASE_URI}/department-unit-link/<department body slug>/<unit_slug>/<body slug>/<link_type with - for _>`.
- JSON-LD: units are `org:OrganizationalUnit`. `department` maps to `org:unitOf` (corrected from `du:department` to match the design), `parent_units` to `org:unitOf` as an array, links are `du:UnitBodyLink` in namespace `{BASE_URI}/ns/du#`. `org:subOrganizationOf` is not used.
- CSV joins `parent_units` with `|`; the CSVW column declares `"separator": "|"`.

- [ ] **Step 1: Write failing tests:** exact URIs for "Finance & Facilities Division" (`.../finance-and-facilities-division`) and one link; two parents joined with `|` in CSV and as a list in JSON-LD; unknown body, unknown parent and duplicate `@id` each raise `ValueError`; `body_link_status` that disagrees with the links raises; every record validates against the schema; `"subOrganizationOf" not in json.dumps(jsonld)`; `"/biographies/"` in any value raises.
- [ ] **Step 2:** Run `uv run pytest tests/test_transform_department_units.py -q`. Expected: import failure.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Re-run. Expected: pass.
- [ ] **Step 5:** Commit `feat(department-units): transform to public files`. Do not run `main()` yet.

### Task 7: Summary report

**Files:** Create `scripts/report_department_units.py`, `tests/test_report_department_units.py`. Modify `scripts/AGENTS.md` (one line).

**Interfaces – Produces:** `summarise(units, links, bodies) -> list[dict]`, one per department: `department`, `units`, `aegis_bodies`, `child_bodies` (own `parent_id`, counted separately), `links_by_type`, `units_general_remit`, `units_none_found`, `bodies_without_unit` (names). Flags `--json` and `--department <slug>`. Reads `apply_links/output.json` and `public/latest/public-bodies/public-bodies.csv`.

- [ ] **Step 1: Write failing tests:** a child body is in `child_bodies` and not in `bodies_without_unit`; a department is not its own aegis body; a `names` link does not remove a body from `bodies_without_unit`, while `oversees` and `same_as` do; a department with one body and no links still appears.
- [ ] **Step 2:** Run. Expected: import failure.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Re-run. Expected: pass.
- [ ] **Step 5:** Commit `feat(department-units): per-department summary`.

### Task 8: Real data, then stop for the user

**Files:** `data/captures/*.json`, `data/role_pages/*.json`, `grades.json`, `short_names.json`, `override.json`, `review.json`.

- [ ] **Step 1:** Fetch each of the 18 pages with the harness page-reading tool as HTML, and copy each saved output to `data/html/departments/<slug>/`. If the tool is refused, stop and ask the user to save the pages from a browser.
- [ ] **Step 2:** Run `uv run python scripts/capture_department_units.py departments --retrieved <date>`. Expected: 18 captures. Search them for "biographies" and "assets.gov.ie": no matches.
- [ ] **Step 3:** Run the first two steps with `uv run python pipelines/departmentunits_pipeline/process.py pipelines/departmentunits_pipeline --to resolve_units --force --stop-on-error`. Extend `grades.json` from real titles; settle clear cases in `override.json`, each justified by the page. Leave genuinely unclear ones in `errors.json`.
- [ ] **Step 4:** List units whose name has governance, oversight, agenc*, state bod*, shareholding or a body's name. Fetch those role pages, capture them, and commit the JSON.
- [ ] **Step 5:** Run the whole pipeline. Fill `review.json` with a recommended decision and reason for every proposal, all with `"confirmed_by_user": false`.
- [ ] **Step 6:** Spot-check three departments (Finance, Justice, Social Protection) against the live pages: every role is a unit, excluded or in `errors.json`.
- [ ] **Step 7:** Commit `data(department-units): capture 18 departments`.
- [ ] **Step 8: STOP.** Show the user the proposed links and general remits with quotes, sources and recommendations, the cross-department ones marked, and the remaining errors. Set `confirmed_by_user` only for what they confirm. Do not start Task 9 until they have answered.

### Task 9: Publish and register

**Files:** Generated `public/v1.0.0/department-units/*` and `public/latest/department-units/*`. Create `public/v1.0.0/department-units/README.md`, `pipelines/departmentunits_pipeline/README.md`. Modify `README.md`, `AGENTS.md`, `DATA_SOURCES.md`, `docs/body-hierarchy.md`, `public/CHANGELOG.md`, `public/README.md`, `public/GET_THE_DATA.md`, `scripts/status_datasets.yml`, `src/lib/semantic_bindings.py` (`PRIMARY_FILE["department-units"] = "units.csv"`), `reference/semantics/bindings.yml`, `tests/test_public_links.py`, `tests/test_readme_dataset_counts.py`, `.github/workflows/ci.yml` (pipeline tests).

- [ ] **Step 1:** Add the dataset to the two registration tests. Run them. Expected: fail.
- [ ] **Step 2:** Run the pipeline and `uv run python scripts/transform_department_units.py`.
- [ ] **Step 3:** Write the READMEs. The public one must state: `none_found` means the sources checked show no link, not that none exists; a link is not ownership; the three relationships table; snapshot date; coverage stops at the level gov.ie lists; remaining known gaps; CC BY 4.0 for our structure, with gov.ie's own terms checked and stated.
- [ ] **Step 4:** Add the three-relationships table to `docs/body-hierarchy.md`. Bind `body_link_status = none_found` to the missingness concept whose definition fits, with a caveat; if none fits, leave it unbound.
- [ ] **Step 5:** Register everywhere listed. Run `scripts/generate_pipeline_docs.py`, `scripts/build_homepage.py` and the existing generators for `llms.txt`, `get-the-data.html` and `bindings.json`.
- [ ] **Step 6:** Run `uv run pytest pipelines/departmentunits_pipeline/tests -q`, `uv run pytest tests/ -q` and `uv run pyright`. Expected: no failures beyond any recorded in the baseline run on this branch before Task 1.
- [ ] **Step 7:** Commit `feat(department-units): publish dataset v1.0.0`. Show the user the report output and the `public/` diff summary. Do not push.
