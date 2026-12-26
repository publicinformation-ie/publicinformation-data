# Handoff: policy_library_pipeline title/URL mismatch fix

Date: 2026-12-24
Status: **implemented (uncommitted)** in the worktree below. The sections before
"Fix as implemented" describe the state before the fix.

## Summary

During the 2026-12-24 review of the 135 Tier 0 policy candidates, an Opus
assessment found candidate rows whose `title_as_listed` came from a different
listing card than their `url`. Two listing sources are affected:

- `agency-heritage-council` — 9 mismatched rows (one already reviewed by the
  user before the Opus pass, eight in the Opus assessment).
- `agency-teagasc` — 10 mismatched rows (all in the Opus assessment).

That is **19 mismatched rows** in total. The full list, including exact
`candidate_id`, URL, current title, expected title from the cached listing
HTML, selector evidence, and current review decision, is in:

`pipelines/policy_library_pipeline/review/title_url_mismatches.json`

The fix belongs in candidate extraction (`extract_candidates`) and should not
require changing URLs or candidate IDs. Candidate IDs are stable URL hashes,
so existing review decisions survive the fix.

## Workspace / branch state

- Detached HEAD at `f6dc89b9` (review-page commits on top of base `142c55bd`).
  The review page is committed; the review artifacts below are untracked.
- `pipelines/policy_library_pipeline/review/` currently contains:
  - `decisions.json` — untracked; 135 decisions (the user's 25 plus the 110
    Opus assessments applied on 2026-12-24).
  - `unreviewed_assessment.json` — untracked; Opus assessment of the 110
    previously unreviewed rows (9 `permanent_policy`, 7 `progress_report`,
    94 `something_else`).
  - `title_url_mismatches.json` — untracked; the 19-row regression list
    described above.
- Gitignored outputs already exist locally in this worktree:
  - upstream `pipelines/cso_pipeline/steps/resolve_website_urls/output.json`
  - upstream `pipelines/minutes_pipeline/steps/export_motions/output.json`
  - `pipelines/policy_library_pipeline/steps/fetch_listings/output.json` and
    `cache/*.html` (including `agency-heritage-council.html` and
    `agency-teagasc.html`).
- Start the review page with `uv run python
  pipelines/policy_library_pipeline/review/serve_review.py`; it prints its URL.

## Affected rows at a glance

Heritage Council source (`agency-heritage-council`): every card has a cover-only
`figure.cover a` with empty text; the extractor gives each card the previous
card's heading. One row (`Climate Action Roadmap 2025` → file
`Sustainability-Strategy.pdf`) was already reviewed by the user and is not in
Opus's 110; the other eight are in `title_url_mismatches.json` and the
assessment.

| URL file (under `https://www.heritagecouncil.ie/content/files/`) | `title_as_listed` before fix | Expected title from listing card | Current decision |
|---|---|---|---|
| `Sustainability-Strategy.pdf` | Climate Action Roadmap 2025 | Sustainability Strategy 2026-2030 | user OK (before Opus) |
| `Archival-Collections-Guide-FINAL.pdf` | Sustainability Strategy | Guide to Caring for Family and Estate Archival Collections in Irish Historic Houses | Opus `something_else` |
| `Heritage-AR-25-design-Draft-Eng-and-Irish-NEW2.pdf` | Archival Collections Guide | 2025 Annual Report of The Heritage Council | Opus `progress_report` |
| `DEI.pdf` | 2025 Annual Report of The Heritage Council | Diversity, Equity and Inclusion (DEI) Policy | Opus `permanent_policy` |
| `County-Biodiversity-Areas-FAQ_2026-07-17-145521_dlnz.pdf` | Heritage Council DEI Policy | County Biodiversity Areas FAQs | Opus `something_else` |
| `Heritage-Council-2024-Annual-Report.pdf` | County Biodiversity Areas FAQs | 2024 Annual Report of The Heritage Council | Opus `progress_report` |
| `Best-Practice-in-Community-Management-of-Heritage-Rich-Landscapes.pdf` | Heritage Council 2024 Annual Report | Best Practice in Community Management of Heritage-Rich Landscapes | Opus `something_else` |
| `TY-Adopt-a-Monument-Guide_2026-03-27-091246_bhmd.pdf` | Best Practice in Community Management of Heritage Rich Landscapes | TY Adopt a Monument | Opus `something_else` |
| `Havens-for-Nature_Supporting-Biodiversity-in-Faith-Grounds.pdf` | TY Adopt a Monument Guide | Havens for Nature: Supporting Biodiversity in Faith Grounds | Opus `something_else` |

(One further Heritage row, `HC-Climate-Action-Roadmap-2025_Final.pdf`, has a
link-text title with a download-size suffix — `Climate Action Roadmap 2025 PDF
(3.766 MB)` — but points at the correct document; not part of the mismatch
list. The fix removes the suffix, so 20 titles change in total, not 19.)

Teagasc source (`agency-teagasc`): 12 rows are extracted. The first two have
visible link text and are fine. The next ten start from an image-only
`a.article-image` anchor inside `article.publication`; each gets the previous
heading `TResearch Autumn/Winter 2026` instead of the card's own title. All ten
are in `title_url_mismatches.json` and are Opus `something_else`.

