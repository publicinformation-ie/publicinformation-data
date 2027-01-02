# Changelog

All notable changes to the Public Bodies dataset will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [documents 3.9.0] - 2027-01-02 (biodiversity and Wicklow documents)

Content change. No contract or schema change. No existing bundle changes.

### Added
- Three documents: the 4th National Biodiversity Action Plan 2023-2030, its 2025 implementation report, and the Wicklow County Council Glyphosate Policy 2022.

### Notes
- The implementation report is read by OCR. Its action numbers and figures were checked against the PDF's text layer.

## [documents 3.9.0] - 2027-01-01 (pesticide policy documents)

Content change. No contract or schema change. No existing bundle changes.

### Added
- Two documents: the National Action Plan for the Sustainable Use of Pesticides (2019), and the Department of Agriculture, Food and the Marine's guidance for local authorities under the Sustainable Use Directive.

## [policy-area 1.1.0] - 2027-01-01

Additive (MINOR) vocabulary change. No existing concept changes.

### Added
- The `environment` area, linked to COFOG 1999 division 05.

## [transport-raci 0.17.0] - 2027-01-01 (frozen)

**Frozen dataset.** This is the last open version, 0.17.0. It was frozen on 1 January 2027 and is no longer updated. We still fix serious errors and remove personal data.

No data file in any version folder changed. The README, methodology, `llms.txt` and catalogue record in `latest/` carry this notice.

## [motions 3.1.0] - 2027-01-01 (16 Kerry notices of motion restored)

Content change. `owl:versionInfo` stays 3.1.0: no schema change. 54,208 -> 54,224.

### Added
- 16 Kerry County Council notices of motion of 2026 that are in the council's minutes but were not in our data: 16 February (`m067` to `m073`), 23 March (`m050` to `m052`), 21 September (`m066` to `m067`), 19 October (`m050` to `m052`) and 16 November (`m054`). Each is numbered after the last published motion of its meeting, so numbers do not follow the order of the minutes.
- The minutes record no seconder or outcome for any of them, so `seconder` is empty and `status` is `not_recorded`. The four civic reception notices of 16 February are separate notices by four members (three have almost the same wording). The National Anthem notice keeps both its Irish and English wording.

## [motions] - 2026-12-30 (more home addresses removed)

Content change. `owl:versionInfo` stays 3.1.0: no schema change. No motion added or removed.

### Changed
- Home addresses, Eircodes, townlands and a land folio reference in 17 Laois and Kerry County Council motions are replaced with `[address removed]`, in the current files and in the v3.0.0 snapshot.

## [foi-disclosures 1.2.0] - 2026-12-30 (Tusla 2021 to 2023 logs read again)

Content change. `owl:versionInfo` stays 1.2.0: no schema change. 93,495 -> 93,516 requests.

### Fixed
- The Child and Family Agency (Tusla) disclosure logs for 2021, 2022 and 2023 are read again, and each value is checked against the page. Descriptions are published again, and the decisions and requester types that were empty are filled.
- 18 rows that carried a wrong reference, mostly by joining two requests, now hold one request with its own reference. Each keeps its `id`.

### Changed
- The website page addresses of the 18 rows with a corrected reference change, because the address is made from the reference. Old and new page ids are listed in `pipelines/foi_pipeline/steps/extract_disclosures_canonicalize/page_address_changes.json` in the source repository.
- A person's name is removed from the description of one request (CU2023029), shown as `[name removed]`.

### Added
- 21 requests from these logs that were missing or joined to another request. Each has a new `id`.

### Withheld
- The descriptions of four requests (CU2023047, CU2023080, CU2024083 and FOI-0115-2021), by the dataset owner's decision.
- The decision of one request (FOI-0075-2021): the log says "Not accepted as transfer".

## [foi-disclosures 1.2.0] - 2026-12-30 (Tusla 2021 to 2023 descriptions withheld)

Content change. `owl:versionInfo` stays 1.2.0: no schema change. No requests are added or removed, and every `id` is unchanged.

### Removed
- The descriptions of all 336 requests in the Child and Family Agency (Tusla) disclosure logs for 2021, 2022 and 2023. **They were wrong: if you used or copied any of them, do not rely on them.** We read text from these logs about one line out of place, so a description could begin with the end of the request before it, or lack its own ending. Each now reads "Description withheld while we correct an error in how it was read from the log. See the source log.", and `known_issues` names `request_description`.
- The decision or requester type of 24 of these requests, where the log shows a different value. They are now empty and named in `known_issues`.
- Known faults still published in these logs: 15 rows join two requests and carry both references, and 6 requests are missing. Check the source log before relying on any of these records.
- These requests no longer appear in `topics.json`.
- Releases already published at `releases.publicinformation.ie` cannot be changed and may still hold the wrong values.

## [motions] - 2026-12-30 (home addresses removed)

Content change. `owl:versionInfo` stays 3.1.0: no schema change. No motion added or removed.

### Changed
- Home addresses of private individuals in five Carlow County Council land disposal motions are replaced with `[address removed]`, in the current files and in the v2.0.0 and v3.0.0 snapshots.

## [foi-request-files 1.3.0] - 2026-12-30 (logs downloaded by hand)

Content change. `owl:versionInfo` stays 1.3.0: no schema change. 2,733 -> 2,828 files.

### Added
- The 97 logs behind the requests added to `foi-disclosures` on the same day.

### Removed
- Two files that are not usable logs: a Donegal Education and Training Board course prospectus, and a broken copy of the Monaghan County Council 2025 log (replaced by the current one).

## [foi-disclosures 1.2.0] - 2026-12-30 (logs downloaded by hand)

Content change. `owl:versionInfo` stays 1.2.0: no schema change. 90,985 -> 93,495 requests; 194 -> 204 public bodies. 6,309 requests are from 2026, up from 6,143.

### Added
- 2,510 requests from 12 bodies whose sites block automated downloads: Donegal Education and Training Board, IDA Ireland, Inland Fisheries Ireland (2016 to 2024), Mater Misericordiae University Hospital, Mental Health Commission, Monaghan County Council (2025 and 2026), Road Safety Authority, South East Technological University, State Examinations Commission, Sunbeam House Services, Sustainable Energy Authority of Ireland and Veterinary Council of Ireland. The logs were downloaded by a person.
- The Sustainable Energy Authority of Ireland logs also list some requests made under other access laws (for example environmental information). They are published as the log gives them.
- South East Technological University logs for 2023 to 2025 mark the decision with a tick under a column heading; the heading is published as the decision. Its 2022 log gives only the month of each request, so those requests have `log_period` and no date.
- The Sustainable Energy Authority of Ireland 2024 workbook holds day and month swapped in many date cells. They are corrected where only one reading is possible; five decision dates where both are possible are left empty.
- A few dates the logs themselves have wrong (for example a decision before the request) are published as the log gives them.

### Removed
- An address in three Inland Fisheries Ireland requests where the log had blanked out a person's name. Each is now `[personal details removed]`.
- The names of four private individuals in request descriptions. Each is now `[name removed]`.
- A house address in one Monaghan County Council request and an Eircode in one Road Safety Authority request. Each is now `[personal details removed]`.

## [foi-disclosures 1.2.0] - 2026-12-30 (2026 logs, and logs missed in earlier years)

Schema and content change. 76,691 -> 90,985 requests; 135 -> 194 public bodies. 6,143 requests are from 2026 (received or decided in 2026, or listed in a log for 2026), up from 4,300.

### Added
- `log_period`: the period a log names for itself (`YYYY`, `YYYY-Qn` or `YYYY-MM`), on requests with neither a received nor a decision date. It is not a date of the request.
- `file_type` can now be `docx`, `csv` or `ods`.
- Requests from 59 more bodies, including An Garda Síochána (its logs are web pages), ESB Networks, the Central Statistics Office and the Office of the Ombudsman.
- Department of Finance logs for 2017 to mid-2022.
- `known_issues` type `CorrectedDecisionStatus`, for three decisions set by hand after a check against the source, added to the `foi-known-issue` vocabulary (1.2.0).

### Changed
- `row_id` now points to a different request on 71 rows of the Pharmaceutical Society of Ireland (it reissued its log with new entries at the top) and 194 rows of the Department of Climate, Energy and the Environment. Join on `foi_reference_id` for these bodies.
- Dates, requester types, review outcomes and decisions are filled in where the source has them under a heading that was not recognised before, and wrong decisions are corrected. For example, the Property Services Regulatory Authority's exemption text was published as the decision.
- A decision cell that gives two different outcomes is published as written, not as one of them.
- `foi_reference_id` is always a string in the per-body files.

### Removed
- Seven requests that the Pharmaceutical Society of Ireland took out of its own log.
- 71 `row_id` values. Those requests are still published under another `row_id`, except two rows that were not requests.

## [foi-request-files 1.3.0] - 2026-12-30

Schema and content change. 2,173 -> 2,733 files.

### Added
- `file_type` can now be `docx`, `csv` or `ods`.

## [foi-disclosures 1.1.0] - 2026-12-29 (text hidden in source PDFs)

Content change. `owl:versionInfo` stays the same: no schema change.

### Removed
- Names in six requests that three public bodies had blacked out in their logs, but whose text was still in the PDF. Each is now `[name removed]`. The requests are still listed under the same `row_id`.

## [motions 3.1.0] - 2026-12-30 (Laois motions with identical wording)

Content change. `owl:versionInfo` stays 3.1.0: no schema change.

### Added
- 43 motions of Laois County Council, 25 May 2026 (`m024` to `m045`) and the 9 June 2026 special meeting (`m030` to `m050`), 54,165 -> 54,208. Each was left out because its wording matched another motion of the same meeting. Each is a separate decision on a submission.

### Fixed
- `motion_text` of `laois/2026-05-25/m004` to `m007`, `m009` and `laois/2026-06-09/m001` to `m028` now gives the submission decided, followed by the decision. A submission of a public body or organisation is given by number and name; any other by number only. The ids do not change.

## [motions 3.1.0] - 2026-12-29 (Tipperary budget meeting of 27 November 2026)

Content change. `owl:versionInfo` stays 3.1.0: no schema change.

### Added
- Three motions from the Tipperary County Council budget meeting of 27 November 2026 (54,162 -> 54,165). The minutes were held because the year in the file name (the 2027 budget) did not match the meeting date. A fourth motion, `tipperary/2026-11-27/m003`, is held for review: it is the formal wording of the decision in `m002`. Its number is left unused.

Tipperary 2026 is not complete: some council and district meetings are not held, and there is nothing for the Carrick-on-Suir, Thurles or Tipperary-Cahir-Cashel districts.

## [motions 3.1.0] - 2026-12-29 (Westmeath repeated motions)

Content change. `owl:versionInfo` stays 3.1.0: no schema change.

### Fixed
- Seven Westmeath council motions were published twice, once from the signed and once from the unsigned copy of the same minutes. The copies from the signed files are removed (54,169 -> 54,162): `westmeath/2026-06-29/m017`, `m018`, `m019`, `m020` (they repeat `m004` to `m007`) and `westmeath/2026-07-27/m020`, `m025`, `m028` (they repeat `m001`, `m014` and `m018`). The removed ids are not used again.

Westmeath 2026 is not complete: none of the Mullingar-Kinnegad district minutes, only September to November for Athlone-Moate, and not the annual, special or budget council meetings.

## [motions 3.1.0] - 2026-12-29 (Offaly 2026 minutes)

Content change. `owl:versionInfo` stays 3.1.0: no schema change.

### Added
- 74 motions from 21 Offaly County Council minutes files not published before (54,095 -> 54,169): full council 20 July and 16 November 2026, Birr and Tullamore municipal districts January to June 2026, and Edenderry municipal district June (annual meeting) to November 2026. No published motion is changed or removed. 9 more motions from these files are held for review: the text does not say what was decided, or it repeats another motion. Their numbers are left unused, so some meetings have gaps in the `motion_id` sequence.

Offaly 2026 is not complete: no Birr minutes after 8 June and no Tullamore minutes after 11 June were listed on 29 December 2026, and the minutes of the full council meeting of 14 December and the Edenderry meeting of 9 December were not posted.

## [motions 3.1.0] - 2026-12-29 (Carlow and Laois January to March 2026 minutes)

Content change. `owl:versionInfo` stays 3.1.0: no schema change.

### Added
- 46 motions from eight Carlow County Council minutes files, January to March 2026, not published before (53,866 -> 54,095, with the Laois motions below). No published motion is removed. 15 more motions from these files are held for review, because their text does not say what was decided. Their numbers are left unused, so some meetings have gaps in the `motion_id` sequence.
- 183 motions from ten Laois County Council minutes files, January to March 2026. 8 more are held for review: the text does not say what was decided, or a name is unclear. Portlaoise district has no February or March 2026 motions, because the files the council posted for those months are the 2025 minutes.

### Fixed
- `status` of three Laois motions, `laois/2026-06-29/m016`, `laois/2026-06-29/m017` and `laois/2026-10-19/m010`: `carried` -> `not_recorded`. The minutes say only that correspondence would issue and state no outcome.

## [public-bodies 2.1.0] - 2026-12-29

Additive change: `owl:versionInfo` is now 2.1.0. The `v2.0.0/` files are unchanged.

### Added
- The page each FOI email address was seen on: `source_url` inside `foi_email` (JSON-LD and `pipeline-data.json`) and the CSV column `foi_email_source_url`, directly after `foi_email_verified`. It is absent where the page is not known. Consumers that read the CSV by column position need to allow for the new column.
- FOI emails for bodies where the crawl found none, taken from foi.gov.ie, the Government's FOI directory, or checked by hand.

## [public-bodies, foi-request-files and foi-disclosures] - 2026-12-29 (Outlook Safelinks URLs)

Data fix, no version change. A link copied from an email through Outlook Safelinks is no longer treated as a valid URL.

### Fixed
- Galway City Council, Donegal County Council and the Institute of Public Administration: `foi_page_url` is now the body's freedom of information page, set by hand (`foi_page_verified` is `true`).
- Institute of Public Administration: `disclosures_page_url` is now its disclosure log page, and `foi@ipa.ie` was found on its freedom of information page.
- `foi-request-files` (2,173 records): two Transport for Ireland maps listed under the Institute are removed, and its 2025 disclosure log is added.
- `foi-disclosures`: the three requests in that log are added (76,691 records, 135 bodies). They were entered by hand, because the table could not be read reliably. A person's name is removed from one description.

## [foi-request-files 1.2.0] - 2026-12-28

Additive change: `owl:versionInfo` is now 1.2.0. No field is added or removed. The catalog record, which still said 1.0.0 and pointed at the `v1.0.0/` files, now points at `v1.2.0/`.

### Added
- `file_type` value `html`. An `html` record is a log published as a table on a web page instead of as a file, so its `document_url` is that page (which may be the same as `source_page_url`). There are 26, from eight public bodies.

### Changed
- The data was rebuilt from the current list of source files, which had moved on since the files were last built: 966 other files added, 416 no longer listed and 8 with a new `source_page_url`. The dataset now holds 2,174 records for 2,168 distinct files: six National Gallery of Ireland files are each listed twice, with the same `id`.

### Known gaps
- 55 of the files no longer listed are still the source of published `foi-disclosures` records.

## [foi-disclosures 1.1.0] - 2026-12-28 (logs published as web pages)

Additive change: `owl:versionInfo` is now 1.1.0. No field is added or removed. The dataset now holds 76,688 records from 134 public bodies.

### Added
- 847 requests from eight public bodies that publish their log as a web page: Dublin City University (247), the Competition and Consumer Protection Commission (183), Gas Networks Ireland (143), the Data Protection Commission (100), Laois and Offaly Education and Training Board (62), Fiosrú (49), the Commission for Railway Regulation (44) and the Pre-Hospital Emergency Care Council (19).
- `file_type` value `html`, for requests read from a table on a public body's web page. Their `file_url` is the page, and their `row_id` comes from the page URL and the request, not from the row's position.

### Changed
- A requester value on an `html` row that is not a recognised category is withheld, so that a name is never published.
- A decision on an `html` row that is not a recognised status is withheld, because it can name people. The row has an empty `decision_status`, and `known_issues` has an entry of the new type `HtmlDecisionWithheld`, added to the `foi-known-issue` vocabulary (1.1.0). 68 records are affected, mostly Dublin City University (42) and Competition and Consumer Protection Commission (25).
- Names of people are removed from the descriptions of 17 of these records, shown as `[name removed]`. Two more descriptions identify someone without a name and are withheld in full, shown as `[withheld]`.

Existing records and their ids are unchanged.

## [department-units 1.0.0] - 2026-12-28 (department link)

Correction made on the day of first release. No `owl:versionInfo` change.

### Fixed
- In the JSON-LD, a unit is now linked to its department with `org:unitOf`, as designed, instead of `du:department`. CSV files and field names are unchanged.

## [department-units 1.0.0] - 2026-12-28

### Added
- A new dataset, `department-units`: 942 units of the 18 government departments as listed on gov.ie, and 30 links from units to public bodies, each with a quote and source. Three units have a general remit over their department's State bodies. A unit with `none_found` means the sources checked show no link, not that none exists.
- A new pipeline, `pipelines/departmentunits_pipeline/`, with four steps and reviewed `override.json` and `review.json` files.

### Known gaps
- 40 role pages were not saved because gov.ie refused further requests, mostly in Health, Housing, Justice, Public Expenditure and Transport.

## [foi-disclosures 1.0.0] - 2026-12-28 (logs kept under a publication scheme)

Content change. No `owl:versionInfo` change. The dataset now holds 75,841 records.

### Added
- 185 requests from the Residential Tenancies Board, from its 2022 to Quarter 3 2026 logs.
- 105 requests from Kilkenny County Council, from its 2021 log.

