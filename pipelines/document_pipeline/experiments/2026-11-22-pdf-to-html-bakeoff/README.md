# PDF → HTML converter bake-off — 2026-11-22

Determines whether an off-the-shelf open-source document converter (Docling,
MinerU, Marker), a positioned-fidelity converter (pdf2htmlEX) or a pushed
text-layer baseline (PyMuPDF4LLM) produces cleaner, more complete and more
accurate HTML than our own PyMuPDF reflow chain
(`extract_pages` → `clean_text` → `assemble_sections`), and in particular
whether any of them can read the three documents `detect_structure` currently
fails on.

Read-only: the harness reads cached pipeline artifacts and source PDFs, and
writes only under `results/` (gitignored, regenerable). It never writes to any
step's `output.json`/`errors.json`. Status: **complete, 2026-12-01 — Marker adopted, Docling fallback (see Conclusion).**

## Question

Is there a conversion **approach** that clearly beats ours on this corpus?
The approaches are:

- **Layout-model reflow:** Docling, MinerU, Marker.
- **Positioned fidelity:** pdf2htmlEX.
- **Text-layer baseline:** PyMuPDF4LLM, and our own chain.

The conclusion names an approach, not just a package.

## Decision rule

> **Status: FROZEN — confirmed by the maintainer 2026-11-22, before any tool
> output was seen.** Do not edit this section. If it turns out to be wrong,
> say so in the Log and the Conclusion; don't rewrite it.

A converter **justifies a follow-up adoption change** only if all of these hold:

1. **Held documents.** It produces a usable chapter/section structure for at
   least **2 of the 3** held documents. "Usable" means a human reviewer
   judges the headings to match the printed contents and hierarchy, with no
   level-1 chapter missing.
2. **No text loss vs ours.** On the hand-reviewed pages, it drops no body
   text that our chain keeps (judged against the printed page, not against
   our spans).
3. **Figures.** On the hand-reviewed pages, each figure appears exactly
   once, near its caption.
4. **Operable.** It runs locally on the target machine, with no paid API, at
   ≤ 10 s/page on average over the subset, and its code and weights licences
   allow our use (noted, not gated, beyond that).

**Keep the in-house stack** if no tool meets rule 1. In that case, record per
held document what each tool got right, so the findings can feed
`detect_structure` work instead.

**Partial result:** if a tool meets rule 1 but fails rule 2 or 3, the
recommendation is "use it for structure detection only" (a hybrid), not
"replace the chain".

## Reference truth: what each measurement is allowed to claim

Most of the repo's reference artifacts are **our own pipeline's output**:
`extract_pages` spans, the `detect_structure` tree and the `extract_figures`
inventory. Scoring a tool against them measures **agreement with ours**, and
our own row scores ~100% by construction. So:

- Only the **printed page** (the hand-review pages) and an **independent
  extractor** (poppler `pdftotext`, a different text engine) count as truth
  for any "beats ours" claim.
- Metrics computed against our artifacts are reported in a separate column
  labelled *agreement with ours*. They are useful for spotting where tools
  diverge, never as a score.
- Text a tool emits that our spans lack is classified **unexplained**, not
  "hallucination". It may be real text PyMuPDF missed (labels inside raster
  maps, failed OCR). Samples are classified by eye during hand review.
- The held documents' existing trees (4 nodes, 1 node, and the CAP 2025
  annex's) are known-bad and are **not** reference truth. Structure there is
  judged only against the printed contents pages.
- A cell that cannot be scored is `n/a — <reason>`, never blank and never a
  silent pass.

## Corpus

| Document | Pages | Stage | Why |
|---|---:|---|---|
| `climate-action-plan-2023` | 284 | 0 | Held: structure collapses to two chapters |
| `climate-action-plan-2023-annex-of-actions` | 103 | 0 | Held: `InvalidStructure`; 445-action invariant |
| `climate-action-plan-2025-annex-of-actions` | 96 | 0 | Held: `InvalidStructure`; 82-action invariant |
| `gda-transport-strategy-2022-2042` | 244 | 1 | Flagship: outline-based, maps, action tables, multi-column spreads |
| `gda-cycle-network-plan-2022` | 30 | 1 | Densest maps; former over-split worst case |
| `sustainable-mobility-policy-action-plan-2022-2025` | 24 | 1 | Action-table plan; 91-action invariant |
| `climate-action-plan-2025-q4-progress-report` | 24 | 1 | OCR path: 16 scanned pages (`ocr_pages`) |
| `all-island-strategic-rail-review-final-report` | 162 | 1 (optional) | Second design house, so results don't rest on one publisher |

Stage 0 covers 483 pages; all eight documents total 967. Action invariants
count actions as `extract_actions` defines them. An action can span rows or
pages, so a tool's table is checked by matching action references
(e.g. `BE/23/38`), not by counting raw `<tr>` elements.

## Inputs

Step outputs and the PDF cache are gitignored, so a fresh worktree has none
of them. The harness takes `--steps-dir` pointing at a checkout that has a
completed `document_pipeline` run, and defaults to this repo's
`pipelines/document_pipeline/steps`. It reads:

