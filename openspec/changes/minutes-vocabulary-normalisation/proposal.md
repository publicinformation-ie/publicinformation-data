# Proposal: minutes-vocabulary-normalisation

The motions dataset's categorical vocabularies are mostly clean already
(`status`: 6 values; `meeting_type`: 3; `municipal_district`: 20 — audited
2026-12-15, see `.cache/motions-vocab-audit-2026-12-15/`). The duplication is
in people and, to a lesser extent, committees:

- `proposer`/`seconder` pass through `canonicalize_motions` unnormalised.
  Published: 5,762 distinct raw strings; per body 5,890 raw forms collapse to
  3,437 once titles (`Cllr.`, `Councillor`, `Comhairleoir`, …) and punctuation
  variants (`D.Bree`, `O'Grady`/`O’ Grady`) are stripped.
- Identity variants remain beyond punctuation: initial vs full name
  (`D. Pender` / `Daniel Pender`), surname-only forms (`Cllr. Kelly`, 6,997
  occurrences), and surname misspellings (`McGuiness` vs `McGuinness`).
  Some are deterministically mergeable per body; many are genuinely ambiguous
  (`B. Connolly` → Bernie *or* Bernadette Connolly) and must not be guessed.

This change coalesces person names around one display form per (body,
person), using deterministic normalisation plus a human-reviewed merge table
for identity variants. It does not change motion counts, IDs, statuses or
schema. Committee renaming is out of scope: the committee string is slugified
into `motion_id`, so renaming changes published URIs and needs its own
versioning decision (follow-up change).

See `design.md` for the approach, rules and acceptance tests.
