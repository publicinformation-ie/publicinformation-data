# Design

## Context

Motivation is in [proposal.md](proposal.md), measurements in [scale-evidence.md](scale-evidence.md). Paths are under `pipelines/foi_pipeline/` unless they start with `src/` or `scripts/`.

What the current code does, checked on 2026-12-28:

| Area | Finding |
|---|---|
| Record key | Every step from `verify_disclosure_files` on keys on `file_url` and skips a second record with the same one. A page must be one record. |
| `row_id` | `sha1(file_url:row position)`, in `compute_row_id`. |
| Redactions | 112 entries in `redactions.json`, keyed by `row_id` only. |
| Fingerprint | Hashes file URLs only. A page with no files always has the same hash. |
| Download cache | Reuses a cached file for ever. Cached files are not in git. |
| Eviction | A dirty body's records are deleted when a step starts, before new ones exist. |
| Committed outputs | `find_disclosure_files`, `verify_disclosure_files` and `transform_disclosure_files` outputs are in git. Later `extract_*` outputs are not. |
| `file_type` branches | `assess_table_structure`, `normalize_disclosure_cells` and `filter_phantom_rows` special-case `pdf` only. |
| Header repair | `normalize_header_row` merges sparse rows into the header. `name_bare_date` treats "Date" after a status as the decision date. |

## Goals / Non-Goals

**Goals:**

- Bodies that are not listed take exactly the same code path as today.
- Extraction is a pure function of page bytes and committed settings.
- An unexpected page change costs a review, never a lost row or an exposed name.

**Non-Goals:**

- A general HTML table reader.
- Changing link scoring, or the ids of any PDF, XLSX or XLS row.

## Decisions

### 1. A reviewed list, not automatic detection

`steps/find_disclosure_files/html_logs.json`, keyed by `public_body_id`:

```json
{
  "1349": {
    "action": "extract",
    "page_url": "https://www.gasnetworks.ie/about/model-publication-scheme/disclosure-log",
    "identity": "reference",
    "columns": {"Status": null, "Request Outcome": "decision_status", "Date": "decision_date",
                "Target Completion Date": null, "Clock Started": null, "FOI Type": null}
  },
  "1156": {
    "action": "extract",
    "page_url": "https://www.ccpc.ie/about-us/corporate-information/governance/freedom-of-information",
    "year_page_pattern": "/foi-disclosure-log-",
    "identity": "content"
  },
  "1497": {"action": "ignore", "reason": "Same requests as the linked PDFs."}
}
```

Optional review settings: `decisions`, `redactions` (section 7), `row_aliases`, `removed_rows`, `retired_pages`, `linked_files` (`hold` by default, or `extract`).

*Alternative rejected: extract any table that looks like a log.* It would need no upkeep, but only eight bodies gain. It would also read Longford, where every HTML request is already published from a PDF: which copy survives deduplication depends on record order, so published ids could change. The columns that need a person's judgement (GNI's Status, LOETB's "Granted / Refused") exist either way.

Unlisted pages are still looked at. `find_disclosure_files` checks the start page it has already fetched and writes matches to `html_candidates.json`. `scripts/find_html_logs.py` does the wider survey, year pages and two clicks out, on demand.

### 2. One record per page, with one header

`file_url` is the page URL. All log tables on a page become one record whose `rows` has a single header row, so later steps need no new structure.

Each table's columns are matched by its own header, then written under a shared label:

- mapped columns use one fixed label per canonical field, which the existing mapper already recognises;
- unmapped columns keep their own heading, so the values stay reviewable in the committed output;
- bare "Date" becomes "Date Received" when it is the first column. Otherwise it gets the existing unmapped label "Date (received or decided not stated)" with one `AmbiguousDateColumn` error per page.

This is the maintainer's rule from 2026-12-28. A column named in the body's `columns` setting overrides it. The maintainer decided on 2026-12-28 that GNI's "Date" is the decision date, so GNI sets that. GNI's "Target Completion Date" and "Clock Started" are still not published, so about 52 GNI rows have no date.

*Alternatives rejected:* one record per table with `#table-7` URLs (table numbers shift when a quarter is added, and the URLs would be published); several records per `file_url` (needs a new key in seven steps, so every body is at risk).