| URL path (under `https://teagasc.ie/publications/`) | Expected title from listing card |
|---|---|
| `national-farm-survey-sustainability-report-2025/` | National Farm Survey – Sustainability Report 2025 |
| `national-farm-survey-sustainability-report-2025-presentations/` | National Farm Survey – Sustainability Report 2025 Presentations |
| `call-for-evidence-on-capital-investments-on-farms-supporting-agriculture-and-land-use-post-cap-2027/` | Call for evidence on capital investments on farms supporting agriculture and land use post CAP 2027 |
| `teagasc-national-beef-conference-2026/` | Teagasc National Beef Conference 2026 |
| `outlook-2027/` | Outlook 2027 |
| `outlook-2027-presentations/` | Outlook 2027 – Presentations |
| `national-dairy-conference-2026-presentations/` | National Dairy Conference 2026 Presentations |
| `national-dairy-conference-2026/` | National Dairy Conference 2026 |
| `water-quality-conference-2026/` | Water Quality Conference 2026 |
| `uplands-symposium-2026-presentations/` | Uplands Symposium 2026 Presentations |

## Likely cause and fix location

File: `pipelines/policy_library_pipeline/steps/extract_candidates/process.py`

Relevant functions: `_nearby_heading`, `_link_title`, `extract_from_html`.

Current flow:

1. `extract_from_html` loops anchors, calls `_link_title(link)`, then adds the
   URL to `seen_urls` and appends the candidate.
2. `_link_title` uses visible link text if non-empty/non-generic; otherwise
   calls `_nearby_heading`.
3. `_nearby_heading` climbs at most four ancestors. If an ancestor has more
   than one heading and is not recognised as an article/list/card node, it
   breaks and falls back to `link.find_previous(["h2", "h3", ...])` — which
   crosses into the previous publication card.

Why each source fails:

- **Heritage:** the cover link is `figure.cover a` with no text. Its
  `div.row` ancestor contains two headings, so `_nearby_heading` breaks before
  reaching the enclosing `article.item-publication` (which has two headings, an h2
  with the correct title and an h5).
  `find_previous` returns the prior card's h2. The card's own h2 is the
  expected title.
- **Teagasc:** the image-only anchor `a.article-image` sits inside
  `article.publication`; the article has no headings of its own, and an
  ancestor `div.content-primary` has several page-level headings. The fallback
  `find_previous` again returns `TResearch Autumn/Winter 2026` from earlier
  page content. The same article contains a later text anchor with the same
  URL and the correct title, but `seen_urls` skips it because the image anchor
  was processed first.

## Fix as implemented

In `extract_candidates/process.py`, `_link_title` resolves in this order:

1. The anchor's own visible text, if non-generic.
2. Otherwise, inside the nearest card ancestor (`article`, `li`, `tr`, or a
   class containing `card`, `item` or `publication`; the search stops at
   `main`/`body`/`html`):
   a. the first non-generic heading `h1`–`h6`;
   b. non-generic text of an anchor in the card with the same normalized URL;
   c. non-generic `img[alt]`, from images in the anchor, or from card images
      only if the anchor has no image.
3. The anchor's `aria-label` / `title`, then the raw-text last resort.
4. With no card ancestor, the earlier behaviour applies, including
   `find_previous`. A link inside a card never uses `find_previous`.

Heading comes before link text on purpose: putting the same-URL link text first
takes Heritage's size-suffixed text anchor and fixes only 10 of the 19 rows.

No `seen_urls` "upgrade" logic is needed, because the image anchor can now read
the title from its sibling text anchor.

## Tests

Three tests were added to `tests/test_fetch_and_extract.py`: the exact URL →
title map for the 10 Heritage fixture cards, a Teagasc-shaped multi-card case,
and a card with no usable title plus the image-alt fallbacks. Expected titles
are written into the tests, which read neither the untracked review files nor
the gitignored cache.

## Observed results

- New tests before the fix: 3 failed, 89 passed. After: 92 passed.
- Re-extraction from `extract_candidates` with cached listings succeeded.
- `document_candidates.json`: 135 rows before and after, same candidate IDs in
  the same order, 20 changed titles, no other field differences.
- All 19 rows in `title_url_mismatches.json` match their expected title.
- Each step's `errors.json` is unchanged apart from timestamps.

## Review artifacts caution

- In `decisions.json`, `OK` means "this is a valid document", not that its
  metadata was right, so title corrections need no decision changes.
- Do not overwrite `review/decisions.json`; it is the user's review record and
  now has all 135 candidates decided (36 OK, 99 Not OK: 95 exclusion, 4
  code-change). The 110 Opus-applied decisions are `OK` for
  `permanent_policy`/`progress_report` and `Not OK` + `exclusion` for
  `something_else`, with reasons prefixed `Opus assessment:`.
- `review/unreviewed_assessment.json` and the saved `title_as_listed` snapshots
  inside `decisions.json` contain the old mismatched titles. Candidate IDs are
  URL hashes, so decisions do not need re-keying, but do not treat the old
  title strings as ground truth for the fixed pipeline. If the review page is
  reopened, it will show the corrected candidate titles next to the old saved
  title snapshots; no automatic title-change detection exists in the page
  (known deferred minor).
- `review/title_url_mismatches.json` is a review-time artifact for regression
  testing. It includes one row that was already reviewed by the user before
  the Opus pass (`331ce3d2...` — Climate Action Roadmap 2025 →
  `Sustainability-Strategy.pdf`) and the 18 rows that appeared in the Opus
  assessment.

## Out of scope for this fix

- No changes to `documents.yml` or the review page are needed for the
  extraction fix.
- The unrelated known review-page minors (POST storage `OSError`, title-change
  detection, cross-site non-JSON write, missing README docs) are not part of
  this pipeline bug.
