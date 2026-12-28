# Tasks

Paths are under `pipelines/foi_pipeline/` unless they start with `src/`, `scripts/` or `public/`. In groups 2 to 5, write the named tests first and see them fail.

Do not run `find_foi_pages_search`, `find_disclosure_pages` or `transform_disclosure_files` without the maintainer's permission for that run. Group 7 is run by the maintainer.

## 1. Baseline and fixtures

- [x] 1.1 Confirm `data/foi-publication-scheme-logs` is merged, then branch from `main`. Verify `git merge-base --is-ancestor a8a92f53 HEAD` succeeds and the FOI tests pass.
- [ ] 1.2 Save fixtures under `tests/fixtures/html_logs/`: the GNI and PHECC pages in full, GNI Wayback snapshots 20250715111046 and 20260714225755, and trimmed DCU, DPC 2022, DPC 2023, CCPC (index, 2025, 2026-q1), LOETB, CRR and Fiosrú pages. Verify a README gives each source URL and date, and that a person has checked the files for names.
- [x] 1.3 Write `scripts/compare_foi_rows.py`: compares two per-body folders by `row_id` and exits non-zero if a row changed or disappeared. Verify tests cover unchanged, added, changed and removed rows.
- [x] 1.4 Write the two replays in design "Proving there is no regression" (discovery and rows), working in temporary directories with saved pages in an uncommitted folder. Verify that old code against old code reports no differences for all bodies and 75,841 rows, or the current totals on `main`.

## 2. Table extractor (`src/lib/html_log_tables.py`)

- [x] 2.1 Load and validate `html_logs.json`. Verify tests cover a missing `identity`, unknown field, unknown body id, `ignore` without a reason, and an empty list.
- [x] 2.2 Find and read log tables. Verify tests: GNI gives 34 tables and 143 rows; PHECC gives 1 of 12 tables and 19 rows; DPC 2023 gives 10 rows with the nested table inside one cell; DPC 2022 blank columns and rows are dropped; a missing `<th>` makes no difference; a near-log table is an error.
- [x] 2.3 Fail closed on merged cells, two columns claiming one field, and rows of the wrong length. Verify a synthetic test for each gives the named error and no guessed value.
- [x] 2.4 Combine tables under one header. Verify DCU's three headers give one date-received column with no value lost, every mapped label resolves to its field through `canonicalize_header`, and GNI's decision always equals its Request Outcome.
- [x] 2.5 Apply the "Date" rule. Verify a first column "Date" becomes the date received, a later one with no list setting is logged as ambiguous, GNI's "Date" becomes the decision date through its list setting, and no GNI row gets a date from "Target Completion Date" or "Clock Started".
- [x] 2.6 Compute row keys. Verify tests: shuffling tables and rows changes nothing; LOETB's zero-width edit changes nothing; adding a decision changes nothing; repeated references get separate keys; identical rows collapse with an error.
- [x] 2.7 Test stability on the three GNI fixtures. Verify all 103 and then all 126 earlier ids are present in the next version, with no id shared by two rows.

## 3. Discovery and change detection

- [x] 3.1 Normalise and follow log pages. Verify DCU and GNI fragment links give one page each, the DPC index gives 9 pages in one URL form, and CCPC gives 11.
- [x] 3.2 Add the table digest to `fingerprint_disclosure_pages` for listed bodies. Verify a new row changes the hash, a changed script does not, and an unlisted body's hash equals the old code's.
- [x] 3.3 Emit HTML page records from `find_disclosure_files`, refresh the cached copy only after a valid response, and allow `html` in the output schema. Verify tests cover a failed fetch and a missing year page (record kept, error logged), and `retired_pages`.
- [x] 3.4 Write `html_candidates.json` for unlisted start pages, with no extra requests. Verify an unlisted log page is reported, an ignored one is not, and neither adds a file record.
- [x] 3.5 Add `scripts/find_html_logs.py`, the on-demand survey (plain GETs, report only), and list it in `scripts/AGENTS.md`. Verify it finds the PHECC table in `steps/find_foi_email_pages/eval/fixtures/`.
- [x] 3.6 Handle listed bodies in `verify_disclosure_files` and its schema. Verify a listed page is verified without a download, and a new linked spreadsheet on a listed page is not extracted and logs an error.
- [x] 3.7 Update the READMEs of the three steps. Verify the discovery replay shows no difference for any body, with the list empty and with the eight bodies added (listed bodies excepted).

## 4. Transform: names and held pages

