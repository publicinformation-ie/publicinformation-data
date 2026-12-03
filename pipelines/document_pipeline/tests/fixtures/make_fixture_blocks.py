#!/usr/bin/env python3
"""Generate `converters/marker_fixture_blocks.json`: a Marker-shaped (normalised)
blocks file for `fixture.pdf`, used by test_end_to_end.py to pre-seed the
convert_pdfs cache so the chain runs without any converter.

Built from the PDF's own text layer with PyMuPDF (no layout model): one block per
PyMuPDF text block, headings (largest fonts) as SectionHeader, the running
header and page number as PageHeader/PageFooter furniture. Regenerate with:
    uv run python pipelines/document_pipeline/tests/fixtures/make_fixture_blocks.py
"""
import html
import json
from pathlib import Path

import pymupdf

HERE = Path(__file__).parent
PDF = HERE / "fixture.pdf"
OUT = HERE / "converters" / "marker_fixture_blocks.json"


def build() -> dict:
    pages, blocks = [], []
    with pymupdf.open(str(PDF)) as doc:
        for index in range(len(doc)):
            page = doc[index]
            number = index + 1
            pages.append({"page": number, "width": round(page.rect.width, 2),
                          "height": round(page.rect.height, 2), "ocr": False})
            for n, raw in enumerate(page.get_text("dict")["blocks"]):
                if raw["type"] != 0:
                    continue
                lines = ["".join(s["text"] for s in ln["spans"]).strip() for ln in raw["lines"]]
                text = " ".join(t for t in lines if t)
                if not text:
                    continue
                size = max(s["size"] for ln in raw["lines"] for s in ln["spans"])
                y0, y1 = raw["bbox"][1], raw["bbox"][3]
                furniture = y1 < 60 or y0 > 780
                if furniture:
                    kind, body = ("PageHeader" if y1 < 60 else "PageFooter"), f"<p>{html.escape(text)}</p>"
                elif size >= 13.5:
                    kind, body = "SectionHeader", f"<h2>{html.escape(text)}</h2>"
                else:
                    kind, body = "Text", f"<p>{html.escape(text)}</p>"
                blocks.append({"id": f"/page/{index}/{kind}/{n}", "page": number,
                               "bbox": [round(v, 2) for v in raw["bbox"]], "type": kind,
                               "html": body, "images": [], "ocr": False,
                               "furniture": furniture, "level": None})
    return {"converter": "marker", "converter_version": "fixture", "config_sha256": "fixture",
            "page_count": len(pages), "pages": pages, "blocks": blocks}


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