- `fetch_pdfs/output.json` + `fetch_pdfs/pdfs/<doc_slug>.pdf` (source PDFs)
- `extract_pages/output.json` + page sidecars, and `ocr_pages/output.json`
- `detect_structure/output.json`, `extract_figures/output.json`
- `assemble_sections/output.json` + `sections/<doc_slug>/` (the `ours` row,
  including the held documents' `publishable: false` Markdown)
- `documents.yml`

**Read-only enforcement:** at the start of a run the harness writes the sha256
of every input file to `results/manifest.json`. At the end it re-hashes them
and fails loudly on any mismatch. `git status` can't catch this, because
step outputs are gitignored.

## Candidates

Each tool gets its own `uv` venv under `results/envs/` (gitignored). The
exact version, config and model-download size are recorded in
`results/versions.md`, and that record is part of the evidence.

| Row | Tool | Config | Licence (code / weights) |
|---|---|---|---|
| `docling` | Docling | default pipeline, `export_to_html`; record OCR engine and device | MIT |
| `mineru` | MinerU | default backend, HTML render target; record backend and device | Apache-2.0 + terms (attribution) |
| `marker` | Marker | balanced/default mode, HTML output; record version and whether any local server was needed | code Apache-2.0 (2.2.0) / GPL-3.0-or-later (1.10.2 fallback); weights modified OpenRAIL-M, free under $5M revenue/funding — confirmed from installed metadata |
| `pdf2htmlex` | pdf2htmlEX | community Docker image (amd64 under emulation on Apple Silicon), single-file HTML | GPL-3.0 |
| `pymupdf4llm` | PyMuPDF4LLM | Markdown → the shared fixed md→html converter | AGPL-3.0 |
| `ours` | our chain | `assemble_sections` Markdown → the same md→html converter | — |
| `docling_vlm_500m` | Docling 2.155.0, Granite Docling V2 500M | `VlmPipelineOptions`, preset `granite_docling_v2_500m`, explicit MLX engine, full-page `<doclang>` prompt, native picture crops, page-scoped (`--page-set`) | Apache-2.0 (both code and weights); VLM path only |
| `docling_vlm_500m_bt` | same | same, plus `force_backend_text=True` on born-digital pages only | as above |
| `docling_vlm_2b` | Docling 2.155.0, Granite Docling V2 2B | preset `granite_docling_v2_2b`; added only if the 500M screening passes | Apache-2.0 |
| `docling_vlm_500m_tf` | same as 500M | Transformers engine on MPS; added only if MLX refuses the 500M checkpoint | Apache-2.0 |

The `docling_vlm_*` rows run in `results/envs/docling_vlm` (hash-locked from
`requirements-docling-vlm.in`) and never replace the 2.151.1 `docling` and
`docling_img` rows. They are page-scoped: any verdict about them covers the
pages that were converted, and rule 1 stays `not judged — subset scope` until
the full-document check. Added by the openspec change `compare-granite-docling-v2`.

**Hardware:** Apple M4, 24 GB unified memory, no CUDA. Model-based tools run
on MPS or CPU, whichever they support; the device used is recorded per run.
Published timing figures for these tools are usually CUDA numbers and do not
transfer.

pdf2htmlEX is the calibration row. It should match the printed page on text
and figure placement and come out worst on HTML cleanliness. If the metrics
don't show that, the metrics are wrong.

## Stages

Each stage ends with a gate. A failed gate ends the experiment: write up the
Results and Conclusion, and don't run the later stages.

### Stage 0 — triage on the held documents (target: about a day)

1. Stand up Docling and MinerU. Smoke-test each on a 5-page slice.
2. Convert the three held documents with both.
3. Build a review page (see *Reviewing results*) showing, per document, the
   printed contents pages beside each tool's heading tree and `ours`.
4. The maintainer judges rule 1 for each tool × held document.

**Gate:** does either tool produce usable structure on at least 2 of the 3?
If neither does, try Marker on the same three before stopping. If all three
fail, stop and conclude "keep the in-house stack".

### Stage 1 — widen

1. Add Marker, PyMuPDF4LLM and pdf2htmlEX, plus the stage-1 documents.
2. Run poppler `pdftotext` per document as the independent text reference.
3. Hand-review rubric pages (below), served for review.
4. Determinism: one document converted twice per model-based tool, with the
   byte diff recorded in `results/determinism.json`.

**Gate:** does any tool meet rules 1–3 on the reviewed pages? If none does,
conclude here.

### Stage 2 — measure (only what stage 1 needs confirmed)

Build automated scoring only for claims stage 1 raised. Each metric names
its truth source: printed page, `pdftotext`, or *agreement with ours*.
Likely candidates:

- Text coverage vs `pdftotext`.
- Action-reference recall vs the 445 / 82 / 91 invariants.
- Figure found / missing / duplicated, plus bytes per document as shipped.
- Cleanliness: share of semantic elements, inline-style and absolute
  positioning counts, tables duplicated as prose (`n/a` for Markdown-native
  rows).
- Cost: wall time per page, peak memory.

Each metric gets a `--self-test` fixture before it is run on real output.

## Hand-review rubric

Pages:

- `gda-cycle-network-plan-2022`: two map pages.
- `gda-transport-strategy-2022-2042`: one action-table spread and one
  multi-column spread.
- `climate-action-plan-2025-q4-progress-report`: three scanned pages.
- One contents page per held document (stage 0).

Each page × tool is judged on:

1. Reading order correct
2. Table cells match the printed page
3. Each figure present exactly once, near its caption
4. No garbled text; any unexplained text is classified as real or invented
5. HTML semantics on inspection (headings, lists, tables used as such)

Each item is recorded as `pass` / `fail` / `n/a` with an optional note, in
`results/rubric.json`.

## Reviewing results

Every review request is served as an **HTML page on the LAN**, so it can be
opened from another machine:

- `review.py` builds the page under `results/review/` and serves it bound to
  `0.0.0.0`. It prints the `http://<LAN-IP>:<port>/` URL.
- The page shows the printed page (rendered PNG) beside each tool's output in
  sandboxed iframes, with the rubric controls next to them.
- Answers are POSTed back to `review.py` and written to `results/rubric.json`,
  so a review survives a reload and needs no copy-paste.
- No authentication: only run it on a trusted network, and stop it when the
  review is done.

## Log

Append-only and dated. Record what was run, what broke and what changed in
the plan, and why.

- **2026-11-22**: Protocol written. Replaces the OpenSpec change
  `pdf-to-html-bake-off` (planning only, never applied), which:
  - fixed 8 scoring dimensions up front;
  - scored tools against our own pipeline output as if it were truth;
  - covered only 2 of the 3 held documents;
  - assumed a CUDA GPU.

  Kept from it: corpus rationale, rubric, tool risks.
- **2026-11-22**: Decision rule confirmed by the maintainer as drafted
  (2-of-3 held documents, ≤ 10 s/page) and frozen. Stage 0 started.
- **2026-11-22**: Stage 0 harness built (`run.py`, `worker_docling.py`,
  `review.py`). Installed in separate Python 3.12 venvs: `docling==2.151.1`
  (torch 2.15.0) and `mineru[core]==3.4.5` + `six==1.17.0`.
  Deviations:
  - MinerU: the brief said "2.x", but PyPI's current line is 4.x, an
    agent/server redesign whose `mineru parse` CLI defaults to a remote
    service. I used the last 3.x release (3.4.5, local `-b pipeline`).
  - MinerU: `six` is an undeclared dependency; the first smoke failed with
    `No module named 'six'`, so I pinned it.
  - MinerU: it has no native HTML output, so its Markdown goes through the
    shared md→html converter (markdown-it-py 4.3.0). Docling uses native
    `export_to_html()`.
  - MinerU: the default processing window (64 pages) made the 103-page annex
    fail with an empty error and no traceback (full-run log
    `mineru-*.log`; smoke and a 25-page window at size 16 were fine). I reran
    all three MinerU documents with `MINERU_PROCESSING_WINDOW_SIZE=16`. The
    cause is unconfirmed (suspected memory); no model change.
  - Docling reports its `heading` levels as flat h2 for section headers in
    the HTML; heading counts are of h1–h6 elements.
  - The harness's `run.py` needs PyMuPDF, which is not in a fresh worktree's
    env, so it runs under `uv run --no-project --with …` (see Reproduce).
- **2026-11-22**: Smoke (first 5 pages of `climate-action-plan-2023-annex-of-actions`,
  device mps for both): Docling 5.4 s/page (4.6 convert-only), 11 headings;
  MinerU 24.4 s/page including its first-run model download (about 2.2 GB into
  `~/.cache/huggingface`), 10 headings. MinerU's heading text shows spurious
  intra-word spaces ("Colou r Cod i ng").
- **2026-11-22**: Stage 0 full runs completed; all 6 tool × doc runs succeeded
  (s/page, wall includes model load; both on mps):
  Docling 0.46 (CAP 2023, 566 headings), 1.17 (2023 annex, 54), 0.59 (2025 annex, 179);
  MinerU 1.42 (480), 2.02 (41), 1.35 (60). Ours (heading tree from
  `assemble_sections`): 2, 5, 18. Input manifest re-check: 429 files, 0
  mismatches. Not judged here; the maintainer judges rule 1 on the review page.
  Contents pages were found by a line "Contents" in the first 15 pages:
  CAP 2023 pp. 3–6 (continuation by line density), both annexes p. 2.
- **2026-11-22**: Stage 0 reviewed by the maintainer (`results/rubric.json`).
  Rule 1, usable structure:

  | Doc | Docling | MinerU | Ours |
  |---|---|---|---|
  | `climate-action-plan-2023` | yes (note: spurious `\x07` control character) | yes | no |
  | `climate-action-plan-2023-annex-of-actions` | yes | yes | no |
  | `climate-action-plan-2025-annex-of-actions` | no (top-level chapters such as "CP \| Carbon Pricing…", "EL \| Electricity" emitted as h2) | no (only the first chapter is h1; "EL \| Electricity" and most other chapters are h2) | yes |

  **Gate passed:** Docling and MinerU each meet rule 1 on 2 of 3 held docs,
  so Marker is not needed as a stage-0 fallback; proceed to stage 1.
  Observations:
  - The two tools fail the same document the same way: a flattened
    chapter level.
  - Ours was judged usable on `climate-action-plan-2025-annex-of-actions`,
    even though `documents.yml` holds it for `InvalidStructure`. Either the
    hold is stale against the current `assemble_sections` tree, or the
    review judged the chapter list rather than the h1 level the validator
    checks. To check outside this experiment; not a finding about the
    converters.
  - Docling's control character is a cleanliness signal for stage 2.
- **2026-11-22**: Stage 1 conversions. Rows and status (8 documents each):
  Docling, MinerU, PyMuPDF4LLM and `ours` 8/8; pdf2htmlEX 0/8
  (`error.json`: Docker not installed — recorded, not installed); **Marker
  2/8 in the first environment and 8/8 in a second**.
  - Marker's first env (`results/marker/`, the `indra-onnx` route) converted
    only the 30- and 24-page documents and died on every longer one with an
    upstream `TypeError: 'NoneType' object is not iterable` in
    `marker/processors/sectionheader.py:46` (a page with no layout blocks).
    That is Marker's own bug, not the harness's. A second env
    (`results/marker1/`, Marker 1.10.2 on the torch/MPS route,
    `torch device=mps`) converted all 8 documents, so **`marker1` is the
    Marker row** and `marker` is recorded as an abandoned configuration.
    Marker 1.10.2 is the protocol's recorded fallback: the v2 local
    inference server was not stood up.
  - Marker is also the slowest model row: 2.5–19.3 s/page (19.3 on the
    284-page CAP 2023), so it fails the ≤10 s/page part of rule 4 on large
    documents. Docling 0.46–3.3 s/page, MinerU 1.0–2.1 s/page,
    PyMuPDF4LLM 0.09–0.87 s/page (CPU).
  - Determinism (cycle plan, two runs): Docling, MinerU and Marker all
    byte-identical, normalised text identical. No nondeterminism found.
  - MinerU text yield is low on image-heavy documents: the cycle plan's
    Markdown is 241 words against Docling's 7,502 and ours' 1,968 — MinerU
    emits each map page as an image. Not evidence of loss by itself (the
    text is inside the images), but it makes MinerU's text metrics
    unfair-looking on such pages and is a hand-review item.
  - Hand-review pages (7): cycle plan pp. 3 (map with an `extract_figures`
    record) and 4 (densest vector map, no figure record); transport
    strategy p. 218 (Table 17.2 beside Figure 17.5) and p. 188 (three-column
    text); CAP 2025 Q4 progress report pp. 4, 12, 20 (all `ocr_pages`).
  - Stage-1 fragments for Marker need a JSON pass over the whole document
    (its HTML carries no page markers); p. 218 of the transport strategy
    costs a re-run of that document (~10–15 min). The pass is idempotent
    and cached under `results/marker*/<doc>/json_pass/`.
  - The Sonnet subagent hit its weekly usage limit mid-resume (resets
    2026-11-23 13:00Z); the review page and this log were finished by hand.
    Disk: 11 GiB free at the stop, boot volume 95% used.
- **2026-12-01**: Vector-map handling of `gda-cycle-network-plan-2022`.
  The maintainer noted that the document is mostly vector maps and that tools
  emit place-name lists for them. Options considered: (A) exclude the
  document, (B) rasterise the map pages first, (C) score map pages `n/a`,
  (D) keep as is and report map behaviour as a finding. An Opus subagent
  recommended D plus a light C (medium confidence); the maintainer agreed.
  **Not B**: rasterising turns the test into OCR on images, which is not
  conversion of our real PDFs, and our chain would see no text layer.
  **Not A**: it would remove the only map evidence. The frozen decision rule
  is unchanged.
  - Ruling for hand review: on map pages (cycle plan pp. 3, 4) rubric items 1
    and 2 are `n/a — map page`. Place-name labels read off a vector map are
    not body text for rule 2: only running text and captions count. Items 3
    and 4 (figure once near caption; unexplained text) stay scored.
  - Report, per tool, what it did on maps: image, label list, or both. This
    is a robustness finding, not a score.
  - Page split (source PDF, 30 pages; vector-path count from PyMuPDF
    `get_drawings()` is a proxy, pages not eyeballed): dense maps pp. 4, 5, 6,
    8, 9, 11 (32k–56k paths, 386–564 native words each); medium pp. 7, 10, 24,
    28 (9k–19k paths); p. 3 a smaller map (4.8k paths); the rest light
    drawings with 129–212 words; pp. 1–2 cover and contents. Every page from
    p. 3 carries the same 209 images (a shared background or logo, not
    per-page figures).
  - Word counts: the text layer holds about 7,255 words; Docling emits about
    7,500 (essentially the text layer, labels included); ours emits 1,968
    (about 27%; cause not confirmed, probably `clean_text` dropping map
    labels); MinerU emits 241 (maps as images).
  - To check separately, after the bake-off: whether the `documents.yml`
    InvalidStructure hold on the CAP 2025 annex is stale (see the stage-0
    note above).
- **2026-12-01**: **Deviation from the frozen decision rule (rule 4, speed
  clause only).** The maintainer relaxed the "≤ 10 s/page on average over the
  subset" requirement: accuracy matters more than speed for this decision.
  The rest of rule 4 stands (runs locally, no paid API, licences allow our
  use). The frozen section is not edited. Effect: Marker (`marker1`,
  2.5–19.3 s/page) is no longer disqualified on speed; it was already
  disqualified by nothing else, and had 16 pass / 0 fail on the rubric items
  judged so far (4 hand-review pages). Rules 1–3 are unchanged.
- **2026-12-01**: Docling's rule 3 failures (figures not displayed) are a
  harness configuration issue, not a Docling limitation. `worker_docling.py`
  used default `PdfPipelineOptions` (`generate_picture_images=False`) and
  default `export_to_html()` (`image_mode=ImageRefMode.PLACEHOLDER`).
  Evidence: for `gda-transport-strategy-2022-2042` the Docling JSON holds 142
  `pictures` items, none with image data, and `docling.html` has 0 `<img>`
  tags. Fix to try: `generate_picture_images=True` (optionally
  `images_scale=2.0`) and export with `ImageRefMode.REFERENCED` (or
  `EMBEDDED`). The existing Docling rows are the as-configured result and
  stay in the record; a re-run goes in as a separate labelled row.
- **2026-12-01**: Licence status of Marker, from the installed package
  metadata (`marker-pdf` 1.10.2 and `surya-ocr` 0.17.1, in
  `results/envs/marker1`): **code GPL-3.0-or-later**; **model weights under a
  modified AI Pubs Open Rail-M licence, "free for research, personal use, and
  startups under $2M funding/revenue"**; broader commercial use or removal of
  the GPL requirement needs a paid licence from the vendor (Datalab). Not
  legal advice; confirm with the primary licence texts before adoption, and
  against the project's funding and revenue status.
- **2026-12-01**: Added a separate labelled row **`docling_img`**: Docling
  2.151.1 with `generate_picture_images=True`, `images_scale=2.0`, full HTML
  exported with `ImageRefMode.REFERENCED` and per-page fragments `EMBEDDED`
  (`worker_docling_img.py`, output under `results/docling_img/`). Run on the 3
  hand-review documents only: cycle plan (30 pp., 94 s), transport strategy
  (244 pp., 191 s), CAP Q4 progress report (24 pp., 67 s). Pictures with image
  data: 142/142, 73/73, 2/2; the HTML now has the matching `<img>` tags. The
  cycle plan's 2 pictures are both on p. 1: Docling does not treat the vector
  maps (pp. 3, 4) as pictures, so its map behaviour (label lists) is
  unchanged. `review.py` now lists `docling_img` as a stage-1 row (after
  `docling`); the as-configured `docling` row and its verdicts are unchanged.
  Rule 3 for `docling_img` is to be judged on the review page.
- **2026-12-01**: **Decision: adopt Marker (`marker1`), Docling as fallback.**
  The maintainer first leaned to Docling (MIT, configurable), then reversed
  after seeing that Marker had no failure outside the infographic page,
  accepting the Marker licence for now (non-commercial; company revenue under
  €2M) and deferring any licence problem. Deviations from the frozen rule are
  listed in the Conclusion. Experiment closed; results and limitations written
  up in Results and Conclusion.
- **2026-12-01 (Rule 1 for Marker on the held documents; coordinator reading, maintainer verdicts recorded 2026-12-01)**:
  This is a coordinator-prepared reading of `results/marker1/<doc>/headings.json`
  against the printed contents page (PNG in `results/review/assets/`), not a
  verdict. Task 1.2 of the OpenSpec change `adopt-marker-html-conversion`; the
  maintainer rules on each document below and the verdict is recorded on the
  `Maintainer verdict` line. Notes on method and gaps:
  - `headings.json` has `level` and `text` only. The "Marker page" column is the page of the
    last picture (`_page_N_*.jpeg`) that precedes the heading in Marker's raw HTML, plus one
    (a lower bound, shown as `≥N`). It matches the printed page wherever a chapter opens with a
    picture and is stale where it does not (flagged).
  - Printed page numbers are the numbers printed on the contents page. The CAP 2025 annex
    prints the same number as the PDF page; the CAP 2023 annex is offset by +7 (printed 1 is PDF 8);
    CAP 2023 body pages are PDF = printed + 7 (not checked per entry).
  - `contents_pages.json` stops CAP 2023 at p. 6, but the contents continue on p. 7 (chapters 21 and 22,
    read with `pdftotext`, no conversion). The PNG for p. 7 was not rendered, so those two rows
    come from the text layer.

  **`climate-action-plan-2025-annex-of-actions`** (printed contents p. 2: 16 entries, no sections)

  | Printed title | Printed p. | Marker heading matched | Marker level | Marker page |
  |---|---|---|---|---|
  | RE \| Research and Innovation | 8 | RE \| Research and Innovation | 1 | ≥8 |
  | JT \| Ensuring a Just Transition to a Climate Neutral Ireland | 10 | same | 1 | ≥10 |
  | JM \| Delivering a Just Transition in the Midlands Region | 13 | same | 1 | ≥13 |
  | BE \| Built Environment | 17 | same | 1 | ≥17 |
  | CP \| Carbon Pricing and Cross-cutting Policy | 21 | CP \| Carbon Pricing and Cross-cutting Policies (title differs) | 1 | ≥21 |
  | EL \| Electricity | 23 | same | 1 | ≥23 |
  | IN \| Industry | 27 | — missing (only a level-3 "2025 KPI:" at ≥27) | — | — |
  | TR \| Transport | 31 | same | 1 | ≥31 |
  | AG \| Agriculture | 46 | — missing | — | — |
  | LU \| Land Use, Land Use Change & Forestry | 51 | same | 1 | ≥51 |
  | MA \| The Marine Environment | 55 | MA \| Marine (title differs) | 1 | ≥55 |
  | LG \| Local Government | 57 | same | 1 | ≥57 |
  | CE \| The Circular Economy and Other Emissions | 59 | same | 1 | ≥59 |
  | AD \| Adaptation | 61 | same | 1 | ≥61 |
  | CAP24 Legacy Actions | 66 | — missing | — | — |
  | CAP23 Legacy Actions | 87 | — missing (last heading is a level-4 "Climate Action Plan 2025", ≥87) | — | — |

  Marker uses levels 1 (38 headings), 3 (7) and 4 (11) in total.
  Provisional reading: **no.** Twelve of 16 chapters are found, all at level 1, but level 1 also carries "Theme:", "2025 KPI:",
  "2025 Abatement Potential:", "Measures:" and the front-matter headings, so chapters cannot be told from sub-headings by level. IN, AG
  and both legacy chapters are missing (the legacy chapters cover pp. 66 to 95, where design D10 expects the coverage gap).
  **Maintainer verdict (2026-12-01):** **no.** Chapters cannot be told from sub-headings by level and four chapters are missing; the hybrid structure (design D1) is required for this document.

  **`climate-action-plan-2023-annex-of-actions`** (printed contents p. 2 = PDF p. 2: 21 entries, no sections)

  | Printed title | Printed p. | Marker heading matched | Marker level | Marker page (PDF) |
  |---|---|---|---|---|
  | Annex of Actions Guide | ii | Annex of Actions Guide | 2 | ≥1 |
  | Glossary of Acronyms | iv | — missing | — | — |
  | CN \| The Critical Nature of the Challenge | 1 | CN \| Critical Nature of the Challenge (title differs) | 2 | ≥8 |
  | PD \| Policy to Date and Expected Impact of Planned Policies | 3 | same | 2 | ≥10 |
  | RE \| Research | 5 | RE \| Research and Innovation (title differs) | 2 | ≥12 |
  | GV \| Governance of the Challenge | 12 | same | 2 | ≥19 |
  | JT \| Ensuring a Just Transition to a Climate Neutral Ireland | 15 | same | 2 | ≥22 |
  | JM \| Delivering a Just Transition in the Midlands Region | 17 | JM \| A Just Transition Implementation Plan for the Midlands Region (title differs) | 2 | ≥24 |
  | CZ \| Citizen Engagement | 19 | same | 2 | ≥26 |
  | PS \| Public Sector Leading by Example | 24 | same | 2 | ≥31 |
  | CP \| Carbon Pricing and Cross-cutting Policies | 29 | same | 2 | ≥36 |
  | EL \| Electricity | 33 | same (repeated twice) | 2 | ≥40 |
  | EN \| Industry | 37 | same (repeated three times) | 2 | ≥44 |
  | BE \| Built Environment | 41 | BE \| Built Environment (Residential), then (Commercial) (title differs, split in two) | 2 | ≥48 |
  | TR \| Transport | 51 | same (repeated four times) | 2 | ≥58 |
  | AG \| Agriculture | 67 | same | 2 | ≥74 |
  | LU \| Land Use, Land Use Change, Forestry | 72 | LULUCF (title differs) | 2 | ≥79 |
  | MA \| The Marine Environment | 78 | MA \| Marine (title differs; a second one at level 3) | 2 | ≥85 |
  | CE \| The Circular Economy | 82 | same | 2 | ≥89 |
  | IC \| International Climate Action | 85 | same | 2 | ≥92 |
  | AD \| Adaptation | 87 | same | 2 | ≥94 |

  Marker uses levels 2 (42 headings), 3 (14), 4 (12) and 1 (1: "Theme: Climate Literacy", which is a sub-heading).
  Provisional reading: **mostly yes.** 20 of 21 printed entries are found, all at level 2, in the
  printed order; the Glossary is missing. But level 2 also carries "Colour Coding", "Measure:" and "Theme:" headings, so it
  is the chapter level only by position, and several chapters repeat (running headers or per-page headings), which would produce duplicate chapters.
  **Maintainer verdict (2026-12-01):** **partial.** Chapters are present and in order but usable only after filtering non-chapter level-2 headings and de-duplicating repeats; not usable as Marker emits it.

  **`climate-action-plan-2023`** (printed contents pp. 3 to 7: 3 front-matter entries, 22 chapters, about 230 sections; the
  table lists front matter and chapters, section coverage is summarised below it)

  | Printed title | Printed p. | Marker heading matched | Marker level | Marker page |
  |---|---|---|---|---|
  | Foreword | 08 | Foreword | 1 | ≥1 |
  | Glossary of Acronyms | 09 | Glossary of Acronyms | 1 | ≥8 |
  | Executive Summary | 15 | Executive Summary | 1 | ≥8 |
  | 1. The Critical Nature of the Challenge | 21 | 1. The Critical Nature of the Challenge | 1 | ≥21 |
  | 2. Where We Stand | 28 | 2. Where We Stand | 1 | ≥28 |
  | 3. Policy to Date and Expected Impact of Planned Policies | 32 | 3. Policy to Date and Expected Impact of Planned Policies | 1 | ≥32 |
  | 4. Research | 39 | 4. Research and Innovation (title differs) | 1 | ≥39 |
  | 5. Choosing the Pathways | 50 | 5. Choosing the Pathways | 1 | ≥50 |
  | 6. Governance of the Challenge | 59 | 6. Governance of the Challenge | 1 | ≥59 |
  | 7. Ensuring a Just Transition to a Climate Neutral Ireland | 67 | 7. Ensuring a Just Transition to a Climate Neutral Ireland | 1 | ≥67 |
  | 8. Delivering a Just Transition in the Midlands Region | 79 | 8. Delivering a Just Transition in the Midlands Region | 1 | ≥79 |
  | 9. Citizen Engagement | 90 | 9. Citizen Engagement | 1 | ≥87 (anchor stale) |
  | 10. Public Sector Leading by Example | 102 | 10. Public Sector Leading by Example | 1 | ≥102 |
  | 11. Carbon Pricing and Cross-cutting Policies | 116 | 11. Carbon Pricing and Cross-cutting Policies | 1 | ≥116 |
  | 12. Electricity | 128 | 12. Electricity | 1 | ≥128 |
  | 13. Industry | 146 | 13. Industry | 1 | ≥146 |
  | 14. Built Environment | 160 | 14. Built Environment | 1 | ≥160 |
  | 15. Transport | 183 | 15. Transport | 1 | ≥160 (anchor stale) |
  | 16. Agriculture | 213 | 16. Agriculture | 1 | ≥213 |
  | 17. Land Use, Land Use Change, Forestry | 226 | 17. Land Use, Land Use Change and Forestry | 1 | ≥226 |
  | 18. The Marine Environment | 240 | 18. The Marine Environment | 1 | ≥240 |
  | 19. The Circular Economy | 249 | 19. The Circular Economy and Other Emissions | 1 | ≥249 |
  | 20. International Climate Action | 260 | 20. International Climate Action | 1 | ≥260 |
  | 21. Sustainable Development Goals | 268 | 21. Sustainable Development Goals | 1 | ≥260 (anchor stale) |
  | 22. Adaptation | 273 | 22. Adaptation | 1 | ≥273 |

  Marker uses only levels 1 (181 headings) and 4 (346 of 527 headings).
  Section level (counted by number prefix over all 209 sections printed for chapters 1 to 20, plus 13 on p. 7 for chapters 21 and 22): all
  are found in the headings, in print order, none duplicated, but split across two levels: 85 at level 1 and 124 at level 4 for chapters 1 to 20.
  Sections of the same depth do not share a level (for example "1.3 Paris Agreement" is level 1 but "1.1 Introduction" is level 4). Level 1 also holds
  22 "Key Messages" headings, other unnumbered headings ("State of Play", "Trends in the Sector", "Box 10.1 ...") and a mis-numbered "8. 3 Actions"
  that looks like a chapter. Marker also emits a spurious level-1 "CITIZEN ENGAGEMENT" before chapter 1 and a level-1 "Transport" before chapter 15.
  Provisional reading: **chapters yes, hierarchy no.** All 22 chapters (plus the three front-matter entries) are present at level 1 and
  in order, so a chapter list could be read from level-1 headings that start with "N. ". That needs a numbering rule and
  there is no sub-chapter nesting: Marker's levels do not encode the printed hierarchy.
  **Maintainer verdict (2026-12-01):** **chapters yes, hierarchy no.** A chapter list could be read with a numbering rule, but Marker's levels do not encode the section hierarchy.

- **2026-12-01 — Granite Docling V2 rows added (compare-granite-docling-v2, harness only).** New rows `docling_vlm_500m`, `docling_vlm_500m_bt`,
  `docling_vlm_2b` and `docling_vlm_500m_tf`, page-scoped through a new `--page-set` option. Locked environment `results/envs/docling_vlm`
  (docling 2.155.0, docling-core 2.109.0, mlx-vlm 0.8.1, transformers 5.24.1). 500M weights (1.1 GB, Apache-2.0) downloaded to `results/docling_models`.
  `results/` moved from the `eager-walrus` worktree into this checkout, with identical `rubric.json`, `versions.md` and `determinism.json` hashes, and
  `rubric.before-vlm.json` saved as a snapshot. No conversion has run yet. No row has a verdict.

- **2026-12-01 — Granite Docling V2 500M screening verdict (subset-scoped, maintainer rulings).** All statements cover only the pages converted:
  the seven review pages plus the 96-page CAP 2025 annex. Rule 1 on the full document is `not judged — subset scope`. Rules 2–3: `docling_vlm_500m` and
  `docling_vlm_500m_bt` both fail rule 2 on gda-cycle-network-plan-2022 p. 3 (the table under the image became plain text), and `docling_vlm_500m` fails rule 3 on
  climate-action-plan-2025-q4-progress-report p. 12 (figures; the maintainer is still deciding whether that page is an infographic and so neutral). Rule 4 (text) passes on every page ruled, with
  one note on `_bt` (transport strategy p. 218: page header prefixed to the body). Rule 1 on the two infographic pages (Q4 report pp. 12 and 20) is `n/a`, neutral, because no model succeeds on an infographic.
  Backend-text variant: no ruling differs between `docling_vlm_500m` and `_bt` except the one header note, so backend text gives no measured benefit on these four pages.
  CAP 2025 annex structure (96 pages): all 16 contents entries appear as headings, but all 157 headings are level 1, chapter headings repeat on every page they span
  and fragments such as "Actions" and "Measures:" appear. Maintainer ruling: usable with cleanup. Action IDs: 146 found, the same in every row, against `expected_action_count: 82` (cause not established).
  Truncation: none. Speed: 3.7–9.0 s/page, 96 pages in about 6 minutes, peak memory 3.2 GB. Weights Apache-2.0, VLM path only.
- **2026-12-01 — Gate decision (recommendation, not yet confirmed by the maintainer).** The spec's criterion is no rule 2–3 fail plus a usable annex structure. Rule 2 fails on cycle plan p. 3 for both rows
  and rule 3 fails on Q4 p. 12, so the criterion is not met. **Confirmed by the maintainer 2026-12-01: close the 500M rows, and the 2B row is ruled out too.** The annex structure alone would pass (usable with cleanup). Reopen this
  if the maintainer rules the Q4 p. 12 rule 3 fail neutral, because the cycle plan rule 2 fail would still stand.

- **2026-12-01 — Granite Docling V2 2B screening and decision (subset-scoped, maintainer rulings).** `docling_vlm_2b` ran the seven review pages and the 96-page CAP 2025 annex
  with no truncation or errors. Annex: 17.8 s/page (28.6 min), peak memory 6.5 GB, against 3.7 s/page and 3.2 GB for 500M. 148 headings (145 at level 1), 16/16 contents entries,
  146 action IDs, repeated headings as in 500M. Rulings: the same as 500M on structure, with two extra fails on the cycle plan (p. 3 rule 3, the map image is missing, and p. 4 rule 2,
  table not kept). Q4 report pp. 12 and 20 are infographics and are ignored (neutral). The maintainer judged the 2B output no better than 500M and, given the
  speed and memory cost, **ruled the 2B row out**. Group 5.2 (the full rule 1 check on CAP 2023 and its annex) was not run, because no row was approved for it.
- **2026-12-01 — Cleanup.** The Granite Docling V2 weights (`results/docling_models`, 6.1 GB) and the Hugging Face cache (`results/hf_home`) were deleted. The conversion outputs, `rubric.json` and the locked environment `results/envs/docling_vlm` were kept. Re-download with `docling-tools models download granite_docling_v2_500m` (or `_2b`) to reproduce.

- **2026-12-01 (Granite Docling V2 considered and rejected)**: Docling 2.155.0 added
  VLM presets for IBM's Granite Docling V2 (`granite_docling_v2_500m`, `_2b`; weights
  Apache-2.0), which would have been a new row testing the fallback on the VLM path
  rather than the 2.151.1 layout pipeline. **Maintainer verdict: no improvement**, so
  no row was added, no environment was built and nothing under `results/` changed. The
  option, its costs and the licence finding are recorded in the archived change
  `compare-granite-docling-v2`. Marker stays primary and Docling 2.151.1 the fallback;
  the Conclusion's Docling weights-licence item still refers to the 2.151.1 layout,
  table and OCR weights, not to the V2 weights.

