#!/usr/bin/env python3
"""Granite Docling V2 worker. Runs INSIDE results/envs/docling_vlm (not the repo env).

    worker_docling_vlm.py <pdf> <outdir> --preset granite_docling_v2_500m|granite_docling_v2_2b
        [--page-set 1-5|3,4,188] [--engine mlx|transformers] [--backend-text] [--crop-pictures]
        [--tool NAME] [--doc-slug SLUG]

Settings are the design decisions of compare-granite-docling-v2: explicit engine (D3),
full-page prompt with no task restriction (D4), native picture crops (D5), one
DocumentConverter per contiguous run of the page set (D6). Output per page:
pNNN.html under fragments/, plus docling.json, docling.md, headings.json, run.json.
"""
import argparse
import glob
import json
import os
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vlm_lib  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("pdf")
ap.add_argument("outdir")
ap.add_argument("--preset", required=True)
ap.add_argument("--page-set", default=None)
ap.add_argument("--engine", choices=["mlx", "transformers"], default="mlx")
ap.add_argument("--backend-text", action="store_true")
ap.add_argument("--crop-pictures", action="store_true", help="harness fallback: crop figures from the source PDF")
ap.add_argument("--tool", default="docling_vlm")
ap.add_argument("--doc-slug", default=None)
args = ap.parse_args()

t0 = time.time()
started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
pdf, outdir = Path(args.pdf), Path(args.outdir)
(outdir / "fragments").mkdir(parents=True, exist_ok=True)
slug = args.doc_slug or pdf.stem

import fitz  # noqa: E402
n_pdf_pages = len(fitz.open(pdf))
pages = vlm_lib.parse_page_set(args.page_set) if args.page_set else list(range(1, n_pdf_pages + 1))
if max(pages) > n_pdf_pages:
    sys.exit(f"page set reaches {max(pages)} but the PDF has {n_pdf_pages} pages")

import docling  # noqa: E402
import mlx_vlm  # noqa: E402
import transformers  # noqa: E402
import docling_core  # noqa: E402
from docling.datamodel.base_models import InputFormat  # noqa: E402
from docling.datamodel.pipeline_options import VlmConvertOptions, VlmPipelineOptions  # noqa: E402
from docling.datamodel.vlm_engine_options import MlxVlmEngineOptions, TransformersVlmEngineOptions  # noqa: E402
from docling.datamodel.backend_options import PdfBackendOptions  # noqa: E402
from docling.document_converter import DocumentConverter, PdfFormatOption  # noqa: E402
from docling.pipeline.vlm_pipeline import VlmPipeline  # noqa: E402
from docling_core.types.doc import ImageRefMode  # noqa: E402

engine_opts = MlxVlmEngineOptions() if args.engine == "mlx" else TransformersVlmEngineOptions(device="mps")
vlm_options = VlmConvertOptions.from_preset(args.preset, engine_options=engine_opts)
# doclang.tasks stays None (full-page prompt, design D4); batch_size stays 1 (clean per-page timing)
opts = VlmPipelineOptions(vlm_options=vlm_options, generate_picture_images=True, images_scale=2.0,
                          force_backend_text=args.backend_text, generate_page_images=True)
if os.environ.get("DOCLING_ARTIFACTS_PATH"):
    opts.artifacts_path = os.environ["DOCLING_ARTIFACTS_PATH"]
backend_options = PdfBackendOptions()
conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(
    pipeline_cls=VlmPipeline, pipeline_options=opts, backend_options=backend_options)})

