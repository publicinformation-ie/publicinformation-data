#!/usr/bin/env python3
"""Docling with picture images ON — runs INSIDE results/envs/docling.

    worker_docling_img.py <pdf> <outdir> <page> [<page> ...]

Separate labelled row `docling_img` (2026-12-01). Identical to worker_docling.py
except `generate_picture_images=True` and image export (REFERENCED for the full
HTML, EMBEDDED for the per-page fragments the review page shows).
The as-configured `docling` row (placeholders) is left untouched.
"""
import json, sys, time
from pathlib import Path

pdf, outdir = Path(sys.argv[1]), Path(sys.argv[2])
pages = [int(p) for p in sys.argv[3:]]
outdir.mkdir(parents=True, exist_ok=True)

from docling.datamodel.accelerator_options import AcceleratorOptions
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import ImageRefMode

opts = PdfPipelineOptions()
opts.accelerator_options = AcceleratorOptions(device="auto")
opts.generate_picture_images = True
opts.images_scale = 2.0
conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})

t0 = time.time()
doc = conv.convert(str(pdf)).document
convert_s = round(time.time() - t0, 1)

doc.save_as_json(outdir / "docling.json", image_mode=ImageRefMode.REFERENCED, artifacts_dir=Path("artifacts_json"))
doc.save_as_html(outdir / "docling.html", image_mode=ImageRefMode.REFERENCED, artifacts_dir=Path("artifacts"))
frag = outdir / "fragments"
frag.mkdir(exist_ok=True)
for p in pages:
    (frag / f"p{p:03d}.html").write_text(doc.export_to_html(page_no=p, image_mode=ImageRefMode.EMBEDDED), encoding="utf-8")
pics = list(doc.pictures)
info = {"convert_s": convert_s, "pages": len(doc.pages), "pictures": len(pics),
        "pictures_with_image": sum(1 for x in pics if x.image is not None)}
(outdir / "worker.json").write_text(json.dumps(info, indent=1))
print(json.dumps(info))
