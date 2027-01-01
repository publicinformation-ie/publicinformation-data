# Minutes Pipeline — Coverage Status and Gap Register

**Last updated:** 2027-01-01
**Published dataset:** 54,224 motions, 27 of 31 local authorities (`public/latest/motions/manifest.json`)

This document is the single register of where minutes/motions coverage is incomplete.
It is the foundation for a series of OpenSpec changes (proposed breakdown in
[§6](#6-proposed-openspec-changes)): each gap below should be closed by work under one
of those changes, and closed only when the published dataset shows it. Update this file
as gaps close; do not let it drift from the published data.

How coverage was measured (2026-12-14):

- Published per-body CSVs in `public/latest/motions/bodies/` — row counts, meeting-date
  ranges, years present, meeting types.
- Step funnels: `uv run python pipelines/minutes_pipeline/status.py --all --csv` and
  per-body `status.py --public-body <slug>`.
- Step `errors.json` files (counts below are from the runs named in §2).

Caveat: "fully covered" means *every file found on the pinned minutes page(s) was
transformed, extracted and published*. No reconciliation against official council
meeting calendars has been done, so a body can look complete while a meeting the
council never posted (or posted somewhere unpinned) is missing. Verifying against
meeting calendars is part of the archive-discovery work (GAP-12/13).

## 1. Coverage by authority

| Authority | Motions | Published range | Verdict |
|---|---:|---|---|
| Carlow | 182 | 2026-01-12 – 2026-11-18 | 2026 only; every 2026 minutes file found is published, some motions held, some meetings have no posted minutes (GAP-12, GAP-15) |
| Cavan | 548 | 2016-02-29 – 2026-06-08 | Sparse 2016–2023, then full (GAP-13) |
| Clare | 1,171 | 2023-01-09 – 2026-10-12 | Shallow — from 2023 (GAP-12) |
| Cork City | 7,277 | 2014-01-13 – 2026-10-12 | Covered |
| Cork County | 219 | 2026-02-23 – 2026-11-11 | Shallow — 2026 only (GAP-12) |
| Donegal | 496 | 2024-06-21 – 2026-07-20 | Shallow — from Jun 2024; ends Jul 2026 (GAP-12) |
| Dublin City | 0 | — | **Absent** (GAP-01) |
| Dún Laoghaire‑Rathdown | 0 | — | **Absent** — SharePoint, needs download (GAP-02) |
| Fingal | 0 | — | **Absent** — page found, zero files (GAP-03) |
| Galway City | 1,865 | 2014-04-28 – 2026-10-12 | **2022 missing**; 2023–24 thin (GAP-07) |
| Galway County | 153 | 2026-01-12 – 2026-11-23 | **2026 incomplete**: nothing for four of five districts, nothing for Loughrea after 13 April (GAP-20); shallow — 2026 only (GAP-12) |
| Kerry | 2,786 | 2022-01-17 – 2026-11-16 | Shallow — from 2022 (GAP-12); 2026 notices left out by extraction restored by hand (GAP-21) |
| Kildare | 1,951 | 2019-01-28 – 2025-12-15 | **Stale** — no 2026 (GAP-10) |
| Kilkenny | 1,169 | 2014-01-20 – 2026-10-19 | **2015 & 2017 missing** (GAP-08) |
| Laois | 680 | 2026-01-14 – 2026-11-30 | 2026 only; some meetings have no posted minutes, Portlaoise February and March included (GAP-12); some motions held (GAP-15) |
| Leitrim | 0 | — | **Absent** — bot challenge (GAP-04) |
| Limerick | 759 | 2023-09-25 – 2026-11-09 | Shallow — from Sep 2023 (GAP-12) |
| Longford | 253 | 2025-01-15 – 2026-10-19 | Shallow — from 2025 (GAP-12); Dec 2025 file failed extraction (GAP-11) |
| Louth | 950 | 2014-04-14 – 2026-10-19 | Sparse 2014–2021, then full (GAP-13) |
| Mayo | 3,163 | 2013-09-09 – 2026-11-09 | Covered (early years sparse) |
| Meath | 5,272 | 2009-01-12 – 2026-11-23 | Covered |
| Monaghan | 443 | 2025-01-06 – 2026-07-20 | Published, collection blocked (GAP-05) |
| Offaly | 502 | 2017-06-19 – 2026-11-16 | **2026 incomplete**: no Birr or Tullamore minutes posted after June; some motions held (GAP-15); spelling variants of names unlinked (GAP-12); sparse 2017–2023 (GAP-13) |
| Roscommon | 219 | 2025-04-28 – 2026-10-19 | Shallow — from 2025 (GAP-12) |
| Sligo | 11,593 | 2002-01-14 – 2026-11-16 | Covered — deepest archive |
| South Dublin | 2,936 | 2006-12-11 – 2026-10-12 | Covered, minus 34 dead early files (GAP-09) |
| Tipperary | 2,012 | 2015-02-12 – 2026-11-27 | **2026 incomplete**: some council and district meetings not held, nothing for three of five districts (GAP-19) |
| Waterford | 1,086 | 2019-01-10 – 2026-09-10 | Covered |
| Westmeath | 1,075 | 2016-01-25 – 2026-11-30 | **2026 incomplete**: no Mullingar-Kinnegad minutes, Athlone-Moate September–November only, three full council meetings missing (GAP-18); 2022 dip: 15 motions |
| Wexford | 3,726 | 2008-01-14 – 2026-10-12 | Covered |
| Wicklow | 1,603 | 2019-11-04 – 2026-07-06 | Published, collection blocked; no 2020 (GAP-06) |

Meeting-type coverage is narrower than the table suggests: 15 bodies publish
full-council motions only (Clare, Cork County, Donegal, Galway City, Kildare,
Limerick, Longford, Louth, Monaghan, Roscommon, Sligo, South Dublin, Waterford,
Wexford, Wicklow). See GAP-14.

## 2. Downstream run, 2026-12-14 — extracted minutes fully processed, nothing new to publish

The downstream steps were run in the main checkout over the merged extraction output
(3,892 records, including the 259-file December round):

```bash
uv run python pipelines/minutes_pipeline/process.py pipelines/minutes_pipeline \
  --from resolve_meeting_date --to canonicalize_motions --force --stop-on-error
# resolve_meeting_date 4,000 records (34 errors)
# dedupe_minutes_files 3,966 records (34 duplicates dropped)
# classify_meeting_scope 3,966 records (6 errors)
# canonicalize_motions 53,874 motions (200 errors)
```

**Publish path (updated 2026-12-25):** the pipeline step `keep_published_motions` now does
the assembly described here. It keeps the published motions and adds motions from
never-published files, so a normal run through `export_motions` followed by
`scripts/transform_motions.py` is safe to publish after review. Its
`errors.json` lists the motions held for a person to check (148 on 2026-12-25). Before that date the
assembly was a script in `.cache/`, and a normal run would have changed about 1,400
published motions.

Re-running that assembly against the current published baseline reproduced the dataset
exactly: **53,519 motions — 0 added, 0 removed, 0 changed.** The 194 motions the
assembly proposed adding were precisely the held-back Dublin City (4) and Wicklow
transcript (190) motions, removed again by the export hold-back. Working artifacts:
`.cache/motions-round3-2026-12-14/` (`assembled.json`, `export.json`, hold lists).

Conclusion: everything extractable that is currently publishable already is published.
What remains unpublished is either held for human review (§4, GAP-15) or not yet
collected (§3). `scripts/pipeline_status.py --pipeline minutes_pipeline` now reports
`up_to_date`; its suggested `find_minutes_files → ocr_minutes_files` window is a fresh
collection run (Oct–Dec 2026 meetings), not a correction — see GAP-16.

## 3. Gaps — collection and sources

### GAP-01 Dublin City — absent; page blocked, deliberate hold-back

Pinned Modern.gov page (`councilmeetings.dublincity.ie`) returns Cloudflare 403. The
only files ever collected are 15 leftover 2020‑21 LTACC committee files (4 with motions),
held back in `steps/export_motions/held_back.json` because publishing committee-only
leftovers without council minutes would misrepresent coverage. Needs an accessible
source for Dublin City council minutes.

### GAP-02 Dún Laoghaire‑Rathdown — absent; minutes live in SharePoint behind tenant auth

The pinned page (https://www.dlrcoco.ie/council-democracy/council-meetings) links to
SharePoint sharing links in the `dlrMeetingPointPublic` site. Verified 2026-12-14 from
this machine: both the `AllItems.aspx` folder URL and the sharing links 302-redirect to
Microsoft tenant login (`login.microsoftonline.com`), so anonymous automated download
is not possible. The collector finds the page but zero files, and logs no error.

Folders linked from the pinned page:

- County Council Meetings — `https://dlrcoco.sharepoint.com/:f:/s/dlrMeetingPointPublic/EquLkslOrk1ElnyVxjDgaQ4BULvwZ5lAcKWI2qajVt8_sw?e=1KL2Ea`
  (folder: `Meeting Documents/01. County Council Meetings`)
- Dundrum CHEPP — `https://dlrcoco.sharepoint.com/:f:/s/dlrMeetingPointPublic/Eq64D9LWYLhGpOou8wubTOUBjxOVhSjF2XwkaG4aMurZkA`
- Dundrum ICC — `https://dlrcoco.sharepoint.com/:f:/s/dlrMeetingPointPublic/Elt6AWTwp1pNvNSX9H89ZsUBaqNhwsfjepNCOXsLi3-JLQ`
- Dún Laoghaire CHEPP — `https://dlrcoco.sharepoint.com/:f:/s/dlrMeetingPointPublic/EvgVdMj2cqJLqhs7gR6nt-QB1-mQm8oEmeAlYH7Ut1l4Xw`
- Dún Laoghaire ICC — `https://dlrcoco.sharepoint.com/:f:/s/dlrMeetingPointPublic/ErtY7HMum_1EkuRFPw1yxUgBxeU8b-si4tun-cd3TbpPtQ`
- SPCs 2025–2029 — `https://dlrcoco.sharepoint.com/:f:/s/dlrMeetingPointPublic/IgAFUut1_zVWSpG47ImoXmfSAUgPtQZkcdZgSvetxPfjZWk?e=U6paEp`
- SPCs 2019–2024 — `https://dlrcoco.sharepoint.com/:f:/s/dlrMeetingPointPublic/IgDwE5XhdfQ2QIcwv52X-_MbAXLRCtL6bPzudRRToxg6pjk?e=9GgoxP`

**Download request (for the maintainer, who has SharePoint access):** download the
whole `Meeting Documents` library if the UI allows (SharePoint folder "Download"
gives a zip preserving the folder tree); at minimum the seven folders above. Preserve
folder structure and filenames. Suggested landing spot: `.cache/dlr-sharepoint/`
(gitignored). Once downloaded: inventory counts/dates, test text extraction on a
sample, then ingest through the normal transform → OCR → extract path (the OpenSpec
change in §6 decides whether ingestion is a manual-drop input or a collector change —
note a collector cannot authenticate to the tenant, so sustained automation would
need DLR to change sharing or publish an alternative feed).

### GAP-03 Fingal — absent; pinned page yields zero files, no error logged

Pinned page `https://www.fingal.ie/council-meetings` (manual override) is found, but
`find_minutes_files` collects 0 files with no error. Investigate the page's actual
link structure (likely JS-driven or non-PDF links the crawler doesn't follow).

### GAP-04 Leitrim — absent; bot challenge

`BotChallengeError` at `find_minutes_files` (`leitrim.moderngov.co.uk`); zero files.

### GAP-05 Monaghan — collection blocked; published data ends Jul 2026

`BotChallengeError` (`monaghan.ie`); zero files in the Oct 2026 run. The published
443 motions (2025–2026) came from 23 earlier-collected files.

### GAP-06 Wicklow — collection blocked; published data ends Jul 2026, no 2020

Zero files found on the pinned page in the Oct 2026 run (no error logged that run;
the site has presented a Sucuri challenge in other runs). Published 1,603 motions come
from earlier-collected files. 2020 is absent from the published range entirely.

### GAP-07 Galway City — 49 dead file links; 2022 missing, 2023–24 thin

49 distinct files fail `transform_minutes_files` ("neither PDF nor DOCX" — the URLs no
longer return a file), sampled Jan 2022 – Dec 2024. Published: 0 motions in 2022, 53 in
2023, 121 in 2024 vs 215–261/year in 2017–2019. Needs replacement links (the
`files.galwaycity.ie` paths may have moved).

### GAP-08 Kilkenny — 29 dead file links; 2015 and 2017 missing

29 files fail transform, concentrated 2014–2016 (plus 2020). Published has no 2015 or
2017 motions at all, and single/double-digit years around them.

### GAP-09 South Dublin — 34 dead file links in the oldest archive

34 files fail transform, mostly the oldest `meetings.southdublin.ie` items (2006–2014
range; many link texts are month-only). All years are present in publication, so the
loss is individual early meetings, not whole years.

### GAP-10 Kildare — pinned page stale; no 2026 meetings

The pinned archive page ends at the 15 Dec 2025 meeting; no 2026 files are found
(the only "2026" hit is the Budget 2026 meeting held Nov 2025). Re-pin to wherever
current full-council minutes are published. Separately, the 9 Dec 2022 CDP special
meeting file was skipped by extraction (`MotionExtractionSkipped`, GAP-15).

### GAP-11 Longford — December 2025 meeting file failed extraction

Single file (`minutes-december-meeting-of-longford-county-council.pdf`,
`MotionExtractionError`). Re-extract when next touching Longford; do not force.

### GAP-12 Shallow bodies — pinned page carries only recent years

Carlow, Cork County, Galway County, Laois (2026 only);
Longford, Roscommon (from 2025); Donegal (from Jun 2024); Clare, Limerick (from 2023);
Kerry (from 2022). For each, either the council only posts recent minutes on that page
or an archive page exists unpinned. Discovery work: find archive/year pages or confirm
none exist (then shallow is the source's limit, and this gap closes as "confirmed").

**Cause for Carlow and Laois (2026-12-29): the meetings list is paginated.** The pinned
page shows only the newest meetings and older ones move to `?page=1`, `?page=2` and so
on. Nothing was removed. Check the other shallow bodies for the same thing first.

*Carlow.* Fixed with a `walk` in `find_meeting_minutes_pages/override.json`, limited to
2026 onwards. Eight files (January to March 2026) were collected and extracted. Earlier
years are on later pages and are not collected. No minutes were posted on 2026-12-29 for:
Carlow district 25 June (annual and ordinary), September and December; Tullow district
6 May (joint with Enniscorthy), 16 July, September, October and 17 December; Muinebheag
district 2 December. Not confirmed as held: Muinebheag special 27 April; a budget meeting
of an unnamed body 27 October; Carlow district October and November; Tullow 19 November;
full council 14 December (agenda posted).

*Laois.* Twelve files for January to March 2026 were not collected. Ten were on later pages.
The other two (full council and Graiguecullen-Portarlington, February) were on none of the
pages read and were found through web search.
`laois.ie/robots.txt` disallows `/*?*` (so the later pages) for every crawler, and
disallows AI agents, Claude included, from the whole site. Do not add a `walk` for Laois or
fetch it with an AI agent unless the council agrees. The maintainer downloaded the files
by hand on 2026-12-29; ten were ingested through the PDF cache and published. A new crawl
will not find them again, and `keep_published_motions` keeps their motions. The collector
does not read robots.txt, so whether it should fetch `laois.ie/meetings` at all needs a
decision.

The other two files are the wrong documents. The links for the Portlaoise district
minutes of February and March 2026 open the minutes of 19 February 2025 and 19 March 2025.
Both URLs are in `held_back.json`. The 2026 meetings (18 February and 23 March) have no
posted minutes.

No minutes were listed on the first page on 2026-12-29 for: Portlaoise 17 June ordinary
meeting (the council's link holds the annual meeting's file) and 21 October; the three
districts in November and December; full council 14 December. Not confirmed as held:
Borris-in-Ossory-Mountmellick in December, and a Portlaoise budget meeting scheduled for
21 October.

*Offaly, 2026 (checked 2026-12-29).* The council and three municipal district pages are
pinned in `find_meeting_minutes_pages/override.json`. Birr posts `.docx`/`.doc` files and
Tullamore posts pages that redirect to PDFs, so both use a `walk` limited to 2026 onwards:
it "walks" from the district page back to itself to apply a `document_url` pattern. No
collector code changed. Four files are not found by the collector and were added to its
output by hand: full council 20 July (`…_MonthlyMeeting.pdf`) and 16 November
(`…_AdpotedMinutes.pdf`, the council's spelling), and the Edenderry and Tullamore annual
meetings of June (their link text does not say "minutes"). Later files named like these
will be missed again. Edenderry uses the default collector, which reads every year on the
page, so a full run would also collect and pay to extract unpublished 2019–2025 files.

Published for 2026: full council January to 16 November; Edenderry January to 11 November;
Birr and Tullamore January to June. Not posted on 2026-12-29: full council 14 December
(agenda only), Edenderry 9 December, Tullamore 16 July. No listing of any kind was found
for Birr July to December or Tullamore August to December, so whether those meetings were
held is not verified. No August meeting is listed for any body; Edenderry's June annual
meeting states that it has none. The full council special in-committee meeting of
23 March has no motions.

Meeting dates read with care: the Tullamore file posted as January 2026 is headed
13 November 2025 and the April one 9 April 2025; both are set in
`resolve_meeting_date/override.json`. The Tullamore March heading says Tuesday for
Thursday 19 March, and the Edenderry annual meeting heading says Thursday for Wednesday
10 June. The Tullamore June minutes adopt minutes of "7 June 2026", apparently 7 May;
the motion text keeps the council's words.

Two proposals were found that were not extracted (the minutes were not checked line by line
for others):

- Tullamore, 7 May: the suspension of Standing Orders for a minute's silence (proposed by
  Cllr O. Bryant, seconded by Cllr N. Feighery).
- Tullamore annual meeting, 11 June: Cllr N. Feighery was proposed for Leas-Chathaoirleach
  by Cllr D. Harvey and seconded by Cllr S. O'Brien, and declined the position.

**Caution for `offaly/2026-07-20/m002`** (Ballincor Wind Farm): the motion text says the
members adopted the Chief Executive's Report, then names a "10 year planning permission".
It reads like support for permission. It is not: the report recommended that permission be
refused, and the minutes say the members supported that recommendation.

Names: the district and new council minutes mostly give initials or surnames, which are
left as written and have no councillor id (as in earlier Offaly motions such as
"N. Feighery"). Totals per councillor therefore need the variants to be combined by hand.
"Murray" alone is ambiguous across the county council.

### GAP-13 Sparse early years — verify against meeting calendars

Cavan (2016–2023: 108 motions total, then 169–179/year), Louth (2014–2021 mostly
≤26/year, then 100–279/year), Offaly (2017–2023 sparse), Westmeath (2022 dip: 15).
These look like partial archives rather than quiet councils; check for unpinned
archive pages and reconcile counts against the councils' meeting calendars.

### GAP-14 Meeting-type coverage — council-only for 15 bodies

Only Meath has municipal districts populated in `find_local_authorities` and multiple
minutes pages pinned; everywhere else, district/committee coverage is whatever types
happen to be linked from the single pinned full-council page. Bodies publishing
council-only motions are listed in §1. Work: discover MD/SPC minutes pages per body
and pin them (overrides), so `find_minutes_files` collects them; committee motions
already flow through `classify_meeting_scope` once the files exist.

### GAP-16 Collection is stale for everyone — fresh run needed

Last full collection run: 2026-10-09 (discovery/transform/OCR). Oct–Dec 2026 meetings
are therefore missing for most bodies (the December extraction round added files it
found itself, which is why published ranges reach Oct/Nov 2026). A fresh
`find_minutes_files → ocr_minutes_files` window, then extraction of the new files only
(never re-run already-extracted files without cause), then the §2 downstream+assembly
path, is the standing refresh procedure.

### GAP-17 Motions with identical text are dropped without an error

`canonicalize_motions` keeps one motion per distinct text in a meeting. Minutes that use
one sentence for several decisions lose the rest, and nothing is logged.

**Laois: fixed by hand on 2026-12-30** for 25 May 2026 (23 -> 45 motions) and the 9 June
2026 special meeting (29 -> 50). Each missing motion decided a different submission on a
development plan variation. They are added to `public/motions/laois.json`, numbered after
the last published motion, so numbers do not follow the order of the minutes.
`keep_published_motions` keeps them.

The 43 new motions, and 33 published ones that did not say what was decided or on which
submission, read `<submission>: <decision>`, both from the minutes. **Private individuals
are not named**: the submission is its number and name for a public body or organisation,
and its number only where the name is, or may be, a person (sole traders, families,
agents acting for a person, and mixed lists included). Follow the same rule for new ones.

Still open:

- The pipeline rule is not changed, so it can drop motions from other meetings.
- Carlow district 29 January 2026 (Community service plan 2026) and Carlow full council
  9 February 2026 (training and conference approvals). Other bodies were not checked.
- The fix for the pipeline needs a rule that separates a real repeat from a second
  decision, and wording that says what each decision was about.

### GAP-18 Westmeath 2026 — posted minutes not collected, blocked by robots.txt

The council's `robots.txt` disallows `/en/media`, where its minutes PDFs are (read
29 December 2026). No minutes were downloaded for this review. The collector already holds
files from that path, and the published Westmeath motions come from them. **Whether to keep
using and publishing them, or to collect more, is a decision for the maintainer.**

The council listed 39 meetings for 2026. It listed no August meetings. 13 have published
motions: the monthly council meetings from January to November (10) and Athlone-Moate on
7 September, 5 October and 2 November.

Minutes posted but not collected (22):

- Full council: 29 June (annual), 25 November (special), 30 November (budget).
- Athlone-Moate: 12 January, 9 February, 2 March, 13 April, 11 May, 8 June (two meetings),
  6 July.
- Mullingar-Kinnegad: every meeting from January to November: 12 January, 9 February,
  9 March, 13 April, 11 May, 8 June (two meetings), 13 July, 14 September, 12 October,
  9 November.

Minutes not posted (4): Athlone-Moate 14 September (special) and 7 December,
Mullingar-Kinnegad 7 December, full council 14 December.

Collector limit: the `walk.file_text` filter for Westmeath in
`steps/find_meeting_minutes_pages/override.json` rejects links marked `MKMD`, `MDMK` or
`MDAM`, and links that do not say "monthly meeting". A new run would not pick up those
files. The config is unchanged.

The signed copies of the 29 June and 27 July council minutes are held back
(`steps/export_motions/held_back.json`): the seven motions published from them repeated
motions from the unsigned copies. The other 2026 meetings each have motions from one file
only.

### GAP-19 Tipperary 2026 — collection blocked by a Cloudflare challenge

The council's site answered a request for its pages with a Cloudflare challenge (403) on
29 December 2026. This is not a `robots.txt` rule. Nothing was collected, and the challenge
was not worked around. The lists below come from the minutes already held, so they are
**not complete**: a meeting that no held file mentions is not listed.

Published for 2026:

- Full council: 12 January, 9 February, 9 March, 13 April, 11 May, 8 June, 30 June,
  13 July, 14 September, 12 October, 27 November (budget).
- Clonmel Borough District: 8 July. Nenagh: 25 June, 16 July.
- Local Community Development Committee: 16 February, 23 March.

Meetings known from held minutes, but not held (whether their minutes are posted could not
be checked):

- Full council: 22 May (special), 18 June (special), 14 December (not confirmed as held).
- Nenagh: 21 May, 25 June (annual).
- Clonmel: 17 June, 18 June (annual).

Nothing is held for 2026 for the Carrick-on-Suir, Thurles or Tipperary-Cahir-Cashel
districts.

The 27 November budget meeting was held back until 29 December 2026 by a false date
conflict (the "2027" in the file name is the budget year). Its date is now set in
`resolve_meeting_date/override.json`.

### GAP-20 Galway County 2026 — not collected, blocked by robots.txt

`galway.ie`'s `robots.txt` disallows `ClaudeBot`, `anthropic-ai` and `Claude-Web` from the
whole site (read 29 December 2026; `Claude-User` is not named). Nothing else was fetched,
and no page listing minutes was inspected.

The council's full meeting minutes name five municipal districts: Athenry-Oranmore,
Ballinasloe, Conamara, Loughrea and Tuam.

Published for 2026:

- Full council: 27 April, 25 May, 19 June (annual), 22 June, 27 July, 28 September,
  19 October, 23 November.
- Loughrea: 12 January, 9 February, 9 March, 31 March (special), 13 April.
- Strategic Policy Committees: 26 March, 23 April, 28 May, 15 June, 17 June, 9 September,
  16 September.

Not held: nothing for the Athenry-Oranmore, Ballinasloe, Conamara or Tuam districts, and
nothing for Loughrea after 13 April. Full council meetings known from held minutes but not
held: the January meeting (date not known here) and 23 March. The budget meeting of
27 November and the meeting of 14 December are not confirmed as held. Whether any of these
minutes are posted is unknown.

### GAP-21 Kerry 2026 notices of motion left out by extraction

The extraction left out 16 notices of motion of the 2026 full council meetings that
are in the minutes: 16 February (`m067` to `m073`), 23 March (`m050` to `m052`),
21 September (`m066` to `m067`), 19 October (`m050` to `m052`) and 16 November
(`m054`). None has a recorded seconder or outcome, so the minutes show
`status: not_recorded` and `seconder` empty. They are added to
`public/motions/kerry.json` and numbered after the last published motion of each
meeting; `keep_published_motions` keeps them. The four civic reception notices of
16 February are separate notices by four members, three with almost the same wording.
The National Anthem notice keeps both its Irish and English wording.

Still open:

- The extraction prompt excludes notices that are neither seconded nor put to a
  decision, so other bodies may also lack such notices. Only Kerry's 2026 full
  council minutes were checked against the published motions.

## 4. GAP-15 Held motions queue — extracted but deliberately unpublished

Per the data principle (never guess a date, name or status), the following are held
with errors logged for human review. Each needs a ruling recorded as an override
(`resolve_meeting_date/override.json`, `classify_meeting_scope` data, or
`export_motions/held_back.json`) — not a code tweak to force them through.

From the 2026-12-14 downstream run:

- `resolve_meeting_date` — 34 files: `UnplacedMotion` ×20 (Wexford), `ContradictoryMeetingDate` ×8,
  `UnresolvedMeetingDate` ×5 (incl. Wicklow May 2021 appendices, month-only headings),
  `ConflictingMeetingDate` ×1.
- `classify_meeting_scope` — 6 files `UnnamedMeetingScope` (Offaly ×2, Laois ×2,
  Waterford ×1, Cavan ×1: committee minutes whose heading names no committee).
- `canonicalize_motions` — 200 errors: `NoMotionsExtracted` ×182 (documents that
  produced no motions, mostly Meath district files — verify these are genuinely
  motion-free rather than extraction misses), `MissingMeetingDate` ×13,
  `MissingMeetingName` ×3, `UnknownStatusLabel` ×1, `SkippedDocument` ×1.
- Assembly hold rules — 89 motions from copies of published documents, 30 repeat copies
  across duplicate documents, 6 committee motions not found in the minutes text or
  under five words. Lists: `.cache/motions-round3-2026-12-14/round2/`.
- Export hold-back (`held_back.json`) — Dublin City body (4 canonical motions,
  GAP-01); 11 Wicklow transcript files (190 canonical motions) duplicating meetings
  whose official minutes are published.

From the 2026-12-29 Carlow run, 15 motions are left out of `public/motions/carlow.json`
because their text is only procedure, or does not name the decision. Their files are now
published, so `keep_published_motions` will not add them and does not list them; this
table is the record. To release one, add it to `public/motions/carlow.json` with reviewed
text and the id below. The subject column is what the minutes show around the motion.

| Held motion | Subject in the minutes |
|---|---|
| `carlow/2026-01-12/m008` | Training and conference approvals |
| `carlow/2026-02-09/m011` | Climate Action Plan implementation report 2025 |
| `carlow/2026-03-09/m012` | Training and conference approvals |
| `carlow/tullow/2026-02-19/m002` | Cúirt Place, Hacketstown ("that the proposal be approved") |
| `carlow/muinebheag/2026-01-28/m002` | Follows the Town Centre First Plan item; motion not stated |
| `carlow/muinebheag/2026-01-28/m003` | Economic Development service plan 2026 |
| `carlow/muinebheag/2026-01-28/m004` | Community service plan 2026; extracted as `carried_as_amended`, which the minutes do not support |
| `carlow/muinebheag/2026-01-28/m005` | Follows the Roads service plan; motion not stated |
| `carlow/carlow/2026-01-29/m002` | Section 183 disposal, 8 Castle Hill |
| `carlow/carlow/2026-01-29/m003` | Section 183 lease, O'Brien Road |
| `carlow/carlow/2026-02-26/m002` | Economic Development service plan 2026; the text says only "The Annual Service Plan 2026" |
| `carlow/carlow/2026-03-26/m002` | Section 183 disposal, 9 Brown Street |
| `carlow/carlow/2026-03-26/m003` | Pride of Place grants 2026 |
| `carlow/carlow/2026-03-26/m004` | Follows the Mobility Hubs Part 8 update; motion not stated |
| `carlow/carlow/2026-03-26/m005` | Follows the Stapletstown Road properties update; motion not stated |

Not extracted: an amendment by Cllr Andy Gladney, with no seconder, at Muinebheag on
28 January 2026 (St. Patrick's Day Parade allocation). Correctly not published: the notice
of motion by Cllr B. Ward on women and girls in Afghanistan, full council 9 March 2026
(item 6.4), which was not heard because the councillor was absent. The three held district
Section 183 items are notices of matters that go to the full council for approval; released
text must say so. Already published and needing a
correction: `carlow/muinebheag/2026-10-28/m003` and `m004`, whose text is only the
proposer and seconder lines (`m004` follows the Section 183 item on lands at McGrath Hall).

From the 2026-12-29 Laois run, 8 motions are left out of `public/motions/laois.json`, in
the same way as the Carlow ones.

| Held motion | Reason |
|---|---|
| `laois/2026-01-26/m004` | Text does not name the decision: Part VIII, Rathdowney Town Square public realm scheme |
| `laois/2026-01-26/m005` | Text does not name the decision: Part VIII, housing at the former Maryborough School site, Portlaoise |
| `laois/2026-01-26/m018` | Text does not name the decision: draft Library Development Plan 2025–2029 |
| `laois/2026-02-23/m002` | Seconder unclear: the minutes say "Councillor James Kelly Bracken" |
| `laois/2026-02-23/m004` | Text does not name the decision: County Laois Road Safety Plan 2026–2030 |
| `laois/2026-02-23/m006` | Text does not name the decision: taking notice of motion 14/2026 early |
| `laois/2026-03-30/m006` | Text does not name the decision: policy for Motorhome Aires |
| `laois/2026-03-30/m008` | Text does not name the decision: training and conferences |

From the 2026-12-29 Offaly run and its review, 9 motions are left out of `public/motions/offaly.json`, in
the same way. Some earlier Offaly Edenderry motions already published have the same
"the following details were accepted:" wording (January to June 2026 and 2025), so grant
approvals are counted for those months and not for July to November.

| Held motion | Reason |
|---|---|
| `offaly/birr/2026-04-13/m003` | "the request was agreed to": CIS schemes funding of €20,648 from the GMA at four locations |
| `offaly/edenderry/2026-07-08/m003` | "the following details were accepted:": two GMA applications (Cllr Fitzpatrick, Cllr Murray Smale) |
| `offaly/edenderry/2026-09-09/m002` | "the following details were accepted:": three GMA applications (Cllr Quinn, Cllr Cribbin) |
| `offaly/edenderry/2026-10-13/m002` | "the following details were accepted:": one GMA application (Cllr McDonnell, Cllr Quinn) |
| `offaly/edenderry/2026-11-11/m002` | "the following details were accepted:": eleven GMA applications (Cllr Murray Smale, Cllr Cribbin) |
| `offaly/2026-07-20/m011` | The same decision as `m012`: the resolution put by the Cathaoirleach, then one proposal (Cllr Ormond, seconded Cllr S. Murray) and one roll call |
| `offaly/tullamore/2026-04-09/m001` | Text ends at "the following minutes were adopted:" with no list |
| `offaly/tullamore/2026-06-11/m002` | "Cllr. D. Harvey was nominated and agreed": does not say for what |
| `offaly/tullamore/2026-06-11/m003` | "Cllr. A. Masterson was nominated and agreed": does not say for what |

The same run set five motions from `carried` to `not_recorded` before first publication,
because the minutes record a proposer and seconder but no outcome:
`offaly/2026-11-16/m005`, `offaly/edenderry/2026-07-08/m001` and `m002`,
`offaly/edenderry/2026-10-13/m001` and `offaly/edenderry/2026-11-11/m001`.

One motion from the Tipperary budget meeting of 27 November 2026 is left out of
`public/motions/tipperary.json`:

| Held motion | Reason |
|---|---|
| `tipperary/2026-11-27/m003` | The formal wording of the budget resolution declared adopted after the single roll call on `m002`, with no proposer or seconder: the same decision |

**Ruling (maintainer, 2026-12-29):** a notice of motion that is seconded, where the minutes
say only that the Members were advised that correspondence would issue, has status
`not_recorded`. "It was agreed that correspondence issue" states an outcome and stays
`carried`. The ruling released `laois/2026-02-23/m008` to `m016`, which were extracted as
`carried`, and corrected three published motions: `laois/2026-06-29/m016`, `m017` and
`laois/2026-10-19/m010`. The extraction still returns `carried` for this wording, so check
it in new Laois council files. Other councils were not checked.

Not extracted: a proposal by Cllr Paddy Buggy at Portlaoise district on 21 January 2026
(item 4) naming two members for a delegation to Transport Infrastructure Ireland. The
minutes give no seconder or outcome.

Also carried over: `extract_motions` errors — Kildare 9 Dec 2022 CDP special meeting
skipped (GAP-10), Longford Dec 2025 file error (GAP-11). And live Kilkenny LCDC
motions use several spellings of the committee name (cosmetic; fold into this queue
when next touching Kilkenny).

## 5. What "done" looks like

A gap closes when: (a) its files are collected and extracted (for source gaps), or a
human ruling is recorded (for holds), **and** (b) the §2 publish path produces the new
motions with a motion-by-motion diff showing only intended additions/changes, **and**
(c) this register is updated. Source-limit confirmations (GAP-12) close by evidence
that no archive exists, recorded in the gap entry.

## 6. Proposed OpenSpec changes

Foundation mapping only — create each change when its turn comes.

1. **`minutes-dlr-sharepoint-ingestion`** — GAP-02. Depends on the maintainer's
   SharePoint download (§3). Scope: inventory the downloaded library, ingest via
   transform/OCR/extract, publish; decide the sustainable collection route
   (manual drop vs alternative public feed). Also the template for any future
   manual-drop source.
2. **`minutes-dead-link-recovery`** — GAP-07/08/09. Find replacement URLs for the
   112 dead files (Galway City 49, Kilkenny 29, South Dublin 34); re-run
   transform → OCR → extract for those files only; publish via §2 path.
3. **`minutes-blocked-sites-access`** — GAP-01/03/04/05/06. Dublin City, Leitrim,
   Monaghan, Wicklow (bot challenges / Sucuri / Cloudflare) and Fingal (zero-file
   page). Scope per body: alternative source (Modern.gov mirrors, agendas portals,
   RSS) or fetch-strategy change; no credential stuffing or challenge evasion —
   if a site stays blocked, close as confirmed-blocked with the evidence recorded.
4. **`minutes-archive-and-current-page-discovery`** — GAP-10/12/13/16. Kildare
   re-pin; archive-page discovery for the ten shallow bodies; calendar
   reconciliation for sparse early years; then the standing fresh-collection run.
5. **`minutes-meeting-type-coverage`** — GAP-14. Pin municipal-district and SPC
   minutes pages for council-only bodies (starting with the Dublin
   authorities' districts once GAP-01/02/03 land, and Clare/Cork County/
   Galway County MDs).
6. **`minutes-held-files-review`** — GAP-11/15. Work the hold queue in §4:
   per-file human rulings into overrides; verify the 182 `NoMotionsExtracted`
   Meath files; re-extract the two failed files. Publishes only what rulings release.

Suggested order: 1 and 2 first (known-unblockable / known-source), then 4
(discovery informs 3 and 5), 3, 5, 6 interleaved as rulings are made. GAP-16's
fresh collection run rides along with whichever change runs next.

## 7. Reproduction commands

```bash
uv run python scripts/pipeline_status.py --pipeline minutes_pipeline
uv run python pipelines/minutes_pipeline/status.py --all --csv
uv run python pipelines/minutes_pipeline/status.py --public-body <slug>
# downstream (free; populates gitignored step outputs):
uv run python pipelines/minutes_pipeline/process.py pipelines/minutes_pipeline \
  --from resolve_meeting_date --to canonicalize_motions --force --stop-on-error
# publish path: run on to export_motions (keep_published_motions protects published
# motions, export_motions applies held_back.json), then scripts/transform_motions.py.
# Never publish canonicalize_motions/output.json directly.
```

## 8. Session learnings (2026-12-14 coverage review)

Durable lessons, in the order they cost time:

1. **The published corpus is assembled, not derived in one run.** (`keep_published_motions` does this since 2026-12-25.) Previously published
   motions are kept verbatim (`public/motions/*.json`); only motions from
   never-published files are added, under explicit hold rules, and `export_motions`
   applies `held_back.json` last. Acceptance test for any data change: diff the export
   against the published baseline motion-by-motion and explain every added/removed/
   changed row (2026-12-14 run: 0/0/0). Never publish `canonicalize_motions` output
   directly — it re-derives everything and regresses the corpus.
2. **Funnel record counts mislead; distinct `file_url`s are the real unit.** Pinned
   pages repeat the same links many times (Laois: 378 records = 18 files; Galway
   County: 117 = 9; Carlow: 28 = 14). Judge drop-off on distinct URLs per step, and
   remember OCR/extraction can legitimately *increase* counts (split documents).
3. **Local step outputs can lag `public/` by a whole PR.** Downstream outputs in the
   main checkout were empty while `public/` was current, making `status.py` report
   every body as drying at `resolve_meeting_date`. Trust `public/latest/motions/`
   for coverage; re-run downstream before diagnosing a "gap" from step outputs.
4. **`export_motions` writes `public/motions/*.json` directly** from its `--input`.
   Run it through the pipeline, never on canonicalize output, and check
   `git status -- public/` afterwards — a correct assembly rewrites byte-identical files.
5. **Dead links announce themselves in bulk.** `transform_minutes_files` errors of the
   form "neither a PDF nor a DOCX" grouped by host identified all 112 dead files across
   exactly three bodies; sampling their link texts mapped the holes onto published
   year-gaps (e.g. Galway City's missing 2022) without reading a single PDF.
6. **Shallow coverage is usually the source's limit, not a pipeline drop-off.** Compare
   the years on the *found* files with the published range: when they match (Carlow,
   Cork County, Galway County, Laois all find 2026-only files), the archive simply
   isn't on the pinned page — discovery work, not debugging.
7. **A SharePoint sharing link does not mean anonymous access.** Test any new source
   with a redirect-chain check (`curl -sI -L`) before designing a collector: DLR's
   links 302 to tenant Microsoft login, which no collector here can satisfy — that
   forces the manual-download path (GAP-02) rather than a crawler change.
8. **Gitignored step outputs are sometimes the only copy.** The merged extraction
   output (3,892 records) exists only as `steps/extract_motions/output.json` locally;
   preserve it into the main checkout before removing worktrees that produced it.
