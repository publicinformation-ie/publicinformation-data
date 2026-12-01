# Tasks

## 1. The master: re-anchor `X6`, then the stable level 4 code

- [x] 1.1 Change `X6`'s `cofog_class` in `reference/transport-raci/groupings.csv` from `09` to `09.6.0`, keeping `cofog_status` at `candidate`, and record the ruling with its source in `reference/transport-raci/coverage_open_items.md`; verify a script reports that no grouping is anchored at a division or group, and that the grouping's anchor exists in `public/vocabularies/cofog-1999.json` at level `class`.
- [x] 1.2 Add the `l4_code` column to `groupings.csv` with the 31 values in design.md's table (30 dotted, `X7` → `x-none`); verify a script reports 31 non-empty codes, 31 unique codes, 30 matching `^\d{2}\.\d+\.\d+\.\d+$` and exactly one non-dotted.
- [x] 1.3 Add `l4_code` to `TABLE_FIELDS["groupings"]` in `src/lib/transport_raci/model.py` and enforce in `src/lib/transport_raci/validate.py`: the anchor is a COFOG class or empty, the code is non-empty and unique, a code begins with its anchor's code, an empty anchor requires `x-none`, and a division or group anchor fails; verify `tests/test_transport_raci_validate.py` gains a case per failure (division anchor, duplicate, empty, wrong prefix, `x-none` with an anchor) and each fails naming the grouping.
- [x] 1.4 Make `scripts/migrate_transport_raci_handoff.py` write the codes by the documented rule (class anchor → `<anchor>.<n>` in natural `grouping_id` order; no anchor → `x-none`) and fail when a grouping cannot be assigned without guessing; verify `tests/test_transport_raci_migration.py` gains a pinned mapping for all 31 codes and a rerun against the committed handoff reproduces `groupings.csv` byte for byte.
- [x] 1.5 Update the count and column pins in `tests/test_transport_raci_master.py` for the new column and the `X6` anchor; verify `uv run pytest tests/test_transport_raci_master.py tests/test_transport_raci_validate.py tests/test_transport_raci_migration.py -q` passes.

## 2. The shared naming pattern

- [x] 2.1 Create `src/lib/cofog_l4.py` with `EXTENSION_PREFIX = "cofog-1999-x-"`, `extension_namespace(subject)`, `term_uri(subject, code)` and `check_subject(subject)`, matching `https://data.publicinformation.ie/ns/cofog-1999-x-<subject>#<code>` and refusing a subject that is not kebab-case or that is only digits; verify a new `tests/test_cofog_l4.py` asserts the URI for `04.5.1.1` and for `x-none`, and that `check_subject` refuses `451`, `Transport` and `x transport`.
- [x] 2.2 Import the helpers from `scripts/build_transport_raci.py` when building the `skos:exactMatch` URI, so the two writers cannot compute different URIs; verify a test asserts the URI `build_transport_raci.py` would emit equals `term_uri("transport", row.l4_code)` for all 31 groupings.

## 3. The extension generator and its distributions

- [x] 3.1 Create `scripts/build_cofog_l4_vocabulary.py` reading `reference/transport-raci/groupings.csv` and `public/vocabularies/cofog-1999.json`, validating its subject with `check_subject`, the provenance of every anchor (the code exists in COFOG 1999 and its level is recorded), unique notations and the placement rules, and building every output in memory before writing; verify a test asserts each failure — an unknown anchor, a duplicate notation, an unknown placement status, a digit-only subject — leaves the committed files untouched and names the offending grouping.
- [x] 3.2 Write `public/vocabularies/cofog-1999-x-transport.json` with scheme metadata (title, version `0.1.0`, namespace, licence, project-defined provenance statement) and one concept per term carrying notation, label, anchor code and level, placement status, term status and its `skos:exactMatch` target; verify a test asserts 31 concepts, the 30/1 notation split, `09.6.0.1` for `X6` and `x-none` for `X7`, and that no official COFOG label is copied.
- [x] 3.3 Write `public/vocabularies/cofog-1999-x-transport.csv` and `.csv-metadata.json` in the four-column shape with `uri` as primary key and `{uri}` as about URL, and the generated description naming the anchor and the placement status; verify a test asserts the header, 31 rows, the CSVW contract, and a notation set equal to the JSON set.
- [x] 3.4 Write `public/vocabularies/cofog-1999-x-transport.ttl` with one `skos:ConceptScheme`, one `skos:Concept` per term, `skos:notation`, English `skos:prefLabel`, `skos:inScheme`, `skos:broader` for confirmed placements, `skos:related` for candidate placements, no COFOG predicate for `x-none`, and `skos:exactMatch` to the RACI grouping; verify a test parses it with `rdflib` and asserts each of those cases plus agreement with the JSON parent for all 31 terms.
- [x] 3.5 Create the resolver page `public/ns/cofog-1999-x-transport/index.html` naming the extension, stating in plain words that the terms are project-defined by PublicInformation.ie and not official COFOG, and linking JSON, CSV, CSVW metadata and Turtle with relative links that resolve from `public/ns/cofog-1999-x-transport/`; verify a test asserts the page exists, carries the provenance sentence, and that every linked file exists.
- [x] 3.6 Write `public/vocabularies/cofog-1999-x-transport.md` covering what an extension is, the naming pattern, the notation rule and its two exceptions, the anchor and placement statuses, each format, provenance, licence, versioning and the regeneration command; verify every command runs as written and every linked file exists.
- [x] 3.7 Add `--check` to the generator, comparing generated bytes with the committed files and exiting non-zero with the differing paths; verify `uv run python scripts/build_cofog_l4_vocabulary.py --check` exits 0 on a clean tree and 1 after a one-byte edit to the Turtle.

