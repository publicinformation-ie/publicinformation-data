#!/usr/bin/env python3
"""Docling page-fragment worker — runs INSIDE results/envs/docling.

    worker_docling_pages.py <docling.json> <outdir> <page> [<page> ...]

Loads the lossless JSON saved by worker_docling.py and exports each requested
page with `export_to_html(page_no=N)` (Docling's own item provenance). Images
are Docling's default placeholders (the stage runs use the default pipeline,
which does not generate picture images).
"""
import sys
from pathlib import Path

from docling_core.types.doc import DoclingDocument

doc = DoclingDocument.load_from_json(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
for p in map(int, sys.argv[3:]):
    (out / f"p{p:03d}.html").write_text(doc.export_to_html(page_no=p), encoding="utf-8")
    print("page", p, "ok")
