# Design

## Context

`detect_structure` is pure functions over `extract_pages` JSON, so real pages
can be test fixtures. Both defects are deliberate rules in the current spec, not
slips. "Pages that stay out of the TOC" excludes a shared non-contents running
header, and "TOC entry continuation" refuses to join after a paged entry. The
rules are therefore being narrowed, with corpus evidence (see proposal.md, Why).
The evidence came from two probe scripts run over all 40 documents. They are
kept in this change as `probes/` so the numbers can be reproduced.

## Goals / Non-Goals

**Goals:** fix the two rules so that every case the measurement found is
handled; stay fail-closed; prove each fix on fixtures cut from the real pages;
review every document whose tree moves.

**Non-Goals:** relaxing the supplement guard (`SupplementHeadingRejected` under
unnumbered chapters); TOC-format work beyond the measured cases; the CAP 2023
holds.

## Decisions

### D1. Continuation pages: page-number continuity replaces the header veto

When a candidate page shares a non-contents running header, it is accepted only
if its first arabic printed page number is at least the last arabic printed page
number on the TOC page before it. All other tests stay as they are (directly
follows, no own title, ≥3 page numbers, not `List of …`).

- *Alternative: drop the shared-header test.* It currently excludes nothing
  correctly, so dropping it changes no output today. But it was written to keep
  out a body page with a numeric right column. Continuity keeps that protection
  with a positive signal, because a body page's numbers do not continue the
  contents' numbering.
- *Alternative: use running-header variation between pages.* All four measured
  cases repeat the same header, so this test would not separate them.
- Roman or absent numbers on either side mean continuity cannot be shown, so
  the page stays out (fail-closed).

### D2. Wrapped titles: a narrow extra join branch, not a looser general rule

Add one branch to `_join_wrapped_rows`. A row joins a previous row that has a
page number when all of these hold: the previous row has a heading number; the
row has no number, no page and no label, and does not open with an entry label;
both rows are in paged columns and the same type size; the row's x0 is more
than 2pt past the previous row's x0 (hanging indent); and the gap from the
previous row's bottom to the row's top is between `-0.2 × size` and the
existing `TOC_WRAP_MAX_GAP × size`. The joined entry keeps the previous row's
page number. The overlap tolerance becomes a named constant. It applies only to
this branch, so the existing join's behaviour does not move.

- *Alternative: allow overlap and paged predecessors in the general join.* That
  would also join unnumbered, unpaged sub-entries under unnumbered paged
  entries, a shape the corpus has not been measured for. The numbered-predecessor
  and hanging-indent requirements are what make the 7 measured joins safe.

### D3. Verification protocol

"Good" is defined by gold before the detector changes. Only 14 of 40 documents
had gold, and only one of the affected documents (`national-roads-2040-final-report`)
was among them. Snapshot diffs and route parity show change, not correctness,
and 1.x is not a correct baseline. So gold is drafted from the printed TOCs for
the three other affected TOC documents and reviewed by the maintainer before
any fix. `gold.py` already refuses to score a file until `reviewed` is true,
and drafting before the fix keeps the expected answer independent of the new
parser. The acceptance criteria are written down in task 0.4 before the first
fix lands.

Gold scores chapters only. Section-level effects of D2 (wrapped `2.1`/`3.3`
titles) are verified by the real-page fixture tests, not by gold.

After each fix, re-run `detect_structure` over all 40 documents into the
scratch area, using main's `extract_pages` output. Diff the trees against the
pre-change baseline, which matched main's committed output exactly on
2026-12-03. Run `eval/score.py --live` and record the results in `eval/RESULTS.md`.
Any document that moves must be explained by the fix. Reviewing a changed
document means checking its TOC against its new tree. A document from the 22
route-identical set that moves needs the maintainer's sign-off.

## Risks / Trade-offs

- [Continuity misfires on a TOC whose numbers restart per part] → Such a page
  would be excluded, which is the current behaviour. No regression.
- [Parsing more TOC entries changes slugs in documents that were previously
  "fine"] → This happens for `moving-together-strategy`,
  `national-roads-2040-final-report` and `climate-action-plan-2024`. Tree diffs
  are reviewed per document, and the route-parity record in the web change
  (task 6.1) is regenerated before the publish.
- [A newly parsed page 5 brings new wrapped lines the join probe has not seen]
  → Re-run the join probe after D1 lands, before D2 is implemented.
- [Overrides keyed to old slugs are orphaned] → Check the `override.json` entries
  of every changed document.