### 3. Row identity comes from the request

Each row gets a key, and `row_id = compute_row_id(file_url, "html:" + key)`.

| `identity` | Key | Bodies |
|---|---|---|
| `reference` | Normalised reference | GNI, DCU, CRR, LOETB, Fiosrú |
| `content` | Hash of date received and normalised description | CCPC, DPC, PHECC |

- **Normalising:** Unicode NFKC, zero-width characters removed, whitespace removed, case folded. This absorbs LOETB's real edit.
- **What is left out:** decision, dates of reply and requester type, because they change. 25 CCPC rows are still open.
- **Shared reference:** all rows with that reference add a hash of date received and normalised description, so a decision added later changes no key. DCU's three shared references are each a request and its internal review.
- **Still shared:** rows with the same key after that (and `content` rows with the same date and description) add a hash of the full row as stored. Such a key changes when the row is edited, so the page is held. Identical rows collapse to one, with `DuplicateHtmlRow`.
- **A key that becomes shared:** when a later row repeats an earlier row's reference, or its date and description, the earlier key changes. The page is held, and the reviewer links the two keys in `row_aliases`.
- **Missing reference** in a `reference` body: the row uses the content key and logs an error.
- **Order:** keys are computed after the requester, email and address redaction. A body's listed `redactions` come after keying (section 7). Rows are stored sorted by key, so page order cannot affect deduplication either.

The transform record carries `row_keys`, a list parallel to `rows`. `extract_disclosures_canonicalize` fails if the lengths differ. HTML rows skip `published_row_ids.json` and the recovered-row logic, which are position-based.

*Alternative rejected: a committed ledger of ids by position.* It needs a write on every run and a matching rule anyway. The previous committed output already serves as the record.

### 4. Hold a page when an update loses a row

`transform_disclosure_files` reads its own committed output before the writer evicts anything, including on `--force`. For each HTML page it compares old and new `row_keys`.

If an old key is missing and is not in `row_aliases` or `removed_rows`, it writes the previous record back unchanged with `held: true` and logs `HtmlLogHeld` with the missing and new keys. The same applies to a failed fetch, no recognised table, merged cells and two columns claiming one field.

To release a page, the reviewer edits `html_logs.json` and reruns that body. An alias maps a new key to the old one, so the published id stays.

No snapshot sequence shows a real removal, so holds should be rare. The weak spot is a reworded description in the 302 rows without references.

`find_disclosure_files` does the same for pages: it keeps an earlier HTML page record if the page is no longer found, unless it is in `retired_pages`.

After all pages are read, a request that appears on two pages of one body is kept on the page that had it first. The other is logged as `DuplicateAcrossHtmlPages`. CCPC's "2026-q1" page makes this likely. Two rows are the same request only when reference, date received and description all match (normalised as for keys). The key alone is not enough: Fiosrú numbers its requests 1, 2, 3, so different requests on two year pages share a reference. A row with neither a date received nor a description is never treated as a repeat.

### 5. One fetch per run, always fresh

`fingerprint_disclosure_pages` adds a digest of the extracted table text of all the body's log pages to its hash, for listed bodies only. Text, not HTML, so scripts and tokens do not trigger reruns.

When the body is dirty, `find_disclosure_files` fetches the pages, replaces the cached copy only after a complete, valid response, and emits the page records. `transform_disclosure_files` then reads that copy. A rerun from the transform step on the same machine therefore gives the same result, and PDF and spreadsheet caching is untouched.

### 6. What each step does with `html`

| Step | Behaviour |
|---|---|
| `find_disclosure_pages` | Code unchanged. `find_scheme_log_page` still requires log files. Four overrides pin DCU, CRR, LOETB and PHECC, because ids depend on the URL. The other four are already pinned. |
| `verify_disclosure_files` | Listed pages are `verified` with signal `html_listed`; no download. Linked files of a listed body are `unverified` with signal `html_log_listed`, unless already rejected or allowed. |
| `transform_disclosure_files` | Extracts, redacts, keys, compares. |
| `assess_table_structure` | Scored, not gated, like spreadsheets. The extractor has already failed closed. |
| `normalize_disclosure_cells` | No change needed. |
| `filter_phantom_rows` | No change needed; the extractor drops blank rows. |
| `extract_disclosures_detect_header_row` | Passes HTML through: the first row is already the header, and searching for one could take a request row. |
| `extract_disclosures_normalize_header` | Passes HTML through, so a sparse first row cannot be merged into the header and "Date" is not reinterpreted. |
| `extract_disclosures_split_combined_columns` | Passes HTML through: each column already holds one field, and a split would cut a description. |
| `extract_disclosures_canonicalize` | Uses `row_keys` for `row_id`. |
| Dedupe, `db_upload` | No change. `db_upload` links topics by reference, so rows without one share a link, as they do for PDFs today. |

