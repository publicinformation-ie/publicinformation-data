## Context

`cut.py` removes the matched heading block; `process.py` skips a section whose
rendered HTML is empty.

## Goals / Non-Goals

Goals: restore routes for headings that are printed with nothing under them,
using only source text. Non-goals: column ordering, unmatched headings,
duplicate titles, any web change.

## Decisions

- Fall back in `process.py`, not `cut.py`: `cut` already exposes `heading_blocks`.
- Body is `render_section([heading])`, so it passes the same sanitiser.
- `source_pages` includes the heading page (unchanged); `word_count` counts the
  heading words.
- The recall guard must count a written heading once: it is already in the
  rendered HTML, so it is not added to `heading_text_by_page` as well. Counting it
  twice could hide a lost repeat of the same words.

## Risks / Trade-offs

- Title appears twice on the web page and in `full.md`. Accepted.
- Six stubs mislead (see proposal). Accepted by the maintainer.
