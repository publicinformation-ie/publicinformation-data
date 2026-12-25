# keep_published_motions

Keeps every published motion as it is and adds motions only from minutes files that were never published. Free and deterministic: no model calls.

## Why

A language model extracts the motions, so extracting a file again gives other wording. Motion numbers follow the record order, so they change too. Step outputs are gitignored, so one checkout can hold a different extraction from the one that was published. This happened in December 2026: 281 files were published on 10 and 11 December from extractions that the main checkout did not have. They were extracted again there on 13 December, and 210 of them came back with other wording. A normal run would then have changed about 1,400 published motions.

For a file that is published, the published motions are the source of truth.

## What it does

1. Reads the published motions from `public/motions/*.json` **at the last commit** (`HEAD`), not from the working tree, which can hold unreviewed output. It stops if the count differs from `public/latest/motions/manifest.json`, or if a file is a Git LFS pointer.
2. Keeps all of them, with their ids and wording. This includes motions whose file is no longer in the pipeline.
3. Does not add pipeline motions from a published file. `metadata.published_files_with_different_pipeline_output` lists the files where the two differ, for information. Two cases also go to `errors.json`:
   - The file has no published motion of that meeting date (for example, a yearbook file that gained a meeting). Dates are compared, not ids, because some committee slugs have changed.
   - The pipeline still has every published motion of the file word for word, and another motion of the file fails the `GarbledText`, `CommitteeMotionNotConfirmed` or `RepeatedMotion` check. So a held motion stays listed after the rest of its file is published.
4. Adds motions from other files. If the meeting already has published motions, the new ones are numbered after the highest published number.
5. Leaves out, and counts in `metadata.left_out`:

| Reason | In `errors.json` | Meaning |
|---|---|---|
| `HeldBack` | no | The body or file is in `export_motions/held_back.json`. |
| `CopyOfPublishedDocument` | no | `dedupe_minutes_files` found that the file is a new upload of a published one, and more than 70% of the words match a published motion of the same body and meeting date in that file. |
| `UnmatchedMotionInCopy` | yes | Such a new upload has a motion of a published meeting that matches none of its published motions. Motions of other meetings in the file are treated as new. |
| `UnpublishedMeetingInPublishedFile` | yes | See point 3. |
| `AlreadyPublished` | no | The meeting already has a published motion with identical text (ignoring case and spacing). |
| `RepeatedMotion` | yes | More than 70% of the words match a motion in another copy of the same meeting's minutes. |
| `GarbledText` | yes | The text or a name has wrongly decoded characters. |
| `CommitteeMotionNotConfirmed` | yes | A committee motion is not found in the minutes, or has under 5 words. |

**Limit:** if a published file was extracted again with other wording, the checks in point 3 are not repeated for it, because most of its differences are new wordings. A motion held from such a file is then no longer listed. The same applies to a held motion whose words match more than 70% of a published motion of its own file.

The step always runs, because a new commit can change the published motions without changing its input. `--public-body` has no effect on it.

## To change a published motion

- **A person's name:** use the name review in `normalize_person_names`. That step runs after this one, so it also reaches published motions.
- **Remove a file or body:** add it to `export_motions/held_back.json`. If this removes all of a body's motions, list the body, or `scripts/transform_motions.py` stops.
- **Correct a motion:** edit `public/motions/<slug>.json`, commit it, then run from this step and run `scripts/transform_motions.py`.

## Input

- `canonicalize_motions/output.json`
- `classify_meeting_scope/output.json` (minutes text) and `dedupe_minutes_files/output.json` (duplicate notes)
- `public/motions/*.json` and `public/latest/motions/manifest.json` at `HEAD` (`--published-ref` to use another commit)

## Output

- `output.json`: `metadata` and `results`, the published motions followed by the added ones.
- `errors.json`: motions left out that a person should check.
