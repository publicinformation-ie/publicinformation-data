# Append-only step writer: design

Approved in conversation on 2026-12-28.

## Why

`IncrementalWriter.append()` rewrites the whole `output.json` after every item. For a
full forced run that is about 266 GB of writes across nine FOI steps and 773 GB across
three minutes steps (calculated from the current outputs). Six of those FOI steps need
about 7 seconds of work without the rewrites. File size is not the cause: the largest
output (143 MB) loads or saves in about half a second.

## Goals

- Write each item once during a step, and `output.json` once at the end.
- See progress and errors while a step runs.
- Keep finished items after a crash, including paid LLM and OCR results.
- Leave `output.json` and `errors.json` in today's format and place.

## Non-goals

- No new storage format or database. No change to published data.
- No automatic stop after too many errors.
- Network, OCR and LLM time is unchanged.
- `document_pipeline` steps that collect errors in memory and write them at the end stay
  as they are: about 50 items per run, so there is little to gain.

## Approaches

1. **Append-only partial file, one final write (chosen).** Small change in one place;
   every reader of `output.json` is unaffected.
2. Save every N items: still quadratic, and loses up to N items in a crash.
3. SQLite or Parquet: loses readable files and diffs, and over 100 scripts read
   `output.json`, to speed up loads that already take under a second.

## Behaviour

**Files.** While a step runs, its folder holds `output.partial.ndjson` (a header line, then
one line per append, holding its records, the keys it replaced and the dirty IDs added since
the last line) and `errors.partial.ndjson` (one line per logged batch). Both are gitignored:
they can hold unredacted source text. An append is one line, so it is kept or lost as a
whole; an incomplete last line is dropped, and any other unreadable line stops the run. If a
write fails in a live process (a full disk), the file is cut back to its last whole line
before the error is raised. Lines are handed to the operating system as they are written, so
they survive a killed process. They are not forced to disk, so a power cut can lose the last
few.

**Finish.** `finalize()` serialises `output.json` once, adds a `finalizing` line with the
sha256 of exactly those bytes, writes them atomically (the same bytes `write_json` produces),
writes `errors.json`, then deletes the partial files.

**Resume.** An ordinary run that finds a partial file continues it when the input content and
the scope are the same.

| Situation | What happens |
|---|---|
| Same input, same scope | Continue; finished items are not redone |
| `--force`, same scope | Start again |
| `--force` with `--public-body`/`--doc`, different scope | Stop |
| `--force`, unscoped | Always allowed; the partial file is set aside |
| Input changed | Start again; the partial file is set aside |
| Different scope, no `--force` | Stop |

A scope refusal says to finish the earlier run with its own scope, or to run `--force`
without `--public-body`/`--doc`; it never suggests a scoped `--force`. A set-aside file is
`output.partial.stale-<n>.ndjson`, with the next free `n`. Only a successful `finalize()` of
an unscoped forced run (including one finished by resuming) deletes them, since everything
has then been redone.

**Content, not times.** The header records the sha256 of the input and of the starting
`output.json` (null if absent). The input hash leaves out the value of
`metadata.completed_at`, so an identical upstream rerun keeps paid progress. It is found
without parsing the file, and only in a `metadata` object that opens the file, after plain
values; anything else counts. On resume, `output.json` must be:

- the file the `finalizing` line (the journal's last) describes: it is the complete result,
  is loaded whole, the journalled records are ignored and the dirty IDs still pass on; or
- unchanged from the header: resume normally; or
- otherwise the run stops, naming both files: restore `output.json`, or use an unscoped
  `--force`. After an unscoped forced run the old output is not used, so an unknown hash is
  ignored.

A resume starts from the previous records, minus those evicted, those of a scoped `--doc`
and those the step had removed, plus the journalled records. A record counts as removed
when `append()` sees a key that has records but is no longer in `processed_keys`. Several
steps add records page by page under one body, so journalled records must not replace others
of the same key. Upstream IDs that turn dirty after the crash, with the input unchanged,
stay pending upstream.

A step knows an item is done by its key, so an item whose append holds only records without
the key is redone. This was already true before this change.

If the interrupted run was forced, starting again after an input change also ignores the old
`output.json`; otherwise its records would look already processed. A directory given as
input is not fingerprinted, so steps that read some other file pass that file.
`find_foi_pages --retry` refuses to run while the step has a partial file.

**Staleness.** A step with a partial file is never "up to date", in `process.py` or in
`scripts/pipeline_status.py`, which shows it as `partial`. Until now a crashed step left a
half-finished `output.json` that could be skipped as current.

**Recovery.** A forced upstream run marks nothing dirty, so finishing a step and carrying on
unforced would leave later steps with old results. For a `partial` step the status tool reads
the first line of the partial file and suggests two commands:

1. `--from <step> --to <step>`, without `--force`, with the run's `--public-body` or `--doc`.
2. `--from <next step>`, with the same scope. It adds `--force` after an unscoped forced run,
   and always with `--doc`, which `document_pipeline` needs downstream.

If the header cannot be read, the tool says so and suggests no command. A resume keeps items
finished by the old code: after fixing a bug that affects them, use `--force`.

**Progress.** One line on stderr with items done and errors so far: updated in place in a
terminal, every 10 seconds otherwise. The first error of each type prints the type and where
to look. Messages and context are never printed: both can quote source text.

**Errors.** `append_error` and `append_errors` add lines while the step has an open partial
file, including from worker processes, and behave as today otherwise. They reach
`errors.json` at `finalize()`, `discard()` or `flush_errors()` (for a step about to exit on
purpose), and from an exit hook after any other exception or `sys.exit`. A killed process
(`SIGKILL`, `SIGTERM`) leaves them in the partial file for the resume. On an unscoped
`--force`, the writer clears old errors. Three steps never did, so their counts are
inflated: `extract_disclosures_normalize_rows` holds 8,058 entries, 1,103 distinct.

A step that reads `errors.json` mid-run does not see journalled errors, and one that prunes
it can have a pruned error added back after a resume. Such a stale entry lasts until the
next run; no work is skipped or lost, so nothing more is done about it.

**Also included.** `normalize_disclosure_cells` stops rewriting its 12 MB `changes.json`
per item. Header and status normalisation are cached (idea from
`scripts/replay_foi_rows.py`), which takes four FOI steps from about 17 s to 11 s.

## Relation to other work

`feat/foi-html-log-extraction` adds `keep_pending()` to `IncrementalWriter`. New logic goes
in its own module, so the overlap is small. Its `replay_foi_rows.py` replaces `append()`
with a version that skips saving; that keeps working, and becomes unnecessary once both
sides of a comparison have this change.

## Calls made while writing this up

- The stale partial file is kept rather than deleted, because it may hold paid results.
- A scope mismatch stops rather than discards, for the same reason.
- Clearing old errors on `--force`.
- A step that accepts `--public-body` but does not pass it to its writer counts as
  unscoped.