## [foi-disclosures 1.0.0] - 2026-12-27 (recovered FOI logs)

Content change. No `owl:versionInfo` change. The dataset now holds 75,551 records.

### Added
- 1,752 requests from disclosure logs that could not be read before, or were read only in part. The largest sets are from the Department of Social Protection (449), Cork County Council (415), Galway County Council (202), An Coimisiún Pleanála (195) and the Department of Education and Youth (121).
- Crawford Art Gallery's log.

### Fixed
- Mayo County Council, Quarter 3 2025: each description is now on its own request.
- Leitrim County Council, Quarter 2 2026: references and requester types are now in their own fields.
- An Coimisiún Pleanála: case numbers and internal review answers are no longer part of the description.
- Dates printed month first (`2/28/2019`) or as spreadsheet day numbers (`44287`) are read correctly in the logs that use them.

### Removed
- Three rows that were not requests of their own: a repeated entry, an empty row and a loose line of text.
- Personal details (dates of birth) that public bodies left in two published requests. The requests are still listed.
- Names, phone numbers and an address that requesters gave in five published requests. The requests are still listed.

## [foi-disclosures 1.0.0] - 2026-12-27 (missing FOI logs)

Content change. No `owl:versionInfo` change. The dataset now holds 73,802 records.

### Added
- 5,717 requests from disclosure logs that were found but not published, the largest sets from the Departments of Health, Finance, Culture and Social Protection, Dublin City Council and the Department of Enterprise.
- Coimisiún na Meán's own quarterly logs, and the Tax Appeals Commission log for Quarter 3 2026 (a scan, typed in by hand).

### Changed
- Requester names and personal email addresses printed in source logs are not published.
- Two requests whose log prints the request date as the decision, and one whose spreadsheet holds 1900-01-01 as the decision date, now have that field empty, with the printed value in `known_issues`.
- Pieces of two requests split across a page break are joined back together.

### Removed
- Links to the Longford and Westmeath ETB FOI page, because the site has been hacked. Records and file addresses are unchanged.
- The FOI page, file and email listed for the Irish Manuscripts Commission, which belong to the Electoral Commission.

## [foi-disclosures 1.0.0] - 2026-12-27 (FOI data quality)

Content change. No `owl:versionInfo` change. The dataset now holds 68,085 records.

### Fixed
- Descriptions, and some dates, outcomes and requester types, where a PDF reader had moved the first character of each paragraph to the start of the cell.
- Department of Education, Quarter 3 2021: decision date and requester type are now separate fields, and each description is on its own request.
- Department of Public Expenditure record `fedd47e564af`, whose description had run into the next three fields.
- Department of Health `f614298802d3`: the log prints the decision date as "6/1-/2021". It was read as 6 January 2021 and is now empty, with the printed value in `known_issues`.

### Removed
- 56 records that were not separate requests: 42 continuation rows and 5 fragments, now part of the description of the request they belong to, and 9 Department of Health requests printed again in the Quarter 4 2021 log.
- One test entry printed in a Department of Health log (`0d6eb1f3892c`).

## [foi-disclosures 1.0.0, public-bodies 2.0.0] - 2026-12-27 (FOI refresh)

Content change. No `owl:versionInfo` change.

### Added
- FOI requests from six government departments that had none: Public Expenditure; Education and Youth; Health; Culture, Communications and Sport; Children, Disability and Equality; and Finance.
- Further requests from other bodies' new logs, including Social Protection, Wicklow County Council and the Department of Defence. The dataset now holds 68,142 records.

### Fixed
- Column headings in the Health and Social Protection logs that were not recognised.
- Columns shifted in the Financial Services and Pensions Ombudsman's 2021 log.

### Removed
- Three Louth County Council records (`2e819835d0c6`, `3e62ca6aa067`, `b2f4ffb4467e`) from a second copy of the 2018 log that the council withdrew. The same requests remain from the other copy.
- Personal email addresses and one requester name printed in source logs.

## [foi-disclosures 1.0.0, public-bodies 2.0.0] - 2026-12-26 (HSE FOI source)

Content change. No `owl:versionInfo` or record `id` changes.

### Changed
- Health Service Executive (public body 1394): the FOI page, FOI contact email and disclosure page now come from the HSE's own pages. The FOI page is https://www.hse.ie/freedom-of-information-foi-requests/, the FOI contact email is corporatefoirequests@hse.ie, and the disclosure page is https://about.hse.ie/publications/?type=FOI+releases. Previously the FOI and disclosure pages pointed at a job advert, the email was not found, and the disclosure files were UK (hse.gov.uk) documents.

### Added
- 661 HSE FOI requests from July 2025 to June 2026, taken from four disclosure logs: 180 (July to September 2025), 162 (October to December 2025), 165 (January to March 2026) and 154 (April to June 2026). Decisions are kept as printed. Two requests from October to December 2025 and eight from July to September 2025 read "Decision Pending at Time of Publication", and those values are kept as printed rather than mapped to a canonical status. Response due dates are not used as decision dates.

## [foi-disclosures 1.0.0] - 2026-12-26 (Cavan County Council 2017)

Content change. No `owl:versionInfo` change. All remaining records keep their `id`.

### Fixed
- Request 17/FOI/5 was published without a decision, because the source spreadsheet continues it on a second row. It now shows Granted, decision date 2017-01-24, with the full description.

### Removed
- One record made from that second row (`by the Council`, id `6c150d652abd`).

## [foi-disclosures 1.0.0, public-bodies 2.0.0] - 2026-12-26 (personal email addresses)

Content change. No `owl:versionInfo` or record `id` changes.

### Removed
- Personal email addresses, of private people and of named officials and staff, are now shown as `[email removed]` in FOI request descriptions. One home address was removed in the same way.
- The Health Service Executive FOI email was a named person's address taken from a job advert. It is now empty. This also changes the `v2.0.0` public bodies files.

Earlier copies remain in git history and in published releases. Published source documents under `documents/` are unchanged.

## [foi-disclosures 1.0.0] - 2026-12-25 (skipped rows)

Content change. `owl:versionInfo` stays 1.0.0: no schema change. Every existing record except one keeps its `id`.

### Added
- 149 records. 144 are the first request on a page, which was skipped when the PDF did not draw a line above it: Department of Justice (84), Louth (16), Offaly (13), and 9 other bodies. 5 are from Fingal 2022. The record count goes from 56,585 to 56,733.

### Changed
- A request withdrawn and then dealt with outside FOI is now always `Handled outside of FOI`. 139 records had been published as `Withdrawn`. Limerick's "WITHDRAWN/OUT" stays `Withdrawn`, because its logs do not say what it means.
- Values from columns that were not recognised: about 510 requester types (Westmeath, Bord Iascaigh Mhara), 58 decision dates (Corporate Enforcement Authority, NTMA, Tipperary), 37 dates received (RTÉ) and 47 decisions (Residential Institutions Redress Board).
- About 130 descriptions that were cut off at the end of a page are now complete.

### Fixed
- The Health and Safety Authority 2021 log had its references published as descriptions (34 records).
- 7 records from the Fingal 2022 log had their values one column out of place.
- References for the National Museum 2025 log (14) were row numbers, and those for one Rural and Community Development log (11) were missing.
- "P. Granted" is now `Part-Granted` (21 records), not `Granted`. Two refusals that mention released records, and two requests still awaiting a report, are no longer `Granted`.

### Removed
- 1 record with no content except an outcome (Central Bank of Ireland).

### Known limitations
- At least 160 requests printed in the source logs are still missing, about 80 of them from Limerick (2021 and 2022). About 80 more are merged into the request beside them, mostly from Tusla, the Charities Regulator and the Department of Transport.

## [foi-disclosures 1.0.0] - 2026-12-25 (unrecognised headers)

Content change. `owl:versionInfo` stays 1.0.0: no schema change.

### Added
- 2,621 records from logs whose column headers were missing, unreadable or not recognised, or whose first requests had been read as part of the header. The record count goes from 54,030 to 56,585. 24 of them are Kildare requests from 2016 whose log says only "Request for Personal Information".

### Changed
- Existing records gain values from columns that were not recognised: about 3,100 descriptions, 1,300 references, 5,700 dates received, 6,900 decision dates, 3,600 requester types and 4,000 decisions. The `id` of existing records is unchanged.
- Dates that were published as printed in the source are now in ISO form.
- Different requests to which a body gave the same reference are now all kept.

### Fixed
- 643 decisions are now `Part-Granted`. 614 had been published as `Granted` and 29 as `Refused`, although the source says, for example, "Granted in part" or "Part/Granted".
- "Refusal - non personal" and similar are now the outcome, not `Personal` (71 records), and "Not granted" is now `Refused`, not `Granted`. A cell that gives two different outcomes keeps its source text and is flagged.
- About 1,250 decision dates were the date the request was received (Cavan and two other bodies). Both dates are now in the right field.
- Where the first column of a log is headed only "Date" and no other date is given, it is now the date received, not the decision date (130 records: Tailte Éireann, RTÉ, Higher Education Authority, Screen Ireland).
- Due dates are no longer published as decision dates. About 370 records whose log gives only a due date now have no `decision_date`.
- `requester_type` gives the requester's category, not `Non-Personal`, where the log has both.
- A personal name in one `requester_type` value (Dundalk Institute of Technology, 2018) is removed.
- About 290 published dates are now blank. Most of the source values are incomplete (`Jan 2025`, `09-May`), and the missing part had been filled in from the date of processing. The source text is in `known_issues`.
- References and descriptions were in each other's column in the Fingal 2016 log, and dates were published as descriptions in the Dún Laoghaire-Rathdown 2024 log.

### Removed
- 66 records: mostly requests published in the same log at two addresses, and broken fragments of the Fingal 2016 log.

### Known limitations
- The Department of Social Protection logs for 2017 and 2020 spread each request over two rows with scrambled text, and are not reliable.
- The Limerick 2021 log is missing about 46 requests, and about 30 requests in its 2022 log have no reference. Both were lost when the PDFs were read.

## [foi-disclosures 1.0.0] - 2026-12-25 (reference numbers recovered)

Content change. `owl:versionInfo` stays 1.0.0: no schema change.

### Changed
- `foi_reference_id` is now filled for about 4,400 existing records whose source log has a reference column that was not recognised (records without one fall to 5,393 of 54,030).
- Bare-number references (`1`, `2`, ...) identify a request only within its own log, so records from different logs are no longer merged on them. This restores requests that were missing, mostly from RTÉ.
- The record count goes from 53,039 to 54,030. About 500 records are removed, mostly the same request published in two logs, which is now recognised by its reference. The `id` of the remaining records is unchanged.
- Description text that had been published as a reference number is cleared.

### Known limitations
- Where a source log gives two different requests the same reference, only the first is kept. Eight removed records are affected or could not be compared.

## [motions 3.1.0] - 2026-12-25 (name spacing)

Content change. `owl:versionInfo` stays 3.1.0: no schema change.

### Fixed
- 42 `proposer` and `seconder` values. Niamh O'Connor (Cork City, 30) loses a stray space. Niall 'Botty' O'Callaghan (Kerry, 2), Peter ‘Chap’ Cleere (Kilkenny, 7) and Kevin ‘Boxer’ Moran (Westmeath, 2) get back the spaces around the nickname. `John 0’O’Shaughnessy` (Tipperary, 1) becomes `John O'Shaughnessy`; the source minutes have a stray `0’`. No motion, identifier or motion text changes.

## [motions 3.1.0] - 2026-12-25 (September to November 2026 minutes)

Content change. `owl:versionInfo` stays 3.1.0: no schema change.

### Added
- 347 motions from 31 minutes files not published before (53,519 -> 53,866). No published motion is removed or changed.

## [documents 3.9.0] - 2026-12-23

Additive (MINOR) bundle-contract change: `index.json` `version` 3.8.0 -> 3.9.0. No bundle, `bundle_sha256`, slug or existing field changes.

### Added
- `index.json` `documents[]` entries gain `policy_area`, `doc_type` (`strategy`, `plan`, `progress-report` or `guide`), `period` and `reported_parts`; `period` and `reported_parts` are null when the document states none.
- `index.json` gains `policy_areas`: the label, URI and COFOG 1999 codes of each area in use.
- A `policy-area` vocabulary under `vocabularies/` and `ns/`, with seven areas linked to COFOG 1999, and its DCAT record in `catalog/`.

## [active-travel-allocations 1.0.0] - 2026-12-23 (NTA reissued the 2027 allocations)

Content change. `owl:versionInfo` stays 1.0.0: no schema change.

### Changed
- The 2027 records now come from the NTA's reissued [2027 allocations PDF](https://www.nationaltransport.ie/wp-content/uploads/2026/12/Active-Travel-Investment-Grants-2027-Allocations.pdf), which replaces the file published earlier. 1,062 records, €474,644,951 (was 1,065 and €474,109,751); 6,122 records and €2,215,187,703 in total.
- Project rows changed for Fingal (65 to 59 rows, same total), Meath (same row count and total) and Kilkenny (35 to 38 rows, €4,000,000 to €4,535,200). Records from the earlier 2027 file that are not in the new one are gone, so some identifiers no longer resolve.
- The 2027 source URL and SHA-256 changed on every 2027 record. 2022–2026 are unchanged.

## [data site] - 2026-12-22 (GitHub Pages retired)

No dataset or URL changed.

### Changed
- `https://data.publicinformation.ie/` is now a homepage generated from `public/README.md`, instead of a redirect to that file on GitHub.
- The README links `catalog/` and `schemas/` on GitHub and `vocabularies/` to the vocabulary registry, because the site serves no directory listings.

### Removed
- The GitHub Pages deploy, which was only a manual rollback since 2026-12-21. `data.publicinformation.ie` is served by Bunny, and the 1 GB limit of GitHub Pages no longer applies to the published tree.

## [transport-raci 0.17.0] - 2026-12-22

Additive change. No row, assignment, role, source or stage definition changed, and existing CSV columns are unchanged.

### Added
- The `management-function` vocabulary: seven functions, with its resolver page.
- A function placement on each of the 20 stages: `function`, `function_uri`, `function_status` and `function_reason` in the stage JSON, `skos:broader` or `skos:related` links and a scope note in the Turtle, and columns on the stage pages.
- The stage crosswalk from four outside frameworks: `stage-crosswalk.csv`, `stage-crosswalk.csv-metadata.json`, `stage-crosswalk.json` and `stage-crosswalk.md`.

## [motions 3.1.0] - 2026-12-21 (built combined files, row order)

Content change to the combined files only. `owl:versionInfo` stays 3.1.0: no schema change, and no row, field value, identifier or count changed.

### Changed
- The combined `motions.csv` and `motions.jsonld` are built from the committed per-council CSVs (`public/latest/motions/bodies/`) and are not committed while 3.1.0 is the current version. `public/v3.1.0/motions/` and `public/latest/motions/` serve identical rebuilt files.
- Rows of the combined files are ordered by council (`public_body`), meeting date, then `motion_id`. This one-time row-order change on 2026-12-21 leaves the 53,519 motions across 27 councils unchanged.

## [active-travel-allocations 1.0.0 content refresh] - 2026-12-21

Content refresh only: no field, vocabulary or `owl:versionInfo` change.