### 7. Names

The transform step checks the requester column of every HTML record. A value is stored only if the whole of it is accounted for by known categories, or it is in `requester_keep`; anything else becomes `[name removed]`, before keys are computed. "Whole" means the value is a known label (for example "Member of Business/Interest Group"), or every part either side of a `/` is one ("Journalist / Iriseoir"). Surrounding punctuation and a "Non-Personal" suffix are allowed. The PDF and spreadsheet rule, where one known half of "A / B" is enough, is not used: it would store the name in "Journalist / Joe Bloggs" in the committed output. `lib.requester_type_map.is_wholly_requester_type` is the test, and error context uses it too.

The maintainer decided on 2026-12-28 to withhold all unusual values, so no body has a `requester_keep` entry at launch. On the pages saved on 2026-12-28 the withheld values are: Bus/Int Group, Client\*, Customer, Garda, Legal, Member of staff, Member of the Public (Complainant), "Other (not confirmed by requester" (cut short in the source), Political Assistant, Political Party, Social democrats researcher and Student.

**Decision text.** A decision that `canonicalize_status` cannot map (free text, a date, a number) is never stored or published for an HTML row. The transform step empties the cell before keys are computed, keeps the row, lists its key in the record's `withheld_decision_keys`, and logs `HtmlDecisionWithheld` with the key, reference and page URL, and no text. `extract_disclosures_canonicalize` adds `decision_status` to that row's `known_issues`. Blank and recognised decisions are unchanged.

- **Keys** are computed from the row as it is after this step, so a key never depends on withheld text. Reference and content keys do not use the decision. The full-row hash does, as an empty cell: rows that differ only in unrecognised text collapse to one, with `DuplicateHtmlRow` (deduplication would treat them as one request anyway).
- **Holds** compare keys, so they are unaffected. The one case: if the mapper later learns a wording held by one of several otherwise identical rows, that row's key changes and the page is held.

**Body wordings.** An entry's `decisions` (`{cell text: status}`) replaces a whole cell, ignoring case and spacing, with a canonical status before the step above. It is stored as the status, so later steps need no change. It is per body because a global mapping would change published rows of other bodies (several use "partial"). Only wordings that state a decision are listed; dates, "sent" notes, bare section numbers and "Ongoing" stay withheld, and no date is moved to another column. On the pages saved on 2026-12-28 this takes the withheld decisions from 107 to 68 (DCU 75 to 42, CRR 2 to 0, GNI 5 to 1, CCPC 25 unchanged).

**Names in descriptions.** An entry's `redactions` list gives, per row, `page_url`, `row_key`, `text_fingerprint`, `spans` and `reason`; no name is recorded. The transform step keys the row first, then replaces the character spans, so adding an entry changes no id and merges no rows.