- **2026-12-02 — Rule 1 verdicts on the hybrid structure (task 8.4, maintainer rulings).**
  The question is now the *published* tree: `detect_structure` gives the chapter list
  and Marker fills the sections (design D1/D10). `extract_pages` was refreshed first,
  because its output predated the rotated-page fix (`972b9192`, CAP 2023 annex); that
  fix changed the annex's live detection from 4 chart-axis nodes to 19 real chapters.
  Scored with `steps/detect_structure/eval/score.py --live` against the committed gold
  contents lists. Boundary evidence is `assemble_html`'s `BoundaryUnmatched` (a
  positional cut, i.e. no heading block matched at the section start).

  | Document | Chapters vs gold | Exact / tolerant | Page accuracy | Boundaries | Verdict |
  |---|---|---:|---:|---:|---|---|
  | `climate-action-plan-2023` | 25 / 25 | 24 / 25 | 0.958 | 61 positional | **no** |
  | `climate-action-plan-2023-annex-of-actions` | 19 / 21 | 19 / 19 | 0.893 | 19 positional | **no** |
  | `climate-action-plan-2025-annex-of-actions` | 16 / 16 (post-override) | 16 / 16 | 1.000 | 17 positional | **yes, with a recorded exception** |

  **`climate-action-plan-2023`: no.** Every printed chapter is found, but
  `detect_structure` assigns inconsistent `order` values (Foreword 100, Glossary 200,
  Executive Summary 300, then Chapter 1 at 101; Just Transition 701 under Governance
  800). The bundle sorts by `order`, so the published chapters run *Foreword, The
  Critical Nature of the Challenge, Glossary of Acronyms, Executive Summary…*. Wrong
  order is a rule-1 failure even though the set is complete. 61 boundaries are
  positional. The structure fix is the named follow-up change; the hold text is
  rewritten to name this, not the old "collapses it to two chapters".

  **`climate-action-plan-2023-annex-of-actions`: no.** The refreshed detector follows
  the printed contents and finds 19 of 21 chapters, in order, with titles matching the
  printed wording. Research (RE) and Electricity (EL) are missing; 19 boundaries are
  positional. Hold text rewritten to name the two missing chapters.

  **`climate-action-plan-2025-annex-of-actions`: yes.** All 16 contents entries are
  published as level-1 chapters in printed order, the `The Marine Environment`
  override included, at page accuracy 1.0. **Exception recorded by the maintainer:**
  the 17 `BoundaryUnmatched` entries are one per chapter and each sits on that
  chapter's printed start page (8, 10, 13, 17, 21, 23, 27, 31, 46, 51, 55, 57, 59,
  61, 66, 87). The chapter titles are printed into the theme-divider artwork, so no
  text block exists to match; the cut is positional and correct. This satisfies
  criterion (b) for this document; the document is un-held.

  Criterion (c), checked on the refreshed chain (`--from clean_text --to
  extract_annex_status`): action counts did not move (2023 annex 445, 2024 annex 126,
  2025 annex 146) and status counts did not move. Two status totals were already
  short of `expected_status_counts` before this work (`2023-q2` Complete 36 vs 35;
  `2023-q3` 24 vs 23); unrelated to the hybrid, recorded as a separate finding.

