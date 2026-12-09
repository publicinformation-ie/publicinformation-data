# classify_meeting_scope

Labels each minutes document with the meeting it records: a full council meeting, a municipal district meeting, or a committee meeting. The step drops no record. It is free and deterministic: it makes no model calls.

## Why

Councils publish district and committee minutes on the same page as their full council minutes. Before this step, the label came from the page. Only a record from a district page got the label `municipal_district`. District and committee minutes on a council page were labeled `council`. Motions from these meetings are valid motions, so the step labels them and does not exclude them.

## What it does

The step reads three signals in this order, and the first signal that names a scope decides:

1. The link text on the council page.
2. The file name.
3. The heading: the first 400 characters of the text. Later text often cites other bodies, so the step does not read it.

These words in a signal name a municipal district: "Municipal District", "Metropolitan District", "Borough District" and "MD".

These words name a committee: "Committee", "SPC", "Strategic Policy Committee", "LTACC", "Corporate Policy Group" and "Joint Policing". If the signal also contains "Full Council" or "Plenary", it does not name a committee. A document with no scope signal is a `council` document.

If the page record already has a `municipal_district`, the step keeps it.

The district name is the place name that appears most often next to "Municipal District". The step counts names in the link text, the file name and the first 1,500 characters of the text. Offaly headings list each member as "Edenderry Municipal District", so the count picks the district and not a member's name. The committee name comes from the heading. "SPC" is written out as "Strategic Policy Committee", and a heading in capitals is title-cased, so that one committee gets one name.

## Output

Each record passes through with these fields added or set:

| Field | Value |
|---|---|
| `meeting_scope` | `council`, `municipal_district` or `committee` |
| `meeting_scope_via` | `page`, `link_text`, `file_name`, `heading` or `default` |
| `municipal_district` | The district name, or `null` |
| `committee` | The committee name, or `null` |

`errors.json` has an `UnnamedMeetingScope` note for a district or committee document with no name found. The record is kept, and `canonicalize_motions` uses `municipal-district` or `committee` as its id segment.

## Scope

`--public-body` labels one body and merges the result back into the existing output.
