# canonicalize_motions

Fan-in that turns `extract_motions` output into a flat list of canonical motion records — deterministic, stateless, no network.

## What it does

For each extracted record (each with a `motions` list or `null`):

1. **Join** `public_body_id` to the authority's `slug`/`name` from `find_local_authorities` (a sibling step). An id with no matching authority is an error (`UnknownAuthority`).
2. **Assign a composite id** `<slug>/[<district or committee slug>/]<meeting_date>/m<NNN>`. The second segment is the district slug for a municipal district meeting and the committee slug for a committee meeting. A council meeting has no second segment. `NNN` is a zero-padded 3-digit sequence numbered by order of appearance across all documents of one meeting.
3. **Deduplicate** identical motion text within the same meeting.
4. **Map the status** to the closed set via `map_status` (`CANONICAL_STATUSES`): `carried`, `carried_as_amended`, `not_carried`, `withdrawn`, `deferred`, `not_recorded`. Aliases (`defeated`/`lost` → `not_carried`, `amended` → `carried_as_amended`, …) are normalised.
5. **Correct motions that were only sent to a committee** (`referrals.py`). Cork City lists motions under "approved the referral to the relevant Committee of the following motions". The council approved the referral and did not decide on the motions, so their status becomes `not_recorded`. A withdrawn motion stays `withdrawn`. `output.json` `metadata.referred_to_committee` has one note per changed motion, with its extracted status.
6. **Read the decision on a staff report** (`staff_reports.py`, Cork City only). "An Chomhairle considered and approved the report … on the following motion" means the motion is `carried`: "An Chomhairle" is the council (ruling of 14 December 2026). A later step in the same item decides instead: sent back or deferred, amended, or withdrawn. If the council only considered or noted the report and took no later step, the status is `not_recorded`. `output.json` `metadata.decided_by_staff_report` has one note per changed motion.
7. **Set the meeting type** from `meeting_scope` (`council`, `municipal_district` or `committee`), written by `classify_meeting_scope`. A record without `meeting_scope` falls back to the earlier rule: `municipal_district` when a district is set, else `council`.
8. **Repair one encoding fault** (`text_repair.py`). Some Sligo pages hold UTF-8 text that was read as Latin-1, so "manager’s" shows as garbled characters. The fault reverses exactly. Text that does not decode is left as it is.

## Fail-closed policy

- An **unmappable `status_label`** becomes `not_recorded` **plus** an `errors.json` entry (`UnknownStatusLabel`) — never a silent default.
- A **missing/unresolved `meeting_date`** excludes the motion (it cannot get a stable id) **plus** an error (`MissingMeetingDate`).
- A district or committee meeting with **no confirmed name** is held with an error (`MissingMeetingName`).
- A document whose LLM extraction **failed** (`motions: null`) produces no canonical motions and an error (`NoMotionsExtracted`).

## Input

- `extract_motions/output.json` (generated upstream)
- `find_local_authorities/output.json` (sibling step, for `slug`/`name`)

## Output

`output.json` — `{ metadata, results: [...] }`, a flat list of canonical motion records with `motion_id`, `public_body_id`, `public_body_slug`, `public_body_name`, `municipal_district`, `committee`, `meeting_date`, `meeting_type`, `source_file_url`, `motion_text`, `proposer`, `seconder`, `status`.

## Notable files

- `errors.json` — per-motion/per-document canonicalization errors.
- `--public-body` scoping uses `merge_replacing_body` (Shape-b merge-back), matching `extract_disclosures_canonicalize_rows`.