### Added
- 1,065 records for the 2027 edition (now 6,125, was 5,060; €474,109,751 for 2027, €2,214,652,503 total). No existing record was removed or altered.
- 2027 source: [Active Travel Investment Grants 2027 Allocations](https://www.nationaltransport.ie/publications/active-travel-investment-grants-2027-allocations/), [PDF](https://www.nationaltransport.ie/wp-content/uploads/2026/12/2027_Allocations_For-Website.pdf), SHA-256 `cb05d42d4c4c48024a3de4978ccd75ec8a886e4d728ff15c92241df1ce9035eb`.
- Extraction recovery for the 2027 layout: a dropped project-code cell read from the printed code column (Fingal other-streams row), and rows printed outside the detected table borders read from the three-column word geometry (Dublin City's St Patrick's BNS €65,000 row and Louth's €6,600,000 total).
- Two reviewed 2027 exceptions pinned to both figures: Campuses/Hospitals/Others active travel (rows €17,630,000; block subtotals €16,030,000, with the omitted AMCIP €100,000 and Community Fund €1,500,000 printed separately in the page-2 summary) and Longford active travel (rows €3,500,001 against the €3,500,000 printed total and summary).

### Not published
- No 2027 rows withheld. The previously reported 2024 Galway County / Sligo and 2025 Wicklow / `N/A*` exclusions are unchanged.

## [public-body-actions 3.5.0] - 2026-12-19 (content refresh: delayed quarter timelines)

Content refresh. `owl:versionInfo` stays 3.5.0: existing vocabulary only, no schema change. The release has 1,169 actions, 1,191 status observations, 203 relationships and 214 milestones.

### Changed
- 153 annex status observations whose timeline cell prints exactly `Q1`-`Q4 2023 Delayed` now carry `reported_deadline_start`, `reported_deadline_end` and `reported_deadline_precision` `quarter` for that quarter; `reported_deadline_raw` and the `status` column are unchanged. The shared narrow rule in `src/lib/timeline_cells.py` is used by both `extract_actions` and `extract_annex_status`.
- `extract_annex_status` errors: `UnparsedTimeline` 157 -> 4 (the four comma-separated quarter-list cells `Q1 2023, Q4 2023` / `Q3 2023, Q4 2023`, which stay blank and logged). `public/status-errors/public-body-actions.json` total 3,112 -> 2,959 (`fault` 2,969 -> 2,816).
- `public/documents/index.json` changes only `generated_at`; all 49 bundles and their members are unchanged.
- No action, original deadline, label, confidence, milestone, relationship, stated deadline or published status changed; no new `DeadlineDivergedAtFirstReport` or `DueDateDisagreement` findings.

## [public-body-actions 3.5.0] - 2026-12-19 (content refresh)

Content refresh. `owl:versionInfo` stays 3.5.0: existing vocabulary only, no schema change. The release has 1,169 actions, 1,191 status observations, 203 relationships and 214 milestones.

### Added
- Two curated `supersedes` lineage edges (old -> new): `climate-action-plan-2023-annex-of-actions#EN/23/6` -> `climate-action-plan-2024-annex-of-actions#PW/24/4` and `sustainable-mobility-policy-action-plan-2022-2025#87` -> `sustainable-mobility-policy-action-plan-2026-2030#82` (not `#15`). Relationship rows are 201 -> 203; JSON-LD relationship `@id`s 1-201 are unchanged and the two new edges are 202 and 203.
- Document bundles updated for the two edges: `actions.json` `replaces` on `PW/24/4` (CAP 2024 and its annex) and on `sustainable-mobility-policy-action-plan-2026-2030#82`; CAP 2026/2027 `action-register.json` gains the `PW/24/4` `EN/23/6` predecessor and `EN/23/6` `PW/24/4` successor. Bundles repacked for `climate-action-plan-2024`, `climate-action-plan-2024-annex-of-actions`, `climate-action-plan-2026-2027` and `sustainable-mobility-policy-action-plan-2026-2030`, and `index.json` records their new sizes and hashes.

### Changed
- `public/status.json` `public-body-actions` errors total 3,170 -> 3,112 and `review` 58 -> 0: the 28 `JoinedRowTextMismatch` and 25 `ActionTextMismatch` records accepted by the owner on 2026-12-19 (dispositions in `pipelines/actions_pipeline/action_text_reviews.yml`) plus the 5 `RelationshipCandidate` records are no longer logged. `resolve_action_identity` errors 197 -> 144; `extract_relationships` errors 5 -> 0.
- No action dates, labels, confidence, milestones, observations, `actions.csv`, `action-status-observations.csv` or `action-milestones.csv` changed.

## [status 3] - 2026-12-19

Additive change. No dataset row, field value or concept URI changed, and no dataset version changed.

### Added
- Error categories in `status.json` and `status-errors/<dataset>.json`: every published error summary entry carries `category` (`fault`, `finding` or `review`), and each dataset `errors` block and error summary carries `by_category` with all three keys always present. Unmapped error types count as `fault`.

### Changed
- `status.json` `schema_version` is now 3. This is additive: every version 2 field keeps its name, type and meaning; `errors` gains `by_category`.

## [public-body-actions 3.5.0] - 2026-12-19

Additive (MINOR) dataset change: `owl:versionInfo` 3.4.0 -> 3.5.0; new immutable release `public/v3.5.0/public-body-actions/`, with `latest` mirroring it. The release has 1,169 actions, 1,191 status observations, 201 relationships and 214 milestones.

### Added
- `reported_under`, a `reference`-family relationship term, published for nine 2023 Climate Action Plan annex actions that state they are reported or delivered under another action (12 edges): `JT/23/4 -> BE/23/18`, `JM/23/7` and `JM/23/8 -> LU/23/15`, `BE/23/20 -> BE/23/3`, `BE/23/5`, `BE/23/12` and `BE/23/13`, `PS/23/7 -> CZ/23/6/A`, `PS/23/9/B -> CZ/23/10/B`, `EL/23/1 -> GV/23/2`, `TR/23/11 -> TR/23/1` and `TR/23/26 -> TR/23/4`. The term is defined in `public/vocabularies/action-relationship.csv` and the JSON Schema, with the dataset README now describing it and the `supersedes` direction.

### Notes
- Only the `action-relationships.csv` data gained rows (189 -> 201 relationships): nine 2023 actions now link to the action they are reported under, in 12 edges. No action dates, labels, confidence, milestones, status observations or existing lineage edges changed.

## [documents 3.8.0] - 2026-12-18

Additive (MINOR) bundle-contract change: `index.json` `version` 3.7.0 -> 3.8.0; 49 published documents and 2 held documents. No slug, section path or section HTML changes.

### Added
- `crosswalk.json` on the newer edition of the CAP 2025 -> CAP 2026/2027 pair (inside the bundle and loose, identical bytes): 27 mappings covering all 27 CAP 2025 and 13 CAP 2026/2027 chapter slugs (9 carried, 12 merged, 6 dropped), each with a stable `chapter_key`, `relation`, `reason` (for dropped mappings) and curated `note`; titles copied from published `meta.json`. Curated in `plan_crosswalks.yml` with strict load-time validation against both editions' chapters.
- `changelog.json` on `climate-action-plan-2026-2027` (inside the bundle and loose, identical bytes): 567 deterministic entries built from published data — 27 chapter, 289 action (including the `EL/24/3` reprint due-date change Q3 2024 -> Q2 2024), 40 target and 211 term entries (including five drifted-term alias entries); no free-form prose. A missing source file yields an empty group.
- `action-register.json` on `climate-action-plan-2026-2027` (inside the bundle and loose, identical bytes): 954 CAP actions across CAP23–CAP27 (annex and Plan-only; transport excluded), newest edition first then natural ID order; 110 report citations attached across 90 rows as `report_mentions` with `unmatched_ids: []`; reconciliation counts `complete` 376, `succeeded` 15, `reviewed-no-successor` 50, `open` 56, `unreported` 457. The register is a derived view of the actions release, never a dataset table; the legacy-report subset is a view filtered by its observation.
- `index.json` `documents[]` entries carry `role`, `reports_on` (always null or a list; single curated slug becomes a one-item list) and `status_annex_url`; the legacy progress report entry shows its three annex slugs and the status-annex XLSX URL, and report entries without a status annex carry null.
- New always-run step `build_series_files` after `extract_targets_glossary` and before `publish_bundles`, with its own README and tests; `publish_bundles` packs the three files and publishes loose copies with identical bytes. A release invariant in `transform_public_body_actions.py` fails the run without writing if the register rebuilt from the finished release differs from the published `action-register.json`.

### Changed
- All 49 published bundles are repacked under contract 3.8.0; `actions.json`, `targets.json`, `glossary.json`, `term-aliases.json` and `coverage.json` carry `contract_version` 3.8.0.
- Curated lineage in `pipelines/actions_pipeline/action_relationships.yml`: 19 new lineage edges with evidence (8 `carried_forward_to`, 6 `split_into`, 3 `merged_into`, 2 `supersedes`, alongside the pre-existing `LU/25/1` carried-forward edge), plus 4 `references` and 2 `complements` reference edges, and 50 `reviewed_without_successor` records with evidence; all 64 open legacy-report actions (31 CAP25 annex, 33 CAP23/CAP24 annex) are now accounted for (14 succeeded, 50 reviewed-no-successor). The actions dataset relationship table grows from 164 to 189 relationships (content refresh in dataset 3.4.0; no schema change).
- `document-bundle-contract.md` documents contract 3.8.0: the three series file URLs and §4 shapes, `index.json` `role`/`reports_on`/`status_annex_url` notes, and consumer migration notes (`legacy-register.json` is not published; filter register rows by the legacy report observation; missing series files are non-errors).
- Baseline and curation evidence: `docs/analysis/2026-12-cap-legacy-reconciliation.md`, `docs/analysis/2026-12-cap-legacy-successor-candidates.md` and `docs/analysis/2026-12-cap-legacy-curation.md`; owner review of the crosswalk and legacy curation recorded 2026-12-18; the owner accepted the recommended defaults (including the develop-to-implement policy ruling).

## [documents 3.7.0] - 2026-12-18

Additive (MINOR) bundle-contract change: `index.json` `version` 3.6.0 -> 3.7.0; 49 published documents and 2 held documents. No slug, section path or section HTML changes.

### Added
- `coverage.json` for every published document, inside `bundle.tar.gz` and loose at `documents/<doc-slug>/coverage.json` with identical bytes. Shape: `{doc_slug, contract_version, pages:{expected, extracted}, sections:{printed_toc, extracted}, actions:{expected, extracted, missing_ids}, parts:[{label, status, evidence}], image_placeholders}`. It is deterministic (no timestamps) and compares source expectations with extraction: page count against section page ranges, top-level printed contents against matched chapters, curated `expected_action_count` and resolved source action IDs against `actions.json`, curated `expected_parts` against published titles/headings and PDF-absence declarations, and image-only table cells (`image_placeholders`; standalone blank-page/back-cover figures are not cells and are excluded).
- New `expected_parts` key in `documents.yml`: curated in-document parts with `label`, `evidence` and optional `absent_from_pdf` (default false), strictly validated. Curated/owner-reviewed entries: the four 2025–2026 progress reports' `Appendix 1` (`absent-in-source`; the detail is each report's separately published `status_annex` XLSX), the Q4 2023 report's `Appendix 2` (`absent-in-source`; published as a separate legacy workbook, not ingested by this change), and CAP 2024 `Appendix 1 Sectoral Emissions Graphics` (`present`, chapter pages 402–416).
- `index.json` `documents[]` and `failed[]` entries carry sorted `coverage_flags`: `actions_missing`, `image_placeholders`, `pages_gap`, `part_absent_in_source`, `part_missing`, `part_unverified`, `sections_missing`; empty when none applies or when there is no coverage result. Flags are overlaid from fresh `build_coverage/output.json` at index write time, so cached bundles get the latest flags without a rebuild.
- New always-run step `build_coverage` after `extract_targets_glossary` and before `publish_bundles`, with its own README and tests. It reads section HTML, structure/printed contents, curated entries, `build_action_files` output and the actions pipeline's resolved source IDs; out-of-edition annex reprints are not counted as missing actions.

### Changed
- All 49 published bundles are repacked under contract 3.7.0; `actions.json`, `targets.json`, `glossary.json` and `term-aliases.json` carry `contract_version` 3.7.0.
- `document-bundle-contract.md` documents contract 3.7.0: `coverage.json` URL and §4 shape, `index.json` `coverage_flags`, and consumer migration notes (read coverage when present; missing file in an older bundle means none published; ignore unknown flag codes).
- Owner review of the six curated `expected_parts` entries recorded on 2026-12-18; evidence and computed results are in `docs/analysis/2026-12-document-coverage-baseline.md`.

## [documents 3.6.0] - 2026-12-17

Additive (MINOR) bundle-contract change: `index.json` `version` 3.5.0 -> 3.6.0; 49 published documents and 2 held documents. No slug, section path or section HTML changes.

### Added
- `targets.json` at the root of the bundle and loose at `documents/<doc-slug>/targets.json` for the three published Climate Action Plan editions: `climate-action-plan-2024` (30 rows, 8 high-confidence), `climate-action-plan-2025` (16 rows, 5 high-confidence) and `climate-action-plan-2026-2027` (14 rows, 9 high-confidence). Each row carries `metric` (the edition's printed wording), stable `metric_key`, `sector`, `year`, `value`, `unit`, `baseline_year`, `baseline_value`, `source_cell`, `source_table`, `source_page` and `confidence`; a garbled, ranged or ambiguous cell keeps `value: null` and `confidence: low`. Curated table selections, metric aliases and review dates are in `pipelines/document_pipeline/plan_targets.yml`; fallback keys are listed in the step audit.
- `glossary.json` at the root of the bundle and loose for each edition with a glossary section: CAP 2024 252 terms, CAP 2025 167 terms and CAP 2026/2027 119 terms, each with `term`, `definition` and `source_page` in source order with the edition's own wording.
- `term-aliases.json` (curated `pipelines/document_pipeline/term_aliases.yml`) on the newest edition `climate-action-plan-2026-2027` only, inside its bundle and loose with identical bytes: five alias entries linking the reviewed term drift (`Private Wires`, `micro-generation`, `zero-emission gas`, `inhibited urea` and district-heating capacity wording) with edition slugs and notes. Source wording is never rewritten.
- New step `extract_targets_glossary` before `publish_bundles`, reading the published section HTML and PDF text layer; no converter re-run and no upstream file rewritten. A document without target tables or a glossary section publishes no corresponding file.

### Changed
- `actions.json` files carry `contract_version` 3.6.0 and bundles whose `toc.json` carries the new contract version gain a new `bundle_sha256`; all 49 published bundles are repacked under contract 3.6.0.
- `document-bundle-contract.md` documents contract 3.6.0: the optional file URLs and bundle members, the three file shapes and the consumer migration note (accept the minor version, ignore unknown files/fields, treat a missing file as none published, and never infer a low-confidence target value).

## [documents 3.5.0] - 2026-12-17

Additive (MINOR) bundle-contract change: `index.json` `version` 3.4.0 -> 3.5.0; 49 published documents and 2 held documents. No slug, section path or section HTML changes.

### Added
- `actions.json` at the root of the bundle and loose at `documents/<doc-slug>/actions.json` for the eight action-source documents: `climate-action-plan-2024`, its annex, `climate-action-plan-2025`, its annex, `climate-action-plan-2026-2027`, `road-safety-strategy-phase-2-action-plan-2025-2027`, `sustainable-mobility-policy-action-plan-2022-2025` and `sustainable-mobility-policy-action-plan-2026-2030`. Each row carries canonical `id`, `id_printed`, `id_variants`, dataset `action_id`, cleaned text, lead/support/timeline, chapter and section, source page, `in_annex` and `in_annex_source`, `sector`, due fields and `recurring`, the latest status fields and curated lineage `replaces`. Progress reports and held documents have no `actions.json`; a missing file means the document prints no actions.
- `toc.json` `action_count` and `action_count_by_theme` filled from `actions.json` (for example the CAP 2025 Plan's `chapter-15-agriculture` has 21 actions, all `agriculture`); both stay null when a document has no `actions.json`.
- `meta.json` companion `expected_action_count` for an `annex-of-actions` companion when the document has `actions.json`: the CAP 2026/2027 pending annex expects the 103 actions the bold reference font marks `in_annex`.

### Changed
- `climate-action-plan-2026-2027` `policy_role` changes from `action-plan` to `primary` (owner decision); its action extraction stays driven by its explicit `table_format: cap-further-actions` declaration.
- `document-bundle-contract.md` documents contract 3.5.0: the `actions.json` URL, the optional bundle member, the fixed shape and the consumer migration note (accept the minor version, ignore unknown fields and files, treat a missing `actions.json` as no actions).

## [public-body-actions 3.4.0] - 2026-12-17

Additive (MINOR) dataset change: `owl:versionInfo` 3.3.0 -> 3.4.0; new immutable release `public/v3.4.0/public-body-actions/`, with `latest` mirroring it. The release has 1,169 actions, 1,191 status observations, 164 relationships and 214 milestones.

### Added
- New `actions.csv` columns `in_annex`, `in_annex_source`, `chapter_slug`, `section_slug`, `sector` and `recurring`, declared in the CSVW metadata, JSON Schema and JSON-LD. `in_annex` is true or false for a plan with an annex and empty for a plan with no annex concept; `in_annex_source` is `annex-document`, `bold-marker` or `not-applicable`. `chapter_slug` and `section_slug` identify the section of the plan's published bundle that prints the action.
- `public/vocabularies/cap-sectors.csv` and its CSVW descriptor: 21 stable sector codes mapping all 22 Climate Action Plan reference prefixes (including the CAP 2023 `EN`, `CN` and `PD`) and printed section headings (including the CAP 2024 `TR │Transport` box-drawing heading) to sector codes. The schema `sector` enum and the vocabulary registry/list bindings use it, with blank and `not-applicable` bound to missingness states.
- New action sources: the CAP 2025 Plan's 85 plan-only actions, the CAP 2024 Plan's 109 plan-only actions (118 further rows join annex actions in that Plan's `actions.json` and mint no second action), and the CAP 2026/2027 Plan's 107 actions (`BE/26/12` absent because the plan does not print it). This release also publishes the already-curated Road Safety Strategy 2021-2030 Phase 2 Action Plan 2025-2027's 29 actions for the first time. CAP rows now total 954 (445 + 126 + 82 annex, + 85 + 109 + 107 Plans); the 186 transport rows are unchanged.
- `shares_reference_with`, a `reference`-family relationship term, published for the 10 colliding references (`AD/25/1`, `AD/25/2`, `AG/24/1`, `AG/24/2`, `LU/25/1`, `MA/24/1`, `RE/24/1`, `RE/24/2`, `RE/24/3`, `RE/25/1`; 14 edges). Same-reference collisions no longer create lineage automatically.
- Two status observations recovered for `EL/23/10/A` (CAP 2023 Q3 progress report, Complete) and `EL/23/10/B` (CAP 2023 Q2 progress report, Complete), now that the attached and slashed sub-action spellings resolve to one action. The two reports' declared `expected_status_counts` are updated to Complete 36 and 24.

### Changed
- Corrected the `JM/24/1` deadline: the printed `Q 4 2024` was previously read as whole-year 2024; it is now Q4 2024 (quarter precision, start 2024-10-01; the label keeps the printed `Q 4 2024`).
- Recurring quarter schedules are parsed and marked: `PS/23/5` and `PS/24/5` (`Q1 and Q3`) and `CP/23/6/A` (`Q2 and Q4 Annually`) gain `annual` precision and `stated` confidence with `recurring: true` and no start or end. Eight actions carry `recurring: true` in all (`CE/23/10`, those three, and the four `Annual` transport rows `sustainable-mobility-policy-action-plan-2026-2030#40`/`#64` and `sustainable-mobility-policy-action-plan-2022-2025#2`/`#62`); every other action is `false`.
- Removed 6 automatic `carried_forward_to` edges that joined unrelated actions sharing a printed reference: `climate-action-plan-2023-annex-of-actions#AD/25/1` -> `climate-action-plan-2025-annex-of-actions#AD/25/1`, `...#AD/25/2` -> `...#AD/25/2`, `...#RE/24/1` -> `climate-action-plan-2024-annex-of-actions#RE/24/1`, `...#RE/24/2` -> `...#RE/24/2`, `...#RE/24/3` -> `...#RE/24/3`, and `...#RE/25/1` -> `climate-action-plan-2025-annex-of-actions#RE/25/1`. The one kept same-reference lineage edge is curated in `action_relationships.yml` with evidence: `climate-action-plan-2023-annex-of-actions#LU/25/1` -> `climate-action-plan-2025-annex-of-actions#LU/25/1` (`carried_forward_to`, method `curated`).

### Notes
- The corrected relationships, deadline and recovered observations are listed in `public/v3.4.0/public-body-actions/README.md`; every 3.3.0 action keeps its identity and its existing column values apart from the four deadline corrections above, and gains the six new columns.

## [documents 3.4.0] - 2026-12-17

Additive (MINOR) bundle-contract change: `index.json` `owl:versionInfo`/`version` 3.3.0 -> 3.4.0; 49 published documents and 2 held documents. No slugs, section keys or paths change.

### Added
- Table rows carry `data-page` when a table continues across a page break.
- Optional `documents.yml` keys `text_alternatives`, `status_glyphs` and `infographic_subset` (no entries curated yet).
- `full.md` keeps `<sup>` and `<sub>` as inline HTML instead of flattening them.

### Changed
- Tables split by a page break are joined into one table; the repeated header rows are dropped (210 tables joined).
- Footnote markers fused to words are restored as superscripts, hyphens at line breaks are restored (383), empty table rows and spans are removed, and inline fragments are merged.
- Heading levels follow the printed numbering (4.1, 4.2.1 and so on).
- Recall guard is hyphen-agnostic and adds a blocking `RepairLowersRecall` check; none fired on the published corpus.

## [semantics, status 2] - 2026-12-17

Additive change. No dataset row, field value or concept URI changed, and no dataset version changed. The vocabulary definitions are active; each source file records the maintainer review of 2026-12-17.

### Added
- Four SKOS vocabularies under `vocabularies/` and `ns/`, each with Turtle, JSON, CSV, CSVW metadata and Markdown: `missingness`, `foi-decision-status`, `foi-requester-type` and `foi-known-issue`. Each has a DCAT record in `catalog/`.
- `semantics/bindings.json`: which dataset fields and values map to which vocabulary concept, with match level, evidence and caveat.
- `semantics/metrics.json`: declarative metric definitions for Motions and Active Travel Allocations, with worked examples stamped with the dataset `content_sha256`.
- `vocabularies/registry.json`: a registry of every vocabulary, with steward, status and known gaps.
- `vocabularies/glossary.md`: a generated glossary that warns where the same field name means different things.
- `llms.txt`: a generated index for LLM agents that lists every dataset and states four analysis rules.
- `schemas/status.schema.json` and `status-errors/<dataset>.json`: a JSON Schema for `status.json` and sanitised error summaries (counts by step and error type only).

### Changed
- `status.json` `schema_version` is now 2. This is additive: every version 1 field keeps its name and type. Each dataset gains `coverage` and `known_limitations`, and `errors` gains an optional `summary_url`.
- The `public-bodies` and `public-body-actions` READMEs mark their count claims, and the public-bodies website count is corrected from 376 to 394.

## [documents 3.3.0] - 2026-12-17

Additive (MINOR) bundle-contract change: `index.json` `owl:versionInfo`/`version` 3.2.0 -> 3.3.0; 49 published documents and 2 held documents.

### Added
- Per-document `toc.json` (inside the bundle and loose) with printed contents, chapter/section titles, title provenance/confidence, page ranges, word counts, `table_word_count`, `md_file` and action counts (null until a document has `actions.json`).
- Loose per-section Markdown at `documents/<doc-slug>/sections/<chapter-slug>/<section-slug>.md`, named by `md_file` in `meta.json` and `toc.json`.
- `meta.json` fields: chapter `number`, `word_count`, `table_word_count`, `title_source`, `title_confidence`; section `title_source`, `title_confidence`, `table_word_count`, `md_file`.
- Section `word_count` now uses the stated tokenisation (every HTML tag boundary is a word separator; tables included) and `table_word_count` counts the subset inside `<table>`.

### Changed
- Section order within a chapter follows source page order; chapter `number` is the printed chapter number while positional `order` and slugs are kept.
- Titles resolve curated `section_titles` -> non-artefact printed/tree title -> first non-artefact heading -> page label; dominant unstructured nodes are reported for re-split review.
- Printed-contents reconciliation re-cut `climate-action-plan-2026-q1-q2-legacy-progress-report`, `climate-action-plan-2025-q2-q3-progress-report`, `climate-action-plan-2025-q4-progress-report` and `climate-action-plan-2024`; `cycle-design-manual-2026` gained 9 section keys (no paths removed). Old-to-new redirect lists are in the archived change folder.
- `assemble_html` and graphic-page outputs were refreshed for the corpus, fixing three previously accepted-loss pages.

## [documents, content only] - 2026-12-16

### Added
- Added the Department of Climate, Energy and the Environment's **Climate Action Plan 2026/2027** (`climate-action-plan-2026-2027`) to the document library: 117 pages, 13 sections, published 2026-12-16 under the `climate-action-plan` policy (`policy_role: action-plan`). The document library now lists 49 published documents and 2 held documents.
- The glossary's pages 3, 6 and 7 are published as lossless graphic pages (page image plus its complete PDF text layer as the long description) because Marker's table reader drops the acronym column on pages 3 and 7 and returns empty cells for page 6. Page 35, a full-page raster governance diagram, is published with its OCR text and listed under `ocr_pages`.
- The plan is an action source: `extract_actions` reads its ten sector Further Actions tables (pages 51-52, 65-66, 76-78, 83-84, 93-94, 106-107) with the new `cap-further-actions` PDF parser, yielding 107 undated actions (`expected_action_count: 107`). The printed BE sequence skips `BE/26/12`; it is left absent rather than guessed. The actions pipeline resolves them as `climate-action-plan-2026-2027#<reference>`; the published `public-body-actions` dataset is unchanged in this release.

### Changed
- No `owl:versionInfo` change. Existing document bundles and document index entries are unchanged apart from the new document and its `policy_role`.

## [motions Meath name merges] - 2026-12-16

Content change: no field, vocabulary, `owl:versionInfo` or count change. The dataset remains 53,519 motions across 27 councils; `motion_id`, `motion_text`, `status`, dates and meeting fields are untouched, and no other council's data changed.

### Changed
- 45 maintainer-confirmed Meath person-name review candidates applied from the name-merge review page (45 confirmed, 0 rejected). `proposer`/`seconder` display forms changed on 280 motions (272 occurrences), including `Michaeal Gallagher` / `Michael Gallager` / `Michael Gallgher` / `M. Gallagher` -> `Michael Gallagher`, `Anne Dillon-Gallagher` / `AnneDillon-Gallagher` / `Dillon Gallagher` -> `Ann Dillon-Gallagher`, `Eddie Fennessy` -> `Edward Fennessy`, `Farrelly` -> `John V. Farrelly`, and nickname/surname-only variants (`William Carey` -> `Willie Carey`, `Leonard` -> `Noel Leonard`, `B. Reilly`/`Brian Reilly` -> `Bryan Reilly`, etc.).
- One review candidate was reversed after checking the official Meath County Council councillor list: the correct surname is `Keogan`, not `Keoghan`. The `Geraldine Keoghan` typo now merges into `Geraldine Keogan`, and the linked councillor identifier is corrected from `meath/geraldine-keoghan` to `meath/geraldine-keogan` (contactyourtd.ie had misspelled the name; a `canonicalize_roster` pin now records the official spelling).
- 115 current-term occurrences of merged forms gained their target's `proposer_councillor_id`/`seconder_councillor_id` (5 distinct councillor identifiers) and one existing identifier was corrected; earlier-term occurrences stay `null`. Merged keys are recorded with manual-review reasons in `persons.json`; all candidates not on Meath remain for later review.

## [motions councillor ids] - 2026-12-15

Additive (MINOR) schema change: `owl:versionInfo` 3.0.0 -> 3.1.0, new release directory `public/v3.1.0/motions/`. No existing field, identifier, vocabulary or count changed; 53,519 motions across 27 councils.

### Added
- Optional `proposer_councillor_id` and `seconder_councillor_id` fields on motion records in both the JSON-LD and CSV (and the per-body/per-district CSVs). Each is an `<authority-slug>/<name-slug>` identifier present only when the occurrence is dated on/after 2024-06-07 and its person is linked to a current-term councillor in the reviewed person registry; omitted in JSON-LD and empty in CSV otherwise. Fields are declared in `public/schemas/motions.schema.json` and `motions.csv-metadata.json`.
- `proposer_councillor_id` and `seconder_councillor_id` are derived from councillor names matched to contactyourtd.ie, an unofficial, independently maintained aggregator; treat as leads to confirm, not proof. The roster itself is not published; only the derived identifiers appear.

### Changed
- Content refresh (same 53,519 motion identifiers, schema and `owl:versionInfo`): 18,990 current-term proposer/seconder occurrences across 11,606 motions now carry a `councillor_id` (649 distinct identifiers); pre-2024, undated and unresolved occurrences stay `null`. Proposer/seconder display forms also follow the reviewed person registry for 3,128 records (roster-backed merges/display changes and earlier reviewed registry merges); motion identifiers, counts and other fields are unchanged. The remaining unresolved cases stay visible in the roster review pack.

## [motions person name normalisation] - 2026-12-15

Content change: no field, vocabulary, `owl:versionInfo` or count change. The dataset remains 53,519 motions across 27 councils; `motion_id`, `motion_text`, `status`, dates and meeting fields are untouched.

### Changed
- `proposer` and `seconder` now use one bare display form per person per council, via the new `normalize_person_names` pipeline step and its committed reviewed registry (`pipelines/minutes_pipeline/steps/normalize_person_names/persons.json`). Titles (`Cllr.`, `Cllr`, `Councillor`, `Comhairleoir`, `Cathaoirleach`, …), punctuation/initial-spacing variants (`D.Bree`, `D Bree`, `O’Grady`/`O'Grady`/`O’ Grady`, `Mac Manus`) are coalesced. Distinct per-body person forms drop from 4,472 to 2,354 for proposers and 4,074 to 2,088 for seconders.
- Reviewed Tier-1 identity merges: 446 reviewed merges (399 initial↔full-name and 47 surname-only, the latter where the surname is unique in the body and occurrences fall inside that person's active date range), each recorded with a reason in the registry. Two further generator candidates were rejected as invalid (an Offaly two-person `and` string wrongly offered as a full name and a Cork City Irish role residue), and the single-person guards exclude multi-person lists, group strings and role-only values from the registry and lookup. Ambiguous initial forms (63), surname-spelling pairs (30) and other ambiguous surname-only forms remain unmerged; resolving them via local-authority councillor lists is deferred in `openspec/changes/archive/2026-12-17-minutes-vocabulary-normalisation/followups.md`.
- Multi-person strings (for example `Cllrs. A. One, B. Two`) are tidied only and never merged into one person; role-only values (`Mayor`, `Cathaoirleach`, `An Leas Ardmhéara`) are kept whitespace-collapsed verbatim, and group/organisation strings (for example `The group: …`, `Sinn Féin Councillors`) are kept verbatim.

## [motions remaining minutes files] - 2026-12-14

Content change: no field, vocabulary or `owl:versionInfo` change. The dataset now has 53,519 motions (was 50,341 after the Wicklow transcript removal; this change stacks on it).

### Added
- 3,178 motions from 236 minutes files collected on 14 December 2026 that had not been extracted before, across all 27 councils. The largest sets are South Dublin (1,085 motions, including its older Word `.doc` minutes), Mayo (266), Wexford (164) and Louth (152). Cavan's Strategic Policy Committee minutes add 50 committee motions under the names their headings use.
- Six meetings whose dates the resolver had refused, dated from their headings: Louth's special Local Property Tax meeting (29 September 2026), three South Dublin meetings (26 June 2020, 13 July 2026, 12 October 2026), Sligo's 2025 annual general meeting (30 June 2025) and Clare's July monthly meeting (13 July 2026; its one motion was already published from an earlier copy of the page).

### Changed
- Committee-name extraction now also reads names that follow "Strategic Policy Committee" in a heading ("Strategic Policy Committee Meeting on Housing, Social Inclusion & Corporate Services"), unwraps "Minutes from ..." headings, and drops a space before a comma. Names already published are unchanged.

### Held back
- Two committee files whose headings name no committee (Cavan SPC, 11 December 2023) or are garbled (Laois Climate Action and Community SPC, June 2026); 38 motions that repeat a motion in another copy of the same minutes; 6 Cork City committee motions not found in their minutes' text.
- Cork County's special meeting of 31 July 2026 records 29 proposed variations by code only (for example `VAR-01-02-01-ALT`); those motions are published with the code as their text, as the minutes record them.

## [motions Wicklow duplicate transcripts] - 2026-12-14

Content change: no field, vocabulary or `owl:versionInfo` change. The dataset now has 50,341 motions (was 50,465).

### Removed
- 124 Wicklow motions from transcripts of ten meetings whose official minutes are already published: 17 May 2021 (45), 14 June 2021 (17), 21 June 2021 (2), 27 July 2021 (6), 4 October 2021 (7), 1 November 2021 (7), 7 February 2022 (8), 13 June 2022 (13), 7 November 2022 (12) and 13 February 2023 (7). Each meeting was checked motion by motion against its minutes, as for the 10 May 2021 transcript removed earlier the same day: the minutes hold the same business, usually in fuller form, and the identifiers of the minutes' motions are unchanged. A few spoken proposals recorded only in a transcript (for example two defeated Local Property Tax rates on 27 July 2021, which the minutes' text does list) are removed with their files; the files are named in `held_back.json`.
- Transcripts with no official minutes of the same meeting stay published (22 March 2021, 12 April 2021, the budget meetings of 29 November 2021 and 28 November 2022, and 5 December 2022).

## [motions Cork City staff reports] - 2026-12-14

Content change: no field, vocabulary or `owl:versionInfo` change. No identifier changed and no motion was removed. The dataset now has 50,465 motions (was 49,157).

Cork City's minutes often record that the council ("An Chomhairle") "considered and approved the report" of a director on a motion. These motions now have the status `carried`. If the council then sent the motion back, amended it or withdrew it, that later step gives the status.

### Added
- 1,308 Cork City motions with a staff report, which were held back until this rule was decided.

### Changed
- The status of 784 published Cork City motions: 754 from `not_recorded` to `carried`, 21 from `not_carried` to `carried`, and 9 from `not_recorded` to `deferred`.

## [motions corrections] - 2026-12-14

Corrections to published records: no field, vocabulary or `owl:versionInfo` change. The dataset now has 49,157 motions (was 49,248).

### Removed
- 91 Wicklow motions, `wicklow/2021-05-05/m001` to `m091`. They came from a draft transcript of the ordinary meeting of 10 May 2021, with the wrong date. The official minutes of that meeting hold the same business, including all 85 development plan amendments, and stay published as `wicklow/2021-05-10/...`.

### Changed
- 10 motions of the Kerry Local Community Safety Partnership were labelled as Corca Dhuibhne district or full council motions. They now have `meeting_type` `committee` and the partnership's name, and their identifiers changed: `kerry/corca-dhuibhne/2026-02-17/...`, `kerry/corca-dhuibhne/2026-04-21/...` and `kerry/2025-12-02/...` are now `kerry/local-community-safety-partnership/<date>/...` with the same motion numbers.
- 2 Kilkenny Local Community Development Committee motions are from 26 September 2025, not 24 September. `kilkenny/kilkenny-local-community-development-committee/2025-09-24/m001` and `m002` are now `kilkenny/local-community-development-committee/2025-09-26/m001` and `m002`.

## [motions 12 more councils] - 2026-12-14

Additive content change: no field, vocabulary or `owl:versionInfo` change. No published motion changed or was removed.

### Added
- 33,712 motions from 1,756 minutes files: full council, municipal district and committee meetings. The dataset now has 49,248 motions from 27 councils (was 15,536 from 15).
- New councils: Cavan, Clare, Cork City, Galway City, Laois, Limerick, Longford, Sligo, South Dublin, Tipperary, Waterford and Westmeath.
- More motions for Cork County, Donegal, Kerry, Kilkenny, Mayo, Meath, Offaly, Wexford and Wicklow. Wexford's 2008 to 2016 files each hold a whole year of meetings, and every motion has the date of its own meeting. This includes Kerry's July 2024 minutes, which had failed extraction before.

### Not included
- 1,308 Cork City motions are held back. The minutes record that the council accepted a staff report on the motion, which is not the same as a decision on the motion.
- 96 Cork City and Tipperary committee motions are held back, because their text was not found in the minutes or is too short to mean anything.
- 29 motions are left out because they repeat a motion in another copy of the same minutes, such as a draft and a signed copy.
- Files with no confirmed meeting date are left out.

### Known limits
- Cork City's minutes list many motions only to send them to a committee. The council did not decide on these, so 1,484 of them that were extracted with another status have the status `not_recorded`.
- Some Tipperary PDFs have margin notes that break up the text of a motion. There the motion text joins the broken lines, so it may not match the PDF's text layer character for character.

## [consultation-feeds 1.0.0] - 2026-12-12

### Added
- Consultation Feeds dataset: one checked RSS feed address per local authority that publishes a feed of its open and upcoming public consultations, with a link to the council's consultation page, the publishing platform (`civiq` or `wordpress`), and the date the address was last checked. 26 of the 31 local authorities are covered; Clare, Cork County, Dún Laoghaire-Rathdown, Leitrim and Wicklow do not publish a usable feed and are named in the dataset README rather than given empty records.
- JSON-LD (single `@context` + `@graph`) and CSV formats for Consultation Feeds, plus an OPML subscription list of all 26 feeds for importing into a feed reader.
- CSVW metadata for the Consultation Feeds CSV.
- JSON Schema for Consultation Feeds.
- DCAT-AP metadata for the Consultation Feeds dataset, related to the Public Bodies dataset via `dct:relation`.
- Hand-kept source register (`reference/consultation-feeds/feeds.csv`), the transform that publishes it (`scripts/transform_consultation_feeds.py`, which fails on an unknown body slug, a duplicate council or feed, an empty field, or an unknown platform), and a hand-run feed checker (`scripts/check_consultation_feeds.py`).

## [motions Louth] - 2026-12-11

Additive content change: no field, vocabulary or `owl:versionInfo` change. No published motion changed or was removed.

### Added
- 798 motions from 84 Louth County Council full-council minutes files (meetings 2014-04-14 to 2026-07-20; 809 raw extracted motions, 798 after canonicalisation). The dataset now has 15,536 motions from 15 councils (was 14,738 from 14).
- Louth is published as `latest/motions/bodies/louth-county-council.csv`. All its motions are labeled `council`; there are no district or committee motions.
- The council website (louthcoco.ie) returned HTTP 500 on 2026-12-11, so minutes posted after October 2026 were not collected.

## [motions Kildare, Kilkenny and Kerry] - 2026-12-10

Additive content change: no field, vocabulary or `owl:versionInfo` change. No published motion changed or was removed.

### Added
- 3,312 motions from minutes files of Kildare, Kilkenny and Kerry that were not extracted before. The dataset now has 14,738 motions from 14 councils (was 11,426).

| Council | Motions | Was | Meeting years | Minutes files with motions |
|---|---|---|---|---|
| Kerry | 2,545 | 576 | 2022-2026 | 75 (was 27) |
| Kildare | 1,848 | 1,170 | 2019-2025 | 99 (was 65) |
| Kilkenny | 1,038 | 373 | 2014-2026 | 99 (was 28) |

- Kerry has 8 Corca Dhuibhne municipal district motions, so it now has a district CSV in `latest/motions/districts/kerry-county-council/`.
- Kilkenny has 138 committee motions, labeled `committee`.
- Kerry's July 2024 minutes are not included: the extraction failed, and the file is held for a manual review.

## [motions 3.0.0] - 2026-12-09

### Changed
- BREAKING: `meeting_type` has a third value, `committee`. The minutes pipeline now sets `meeting_type` from each minutes file (its link text, its file name and its first-page heading), not from the page the file was found on. District and committee minutes that a council publishes on its full-council page were labeled `council` before.
- BREAKING: the `motion_id` and `@id` of a committee motion include the committee slug, and those of a district motion found on a council page include the district slug. 65 identifiers from 2.0.0 changed: 63 Offaly motions, now `offaly/edenderry/<meeting date>/m<NNN>`, and 2 Mayo motions, now under `mayo/tourism-recreation-food-community-engagement-strategic-policy-committee/`.

### Added
- A `committee` field (JSON-LD, CSV and CSVW): the committee a motion was moved at. It is absent for full-council and municipal district motions.
- 52 motions from minutes held back in the previous release: Carlow municipal districts (29), Galway County Loughrea municipal district (17) and Galway County strategic policy committees (6).
- 3 motions of the Galway County 22.06.2026 meeting. The held-back 2026-07 upload had hidden them from the kept 2026-09 upload.

### Removed
- 49 duplicate motions from repeated copies of one minutes document: Wicklow (42, the 17 May 2021 transcript was extracted twice), Mayo (3, the 12 June 2023 minutes at two URLs) and Meath (4, a Ratoath re-upload).

The dataset now has 11,426 motions (was 11,420). Dublin City stays held back: its only source files are 2020-21 LTACC committee minutes from a stale page.

## [motions Carlow and Galway County] - 2026-12-09

Additive content change: no field, vocabulary or `owl:versionInfo` change.

### Added
- Motions from Carlow and Galway County. The dataset now has 11,420 motions from 14 councils (was 11,279 from 12). Each council has its own CSV in `latest/motions/bodies/` and its own file in `motions/`.

| Council | Motions | Meeting years | Minutes files extracted |
|---|---|---|---|
| Galway County | 74 | 2026 | 4 |
| Carlow | 67 | 2026 | 5 |

- Galway County's 22.06.2026 minutes were uploaded twice (2026-07 and 2026-09). The 2026-09 upload is kept and the 2026-07 one (19 motions) is held back.
- Carlow and Galway County contain full council minutes only. Municipal district and strategic policy committee minutes (10 files each) are held back for now, pending a scope check.
- Neither council has municipal district values, so neither has district CSVs.
- Dublin City was extracted but is not published: its source files are 2020-21 LTACC committee minutes, not full council minutes.

## [motions ten more councils] - 2026-12-09

Additive content change: no field, vocabulary or `owl:versionInfo` change.

### Added
- Motions from ten more county councils. The dataset now has 11,279 motions from 12 councils (was 6,341 from Meath and Kildare). Each council has its own CSV in `latest/motions/bodies/` and its own file in `motions/`.

| Council | Motions | Meeting years | Minutes files extracted |
|---|---|---|---|
| Wicklow | 1,858 | 2019 to 2026 | 98 of 98 |
| Mayo | 1,230 | 2022 to 2026 | 47 of 162 |
| Kerry | 576 | 2022 to 2026 | 28 of 77 |
| Monaghan | 443 | 2025 to 2026 | 23 of 23 |
| Kilkenny | 373 | 2014 to 2026 | 28 of 105 |
| Roscommon | 197 | 2025 to 2026 | 15 of 15 |
| Donegal | 114 | 2024 to 2026 | 27 of 40 |
| Cork County | 77 | 2026 | 6 of 10 |
| Offaly | 63 | 2019 to 2026 | 26 of 71 |
| Wexford | 7 | 2026 | 1 of 159 |

- Coverage is partial where fewer files are extracted than found. More files will be added in later releases. Roscommon was extracted with `deepseek-v4.1-flash`, as Meath was. The other nine councils were extracted earlier with an older model and prompt.
- None of these ten councils has municipal district values in its records, so they have no district CSVs. Meath stays the only council with district files.

## [motions Kildare and per-body and per-district CSVs] - 2026-12-09

Additive content change: no field, vocabulary or `owl:versionInfo` change.

### Added
- 1,170 Kildare County Council motions, 2021 to 2025, in `motions.csv`, `motions.jsonld` and `motions/kildare.json` (the combined dataset had Meath only). Kildare holds full-council meetings only, so it has no municipal district files. The extraction predates the `deepseek-v4.1-flash` prompt used for Meath, and 38 of its 106 minutes files are not yet extracted.
- Per-body and per-municipal-district CSV extracts under `latest/motions/`: `bodies/<body-slug>.csv`, `districts/<body-slug>/<district-slug>.csv` and `manifest.json`, with the same columns as `motions.csv`.

## [motions per-authority files content refresh] - 2026-12-09

Content refresh only: no field, vocabulary or `owl:versionInfo` change.

### Changed
- `motions/meath.json` now matches motions 2.0.0: 5,171 motions (was 3,959, the 1.0.0 content), with district-qualified `motion_id`s. Release publication now rewrites these files with the combined dataset.

## [motions 2.0.0] - 2026-12-08

### Changed
- BREAKING: `motion_id` and `@id` for municipal district motions now include the district, `<body slug>/<district slug>/<meeting date>/m<NNN>`. Before, districts meeting on the same day shared identifiers (86 identifiers covered 176 records in 1.0.0). Full-council identifiers keep their form. `municipal_district` is unchanged.

### Added
- 1,213 Meath County Council motions (now 5,171, was 3,959) from minutes files not previously extracted, including annual meetings and meetings up to October 2026. New extraction uses `deepseek-v4.1-flash` and a prompt that copies motion wording from the minutes.

### Removed
- One record, from the Trim Municipal District January 2016 minutes, which was published under 2015-01-15. Documents whose meeting date is in the future, or disagrees with both the link text and the file name, are now held for review (seven documents).

## [active-travel-allocations 1.0.0 content refresh] - 2026-12-07

Content refresh only: no field, vocabulary or `owl:versionInfo` change.

### Added
- 185 records (now 5,060, was 4,875). No record was removed or altered.
- Rows from tables the extractor had been discarding: it read only the largest table on each page, which lost other-funding-stream blocks and section totals.
- Streams that now reconcile after cells the table finder dropped are read from the page, including South Dublin 2022 and Fingal 2024.
- Three streams that differ from the printed total by one euro, approved as reviewed exceptions: Wexford 2022, Campuses, Hospitals, Educational Institutions and Others 2024, and Waterford 2026. The dataset README lists both figures for each.

### Not published
- Wicklow 2025 other-NTA-streams rows (€655,000 against a printed subtotal of €605,000), Galway County 2024 (no printed total), one row printed `€ -`, and 31 rows printed `N/A*`.

## [public-body-actions 3.3.0] - 2026-12-06

### Added
- `action-status-observations.csv` gains `stated_deadline_start`, `stated_deadline_end`, `stated_deadline_precision` and `stated_deadline_quote`: the delivery target the latest progress report states in its free-text update, with the exact sentence it came from. Populated only on the latest observation of an open action.
- `extract_stated_deadlines`, a guarded LLM step in `actions_pipeline`, with a committed response cache so reruns pay only for new text.

### Notes
- MINOR: additive columns. `actions.csv`, the relationships, the milestones and every value of `original_deadline_*` and `reported_deadline_*` are unchanged.
- Precision over recall: ambiguous text yields no date; no date is published unless the quote is a verbatim substring of the update and the label parses through the shared deadline parser.

## [public-body-actions 3.2.0 content refresh] - 2026-12-06

Content refresh only: no field, vocabulary or `owl:versionInfo` change.

### Added
- 94 status observations from the Climate Action Plan 2025 Q2 & Q3 Progress Report annex (34 `Complete`, 60 `Delayed`), for example `AD/25/8` is `Complete`.
- 97 status observations from the Climate Action Plan 2025 Q4 Progress Report annex (23 `Complete`, 74 `Delayed`).
- `action-status-observations.csv` now has 1,189 rows (was 998).
- Neither report states a publication day, so their `as_of` values are upper bounds, not stated dates. Q2 & Q3: `2026-01-31`; Taoiseach written answers of 10 and 17 February 2026 say it was published in January 2026. Q4: `2026-04-16`; the answer of 17 February says it was still being compiled, and one of 16 April cites its results. They will be replaced when exact dates are found.

### Not published
- Two `Discontinued` rows (`AG/23/10`, `JM/24/9`) remain excluded: the status is outside the closed vocabulary.

## [documents 2.0.0] - 2026-12-03

### Changed (breaking)
- Document sections are HTML, not Markdown: `sections/<chapter>/<section>.html`, with no frontmatter (section metadata is only in `meta.json`). Content is a fixed, sanitised subset of HTML with `data-page` on every top-level element and `data-ocr` on machine-read blocks. The visible machine-read note of 1.x is gone. See `pipelines/document_pipeline/document-bundle-contract.md`.
- Text is converted with a different converter (Marker). Tables with merged cells are HTML tables with `colspan`/`rowspan` instead of images, and rasterised graphic pages are assets of kind `g`.
- `meta.json` records the converter and its configuration. `full.html` is new and `full.md` is derived from it.
- Chapter and section addresses change in 13 of the 37 previously published documents. In 10 of them, 115 old section addresses no longer exist (91 now under a different chapter, 12 renamed or moved, 12 with no match). No redirects are provided.

### Added
- The Climate Action Plan 2025 Annex of Actions is now published: 38 documents and 1,332 sections (previously 37 and 1,258). The Climate Action Plan 2023 and its annex stay held.
- A heading printed with nothing under it is published as a section containing that heading.

### Known defects
- In the Code of Practice for recreational craft, sections 1.2.3.2, 1.6.2, 3.1, 7.8, 10.9 and 11.6 show only their heading. Their text is in the PDF but is published under a neighbouring section.
- The same appears to affect EV Charging Infrastructure Strategy section 5.3, and National Investment Framework for Transport sections 1.4, 4.2.3 and 6.3.1: they show only their heading, and the text that belongs to them appears under a neighbouring section. In Moving Together, "Guiding Principles in Developing and Implementing the Strategy" shows only its heading; whether text is misplaced there is not confirmed. The Framework and Moving Together sections were already like this in 1.x.
- Some chapters are still not detected, for example the six "Section N:" chapters of the National Investment Framework for Transport.

## [transport-raci 0.16.0] - 2026-12-01

The level 4 COFOG notation is now readable in the dataset itself, not only in the separate extension vocabulary.

### Added
- `rows.csv` and `raci-wide.csv` have two new columns directly after `cofog_label`: `l4_code`, the level 4 notation of the primary grouping (for example `04.5.1.1`), and `l4_label`, its name. `l4_code` is `x-none` for the one grouping with no COFOG anchor; that means "no anchor", not a missing value.
- `transport-raci.json` grouping nodes carry `l4_code` and `l4_uri`, the term's URI in the `cofog-1999-x-transport` vocabulary. The JSON Schema declares both as required.

### Changed
- **Breaking.** `rows.csv` columns are now `row_id`, `activity`, `grouping_id`, `cofog_code`, `cofog_label`, `l4_code`, `l4_label`, `stage`, `coverage`, `assessed_lines`.
- **Breaking.** `raci-wide.csv` columns are now `row_id`, `assignment_id`, `activity_id`, `activity`, `grouping_id`, `cofog_code`, `cofog_label`, `l4_code`, `l4_label`, `stage_id`, `stage`, `variant`, `evidence`, `jurisdiction`, `R`, `A`, `C`, `I`, `sources`, `public_note`, `no_local_authority_role`.
- `grouping_id`, `cofog_code` and `cofog_label` are unchanged: the grouping ID stays the join key to the `transport-activity` vocabulary and the COFOG code stays the official class the level 4 term extends.
- Published at `public/v0.16.0/transport-raci/`. Earlier version folders stay in place unchanged.

## [cofog-1999-x-transport 0.1.0] - 2026-12-01

The first COFOG 1999 level 4 extension: the transport RACI's groupings, published as terms beneath the official classes.

### Added
- `cofog-1999-x-transport.json`, `cofog-1999-x-transport.csv`, `cofog-1999-x-transport.csv-metadata.json` and `cofog-1999-x-transport.ttl`: 31 project-defined terms, such as `04.5.1.1` "Road network infrastructure", anchored on eleven COFOG 1999 classes.
- The resolver page [`/ns/cofog-1999-x-transport/`](https://data.publicinformation.ie/ns/cofog-1999-x-transport/), a vocabulary README, and a DCAT record at `public/catalog/dataset-cofog-1999-x-transport.ttl`.
- Each term is `skos:exactMatch` its transport activity vocabulary grouping, and the grouping matches back.
- A link from the `cofog-1999` README, resolver page and catalogue record to the extension.

### Changed
- No change to `cofog-1999.json`, `.csv`, `.csv-metadata.json` or `.ttl`: the official vocabulary still has 188 terms, the same notation set and the same URIs, and `https://data.publicinformation.ie/ns/cofog#<code>` still means the COFOG 1999 concept.
- No published SPC record changes, and the SPC meetings schema's COFOG enum still holds 188 codes.

## [transport-raci 0.15.0] - 2026-12-01

### Added
- Each grouping in `transport-activity.ttl` is `skos:exactMatch` its term in the new COFOG 1999 level 4 extension, for example `RT1` matches `cofog-1999-x-transport#04.5.1.1`. Grouping URIs do not change.

### Changed
- **Breaking (data).** Grouping `X6` "Education and school-facility functions" moves from COFOG division `09` to class `09.6.0` "Subsidiary services to education", whose UNSD note covers the operation or support of transportation for students. The placement stays `candidate`, so the link stays `skos:related`. `rows.csv` and `raci-wide.csv` show `09.6.0` for `X-10` and `X-11`, whose primary grouping is `X6`, and the activity-level COFOG links for `X-10`, `X-11` and `X-12` follow it.
- `groupings.csv` gains a stable `l4_code` column: the four-segment level 4 notation of each grouping, or `x-none` for the one grouping with no COFOG anchor.
- Published at `public/v0.15.0/transport-raci/`. Earlier version folders stay in place unchanged.

## [transport-raci 0.14.0] - 2026-11-30

Changes from the first public review of the published CSVs.

### Added
- `rows.csv` and `raci-wide.csv` have three new columns: `grouping_id`, `cofog_code` and `cofog_label`. They give the activity's primary grouping and the COFOG 1999 class of that grouping. The label comes from the COFOG vocabulary when the files are built. Grouping `X7` has no COFOG class, so its COFOG cells are empty.

### Changed
- **Breaking.** `raci-wide.csv` columns are now in this order: `row_id`, `assignment_id`, `activity_id`, `activity`, `grouping_id`, `cofog_code`, `cofog_label`, `stage_id`, `stage`, `variant`, `evidence`, `jurisdiction`, `R`, `A`, `C`, `I`, `sources`, `public_note`, `no_local_authority_role`. `assignment_id` is still the unique key: it differs from `row_id` when a row has variants.
- **Breaking.** `rows.csv` columns are now `row_id`, `activity`, `grouping_id`, `cofog_code`, `cofog_label`, `stage`, `coverage`, `assessed_lines`.
- **Breaking.** Party plain labels no longer start with "the", and each starts with a capital letter, so the R, A, C and I cells sort by name. For example, "the Department of Transport" is now "Department of Transport", and "the elected members of Meath County Council" is now "Elected members of Meath County Council". Proper names keep their own form (`daa`).
- **Breaking.** Every human-readable label starts with a capital letter. Evidence plain labels are now "Set by law", "Stated in official guidance or observed practice", "Assumed by default (…)", "Not yet confirmed" and "Not yet assessed". The evidence label `UNVERIFIED` is now "Unverified". Coverage in `rows.csv` is now `Assessed` or `Not assessed`. IDs and URIs do not change, and the coverage codes in `transport-raci.json` stay `assessed` and `not assessed`.
- The public notes are rewritten in plain English. Every legal citation, number, date, source ID and row ID from the 0.13.1 note is kept exactly.
- Published at `public/v0.14.0/transport-raci/`. Earlier version folders stay in place unchanged.

## [transport-raci 0.13.1] - 2026-11-30

### Added
- A JSON Schema for `transport-raci.json`, published at <https://data.publicinformation.ie/schemas/transport-raci.schema.json> and linked from the catalogue, the README and `llms.txt`.

### Changed
- The CSVW metadata files are enriched with column descriptions, datatypes, required flags, list separators and foreign keys.
- `assessed_lines` is now typed integer for CSVW readers.
- In the `raci-wide` CSVW metadata, `activity`, `stage` and `evidence` are now typed string rather than uri, because they hold labels.
- The version list in `llms.txt` is fixed; 0.11.0 and 0.12.0 were missing.
- No data change. Every CSV is identical to 0.13.0, and `transport-raci.json` differs only in its `version` field.
- Published at `public/v0.13.1/transport-raci/`. Earlier version folders stay in place unchanged.

## [transport-raci 0.13.0] - 2026-11-30

### Added
- Ten rows completing the funder retags and the ZEVI transition.
  - `RT-26.S15`: the council monitors shared micromobility performance and operator data, as the Department's advice note for local authorities recommends. R=LA-CE; A=LA-CE; C=TP; I=LA-M.
  - `RT-34.S15`: the council completes an accessibility audit report and monitors the scheme after implementation, using the National Transport Authority's Infrastructure Equality Guidance. R=LA-CE; A=LA-CE; C=NTA; I=LA-M.
  - `AT-02.S15`: the Department reviews airport surface access under the 2015 National Aviation Policy; there is no airport in Meath. R=DAA; A=DoT; C=LA-CE; I=IAA.
  - `X-03.S15`: the executive reviews school warden provision; a change to the arrangements is reserved under section 96 of the Road Traffic Act 1961. R=LA-CE; A=LA-CE; C=AGS; I=LA-M.
  - `X-09.S3` and `X-09.S15`: public lighting is funded from the council's own resources. The elected members are Accountable for the budget line; the executive monitors the service and the Road Management Office supports the Public Lighting Energy Efficiency Project reporting. The project is a separate regional capital programme.
  - `X-12.S15`: the Road Safety Plan 2025-2027 provides for an annual review by the Road Safety Working Together Group and a report to the Transportation Strategic Policy Committee. R=LA-CE; A=LA-CE; C=RSA; AGS; I=LA-M.
  - `X-16.S15`: the annual report under section 50 of the Local Government Act 1991 must report development contributions paid or owing and how they were spent. The executive prepares it and the members adopt it, a reserved function.
  - `X-07.S5G` and `X-07.S15`: on 30 March 2026 the infrastructure functions of Zero Emission Vehicles Ireland moved to Transport Infrastructure Ireland, and the Department allocates funding to the Authority as the Approving Authority for local-authority EV schemes. R=LA-CE; A=TII; I=DoT.
- Sources W12S-05 to W12S-09. No new variant.
- Provisions FR-39 to FR-46.

### Changed
- Assessed rows move from 595 to 605 of 613; published lines from 645 to 655; open rows from 18 to 8.
- The notes on `X-07.S1`, `X-07.S3` and `X-07.S4` record the March 2026 transition; `X-07.S3` remains with the Department because it retains the budget.
- Published at `public/v0.13.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.13.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.12.0] - 2026-11-30

### Added
- The three remaining single rows, completing the gap list.
  - `X-07.S8`: the council does not acquire land for a public charging hub. Under the lease model in the Regional and Local EV Charging Network Plan it leases its own site to the charge point operator, which takes the site interest. A lease for more than one year is a disposal of local-authority land under section 183 of the Local Government Act 2001, so the elected members may resolve that it not proceed or proceed on specified terms. The executive prepares and executes the lease.
  - `RT-15.S2`: the National Transport Authority's Greater Dublin Area Transport Strategy 2022-2042 is the network and investment planning line for interchanges (measures INT5 and INT6). The Navan town centre interchange was funded by the Authority through Project 2040 and aligned with the strategy. The Authority is Accountable; the council and the Department of Transport are consulted.
  - `RT-20.S6`: for a private freight application the planning authority is the competent authority for environmental impact assessment and appropriate assessment at first instance under the Planning and Development Act 2024 (sections 208, 212, 217, 223, 229 and 236). The Commission is the competent authority on appeal or for development under Chapter 4 of Part 4. The provisions commenced on 26 November 2026.
- Sources W12S-01 to W12S-04. No new variant.
- Provisions FR-36 to FR-38.

### Changed
- Assessed rows move from 592 to 595 of 613; published lines from 642 to 645; open rows from 21 to 18.
- Published at `public/v0.12.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.12.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.11.0] - 2026-11-29

### Added
- Eleven rows completing the competing-accountable and policy-owner themes, on the evidence in `reference/transport-raci/coverage_research_competing.md`.
  - `RT-01.S6` splits by proposer. Under section 50(1)(c) of the Roads Act 1993 and regulation 42 of the Habitats Regulations, the body that proposes the development is the competent authority for environmental assessment: Transport Infrastructure Ireland for `tii-works`, the council for `part-8-route`.
  - `RT-12.S1`, `RT-12.S5` and `RT-12.S5G`: the Department of Transport owns the policy and accepts the Cycle Design Manual, and the National Transport Authority prepares it. The Authority states that it has no statutory power to set standards.
  - `RT-34.S5`: the council audits the accessibility of the transport infrastructure it owns, using the National Transport Authority's Infrastructure Equality Guidance.
  - `RT-28.S13a` and `RT-28.S14` split by operator type. Passenger operator rules and prosecutions are the Authority's (Public Transport Regulation Act 2009); haulage rules are the Minister's (Road Traffic and Transport Act 2006 s.2(6)) and haulage enforcement the Road Safety Authority's.
  - `X-15.S13a`: the Minister makes the driver and vehicle regulations (Road Traffic Act 1961 ss.11 and 42), with the Road Safety Authority developing the standards. `X-15.S14`: the Authority enforces them.
  - `AT-02.S1`: the 2015 National Aviation Policy puts airport surface-access policy with the Department of Transport.
  - `X-03.S1`: the school warden arrangements are a reserved function, so the elected members set the local policy.
- Sources W11S-01 to W11S-06. No new variant.
- Provisions FR-29 to FR-35.

### Changed
- Assessed rows move from 581 to 592 of 613; published lines from 628 to 642; open rows from 32 to 21.
- Published at `public/v0.11.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.11.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.10.0] - 2026-11-29

### Added
- Six rows for bus stop furniture and shelters, on the evidence in `reference/transport-raci/coverage_research_bus_stops.md`.
  - `RT-14b.S5`: the council designs the stop works to the National Transport Authority's standards and prepares the site; the Authority supplies the shelter. The council is Accountable and the Authority is consulted.
  - `RT-14b.S5G`: the Authority accepts the stop into the Bus Stop Enhancement Programme and specifies the shelter it supplies through its contractor. The shelters are NTA-managed assets, so the Authority is Accountable for the acceptance.
  - `RT-14b.S6`: the council records the exemption basis for the shelter and carries out environmental impact assessment and appropriate assessment screening for the traffic works.
  - `RT-14b.S7a` (`s38-route`): not engaged. Local authority development in its functional area is exempted development, and a bus shelter installation below the EUR 126,000 threshold prescribed for Part 8 (article 80(1)(k) of the 2001 Regulations) is not Part 8 development. The section 38 determination is the consent route; a scheme above the threshold would need a members' resolution.
  - `RT-14b.S7b`: bus shelters are traffic calming measures under section 38 of the Road Traffic Act 1994, so the council makes the traffic works determination as an executive function, with Garda consultation.
  - `RT-14b.S7c`: where the works require an environmental impact assessment or an appropriate assessment, the council applies to An Coimisiún Pleanála.
- One source, W10S-01 (article 80 of the Planning and Development Regulations 2001). No new variant.
- One provision, FR-28.

### Changed
- Assessed rows move from 575 to 581 of 613; published lines from 622 to 628; open rows from 38 to 32.
- Published at `public/v0.10.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.10.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.9.0] - 2026-11-29

### Added
- Thirteen rows that depended on a sibling line, route or instrument, on the evidence in `reference/transport-raci/coverage_research_siblings.md`.
  - `RT-10.S2`: TII manages the greenway programme and is its Approving Authority; local authorities propose, design and deliver as Sponsoring Agencies.
  - `RT-11.S2`: the council's Active Travel Office plans cycle parking under the NTA's active travel allocation.
  - `RT-13.S2` and `RT-17.S2`: the NTA's integrated implementation plan under section 13 of the Dublin Transport Authority Act 2008 is the network and investment planning line.
  - `RT-13.S7a` and `RT-13.S7b`: a council-delivered bus priority variant, evidenced by the Navan 2030 Part 8 application that included a bus gate. Part 8 is reserved to the members; the s.38 traffic works route is executive.
  - `RT-21.S2`, `RT-21.S13a` and `RT-21.S14`: local freight access planning is executive; Meath's loading bays are parking bye-laws, a reserved function under section 36(5) of the Road Traffic Act 1994; traffic wardens enforce them under the Local Authorities (Traffic Wardens) Act 1975. HGV weight restrictions are a separate executive instrument.
  - `RT-25.S2`: two variants. TII makes bye-laws for national managed roads (section 9A of the Road Traffic Act 2004); the council reviews and makes bye-laws for other national roads with TII's consent.
  - `AT-02.S2`: airport surface access is planned by the airport operator; there is no airport in Meath, so this is a representative-body line.
  - `X-07.S6`: electric vehicle charging points and small hubs are exempted development under Classes 29A and 29B of the Planning and Development Regulations 2001 (S.I. No. 115 of 2021).
  - `X-09.S2`: public lighting is own-resource revenue; the annual budget is adopted by resolution, so the members are Accountable.
- Five sources: the Meath active travel programme, the Navan 2030 Part 8 notice, Meath's loading bays and parking bye-laws, the Local Authorities (Traffic Wardens) Act 1975, and S.I. No. 115 of 2021.
- A variant, `la-delivered-bus-priority`.
- Eleven provisions, FR-17 to FR-27.

### Changed
- Assessed rows move from 562 to 575 of 613; published lines from 608 to 622; open rows from 51 to 38.
- Published at `public/v0.9.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.9.0`. Earlier version folders stay in place unchanged.

### Left open
- `X-07.S8` (land and rights acquisition for a charging hub) stays unassessed: no instrument says whether the council acquires the land or rights, or the charge point operator obtains the site interest.

## [transport-raci 0.8.0] - 2026-11-29

### Added
- Eleven rows that depended on a local plan or on the assessment of one.
  - Six policy rows now cite the county development plan: `RT-21.S1` (freight access and delivery), `RT-22.S1` (parking and kerbside), `RT-32.S1` (Local Transport Plans), `RT-33.S1` (road asset policy), `X-02.S1` (parking control) and `X-13.S1` (port access roads). The plan is made by the elected members by resolution (Planning and Development Act 2000 s.12(7)), so the members are Accountable and the executive prepares and implements it.
  - `X-12.S1` cites the Meath Road Safety Plan 2025-2027, prepared by the Road Safety Officer with the Road Safety Working Together Group and approved by the full plenary in December 2025.
  - `RT-39.S1` records the winter service plan as an executive function: no enactment reserves it to the members, who are consulted through the Transportation SPC.
  - `RT-32.S6`, `X-06.S6` and `X-08.S6` record the strategic environmental assessment and appropriate assessment screening of a local plan. The council is the authority that prepares the plan, so it carries out the assessment; the work is executive and the members adopt the plan. The EPA and the Department are consulted as environmental authorities.
- Eight sources: the development plan movement strategy, Planning and Development Act 2000 s.12, the Meath Road Safety Plan and its adoption, the winter service plan, S.I. No. 435 of 2004, S.I. No. 436 of 2004, S.I. No. 477 of 2011 reg 42, and the Meath plan-level environmental assessments.
- Four provisions: FR-13 (development plan policies), FR-14 (road safety plan), FR-15 (winter service plan) and FR-16 (SEA and AA of local plans).

### Changed
- Assessed rows move from 551 to 562 of 613; published lines from 597 to 608; open rows from 62 to 51.
- Published at `public/v0.8.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.8.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.7.0] - 2026-11-29

### Added
- Five compulsory purchase rows (`RT-03.S8`, `RT-06.S8`, `RT-09.S8`, `RT-35.S8`, `X-13.S8`). Making a compulsory purchase order is an executive function: section 149(4) of the Local Government Act 2001 makes every function that is not reserved executive, Schedule 14 does not list compulsory purchase, and confirmation of the order stays with An Coimisiún Pleanála. The evidence level is "Default (s.149(4))", not "Statute", because the Act supplies the default rather than naming the function.
- Ten rows of `X-11` (bicycle parking on school and campus property). School cycle parking is delivered by Green-Schools under the Safe Routes to School Programme, funded by the Department of Transport with the National Transport Authority and local authorities as partners; the school is the site owner and maintains the parking. The deliverer is Accountable as a third party under the new `green-schools-delivery` variant, which also records that Part 8 is not engaged because the works are not the council's own development.
- Nine rows of `X-04` (low-emission zones and congestion charging) record no council role. A congestion charge is introduced, set and reviewed by the Minister for Transport under S.I. No. 601 of 2024, and a vehicle low-emission zone needs legislation; Moving Together (2026) recommends a review of powers.
- Five rows of `X-05` (transport-related air pollution and noise). The air quality management plan is a reserved function (Air Pollution Act 1987 s.46(5)); the council is the action planning authority for major roads and the noise-mapping body for major non-national roads (S.I. No. 549 of 2018), monitors air quality (s.54) and delivers low-noise surfacing through its roadworks programme.
- A party, the Environmental Protection Agency, the national authority for environmental noise and the competent authority for ambient air quality.
- Seven sources: Local Government Act 2001 s.149(4), the Air Pollution Act 1987, S.I. No. 549 of 2018, S.I. No. 180 of 2011, S.I. No. 601 of 2024, Moving Together (2026), and the Meath noise action plan with the council's Annual Report 2024.

### Changed
- Assessed rows move from 522 to 551 of 613; published lines from 568 to 597.
- Published at `public/v0.7.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.7.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.6.0] - 2026-11-29

### Added
- Fourteen rows of `RT-20` (road freight and logistics facilities) now assessed, from research showing that freight facilities in Meath are provided by the private sector. The council's roles are policy and planning: `S1` and `S2` carry two variants each (national freight policy led by the Department of Transport and the NTA; the county development plan, made by the elected members with the executive preparing it), `S5G` records the council agreeing planning conditions, and `S7c` records appeals to An Coimisiún Pleanála. Ten rows (`S3`, `S4`, `S5`, `S7a`, `S8` to `S12`, `S15`) record no council role, with a third party Accountable as provider under a planning permission. `S6` stays not assessed.
- A party, "Freight and logistics operators", a category used as Responsible or Consulted only.
- Two variants, `national-freight-policy` and `development-plan`, and five sources: the Meath County Development Plan section on freight, Ireland's Road Haulage Strategy 2022-2031, TII's Service Area Policy 2023, TII's 2022 submission on the strategy and the NTA's Greater Dublin Area Transport Strategy chapter on freight.

- Sixteen rows of `RT-15` (road transport interchanges) and `RT-16` (passenger information infrastructure). Interchanges: the NTA funds and approves the Navan town centre scheme, and the council designs, screens, consents under Part 8, acquires land and delivers. Passenger information: the NTA allocates the Bus Stop Enhancement Programme funding, and the council designs, approves stop locations, screens and builds under section 38 of the Road Traffic Act 1994. `RT-16.S7a` records that Part 8 is not the route, because bus poles are exempted development and shelters are section 38 works.
- Four sources: the Meath Part 8 register, the NTA bus stops page, S.I. 269/2023 with circular PL 05/2023, and section 38 determination reports from Leitrim and Clare.

### Changed
- Assessed rows move from 492 to 522 of 613; published lines from 536 to 568.
- Published at `public/v0.6.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.6.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.5.0] - 2026-11-29

### Added
- Four rows now assessed. `RL-02.S7a`: no local-authority role; metro and light rail works under a railway order are exempted development, with Transport Infrastructure Ireland Accountable. `RT-01.S7a`, split into two variants: works by or on behalf of TII are not engaged (s.19(6) Roads Act 1993), and council works on a national road follow the Part 8 members' resolution route. `X-03.S3`: school wardens are funded from the council's own budget, with the elected members Accountable through budget adoption (Local Government Act 2001 ss.103 and 131).
- Two sources: the Meath County Council Annual Budget 2026 and Local Government Act 2001 ss.103 and 131.

### Changed
- `X-09.S3` and `X-09.S15` (public lighting) reopened to not assessed. The 2026 council budget shows lighting funded from own resources (EUR 4.59m spend against EUR 23 income), which contradicts the Department of Transport grant lines. Assessed rows move from 491 to 492 of 613; published lines from 534 to 536.
- Published at `public/v0.5.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.5.0`. Earlier version folders stay in place unchanged.

## [transport-raci 0.4.0] - 2026-11-29

### Added
- Five rows now assessed from the "funder unknown" research. `RT-35.S5G`: the Department of Transport is the Approving Authority for regional and local road projects, with business cases and tenders approved by Department inspectors for Specific and Strategic grant schemes. `RT-01.S15`: TII receives the completion and ex-post reports for national road projects. `RT-39.S15` (DoT Inspectorate verification variant): the Department verifies grant-funded winter and severe-weather works. `RT-36.S15`: licence close-out after the guarantee period for works by others on public roads. `RT-25.S15` (other national roads variant): the council reviews speed limits, with TII informed. Assessed rows rise from 486 to 491 of 613; published lines from 529 to 534.
- Three sources: the Department's regional and local roads stage-gate presentation, the Department's Annual Report 2025 and its speed limit guidelines (chapter 4).

### Changed
- Published at `public/v0.4.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.4.0`. `v0.3.0/`, `v0.2.0/` and `v0.1.0/` stay in place unchanged.

## [transport-raci 0.3.0] - 2026-11-29

### Added
- Two parties from the published public-bodies dataset, each linked by `skos:exactMatch`: `DPC` (Drogheda Port Company) and `MARA` (Maritime Area Regulatory Authority). The party vocabulary grows from 25 to 27 terms.
- 35 rows now assessed, closing the whole "council as harbour authority or pier owner" theme. `WT-02` (own, operate and maintain local authority piers and harbours) and `WT-03` (provide and maintain local water transport facilities) are recorded as no-role findings naming Drogheda Port Company, because the statutory harbour limits under the Harbours Act 1996 run to the southern limit of Bettystown and the Mornington high water mark. `WT-05` (administer local harbour and marine asset arrangements) now names the council: the elected members make the Foreshore Bye-Laws and the executive enforces them. `WT-04.S3` is assigned to Waterways Ireland, matching its sibling rows. Assessed rows rise from 451 to 486 of 613; published lines from 494 to 529.
- Seven sources for the port research, including S.I. No. 424/2017, the substituted Drogheda harbour limits, the Meath Foreshore Bye-Laws and MARA application MUL240011.

### Changed
- The commercial-port rows (`WT-01`) are re-lined. They previously named the Department of Transport as a representative Accountable body and said "Meath has no commercial port and no port company". Drogheda Port Company is now Accountable for planning, design, construction, operation, maintenance and monitoring; its registered office and its statutory harbour limits are in County Meath, and the proposed Bremore port is in the county. The Department of Transport keeps the policy stage.
- Published at `public/v0.3.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.3.0`. `v0.2.0/` and `v0.1.0/` stay in place unchanged.

## [transport-raci 0.2.0] - 2026-11-29

### Added
- Four parties from the published public-bodies dataset, each linked by `skos:exactMatch`: `IE` (Iarnród Éireann), `CRR` (Commission for Railway Regulation), `IAA` (Irish Aviation Authority) and `DAA` (daa plc). The party vocabulary grows from 21 to 25 terms.
- 83 rows now assessed: 16 with a council role (consulted at strategy, planning or consent) and 67 recorded as `NO_ROLE` with the accountable body named. They cover heavy railway infrastructure, railway passenger and freight services, railway freight interchanges, railway safety regulation, airport and airfield infrastructure, regional air services, local aerodrome administration, commercial port infrastructure and local water services. Assessed rows rise from 368 to 451 of 613; published lines from 411 to 494.
- The public notes on the airport, port and water rows say when the named body is representative rather than the owner, because Meath has no airport, commercial port or local water service.

### Changed
- Published at `public/v0.2.0/transport-raci/`; the catalogue download links and `owl:versionInfo` move to `0.2.0`. `v0.1.0/` stays in place unchanged.
- The party table is hand-extended after the handoff migration when a ruled line needs a body the handoff did not supply; the migration test asserts the handoff's parties survive rather than byte-comparing the table.

## [spc-meetings 2.0.0] - 2026-11-28

### Changed
- MAJOR: transport agenda items carry `groupings`, a JSON-LD array and a pipe-separated CSV column declaring its separator, holding `transport-activity` grouping IDs such as `RT1`, `RT2` and `RL3`. Published at `public/v2.0.0/spc-meetings/`; `v1.2.0/` stays in place.
- The groupings are mapped from the transport subdomain tags the classification step already recorded, through the committed crosswalk `pipelines/spc_pipeline/reference/transport_subdomains.json`. No paid step was re-run; no decision, item key or attendance record changed. The groupings are coarser than the retired tags: national and regional roads both become `RT1`, and an active-travel item is tagged `RT2` and `RT3`.
- `vocabularies/transport-subdomain.csv` and its CSVW metadata are unchanged and stay published. The vocabulary is retired: `vocabularies/transport-subdomain.ttl` marks every term `owl:deprecated` with a `dct:isReplacedBy` link, `vocabularies/transport-subdomain.md` is its human page, and `ns/transport-subdomain/` resolves the term URIs to a retirement notice. One tag, `svc/light-rail`, has no replacement grouping and is recorded as such with its reason rather than mapped to the nearest term.

### Removed
- The `subdomains` field in `items` (CSV column, JSON-LD property and CSVW description), replaced by `groupings`.

### Documentation
- The SPC meetings README, `GET_THE_DATA.md` and `get-the-data.html` link `transport-activity` and say the groupings are mapped from the retired subdomain tags and are coarser than them.

## [transport-raci 0.1.0] - 2026-11-28

### Added
- New analytical dataset [Transport RACI](latest/transport-raci/README.md):
  who is Responsible, Accountable, Consulted and Informed for local transport
  activities and lifecycle stages, analysed for Meath County Council only.
  Every line carries its evidence (`statute`, `source`, `default-s149-4` or
  `unverified`) and its sources; rows with no assessment are published as
  `not assessed`, never as "no role".
- Four vocabularies under `public/vocabularies/`, each as JSON, CSV with CSVW
  metadata, SKOS Turtle and a README: `transport-stage`, `transport-activity`
  (groupings and activities in one scheme, linked to COFOG 1999 by URI),
  `transport-raci-party` (linked to `public-bodies`) and
  `raci-evidence-level`. Each namespace resolves at `ns/<vocabulary>/`.
- The dataset is published at `latest/transport-raci/` and `v0.1.0/transport-raci/`,
  with a wide reading view, coverage rows, nested JSON, `llms.txt` and a
  hand-reviewed methodology. A DCAT record is at
  `catalog/dataset-transport-raci.ttl`.
- The master tables are committed under `reference/transport-raci/`, with the
  one-off migration in `scripts/migrate_transport_raci_handoff.py` and the
  single writer `scripts/build_transport_raci.py` (with `--check`).

### Notes
- This is analysis by PublicInformation.ie, not official or republished data.
  It is not legal advice. Roles still awaiting a ruling are not published and
  are listed in the README.
- Scenario, finding and decision references stay internal; published notes
  cite only sources and boundary rules.

## [cofog-1999 vocabulary] - 2026-11-28

### Added
- The COFOG 1999 classification is now published as a first-class vocabulary,
  not only the flat CSV. New files under `public/vocabularies/`:
  [cofog-1999.json](https://data.publicinformation.ie/vocabularies/cofog-1999.json) (scheme metadata, the nested
  divisions → groups → classes tree and a flat concept index, with each
  class's collective/individual service type),
  [cofog-1999.ttl](vocabularies/cofog-1999.ttl) (SKOS: one concept per term,
  the `skos:broader` hierarchy, and a `skos:scopeNote` on each class), plus a
  README at [cofog-1999.md](vocabularies/cofog-1999.md) and a DCAT record at
  `catalog/dataset-cofog-1999.ttl`.
- Term URIs (`https://data.publicinformation.ie/ns/cofog#<code>`) now resolve:
  `ns/cofog/` serves a page naming the vocabulary, listing the ten divisions
  and linking every distribution.
- All four vocabulary files (JSON, CSV, CSVW metadata, Turtle) are generated
  by `scripts/build_cofog_vocabulary.py` from the pinned UNSD reference, with
  a `--check` mode that fails when a committed file drifts.

### Notes
- The CSV keeps its existing four-column shape (`uri`, `notation`, `name`,
  `description`) and is byte-identical to the previous file; the CSVW metadata
  is unchanged.
- No published SPC record changes: the SPC schema's COFOG enum, and every
  record under `latest/spc-meetings/` and the versioned releases, are exactly
  as before. The SPC vocabulary build no longer writes `cofog-1999` (the root
  script owns it) but still writes the attendance, decision and
  transport-subdomain vocabularies.

## [spc-meetings 1.2.0] - 2026-11-27

### Added
- Two more committees: Kildare County Council's Transport, Mobility and Open Spaces SPC and Westmeath County Council's Planning, Regeneration & Transportation SPC, minutes for 2025 and 2026. Wicklow and Monaghan block non-browser clients and are not covered.
- `meetings` carries `text_source` (`text_layer`, `ocr` or `mixed`) and `ocr_engine` (the engine and settings, empty when no page was OCR'd). Most Kildare and Westmeath minutes are scanned images; they are read by OCR (Tesseract). Meath's meetings are `text_layer`.
- Vocabulary terms: attendance status `absent` and attendee categories `guests` and `absent` (Kildare prints "Not Present" apart from "Apologies"; it is not folded into apologies), and a new `spc-text-source` vocabulary.
- Each rendered minutes file's front matter carries `text_source` and, for OCR'd meetings, `ocr_engine`.

- 42 decisions in total (25 new, all with newly allocated IDs; no Meath decision ID or topic changed). 14 proposers and seconders named only by surname ("Cllr Farrell") are withheld with their `*_unresolved` flag set, because the pipeline resolves only full names. Three items' topics are withheld (`CofogGroupNotSpanned`). Kildare 6 February 2025 has no attendance rows (`attendance_published: false`): "Joseph Knox" is not in the register.

### Changed
- MINOR: additive fields and vocabulary terms. Published at `public/v1.2.0/spc-meetings/`; `v1.1.0/` is unchanged. Meath meetings gain only `text_source: text_layer` and an empty `ocr_engine`.
- For `ocr` and `mixed` meetings "verbatim" means verbatim to the OCR text. OCR can misread words, accents and bullet marks, so the source PDF (`source_url`, `source_sha256`) is authoritative. A page whose OCR confidence is below the pipeline's threshold is never published.
- The `status` and `category` columns document the new values. The dataset README lists every council covered, its source page and the attribution.

## [spc-meetings 1.1.0] - 2026-11-26

### Added
- `decisions.csv` now carries `item_key`, `proposer_unresolved` and `seconder_unresolved`, so a decision joins its item even when two items share a number, and a consumer can tell "not named" from "named but withheld". `items.csv` carries the `item_id` already present in `items.jsonld`.
- The JSON Schema closes every record type (`additionalProperties: false`) and declares `item_id`, `item_key` and the unresolved flags. CSVW marks the pipe-separated arrays with `"separator": "|"` and `"null": ""`.

### Changed
- MINOR: additive fields and a closed schema. Published at `public/v1.1.0/spc-meetings/`; `v1.0.0/` remains the previous release.
- A proposer or seconder is withheld when the named person is not printed in the item text or is not recorded present. The decision still publishes, with the field null and the matching `*_unresolved` flag true.

### Documentation
- The dataset README, catalogue record and the three discovery pages now state the real coverage: Meath County Council's Transportation and Urban Regeneration committee, six meetings, February 2025 to May 2026. The catalogue adds `dct:spatial` and `dct:temporal`.
- The dataset README now has the dataset URI, versioning, a field table per file, null and withheld semantics, a "People named in this dataset" statement, attribution, and a note that Meath's own re-use terms are unconfirmed.
- Decision IDs are now allocated from a committed registry, so a `decision_id` stays the same however the extraction is re-run. No published ID changed. A number can be absent from a meeting (a retired decision); it is never reused.
- Added `minutes/index.md`, which the catalogue's "Verbatim minutes" distribution now points at (the `minutes/` directory has no index on Pages).

### Fixed
- Extraction prompt `spc-items-v4`: a purely procedural item is always 01.1.1 with no subdomains, at most two subdomains per item, a note that another body decided something is not extracted as a committee decision, and a proposer named in the decision sentence is recorded. Content refresh, no schema change. 2025-11-20 `d03` now quotes its full sentence, and item topics change in 5 meetings.
- A decision that approves the minutes and also does something substantive is no longer discarded as a minutes approval.
- A duplicate or unknown item key, a blank or duplicated decision, a division COFOG code, or a group code not justified by the item's detail now withholds the affected data (or fails the meeting) instead of publishing it.

## [spc-meetings 1.0.0] - 2026-11-26

### Added
- A new dataset, `spc-meetings`: Meath County Council's Transportation and Urban Regeneration Strategic Policy Committee meetings from February 2025 to May 2026. It publishes meetings, people, attendance, agenda items with COFOG 1999 topics, official decisions as verbatim quotes, and one verbatim Markdown file per meeting.
- A new pipeline, `pipelines/spc_pipeline/`, with eight steps from the local-authority list to the export, plus committed committee, people, COFOG and transport-subdomain reference data and a `status.py` funnel view.
- `public/catalog/dataset-spc-meetings.ttl`, `public/schemas/spc-meetings.schema.json`, `scripts/transform_spc_meetings.py`, the vocabularies (`cofog-1999`, `transport-subdomain`, `spc-attendance-status`, `spc-attendance-mode`, `spc-attendee-category`, `spc-decision-type`), and discovery links.

### Notes
- MAJOR: initial publication of a new dataset at schema version 1.0.0. No existing dataset is modified.
- Attendance is withheld for a whole meeting when any printed name cannot be resolved to the committed register; the meeting record then carries `attendance_published: false`.
- Topics or a single decision are withheld when the model's response violates a closed list or the verbatim-quote check; the rest of the meeting still publishes.
- `extract_spc_items` is a paid step and needs explicit permission per run; results are cached by source sha256, model and prompt version.

### Fixed
- Verbatim minutes now keep attendance role text printed as a separate fragment: 24 entries across the six files, for example "Martin Murray (MM), DOS" and the full "Footpath Extension Programme & Abandonment of unused public roads". The render word check now compares the words read from the PDF pages with the words recovered from the final Markdown and also checks the attendance block, so role text that fails to reach the minutes stops that meeting's render instead of being dropped silently.
- Removed decision `meath/transportation-urban-regeneration/2025-11-20/d01`: it recorded a Plenary Council adoption noted under Matters Arising, not a decision of this committee. The meeting's other decision IDs are unchanged.
- Items 7.0 and 9.0 of 2025-05-27 ("No update") are now `01.1.1` with no subdomains, as the topic spec requires for procedural items. Extraction now withholds an item flagged procedural whose primary COFOG code is not `01.1.1`.

## [datacatalogue-gov-ie-links 1.0.0] - 2026-11-20

### Added
- A new dataset, `datacatalogue-gov-ie-links`: 76 links from Irish public bodies to their organisation page on datacatalogue.gov.ie, the Public Service Data Catalogue. Each record carries the organisation's slug, display name and URL, its dataset count and self-description where the source provides them, and the `public-bodies` `@id` it resolves to. 58 of the 85 listed organisations matched by name, 18 more resolved through a reviewed override, and 9 were dropped as unresolved.
- A new pipeline, `pipelines/datacatalogue_pipeline/`, with three steps (`fetch_datacatalogue_orgs`, `match_public_bodies`, `apply_overrides`) and a reviewed `override.json`.
- `public/catalog/dataset-datacatalogue-gov-ie-links.ttl`, `public/schemas/datacatalogue-gov-ie-links.schema.json`, `scripts/transform_datacatalogue_links.py`, and the dataset README, CSVW metadata and discovery links.

### Notes
- MAJOR: initial publication of a new dataset at schema version 1.0.0. No existing dataset is modified.
- A separate dataset from `data-gov-ie-links`, on purpose: data.gov.ie publishes open datasets, while datacatalogue.gov.ie inventories the data public sector bodies hold, including "protected data" under the EU Data Governance Act.
- Overrides exist mainly because the catalogue carries the name a body had when its page was created: departments renamed since do not match on name alone, and several bodies are listed under their Irish name.
- Successor bodies (Commission for Aviation Regulation, Science Foundation Ireland) are left unlinked rather than pointed at the body that absorbed them.
- The source publishes no reuse licence; its pages carry only "© Government of Ireland".

## [staff-numbers 1.0.0] - 2026-11-20

### Added
- A new dataset, `staff-numbers`: 220 rows of full-time-equivalent (FTE) staff numbers for the 2025 Q4 reporting quarter, from the Department of Public Expenditure's public service numbers file. 173 rows are linked to 172 public bodies via their `public-bodies` `@id` (96 `exact`, 29 local-authority `rule`, 48 reviewed `override`); 47 are kept as `unmatched` rows (aggregates, sub-units and rows awaiting review) so the published FTE sums to the source total.
- A new pipeline, `pipelines/staffnumbers_pipeline/`, with three steps (`fetch_staff_numbers`, `match_public_bodies`, `apply_overrides`), a reviewed `override.json`, and `scripts/transform_staff_numbers.py`.
- `public/catalog/dataset-staff-numbers.ttl`, `public/schemas/staff-numbers.schema.json`, the CSVW metadata and the dataset README.

### Notes
- MAJOR: initial publication of a new dataset at schema version 1.0.0. No existing dataset is modified.
- Single quarter only; the source holds a quarterly series back to 2008 that is not published in this release.
- Matching is deterministic (exact normalised name, or local-authority rewrite). There is no fuzzy threshold: near-misses are decided by a person and recorded in `override.json`.
- The licence of the source file has not been confirmed.

## [active-travel-allocations 1.0.0] - 2026-11-15

### Added
- A new dataset, `active-travel-allocations`: 4,875 project-level grant allocations from the National Transport Authority's annual Active Travel Investment Grant programme, 2022–2026 (990 / 1,156 / 833 / 913 / 983 records). Each record carries the year, recipient, project code and name, the allocation in whole euro, the funding stream (`active_travel` or `other_nta_streams`), and the source document, digest and page. Local-authority recipients link to their `public-bodies` `@id`.
- A new pipeline, `pipelines/activetravel_pipeline/`, with ten steps from the committed publication list to the export, plus a `status.py` funnel view. The 2022 Annex 1 (programme budget) is cached for provenance but never extracted as project rows.
- `public/catalog/dataset-active-travel-allocations.ttl`, `public/schemas/active-travel-allocations.schema.json`, `scripts/transform_active_travel_allocations.py`, and the dataset README, CSVW metadata and discovery links.

### Notes
- MAJOR: initial publication of a new dataset at schema version 1.0.0. No existing dataset is modified.
- Coverage is deliberately partial where a document's own arithmetic does not confirm it: 11 recipient funding streams are withheld across 2022–2026 (most because later editions declare money for other-NTA-streams blocks whose project rows they do not print). The dataset README lists them, and each is reported by the pipeline with both sums and the difference.
- Nine 2022 amount cells where a project name overflows into the amount column are recovered from `row_repairs.json`, each confirmed by the section's declared total.

## [public-body-actions 3.2.0] - 2026-11-12

### Added
- A new table, `action-milestones.csv` (215 rows), with one record per interim milestone of an action, split from `original_deadline_milestones` (for example SMP 2026-2030 action 4 gives two dated milestones). Each row has an id, ordinal, due label, start, end, precision (`quarter` or `year`) and the milestone text. The CSVW, JSON Schema (`ActionMilestone`), JSON-LD and DCAT metadata describe it.

### Notes
- MINOR: additive. `actions.csv`, the observations and the relationships are unchanged, and `original_deadline_milestones` keeps its text.
- A date is published only where the plan states one; 8 SMP 2026-2030 actions carry one undated milestone. Known miss: SMP 2022-2025 action 20 has a year with no delimiter and stays inside the previous milestone.

## [public-body-actions 3.1.0] - 2026-11-10

### Added
- Dated status observations for Climate Action Plan actions, read from the Department of the Taoiseach's quarterly XLSX status annexes (2023 Q1 to 2026 Q1&Q2: 719 observations). Each observation is dated from its report's publication date and attributed to the plan edition that declared the action.
- Eight Climate Action Plan progress reports are now linked to their annex and observe the 2023, 2024 and 2025 Annexes of Actions, and a new document, the Q1 and Q2 2026 Progress Report on Legacy Actions, is published.

### Notes
- MINOR: records only. No field, type or status-vocabulary change; transport observations and all declared actions are unchanged.
- Excluded and logged, not published: `AG/23/10` (`Discontinued`, 2024 Q1&Q2), because the closed status vocabulary cannot express it; two observations (`EL/23/10A`, `EL/23/10B`) whose printed references do not match the plan's `EL/23/10/A` and `EL/23/10/B`.
- The Q2&Q3 2025 and Q4 2025 reports have no curated publication date, so they contribute no observations (the `Discontinued` row on the Q2&Q3 2025 Legacy sheet is among those not read).
- 64 observations whose annex text differs from the declared action's text are published and flagged for review.

## [documents, content only] - 2026-11-08 (OCR)

### Added
- The Climate Action Plan 2025 Q1 and Q4 progress reports are now published. Their full-page image pages (Q1: 1, 20, 24; Q4: 16 pages) are read with OCR (Tesseract) by a new opt-in `ocr_pages` pipeline step, and each affected section opens with a note that its text is machine-read and may contain recognition errors. `meta.json` sections list these pages as `ocr_pages`.
- No `owl:versionInfo` or contract-version change. All other document bundles and index entries are unchanged; the Climate Action Plan 2023 stays held.

## [documents, content only] - 2026-11-08

### Added
- 9 Climate Action Plan documents (the 2024 and 2025 plans and 7 quarterly or half-yearly progress reports) added to the document library. The Climate Action Plan 2023 (poor structure detection, held back) and the Q1 2025 and Q4 2025 reports (full-page images with no extractable text, pending OCR) are listed under `failed` (`not_publishable`).
- No `owl:versionInfo` change. Existing document bundles are unchanged; no actions or statuses are extracted for the climate documents.

## [public-bodies, documentation only] - 2026-11-07

### Documented
- Documented the `parent_id` / `government_department_id` distinction (README, schema descriptions); no field or version change.

## [public-body-actions 3.0.0] - 2026-11-09

### Changed (breaking)
- `action_number` changes from integer to text (coded references such as `EL/23/6/A`). Existing transport `action_id` values are unchanged.
- `original_deadline_label` may be null where a plan prints no deadline; `original_deadline_precision` is null where the printed timeline cannot be parsed, in which case the label holds the printed text.

### Added
- Climate Action Plan 2023, 2024 and 2025 annexes of actions: 445, 126 and 82 actions (653 in all). CAP 2024 and CAP 2025 hold only new high-impact actions, not each plan's full roadmap.
- New `actions.csv` fields `action_reference_printed` and `action_flags`.
- New relationship value `part_of` and new family value `structure`.

### Fixed
- Transport text fields carry the table ligature repairs.
- "-" sub-action text is inherited from the parent action.
- One curated misprint correction (BE/23/38).

## [public-body-actions 2.1.0] - 2026-11-07

### Added
- `original_deadline_label`, `original_deadline_milestones`, `action_text_clean` on actions and `progress_text_clean` on status observations.
- `annual` and `ongoing` values for `original_deadline_precision` and `reported_deadline_precision`.

### Fixed
- Action `…2022-2025#20` final deadline 2023 → 2025.

### Documented
- `latest_status` null semantics ("not yet reported", not "unknown") and the `parent_id`/`government_department_id` distinction.

## [Unreleased] - 2026-10-18

### Fixed
- `foi_subject` was being read from a stale hand-maintained inclusion list, so 49 bodies that foi.gov.ie lists as subject to FOI (including Atlantic Technological University, Avista CLG, Carriglea Cairde Services, CMETB) were published as `foi_subject=false` / `foi_scope=NoScope`. The published flag now follows the same resolved inclusion set the FOI pipeline crawls: `foi_subject=true` 229 -> 278.
- Four bodies that the register holds but foi.gov.ie's directory omits — the Agri Food Regulator, the External Oversight Body, Fiosru (Garda Ombudsman) and the Protected Disclosures Commissioner — had been dropped from the FOI-subject set and lost their FOI page, email and disclosure-log data. They are restored via a curated `inclusion_overrides.json`, which is unioned with the foi.gov.ie-derived set on every run.
- `website` was empty for Forensic Science Ireland, the Health and Safety Authority and the Road Safety Authority: the step that resolves website URLs discarded a correct candidate whenever its fetch failed, including when the site merely bot-blocked the crawler. FSI's crawled `website_url_url` also carried an unrelated IBEC page; it is now `https://forensicscience.ie/`. HSA and RSA publish `website_url_verified=true` — their sites are live but serve a WAF challenge to non-browser clients, so the crawler cannot confirm them.
- `website` recovered for 8 further bodies whose register-matched gov.ie URL had been discarded by the same fault (Agrifood Regulator, Digital Hub, IDA Ireland, OPLR, SPIPO, VCI, Dept of Rural and Community Development, OAG) and for 5 county councils whose manual overrides had never propagated. Bodies with no website anywhere: 507 -> 491.

### Changed
- The published dataset is regenerated by the FOI pipeline's `export_status` step again. The publisher had no caller, so `public/` had been frozen while the pipeline moved on — which is how a wrong crawled URL survived in both the `v2.0.0/` and `latest/` snapshots. As a result this release also carries catch-up changes to FOI page, email and disclosure-log columns that drifted while the artifacts were stale.
- CSV row order now follows `find_public_bodies` (which is stable and id-ordered); the previously published CSV had been generated from a different body ordering. Same 883 bodies, no additions or removals.

## [documents 1.2.0] - 2026-10-17

### Added
- `detection_method` gains a new value `toc`: documents without a PDF outline now split on their own Table of Contents, using TOC titles as canonical headings and font rules only as a disambiguator (with a numbered-heading supplement and a match-rate gate, falling back to the previous cascade otherwise). Bundle contract bumped 1.1.0 → 1.2.0 (MINOR — a new `detection_method` value).

## [Unreleased] - 2026-10-06

### Changed (breaking)

- Host migration: every published identifier under the retired legacy hosts now resolves under the canonical base URI `https://data.publicinformation.ie` (dataset `@id`s, `Base URI`s, curl/fetch examples, schema `$id`s, vocabulary term URIs, catalog URLs, and repository links now point at GitHub). The same entity keeps the same path — only the host prefix changed — but consumers matching on the old host strings must update. The previously immutable `v1.0.0/` and `v2.0.0/` snapshots were rewritten once for this move; their record content is untouched.
- The documents bundle is re-published as the transport policy documents (`public/documents/index.json` + per-document bundles), now covering only the curated transport-policy PDFs that convert fully (documents with coverage gaps are listed under `failed` in `index.json`). `index.json` (bundle contract 1.1.0) gains `policy_id` and `policy_role`.

## [public-body-actions 2.0.0] - 2026-10-13

### Removed
- 12 rows from the "Statement of Strategy" (Department of the Environment, Climate and Communications) plan: it is outside the transport policy inventory that now defines the document corpus.
- Published actions: 198 -> 186. Action extraction is now scoped to curated action-plan documents.

## [transport-policies 1.0.0] - 2026-10-13

### Added
- Transport Policies dataset: the 21 transport policies, strategies and codes of practice defining the transport document corpus, with `has_document` / `doc_slugs` linking each to its curated PDFs (curated in the documents pipeline; see `documents/index.json` for whether each is published or listed under `failed`)
- CSVW metadata, JSON Schema and DCAT-AP entry

## [public-bodies 1.0.0] - 2026-07-02

### Added
- Public Bodies dataset (Slice 1) with all 883 known public sector organizations
- JSON-LD (single `@context` + `@graph`) and CSV formats for Public Bodies
- CSVW metadata for the Public Bodies CSV
- JSON Schema with `enum` constraints tied to the `body-type` and `foi-scope` vocabularies
- Controlled vocabularies: `body-type` (3 terms), `foi-scope` (2 terms) — trimmed to terms actually backed by pipeline data
- DCAT-AP metadata for the Public Bodies dataset, with corrected primary source and dereferenceable base URIs
- Versioned (`v1.0.0/`) and `latest/` directory structure

## [foi-request-files 1.0.0] - 2026-07-02

### Added
- FOI Request Files dataset with all 1593 known disclosure log source files (PDF/Excel)
- JSON-LD (single `@context` + `@graph`) and CSV formats for FOI Request Files
- CSVW metadata for the FOI Request Files CSV
- JSON Schema with `file_type` enum
- DCAT-AP metadata for the FOI Request Files dataset, related to the Public Bodies dataset via `dct:relation`
- Versioned (`v1.0.0/`) and `latest/` directory structure, versioned independently of Public Bodies
- Each record's `public_body` field links to the same `@id` published in the Public Bodies dataset

## [foi-disclosures 1.0.0] - 2026-07-10

### Added
- FOI Disclosures dataset with all 60,177 known individual FOI request records extracted from disclosure log files
- JSON-LD (single `@context` + `@graph`, with a root-level `version` field) and CSV formats for FOI Disclosures
- CSVW metadata for the FOI Disclosures CSV, including `|`-delimited array column documentation
- JSON Schema for FOI Disclosures
- DCAT-AP metadata for the FOI Disclosures dataset, related to the Public Bodies dataset via `dct:relation`
- `latest/`-only directory structure (no permanent `v1.0.0/` copy) — this dataset does not guarantee old versions' exact bytes remain fetchable, unlike the rest of the catalog; see the dataset README's Versioning section
- Each record's `public_body` field links to the same `@id` published in the Public Bodies dataset
- `known_issues`/`missing_columns` published per record as data-transparency confidence signals

## [data-gov-ie-links 1.0.0] - 2026-07-11

### Added
- data.gov.ie Links dataset linking public bodies to their organisation page on Ireland's open data portal (data.gov.ie)
- JSON-LD (single `@context` + `@graph`) and CSV formats for data.gov.ie Links
- CSVW metadata for the data.gov.ie Links CSV
- JSON Schema for data.gov.ie Links
- DCAT-AP metadata for the data.gov.ie Links dataset, related to the Public Bodies dataset via `dct:relation`
- Versioned (`v1.0.0/`) and `latest/` directory structure, versioned independently of Public Bodies
- Each record's `public_body` field links to the same `@id` published in the Public Bodies dataset
- Source fetched live from data.gov.ie's CKAN REST API on every pipeline run, matched against Public Bodies by fuzzy name matching (threshold 0.90) via the shared `src/lib/body_matching.py` helper

## [lobbying-ie-links 1.0.0] - 2026-07-13

### Added
- lobbying.ie Links dataset linking public bodies to their page on Ireland's Register of Lobbying (lobbying.ie), with a point-in-time count of lobbying returns filed against each body
- JSON-LD (single `@context` + `@graph`) and CSV formats for lobbying.ie Links
- CSVW metadata for the lobbying.ie Links CSV
- JSON Schema for lobbying.ie Links
- DCAT-AP metadata for the lobbying.ie Links dataset, related to the Public Bodies dataset via `dct:relation`
- Versioned (`v1.0.0/`) and `latest/` directory structure, versioned independently of Public Bodies
- Each record's `public_body` field links to the same `@id` published in the Public Bodies dataset
- Source fetched live from lobbying.ie's public JSON API on every pipeline run, matched against Public Bodies by fuzzy name matching (threshold 0.90) via the shared `src/lib/body_matching.py` helper

## [documents 1.0.0] - 2026-08-11

### Added
- Documents dataset: large public-interest PDFs (transport strategies, statutory reviews, policy reports) split into per-section Markdown plus extracted figures, one reproducible `bundle.tar.gz` per document
- `public/documents/index.json` library manifest — one record per published document with page/chapter/section/figure counts, `bundle_sha256` and `source_sha256` for provenance and skip-if-unchanged caching
- Bundle interior fixed by `docs/superpowers/specs/2026-08-10-document-bundle-contract.md`: `meta.json` (navigation tree), `llms.txt`, `full.md`, `sections/<chapter-slug>/<section-slug>.md`, `assets/<figure-id>.webp` — `llms.txt` and `full.md` also published loose alongside the bundle
- DCAT-AP metadata for the Documents dataset, related to the Public Bodies dataset via `dct:relation`
- Each document's `public_body_id` field, where set, is a real id from the Public Bodies dataset
- Curated via a hand-authored `documents.yml`; first document is the National Transport Authority's Greater Dublin Area Transport Strategy 2022–2042
- A document that fails to build (e.g. a coverage gap) is omitted from `index.json`'s `documents` array and listed under `failed`, never half-published

## [public-body-actions 1.0.0] - 2026-08-29

### Added
- Public Body Actions dataset: three tables — `actions.csv`, `action-status-observations.csv`, `action-relationships.csv` — covering the Department of Transport's Sustainable Mobility Policy corpus (the 2022-2025 plan, its four progress reports, and the 2026-2030 plan)
- One CSVW `TableGroup` covering all three tables, declaring the foreign keys between them
- JSON-LD (single `@context` + `@graph`) and a JSON Schema with a `$defs` entry per table
- Controlled vocabularies: `action-status` (5 terms, with `first_seen_in` recording when each term entered the series) and `action-relationship` (7 terms, with `family`)
- DCAT-AP metadata for the dataset

### Removed
- `public/documents/actions.json` — the flat, document-centric action list published by `extract_actions`. Superseded by the `public-body-actions` dataset, which carries `public_body_id`, stable `action_id`s, original-vs-reported deadlines and a status history per action. This is a breaking change to a published path.

### Known limitations
- `action-status-observations.csv` includes observations only from the Year One progress report. Year Two, Year Three and the Final progress report use a table format the shared `extract_pages` table-header detection does not yet parse (`UnknownReportFormat`), so their observations are correctly skipped rather than fabricated. Tracked as a follow-up.
- Within Year One's own annex, only 5 of 24 annex tables carry a header this step recognizes, yielding 15 observations from roughly 67 total annex data rows; the other 19 tables are logged individually as `UnrecognisedAnnexTable` (page/table context in `errors.json`) so the gap is auditable rather than silent. Same underlying class of gap as above, tracked alongside it.
- A small number of Year One observations use a status term ("At Risk of Delay") not yet in the published `action-status` vocabulary; correctly omitted (`UnknownStatusValue`) pending a vocabulary decision.

## [motions 1.0.0] - 2026-09-10

### Added
- Motions dataset with all 3,959 motions recorded in the ingested meeting minutes of Irish local authorities (Meath County Council to date)
- JSON-LD (single `@context` + `@graph`) and CSV formats for Motions
- CSVW metadata for the Motions CSV
- JSON Schema with `status` and `meeting_type` enums
- Controlled vocabulary: `motion-status` (6 terms)
- DCAT-AP metadata for the Motions dataset, related to the Public Bodies dataset via `dct:relation`
- Versioned (`v1.0.0/`) and `latest/` directory structure, versioned independently of Public Bodies
- Each record's `public_body` field links to the same `@id` published in the Public Bodies dataset, resolved through the permanent slug machinery rather than the minutes pipeline's own body slug

## Template

For future entries, use this template:

```markdown
## [X.Y.Z] - YYYY-MM-DD

### Added
- [Feature description]

### Changed
- [Change description]

### Fixed
- [Bug fix description]

### Removed
- [Removal description]
```