## 4. The RACI vocabulary names the extension

- [x] 4.1 Add `skos:exactMatch` from each grouping in `public/vocabularies/transport-activity.ttl` to its extension term, built from the master's `l4_code`, leaving every grouping URI unchanged; verify `tests/test_transport_raci_vocabularies.py` asserts `RT1` matches `#04.5.1.1`, that `X6` matches `#09.6.0.1` and is `skos:related` `cofog#09.6.0`, that a retired grouping still matches, and that no grouping URI changed.
- [x] 4.2 Bump `VERSION` to `0.15.0` in `scripts/build_transport_raci.py`, publish `public/v0.15.0/transport-raci/`, and leave `public/v0.14.0/` and earlier untouched; verify the generator's `--check` is clean, the two current folders are byte-identical, and the earlier folders are unchanged in `git status`.

## 5. Catalogue and discovery

- [x] 5.1 Add `public/catalog/dataset-cofog-1999-x-transport.ttl` describing the extension with its JSON, CSV and Turtle distributions, licence, `owl:versionInfo`, `dct:source` to the RACI master, and a description stating it is analysis compiled by PublicInformation.ie; verify a test parses it as Turtle and asserts the dataset URI, three distributions, licence and the project-defined wording.
- [x] 5.2 Add `dct:relation` from `public/catalog/dataset-cofog-1999.ttl` to the extension's dataset; verify a test parses the COFOG record and asserts the relation target.
- [x] 5.3 Link the extension from `public/vocabularies/cofog-1999.md`, from the header of `public/ns/cofog/index.html`, from `public/README.md` and `public/GET_THE_DATA.md`, and name its licence and project-defined status in `DATA_SOURCES.md`; verify a test asserts the COFOG README and resolver page each link `/ns/cofog-1999-x-transport`, and that `DATA_SOURCES.md` names the extension.
- [x] 5.4 Add the `public/CHANGELOG.md` entries for the extension `0.1.0` and transport-raci `0.15.0`, stating that no official COFOG term, URI, count or SPC record changed; verify the entries name the formats, the resolver, the exactMatch addition, the `X6` re-anchor (with the COFOG code change for `X-10` and `X-11` in the published CSVs) and the no-official-change note.

## 6. Integration and review

- [x] 6.1 Add a test asserting the two vocabularies are disjoint: no extension notation appears in the COFOG 1999 notation set, and vice versa; verify it fails if a dotted code is retyped as three segments.
- [x] 6.2 Add a test that rebuilds both vocabularies and asserts the four official COFOG distributions and `public/schemas/spc-meetings.schema.json` are byte-identical before and after; verify it passes with the extension present and fails when an extension term is added to the COFOG JSON.
- [x] 6.3 Run every check as written: `uv run python scripts/build_cofog_vocabulary.py --check`, `uv run python scripts/build_cofog_l4_vocabulary.py --check`, `uv run python scripts/build_transport_raci.py --check`, `uv run pytest tests/ -q`, `uv run pytest pipelines/document_pipeline/tests -q`, `uv run pytest pipelines/spc_pipeline/tests -q`, `cd pipelines/foi_pipeline && uv run pytest tests/ -q`, and `uv run pyright`; verify all pass and record the counts in the change's implementation notes.
- [x] 6.4 Review the generated `public/` diff before merge: confirm the official COFOG files and the SPC schema are absent from it, that the extension and `v0.15.0/` files are the only additions, and that the resolver links resolve on disk; verify by `git diff --stat` and a link-existence check over both resolver pages.

## Workflow follow-up

- Run `openspec archive add-cofog-l4-vocabulary` after merge, syncing the four capability deltas into `openspec/specs/`.
- Only after review, merge to `main`: merging is what publishes, via `deploy-pages.yml`.
