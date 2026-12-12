# Corpus html-validate timing (task 7.1, design D9)

Measured 2026-12-11 on the development machine (node v24, pinned
html-validate 11.28.0 from `pipelines/document_pipeline/package.json`):

```
$ time pipelines/document_pipeline/node_modules/.bin/html-validate public/documents/*/full.html
3.388s total for all 47 published full.html files
```

Decision: **full-corpus validation in CI** (no sampling). At ~3.4 s it fits
trivially in the existing verify job; the python corpus scan (D2) covers the
specific defect classes on every run regardless.

Rule scoping (`.htmlvalidate.json` in `pipelines/document_pipeline/`,
extends `html-validate:recommended`): the default preset reported 17,193
`wcag/h63` errors (`<th>` without `scope`), 5 `long-title` and 6
`no-trailing-whitespace` on the pre-fix corpus. `wcag/h63` is a known
corpus-wide gap (the converter rarely emits `scope`; fixing it is a
separate change), document `<title>`s are verbatim document titles that
legitimately exceed 70 chars, and trailing whitespace inside converter
text is preserved verbatim — those three rules are off in the project
config. Everything structural (doctype, close order, permitted content
order, required attributes, ...) stays on; the 14
`element-permitted-order` hits it found in graphic figures (figcaption
neither first nor last child) were fixed in `_graphic_figure`.
