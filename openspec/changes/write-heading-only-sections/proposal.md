## Why

`assemble_html` drops the matched heading block from a section's body and then
writes no file when nothing is left. The route disappears, although 1.x had it.
This is the last route loss the maintainer wants fixed before the single 2.0.0
publish.

Measured 2026-12-03 over the 40 documents: 56 empty sections. 43 matched a
heading (36 with child sections, 7 leaves); 13 matched none.

## What Changes

- A section with no rendered content but a matched heading block is written with
  that heading block as its body, and logged as informational `HeadingOnlySection`.
- A section with no matched heading stays unwritten (`EmptySection`).
- Bundle contract: the one exception to "the title is not repeated in the body".

Maintainer decisions (2026-12-03): keep the heading (not an empty body); apply to
parents and leaves; write the six misplaced-text stubs and record them.

## Capabilities

### New Capabilities
- `document-bundles`: delta on the capability introduced by
  `adopt-marker-html-conversion` (not yet archived).

### Modified Capabilities
None.

## Impact

`steps/assemble_html/process.py`, its README, `document-bundle-contract.md`.
`detect_structure` is untouched, so gold scores cannot move. No change to
coverage or recall thresholds. `public/` is not touched.

## Known defects carried into publish

In `code-of-practice-recreational-craft`, sections 1.2.3.2, 1.6.2, 3.1, 7.8, 10.9
and 11.6 have real body text that two-column ordering publishes under a
neighbouring section. Their heading-only pages look as if the section has no
text; the PDF page link on each page is the reader's way to it. The
`HeadingOnlySection` log cannot tell these six from genuine heading-only
sections. Fixing the ordering (`cut.py` sort by page and y) is a separate change.
The other leaf stubs (ev-infrastructure 5.3, moving-together guiding principles,
NIF 1.4, 4.2.3, 6.3.1) have not been checked against the PDF.

Unmatched empty sections are not restored, including four live 1.x routes: two in
EMRA, one in ev-infrastructure, one junk "DRAFT" title in a CAP 2025 report.
