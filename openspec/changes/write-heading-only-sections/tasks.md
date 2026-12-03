## 1. Implement
- [x] 1.1 Failing tests: heading-only written; unmatched empty not written; heading counted once in recall
- [x] 1.2 `assemble_html/process.py` fallback and `HeadingOnlySection`
- [x] 1.3 README and bundle contract
## 2. Verify
- [x] 2.1 Document pipeline tests, root tests, pyright
- [x] 2.2 Rebuild the candidate from cached conversions; account for every new and missing section
- [x] 2.3 Gold scores unchanged
- [x] 2.4 Re-seed the web repo, build, re-run route parity; update web validation.md and tasks.md 6.1
- [ ] 2.5 Ask the maintainer before any publish

## Results (2026-12-03)
- Tests: document pipeline 848 passed, 4 skipped; root 882 passed, 9 skipped, 1 xfailed; pyright 0.
- Section files: 1,535 -> 1,578 (43 added, 0 removed, all others byte-identical). Published candidate: 1,295 -> 1,332.
- `EmptySection` 56 -> 13; `HeadingOnlySection` 43. Publishability, recall and detected trees unchanged, so gold scores cannot move (score.py --live: ev-infra 0.63, cop-fishing 0.60, cop-rec 0.59, NIF 0.50, as recorded).
- cop-rec 149 -> 161 (route-identical to 1.x). cop-fishing 131 -> 141 (the handoff expected 140; it has 10 matched empties).
- Route parity: 26/37 identical, 11 changed; 12 dropped (was 33).
- NIF's five restored headings show the printed pipe (`4.3 | Investment Hierarchies`).

## Publish (2026-12-03, local, on this branch)
- Final review run; maintainer decided to list five further heading-only stubs as known defects and publish.
- Bounded publish: `assemble_html` then `publish_bundles --force` (not the full pipeline): 38 published, 2 held, 1,332 sections, no publish errors.
- Awaiting maintainer review of the `public/documents` diff before push and merge.
