# resolve_meeting_date

Gives each minutes document one confirmed meeting date. The date is part of every motion's permanent identifier, so the step holds a doubtful date and does not guess. It is free: it makes no model calls.

## What it does

1. **Split year files** (`yearbook.py`). Wexford publishes one PDF for each year from 2008 to 2016. A file with meeting headings for five or more dates becomes one record per meeting, with `meeting_part` set. Each page has a line with its meeting's date, and the step uses these lines to check the split.
2. **Use a date checked by hand**, if `override.json` has one for the file.
3. **Find the date** (`date_resolver.py`): the date from `find_minutes_files`, then the date the model read, then the day and month in the heading with a year that agrees with the link text.
4. **Check the date.** A date that fails a check is held.

## Errors

| `error_type` | Meaning |
|---|---|
| `UnresolvedMeetingDate` | No full date was found. |
| `FutureMeetingDate` | The date is in the future. |
| `ContradictoryMeetingDate` | The year is in neither the link text nor the file name. |
| `ConflictingMeetingDate` | The heading gives another date, or its weekday fits another date in the link text or file name. |
| `MissedMeetingHeading` | Pages in one part of a year file show another meeting's date. That meeting is held. |
| `UnplacedMotion` | A motion in a year file fits more than one meeting. That motion is held. |

## override.json

A list of `{file_url, meeting_date, reason, source_method: "manual", overridden: true}`. Read the minutes before you add one, and give the evidence in `reason`.
