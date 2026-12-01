#!/usr/bin/env python3
"""Docling worker — runs INSIDE results/envs/docling (not the repo env).

    worker_docling.py <pdf> <outdir> [--pages N]   # first N pages only

Default pipeline, `export_to_html()` with default arguments. Also dumps the
lossless JSON, Markdown, and the document's own heading list (from
SectionHeaderItem / TitleItem) as `docling_headings.json`.
"""
import json
import sys
import time
from pathlib import Path

t0 = time.time()
pdf, outdir = Path(sys.argv[1]), Path(sys.argv[2])
pages = int(sys.argv[sys.argv.index("--pages") + 1]) if "--pages" in sys.argv else None
outdir.mkdir(parents=True, exist_ok=True)

import torch  # noqa: E402
from docling.datamodel.accelerator_options import AcceleratorOptions  # noqa: E402
from docling.datamodel.pipeline_options import PdfPipelineOptions  # noqa: E402
from docling.document_converter import DocumentConverter, PdfFormatOption  # noqa: E402
from docling.datamodel.base_models import InputFormat  # noqa: E402
import docling  # noqa: E402

opts = PdfPipelineOptions()
opts.accelerator_options = AcceleratorOptions(device="auto")
conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})

info = {
    "accelerator_requested": "auto",
    "torch": torch.__version__,
    "mps_available": bool(torch.backends.mps.is_available()),
    "cuda_available": bool(torch.cuda.is_available()),
    "ocr_options": type(opts.ocr_options).__name__,
    "do_ocr": opts.do_ocr,
    "do_table_structure": opts.do_table_structure,
}
try:
    from docling.utils.accelerator_utils import decide_device
    info["device_decided"] = decide_device("auto")
except Exception as e:  # noqa: BLE001
    info["device_decided"] = f"unknown ({e})"

t1 = time.time()
kwargs = {"page_range": (1, pages)} if pages else {}
res = conv.convert(str(pdf), **kwargs)
t2 = time.time()
doc = res.document

(outdir / "docling.html").write_text(doc.export_to_html(), encoding="utf-8")
(outdir / "docling.md").write_text(doc.export_to_markdown(), encoding="utf-8")
doc.save_as_json(outdir / "docling.json")

heads = []
for item, level in doc.iterate_items():
    label = str(getattr(item, "label", ""))
    if label in ("title", "section_header") or label.endswith("TITLE") or label.endswith("SECTION_HEADER"):
        heads.append({"level": getattr(item, "level", None) if label.endswith("section_header") or "SECTION" in label.upper() else 0, "label": label, "text": item.text})
(outdir / "docling_headings.json").write_text(json.dumps(heads, indent=1), encoding="utf-8")

info.update(
    docling_version=getattr(docling, "__version__", "?"),
    load_s=round(t1 - t0, 2),
    convert_s=round(t2 - t1, 2),
    pages_converted=len(doc.pages),
)
(outdir / "worker.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
print(json.dumps(info))