- [x] 4.1 Add the `html` branch to `transform_disclosure_files`, with default withholding of requester values. Verify an unknown value becomes `[name removed]`, an allowed one stays, and keys are computed after redaction.
- [x] 4.2 Compare with the previous committed record and hold on a missing key. Verify tests cover a removed row, a reworded description, a fetch failure, no log table, a forced run and a first run with no previous record.
- [x] 4.3 Apply `row_aliases` and `removed_rows`. Verify an aliased row keeps its old id with new text, and an entry that matches nothing is an error.
- [x] 4.4 Keep repeats across pages out. Verify the same CCPC request on a new URL is published once, from the first page.
- [x] 4.5 Update the step README with how to review and release a held page. Verify the documented command works against a fixture copy.

## 5. Canonical records

- [x] 5.1 Pass HTML records through `extract_disclosures_normalize_header` unchanged. Verify a first row that is mostly empty is not merged into the header.
- [x] 5.2 Use `row_keys` for `row_id` in `extract_disclosures_canonicalize`. Verify a length mismatch stops the run, and ids for non-HTML records are unchanged.
- [x] 5.3 Support `file_url` on `redactions.json` entries. Verify a redaction follows its row between the 2025 and 2026 GNI fixtures, and one that matches nothing stops the run.
- [x] 5.4 Run all HTML fixtures from extraction to deduplication in a test. Verify the row counts, unique ids and field values against a hand-checked sample of at least five rows per body.
- [x] 5.5 Run the row replay. Verify all existing per-body files are byte-identical.

## 6. Documentation and schema

- [x] 6.1 Add `html` and the meaning of `file_url` and `row_id` to the dataset README and CSV metadata. Set schema version 1.1.0 in `scripts/transform_foi_disclosures.py` and `public/catalog/dataset-foi-disclosures.ttl`, and add a changelog entry. Verify the root tests and `scripts/build_foi_combined.py` pass.
- [x] 6.2 Document the list, holds and candidates in the pipeline `AGENTS.md`. Verify `scripts/generate_pipeline_docs.py --check` passes.
- [ ] 6.3 Remind the maintainer, before publishing, that the web repository must accept `file_type` `html` (the maintainer makes that change). Verify the maintainer says it is ready.

## 7. Add the bodies (maintainer runs)

- [x] 7.1 Add the eight entries and Longford as `ignore`, plus `find_disclosure_pages` overrides for 1238, 1152, 1469 and 1643. Check each id against `steps/find_public_bodies/output.json`. Verify the list loads and `test_disclosure_discovery.py` passes.
- [x] 7.2 Leave `requester_keep` empty for every body (maintainer's decision, 2026-12-28: withhold all unusual values). Verify no unusual value appears in the extracted rows.
- [x] 7.3 Run each body, starting with 1349 and 1643. These runs make no paid calls: none of the eight is a gov.ie body, and paid OCR is off by default.

  ```bash
  cd pipelines/foi_pipeline
  for id in 1349 1643 1238 1152 1469 1156 1782 1298; do
    uv run python process.py --from find_disclosure_pages \
      --to extract_disclosures_deduplicate --public-body $id --stop-on-error || break
  done
  ```

  Verify row counts against [scale-evidence.md](scale-evidence.md) and explain each difference. Expect one fewer for DCU and CRR, where deduplication already treats a repeated reference as the same request.
- [x] 7.4 Read every new row for personal names, and review errors by type. Verify redactions are added and the affected bodies rerun.
- [x] 7.5 Run 1349 a second time. Verify the output is unchanged and nothing is held.
- [x] 7.6 Check the size of `transform_disclosure_files/output.json`. Verify `tests/test_foi_storage_guards.py` passes with at least 0.5 MB to spare.

## 8. Export and final check

- [x] 8.1 Export with `uv run python process.py --from export_status --to export_status --force --stop-on-error`. Verify `scripts/compare_foi_rows.py` against `main` shows only added rows, in eight new files.
- [ ] 8.2 Update the changelog with final counts. Verify all test suites, `pyright` and `scripts/check_site_files.py` pass, and the maintainer has reviewed the `public/` diff.

## 9. Follow-ups

- [x] 9.1 Handle `html` in the `foi-request-files` dataset. See [follow-ups.md](follow-ups.md), item 1.
- [x] 9.2 Teach the status mapper the legitimate decision wordings withheld from web page rows, then rerun those bodies. See [follow-ups.md](follow-ups.md), item 2.
