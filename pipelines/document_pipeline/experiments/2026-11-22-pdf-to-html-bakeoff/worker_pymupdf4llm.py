#!/usr/bin/env python3
"""PyMuPDF4LLM worker — runs INSIDE results/envs/pymupdf4llm.

    worker_pymupdf4llm.py <pdf> <outdir>

`to_markdown(page_chunks=True, write_images=True)`; writes chunks.json (per-page
text + metadata, the page provenance), pymupdf4llm.md (chunks joined by a blank
line) and images/. Markdown -> HTML is done by the harness (shared converter).
"""
import json
import sys
import time
from pathlib import Path

t0 = time.time()
pdf, outdir = sys.argv[1], Path(sys.argv[2])
outdir.mkdir(parents=True, exist_ok=True)
(outdir / "images").mkdir(exist_ok=True)

import pymupdf  # noqa: E402
import pymupdf4llm  # noqa: E402

chunks = pymupdf4llm.to_markdown(pdf, page_chunks=True, write_images=True,
                                 image_path=str(outdir / "images"), image_format="png")
(outdir / "chunks.json").write_text(json.dumps(
    [{"page": (c.get("metadata") or {}).get("page_number", i + 1), "text": c.get("text", ""),
      "metadata": {k: v for k, v in (c.get("metadata") or {}).items() if isinstance(v, (str, int, float))}}
     for i, c in enumerate(chunks)], ensure_ascii=False, indent=0), encoding="utf-8")
(outdir / "pymupdf4llm.md").write_text("\n\n".join(c.get("text", "") for c in chunks), encoding="utf-8")
info = {"pymupdf": pymupdf.__version__, "pymupdf4llm": getattr(pymupdf4llm, "__version__", "?"),
        "chunks": len(chunks), "convert_s": round(time.time() - t0, 2), "device": "cpu"}
(outdir / "worker.json").write_text(json.dumps(info), encoding="utf-8")
print(json.dumps(info))
