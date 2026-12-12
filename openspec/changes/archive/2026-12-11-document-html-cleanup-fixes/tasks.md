# Tasks

## 1. Split escaped-markup repair + corpus scan (review P1-1)

- [x] 1.1 Extract failing fixtures from the real converter cache (national-cycle-network-plan footnote pages with the split `<sup>&amp;</sup>lt;sup&gt;` shape) and reproduce the visible-junk output with a failing unit test in `test_assemble_html_sanitise.py`; verify the fixture renders junk before the fix
- [x] 1.2 Implement run-based (or narrowly-scoped pre-parse) repair per design D1 in `sanitise.py`, with repair counting/logging unchanged in shape; verify with unit tests: split-sup/sub fixtures become real elements, legitimate-literal negatives still preserved, idempotence holds
- [x] 1.3 Add the corpus regression test (design D2) scanning committed `public/documents/**` bundles for escaped allowlist inline markup, empty `p`/`li` at any depth, and misplaced `<caption>`; verify it FAILS on the current published corpus for exactly the known classes (count matches the review: ~25 split-sup lines in 5 docs, ~90 empty `<li>`) and skips cleanly on LFS pointers

## 2. Recursive empty artefacts + caption separator (review P2-5, P2-6)

- [x] 2.1 Implement recursive empty removal in the tree walk (design D3): `p`/`li` without text or img, empty `ul`/`ol`, empty `figure`, zero-width/BOM-aware emptiness, cell-text-only table test; extend `html_cleanup` counters (`empty_list_items`, `empty_lists`, `empty_figures`) and error contexts; verify with unit tests incl. caption-only table, bound-caption-to-live-table ordering, and non-empty content untouched
- [x] 2.2 Tighten caption binding to require a separator after the table number (design D4); verify with tests: "Table 3 below sets out…" does not bind, "Table 3.1 – …" / "Table 4.1 - Actions" / "Table 2:" bind, different-page and intervening-block negatives still hold

## 3. Image accounting: per-image matching + spec alignment (review P1-2)

- [x] 3.1 Audit multi-image pages from cached conversions (pages with ≥2 significant embedded xrefs and ≥1 converter image): measure bbox overlap distribution between embedded placements and converter image blocks; verify by recorded findings in this change folder and a chosen threshold written into design.md D6
- [x] 3.2 Implement per-image matching in `image_coverage.py` (converter image accounts only for overlapped placements; ≥80% text/table exemption unchanged and now spec'd); verify with fixture tests incl. two-chart page with one extracted logging `ImageLoss` for the other, plus all previous guard tests still passing
- [x] 3.3 Re-run `assemble_html` over the corpus into candidate bundles and list any newly-unaccounted pages from the tightened rule; verify each is either accepted with a recorded reason or carried into task group 4 — none silently absorbed

## 4. Graphic-page evaluation for accepted chart/diagram losses (review P2-4)

- [x] 4.1 For CAP2024 p68, NIFTI p22/p56, TII p9: inspect each page against its PDF and record per-page verdict (declare graphic vs keep accepted) with reasons in this change folder; verify verdicts cite what rasterising would lose/gain on mixed text pages
- [x] 4.2 Apply approved declarations in `documents.yml`, run `rasterise_graphic_pages` + `assemble_html` for affected documents, and prune replaced `accepted_image_loss` entries; verify no `StaleAcceptedImageLoss` and sections render the graphic figure with long description
- [x] 4.3 Record CAP2023 p52/p56/p83 as deferred (held document) in the evaluation notes; verify no `documents.yml` change for the held doc in this change

## 5. Sections-only stylesheet, contract 3.1.0 (review P2-3)

- [x] 5.1 Split stylesheet constants in `publish_bundles/process.py` (document `STYLESHEET` element-only for the section subset; `FULL_PAGE_CSS` frame rule embedded only in `full.html`; `INDEX_CSS` for the library page incl. restored lead rule) and bump `CONTRACT_VERSION` to `3.1.0`; verify with publish tests: bundle `style.css` contains no `body`/combinator/`a`/`code` selectors, embedded copy in `full.html` matches file + frame rule, `full.md` derivation unchanged, index page renders with its own CSS
- [x] 5.2 Update `document-bundle-contract.md` (§4 stylesheet form, §8 version history 3.1.0) and step READMEs; verify docs state the allowed selector form and the version publishers/consumers must expect

## 6. Slug-set guard in publish_bundles (review P2-8)

- [x] 6.1 Implement the guard (design D8): compare candidate slug set vs existing loose `meta.json` at the target root; on mismatch fail that document with added/removed slugs listed and leave the existing published directory untouched; `--allow-slug-changes` opts in for a run and is echoed in step output; verify with process tests (mismatch blocked + dir preserved, opt-in passes, first publication exempt, other documents still publish)

## 7. Corpus html-validate gate (review P2-7)

- [x] 7.1 Time pinned `html-validate` over all `public/documents/*/full.html`; verify by recorded timing in this change folder and choose full-corpus vs recorded sample per design D9
- [x] 7.2 Wire the chosen validation into CI (`.github/workflows/ci.yml`, after the existing pinned install); verify the CI step runs the pinned version against real published files and fails on deliberately broken markup (local run with a corrupted copy)

## 8. Corpus comparison, republication, web verification

- [x] 8.1 Run the corpus comparison report (candidate scratch bundles vs published 3.0.0) over all 49 documents; verify counts reviewed: split-sup repairs, recursive-empty deltas per doc, caption deltas, new `ImageLoss` from task 3.3, slug sets unchanged (guard would block anyway), and record the review in this change folder with PDF spot-checks
- [x] 8.2 Republish `public/documents/**` at 3.1.0 and verify: exact bundle membership incl. new `style.css`, embedded-vs-file stylesheet identity, corpus scan test green, 0 missing image refs, full document-pipeline test suite passing
- [x] 8.3 Web verification (separate repo, after data merge): seed from live 3.1.0 bundles, run web tests + build, verify one caption page and one graphic page live; confirm the existing CSS scoping transform handles the new stylesheet unchanged (or land the trivial simplification if it doesn't)
  - Verified 2026-12-11 in a clean web worktree off origin/main (d22459c): documents seed from the merged 3.1.0 tree (47 documents, 2 held), full seed, web tests 1271 passed, production build succeeds. Built pages checked: NCN caption page renders `<caption>Table 4.1: …` with the scoped stylesheet linked; permeability graphic page renders the p011-g01 figure; NCN footnote renders a real `<sup>9</sup>` with zero `&lt;sup&gt;` remaining. The existing `scopeDocumentCss` transform handles the sections-only stylesheet unchanged (every selector correctly scoped under `.document-body`, no `body`/`a`/`code` leak) — no web code change needed. (Seed source during the check was a locally served copy of the merged tree while data-side Pages deploys were retrying through GitHub artifact/timeout flakiness; bundles are byte-identical to the merged `public/documents`.)

## Workflow follow-up

- Archive the change after task 8.3 web verification, and verify the archived result against `openspec/specs/document-bundles/spec.md` (rename the synced layout requirement heading to 3.1.0 at archive time if the tooling keeps the old name).