## Results

Written 2026-12-01. Evidence is a **small hand-reviewed sample** (7 pages in 3
documents, not every tool on every page), so read the numbers as a ranking
signal, not a measurement. Verdicts are in `results/rubric.json`; the review
page is `results/review/index1.html`.

### Stage 0 — structure on the 3 held documents (rule 1)

| Doc | Docling | MinerU | Ours |
|---|---|---|---|
| `climate-action-plan-2023` | yes (spurious `\x07`) | yes | no |
| `climate-action-plan-2023-annex-of-actions` | yes | yes | no |
| `climate-action-plan-2025-annex-of-actions` | no (chapters flattened to h2) | no (same) | yes |

Docling and MinerU each met rule 1 on 2 of 3. Marker, PyMuPDF4LLM and
`docling_img` were **not** judged on this gate (see Limitations).

### Stage 1 — conversion coverage, speed, determinism

- 8 documents per row. Docling, MinerU, PyMuPDF4LLM and ours converted 8/8;
  Marker (`marker1`, 1.10.2 on torch/MPS) 8/8; the first Marker environment
  (`marker`, the `indra-onnx` route) 2/8 (upstream `TypeError` in
  `sectionheader.py`), abandoned. pdf2htmlEX 0/8: Docker not installed.
- Speed (s/page, Apple MPS or CPU): Docling 0.46–3.3, MinerU 1.0–2.1,
  PyMuPDF4LLM 0.09–0.87, **Marker 2.5–19.3** (19.3 on the 284-page CAP 2023).