per_page, device = [], "mps (mlx)" if args.engine == "mlx" else "mps"
t_load = None
t_conv0 = time.time()
last_doc = None
for a, b in vlm_lib.contiguous_runs(pages):
    t_run = time.time()
    res = conv.convert(str(pdf), page_range=(a, b))
    if t_load is None:
        t_load = round(t_run - t0, 2)  # imports + converter build; the model loads on the first convert
    run_s = time.time() - t_run
    doc = res.document
    last_doc = doc
    errs_by_page = {}
    for e in res.errors:
        errs_by_page.setdefault(getattr(e, "page_no", None), []).append(str(getattr(e, "error_message", e)))
    for pg in res.pages:
        p = pg.page_no
        resp = getattr(getattr(pg, "predictions", None), "vlm_response", None)
        text = getattr(resp, "text", None)
        stop = getattr(getattr(resp, "stop_reason", None), "value", None) or str(getattr(resp, "stop_reason", ""))
        gen = getattr(resp, "generation_time", -1)
        (outdir / "fragments" / f"p{p:03d}.html").write_text(doc.export_to_html(page_no=p, image_mode=ImageRefMode.EMBEDDED), encoding="utf-8")
        per_page.append({"page": p, "seconds": round(gen if gen and gen > 0 else run_s / max(1, b - a + 1), 2),
                         "errors": errs_by_page.get(p, []) + errs_by_page.get(None, []),
                         "truncated": vlm_lib.is_truncated(text, stop), "stop_reason": stop})
    if len(vlm_lib.contiguous_runs(pages)) == 1:
        (outdir / "docling.md").write_text(doc.export_to_markdown(), encoding="utf-8")
        doc.save_as_json(outdir / "docling.json")
        doc.save_as_html(outdir / "docling.html", image_mode=ImageRefMode.REFERENCED, artifacts_dir=Path("artifacts"))
    else:
        (outdir / f"docling_{a:03d}-{b:03d}.md").write_text(doc.export_to_markdown(), encoding="utf-8")
        doc.save_as_json(outdir / f"docling_{a:03d}-{b:03d}.json")
convert_s = round(time.time() - t_conv0, 2)

# headings: TitleItem plus every SectionHeaderItem level, from the converted pages
heads = []
if last_doc is not None:
    from docling_core.types.doc import DoclingDocument
    jsons = sorted(glob.glob(str(outdir / "docling*.json")))
    for jp in jsons:
        heads += vlm_lib.headings_from_doc(DoclingDocument.load_from_json(jp), pages)
(outdir / "headings.json").write_text(json.dumps(heads, indent=1), encoding="utf-8")

images = None
if args.crop_pictures:  # off by default (design D5); the verdict notes it as a harness intervention
    from docling_core.types.doc import DoclingDocument
    cropped = []
    for jp in sorted(glob.glob(str(outdir / "docling*.json"))):
        cropped += vlm_lib.crop_pictures(pdf, DoclingDocument.load_from_json(jp), outdir)
    images = "cropped-from-source"

# invented-text signal (design D11): output words that are absent from the PDF text layer, born-digital pages only
src_pdf = fitz.open(pdf)
invented = {}
for p in pages:
    layer = src_pdf[p - 1].get_text()
    frag = outdir / "fragments" / f"p{p:03d}.html"
    if vlm_lib.is_born_digital(layer) and frag.exists():
        invented[str(p)] = vlm_lib.invented_words(frag.read_text(encoding="utf-8"), layer)
(outdir / "invented_words.json").write_text(json.dumps(invented, indent=1, ensure_ascii=False), encoding="utf-8")

peak_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6)  # bytes on macOS
run = vlm_lib.build_run_json(
    tool=args.tool, doc_slug=slug, pages=pages, preset=args.preset,
    repo_id=vlm_options.model_spec.default_repo_id, engine=args.engine, device=device,
    scale=vlm_options.scale, max_new_tokens=vlm_options.model_spec.max_new_tokens,
    batch_size=vlm_options.batch_size, doclang_tasks=None, force_backend_text=args.backend_text,
    do_char_normalization=backend_options.do_char_normalization,
    versions={"docling": docling.__version__ if hasattr(docling, "__version__") else "2.155.0",
              "docling-core": __import__("importlib.metadata").metadata.version("docling-core"),
              "mlx-vlm": __import__("importlib.metadata").metadata.version("mlx-vlm"), "transformers": transformers.__version__},
    model_load_s=t_load, convert_s=convert_s, per_page=sorted(per_page, key=lambda r: r["page"]),
    peak_memory_mb=peak_mb, started=started, finished=time.strftime("%Y-%m-%dT%H:%M:%S%z"), images=images)
(outdir / "worker.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
print(json.dumps({k: run[k] for k in ("pages", "model_load_s", "convert_s", "peak_memory_mb")}))
