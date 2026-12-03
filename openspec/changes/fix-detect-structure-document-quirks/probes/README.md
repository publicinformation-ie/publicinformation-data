# Probes

Evidence scripts behind the numbers in proposal.md and review.md. They read
only `extract_pages` output and the step's code; they write nothing.

Run from this directory, with the main checkout's extracted pages (the worktree
has none) and the worktree's code first on the path:

```bash
M=/path/to/publicinformation-data
PYTHONPATH="$PWD/../../../pipelines/document_pipeline/steps/detect_structure:$PWD/../../../pipelines/document_pipeline:$PWD/../../../src" \
  uv run python probe_continuation.py $M/pipelines/document_pipeline/steps/extract_pages/output.json
# ... probe_join_corpus.py <same input>          candidate joins across all TOCs
# ... probe_join.py <pages dir> <slug> <page>    one page's rows before the join
```

`probe_continuation.py` needs `pipelines/document_pipeline` on the path too
(it imports `process` from the step directory).

- `probe_continuation.py` — for each document: TOC pages and the first page
  after them, with each continuation test's outcome. `HEADER-GUARD-ONLY` marks
  a page excluded only by the shared-running-header rule (2026-12-03: 4 pages,
  all genuine continuations).
- `probe_join_corpus.py` — every row a candidate "page number on the first
  line" join would join (2026-12-03: 7 rows, all genuine wraps).
- `probe_join.py` — one page's TOC rows just before `_join_wrapped_rows`.