- Determinism (cycle plan, two runs): Docling, MinerU and Marker byte-identical.

### Stage 1 — hand-review verdicts (rubric items 1–5, latest verdict wins)

Per page, items 1–5 in order; P pass, F fail, n n/a, `-` not judged, `.` item not judged.

| Page | marker1 | docling | docling_img | mineru | pymupdf4llm | ours |
|---|---|---|---|---|---|---|
| CAP Q4 p. 4 (scan) | PPnPP | PPnPP | PPPPP | PPnPP | PFnFP | PFnFF |
| CAP Q4 p. 12 (infographic) | FFFFF | - | FFFFF | FFFFF | FFFFF | FFFFF |
| CAP Q4 p. 20 (infographic) | FFFFF | - | - | - | FFFFF | FFFFF |
| Cycle plan p. 3 (map) | nnPPP | nnFFn | nnFFn | nnPPP | nnPFF | - |
| Cycle plan p. 4 (dense map) | nnPPP | - | nnFFF | - | - | - |
| Transport strategy p. 188 | PnPPP | PnFPP | PnPPP | PnPPP | PnPFF | FnFFF |
| Transport strategy p. 218 | PPPPP | PPFPP | PPPFP | PPFF. | FPPPP | PFPF. |

Totals excluding the infographics (pp. 12 and 20, which every judged tool failed
and which are not treated as a differentiator): marker1 **19 pass / 0 fail**; MinerU 13 / 2;
docling_img 13 / 6; docling 11 / 4; PyMuPDF4LLM 9 / 7; ours 3 / 9.