- **Fails closed:** an entry that does not fit (unknown key or page, other hash, bad spans, two for one row) or that would make two rows identical holds the page.
- **Stored records** carried for a held or missing page get the spans removed too; where the stored text differs, the whole description is withheld.
- **Repeats:** pages are compared on the text before redaction (the record's `redactions` keeps that digest), so requests differing only in a name both stay. The same text, or a repeat of a redacted request, is redacted wherever it appears in the body.
- **Errors:** a body with any entry logs no description or row content.
- **Accepted limit:** `text_fingerprint`, and the key and `row_id` of `content` rows, derive from the unredacted text, so a guessed name can be tested against them. Keying after redaction would avoid this for ids, but adding an entry would then change a published id.

*Alternative rejected: `redactions.json` in canonicalize.* It runs after the transform output, which is committed, and it empties the whole field.

`redactions.json` entries for HTML rows also record `file_url`. If one matches no row, canonicalize stops the run.

### 8. HTML rules

| Case | Rule |
|---|---|
| Nested table | A row belongs to its nearest table. Read direct cells only; nested text stays in the cell. |
| Layout table | Its header does not match, so it is skipped. The tables inside are judged on their own. |
| No `<th>` | Ignored; the first non-blank row is the header. |
| Accordion or hidden content | Read, because it is in the HTML. |
| Links to the same page | Fragment, scheme and `www` are normalised before comparing. |
| Client-side paging | Works, because all rows are in the HTML. |
| Server paging, JavaScript-only tables | Out of scope. If a listed page changes to one, rows go missing and the page is held. |
| `colspan` or `rowspan` over 1 | Page held. |

## Proving there is no regression

1. **Discovery replay.** Save every current disclosure page and year page once. Run old and new `fingerprint_disclosure_pages` and `find_disclosure_files` on the same bytes. Output for all bodies not listed must be identical, including hashes.
2. **Row replay.** From the committed `transform_disclosure_files` output, run `assess_table_structure` to `extract_disclosures_deduplicate` with old and new code in temporary directories. All 126 per-body files (75,841 rows) must be byte-identical.
3. **Stability test.** GNI snapshots from 2025-07-15, 2026-07-14 and 2026-12-28 as fixtures: every earlier `row_id` must survive in the later ones.
4. **After the real run.** `scripts/compare_foi_rows.py` compares published rows with `main` and fails if any existing row changed or disappeared.

The replays do not run `transform_disclosure_files` for existing files. Its PDF and spreadsheet branches are covered by existing tests, and check 4 covers the real output.

## Risks / Trade-offs

- [A body redesigns its site and the page URL changes, which changes every id] → The page is held as missing. Moving it is a reviewed edit to the list, where `page_url` can stay as the identity. Today's PDFs have the same weakness.
- [A held page stops receiving new requests until someone reviews it] → Chosen over publishing a wrong or exposed row. `HtmlLogHeld` appears in the step's errors, and so in `pipeline_status.py`.
- [A name appears in a description, not the requester column] → Same exposure as PDFs. The first extraction of each body is read by a person before publishing, and names are listed in `redactions` (section 7).
- [`transform_disclosure_files/output.json` nears its 47.2 MB limit] → Measure after the first run. If less than 0.5 MB remains, raise it with the maintainer before publishing.
- [Decision cells hold dates, day numbers, or notes that name people] → Withheld (section 7). Those rows publish no decision; see [follow-ups.md](follow-ups.md). After the body wordings, 68 rows of the eight bodies on the saved pages, 42 of them DCU's.
- [The list goes stale as other bodies move to HTML] → `html_candidates.json` on each crawl, and the survey script.

## Migration Plan

1. Merge `data/foi-publication-scheme-logs`, then branch from `main`.
2. Land the code with an empty list. Both replays must pass. Nothing published changes.
3. Add the eight bodies. The maintainer runs each one on their own machine and reviews its rows.
4. Export, compare with `main`, update the dataset documents, publish.

**Rollback before publishing.** Setting `action` to `ignore` and rerunning the body is not enough. A step run with `--public-body` that receives no record for the body exits without touching its output, so the steps after the transform keep the old rows.

1. Set the body's `action` to `ignore`, with a `reason`, and remove any `redactions.json` entries whose `file_url` is one of its pages (canonicalize stops on an entry that matches no row).
2. Drop the page records. `transform_disclosure_files` handles this even when it has no input for the body:

   ```bash
   cd pipelines/foi_pipeline
   uv run python process.py --from find_disclosure_files --to transform_disclosure_files \
     --public-body <id> --force --stop-on-error
   ```

3. Rebuild the later steps for all bodies, without `--public-body`. These steps make no paid calls:

   ```bash
   uv run python process.py --from assess_table_structure --to extract_disclosures_deduplicate \
     --force --stop-on-error
   ```

`verify_disclosure_files/output.json` can keep the old page record; the transform step does not publish it. If the body had already been exported, run the export again.

**Rollback after publishing:** reverting the data commit alone does not last, because the next run publishes the rows again. Set the body's `action` to `ignore`, follow the steps under "Rollback before publishing", then export. Ids are derived, so a later re-release gives the same ones.