Cycle plan p. 4 and CAP Q4 p. 20 were judged on 2026-12-01 (task 1.3 of
`adopt-marker-html-conversion`). Maintainer note on p. 20: "this is an
infographic". pdf2htmlEX was also judged on both pages (FFFFF each) but has no
column in this table. Consequence: CAP Q4 p. 20, like p. 12, is a
curator-declared graphic page (`graphic_pages`, task 8.3), not a converter
defect; the vector-only classifier does not flag it (task 4.3 found no
candidates in this document), so declaring it logs `GraphicPageNotCandidate`.

Observations:
- **Marker**: no failure on any judged page except the infographic. It also
  passed cycle p. 3 where Docling and PyMuPDF4LLM failed.
- **Docling (as configured)** failed rule 3 on every page with figures: its
  default pipeline did not generate picture images (a harness configuration
  issue, see `docling_img`). It also dumps map place-name labels as text
  (cycle plan: about 7,500 words against a 7,255-word text layer; ours 1,968).
- **`docling_img`** (`generate_picture_images=True`, `images_scale=2.0`, 142/142,
  73/73, 2/2 pictures now carry image data) fixed figures on pp. 188 and 218
  but placed text below the image on p. 218 (rule 4) and, like every tool,
  does not treat vector maps (cycle pp. 3, 4) as pictures.
- **MinerU**: figure placement failure and a chart emitted as raw JSON text on
  p. 218; low text yield on map pages (241 words; maps emitted as images);
  spurious intra-word spaces in headings in the smoke test.
- **PyMuPDF4LLM**: no layout model; two-column order, page header prefixed to
  body, H3 rendered as text.
- **Ours** is the weakest on these pages (garbled start and `webp` references
  on p. 218, table and semantics failures on p. 188), but is the baseline, not a
  candidate.

### Granite Docling V2 500M screening (subset-scoped; see the Log entry of 2026-12-01)

Seven review pages and the 96-page CAP 2025 annex only, for `docling_vlm_500m`, `docling_vlm_500m_bt` and `docling_vlm_2b` (2B ruled out, see the Log). The rules 2–5 rulings are in `results/rubric.json` under the rows `docling_vlm_500m` and `docling_vlm_500m_bt`.
The structure table is `results/structure_cap2025_annex.md`. Rule 1 on the full documents is `not judged — subset scope`.

## Conclusion

Written 2026-12-01.

**Decision (maintainer, 2026-12-01): adopt Marker (`marker-pdf` 1.10.2,
`marker1` configuration) as the primary converter; Docling as the fallback.**

Reasoning: on the hand-reviewed pages Marker is the only tool with no failure
outside the infographic, including figure placement and the map page where
Docling and PyMuPDF4LLM fail. The frozen decision rule's speed clause was
relaxed by the maintainer (accuracy over speed; Log, 2026-12-01), so Marker's
2.5–19.3 s/page is accepted. Docling is the fallback because it is the
permissive-licence option (code MIT, confirmed from package metadata) and is
fast, and its figure failure was a configuration problem, now fixed in
`docling_img`.

This is a **deviation from the frozen decision rule**, recorded as such:
- rule 4 speed clause relaxed;
- the infographic page (CAP Q4 p. 12) not counted as a differentiator, because
  no tool treats it correctly;
- rule 1 was never judged for Marker (see Limitations), so Marker is adopted on
  page-level evidence, not on the formal 2-of-3 held-document gate.

### Constraints for the implementation

- **Pinned versions:** `marker-pdf==1.10.2` (with `surya-ocr==0.17.1`),
  torch/MPS route, `six==1.17.0`; Docling `2.151.1`. The abandoned `marker`
  2.x configuration crashes on long documents: do not use it.
- **Runtime:** local, no paid API. About 2.2 GB of models for MinerU and
  further models for Marker/Docling are downloaded to `~/.cache`; mind the
  boot-volume headroom (95% used, 11 GiB free at last check). Marker's HTML
  carries no page markers: per-page output needs a JSON pass over the whole
  document (cached and idempotent in this harness), costing a re-run of that
  document (about 10–15 min for large ones).
- **Determinism:** Marker was byte-identical across two runs; keep it pinned
  and re-test on upgrade.
- **Marker licence (primary-source reading 2026-12-01; not legal advice):**
  weights under a modified AI Pubs Open Rail-M licence. The current vendor text
  grants free use unless **revenue exceeded $5M in the prior year** or **more
  than $5M equity or debt funding was raised** (either one), with personal and
  research use exempt; it also bars use where you provide a product or service
  that competes with the vendor's, and has a share-alike clause applying the
  licence to "the Output", plus an attribution requirement. Commercial use
  above the threshold needs a paid licence (no price published). The installed
  1.10.2 package metadata instead says `$2M` and code `GPL-3.0`, while the
  current repo README says code `Apache-2.0`: **the text governing the 1.10.2
  weights is unresolved.** The maintainer's position: acceptable for now
  (non-commercial, company revenue under €2M); to be revisited if it becomes
  a problem. Whether published converted HTML is "Output" under the
  share-alike clause is **not stated** by the licence and is the main open
  legal question.
- **Docling fallback:** code MIT; the licences of its layout, table and OCR
  model weights are **not yet checked**. The Granite Docling V2 weights (500M
  and 2B, ibm-granite) are Apache-2.0, but that covers the VLM path only. The
  2.151.1 classic pipeline weights stay unchecked, so this does not close the
  licence gap for the classic pipeline.

### Known limitations

- **Small sample.** 7 pages in 3 documents; no tool was judged on every page.
  Marker was not judged on cycle p. 4 or CAP Q4 p. 20; Docling and
  `docling_img` not on p. 20 and (Docling) not on p. 4 of the cycle plan.
- **Rule 1 never judged for Marker** (nor PyMuPDF4LLM, `docling_img`): the
  held-document structure gate is unverified for the winner. First
  implementation task: compare Marker's headings against the printed contents
  of the three held documents, and fall back to Docling's structure (or a
  hybrid) if Marker flattens a chapter level as Docling and MinerU did on the
  CAP 2025 annex.
- **Infographics and vector maps are unsolved by every tool.** They need a
  page classifier (dense vector paths, few real text blocks) that rasterises
  such pages and treats them as one image. This is the highest-value
  improvement and applies to Marker, Docling and the in-house chain alike.
- **Cycle plan maps**: Docling emits place-name label lists; MinerU emits
  images; ours drops about 73% of the text layer (cause unconfirmed).
- **pdf2htmlEX was never run** (no Docker), so "positioned fidelity" was not
  evaluated as an approach.
- **Docling artefacts:** a spurious `\x07` control character on the CAP 2023
  document; chapters flattened to h2 on the CAP 2025 annex.
- **Reference truth** for rules 2 and 4 was the printed page by eye plus an
  independent `pdftotext` hint, not a machine-scored reference. Scores here are
  one reviewer's judgements; there is no inter-rater check.
- **`documents.yml` hold on the CAP 2025 annex** may be stale (ours was judged
  usable there). Check separately; not a finding about the converters.
- **Experiment hygiene:** the experiment is **untracked** in the worktree
  (`results/` is gitignored and regenerable; `docling_img` and the review page
  were added during review).

### Next

Open an OpenSpec change with real spec deltas (e.g.
`document-structure-detection`); un-holding documents belongs to that change.
Suggested order: (1) Marker rule 1 check on the three held documents;
(2) infographic/map page classifier; (3) wire Marker into the pipeline behind
the existing step contract with Docling as fallback; (4) resolve the Marker
licence text and the share-alike question before any commercial use.

## Reproduce

```bash
cd pipelines/document_pipeline/experiments/2026-11-22-pdf-to-html-bakeoff
# The repo has no pyproject/shared env with PyMuPDF on a fresh worktree, so the
# harness pulls its own tiny deps; each converter gets its own venv under results/envs/.
H="uv run --no-project --with pymupdf==1.28.0 --with markdown-it-py==4.3.0"
$H python run.py --stage 0 --smoke --doc climate-action-plan-2023-annex-of-actions   # 5-page smoke -> results/smoke/
$H python run.py --stage 0 --steps-dir <path-to>/pipelines/document_pipeline/steps   # full stage 0 (docling, mineru, ours)
$H python run.py --stage 1 --steps-dir <path-to>/pipelines/document_pipeline/steps   # stage 1 (all rows, all 8 docs)
$H python run.py --stage 1 --phase fragments    # per-page review fragments (idempotent; marker JSON pass is cached)
$H python run.py --stage 1 --phase determinism  # cycle plan twice per model-based tool -> results/determinism.json
#   per-tool/per-doc: --tool docling|mineru|marker1|pymupdf4llm|ours  --doc <doc_slug>
# Granite Docling V2 rows (page-scoped; never run by a bare command; need --tool and --doc):
$H python run.py --stage 1 --tool docling_vlm_500m --doc climate-action-plan-2023-annex-of-actions --page-set 1-5 --force
#   one page at a time with the CLI, for reference (same preset, same page range):
#   results/envs/docling_vlm/bin/docling --pipeline vlm --vlm-model granite_docling_v2_500m --page-range 1-5 <pdf>
#   weights: HF_HOME=results/hf_home results/envs/docling_vlm/bin/docling-tools models download granite_docling_v2_500m -o results/docling_models
python3 review.py --stage 0 --port 8765    # stdlib only; prints the LAN URL; no auth
python3 review.py --stage 1 --port 8766    # stage-1 rubric pages (8765 is often taken by another session)
```

Outputs: `results/{docling,mineru,marker,marker1,pymupdf4llm,pdf2htmlex,ours}/<doc_slug>/`
(raw output, `run.json`, `headings.json`, `error.json` on failure),
`results/reference/<doc_slug>/` (independent text), `results/fragments/` + `review_pages.json`,
`results/manifest.json` + `manifest_check*.json`, `results/versions.md`,
`results/contents_pages.json`, `results/determinism.json`, `results/review/`,
`results/rubric.json` (written by the review server).
`results/docling_vlm_*/<doc_slug>/` also hold `fragments/pNNN.html`, `worker.json`, `invented_words.json` and per-page errors and truncation flags in `run.json`.
The tests for the VLM rows run with `python3 -m unittest test_run_vlm test_review_vlm` and `results/envs/docling_vlm/bin/python -m unittest test_vlm_lib`.
