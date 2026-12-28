#!/usr/bin/env python3
"""Step: rasterise_graphic_pages — render each curator-declared graphic page to
one deterministic WebP and capture its text layer as a long description.

Input is `detect_graphic_pages/output.json`. Per document it carries
`rasterise_pages` (sorted 1-based ints, already range-checked and restricted to
pages declared in `documents.yml`). This step renders exactly those pages and
nothing else: it never decides which pages are graphics.

Why the text layer is read from the PDF with PyMuPDF and not from
`extract_pages`: the sidecars hold spans grouped for structure detection, not a
reading order, and this step needs the same words in the order a reader would
meet them. `page.get_text("blocks", sort=True)` gives blocks ordered top to
bottom then left to right, straight from the file, with no dependency on a
sidecar that could be stale against the PDF being rendered.

Determinism: the same page must yield the same bytes on every run and machine.
Render at a fixed DPI with no alpha, hand the raw RGB samples to Pillow, and
save lossless WebP with `method=6` and no EXIF/ICC/XMP. Lossless rather than a
fixed quality because these pages are maps and diagrams with thin lines and
small labels (lossy WebP smears both) and because lossless has no quality knob
whose encoder behaviour could drift between libwebp versions.

The step emits no body text. The labels live only in `long_description`;
`assemble_html` turns the record into `<figure>`/`<details>`.
"""
import argparse
import hashlib
import io
import re
from datetime import datetime, timezone
from pathlib import Path

import pymupdf
from PIL import Image

from lib.cli_utils import add_doc_arg
from lib.file_utils import (IncrementalWriter, append_error, read_json, retained_errors,
                            write_json, write_status)

STEP_NAME = "rasterise_graphic_pages"

DPI = 150
WEBP_SETTINGS = {"lossless": True, "quality": 100, "method": 6}
# A title must be clearly larger than the page's typical text, else the page
# has no identifiable title and the positional fallback is used.
TITLE_SIZE_RATIO = 1.2
TITLE_MAX_CHARS = 120


def asset_id(page: int) -> str:
    """`p003-g01`; four digits from page 1000 on (`^p\\d{3,4}-[ftg]\\d{2}$`)."""
    return f"p{page:03d}-g01"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def encode_webp(pixmap) -> bytes:
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", exif=b"", icc_profile=None, **WEBP_SETTINGS)
    return buffer.getvalue()


def render_page(pdf_page) -> tuple:
    """(webp bytes, width px, height px) of the whole page."""
    pixmap = pdf_page.get_pixmap(dpi=DPI, alpha=False)
    return encode_webp(pixmap), pixmap.width, pixmap.height


def long_description(pdf_page) -> str:
    """Text-layer blocks in reading order, one per line; empty with no text layer."""
    lines = []
    for block in pdf_page.get_text("blocks", sort=True):
        if block[6] != 0:  # image block
            continue
        text = _clean(block[4])
        if text:
            lines.append(text)
    return "\n".join(lines)


def page_caption(pdf_page, page: int) -> str:
    """The page's own title: the first contiguous run of lines set in the
    largest type on the page, provided that type is at least TITLE_SIZE_RATIO
    times the median span size. Otherwise `Graphic from page N`."""
    spans = []
    for block in pdf_page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = _clean("".join(s["text"] for s in line["spans"]))
            if text and line["spans"]:
                size = max(s["size"] for s in line["spans"])
                spans.append((round(size, 1), line["bbox"][1], line["bbox"][0], text))
    fallback = f"Graphic from page {page}"
    if not spans:
        return fallback
    sizes = sorted(s[0] for s in spans)
    median = sizes[len(sizes) // 2]
    largest = sizes[-1]
    if largest < TITLE_SIZE_RATIO * median:
        return fallback
    top = sorted((s for s in spans if s[0] == largest), key=lambda s: (s[1], s[2]))
    group, last_y = [], None
    for _, y, _, text in top:
        if last_y is not None and y - last_y > 1.5 * largest:
            break
        # Overprinted duplicate layers repeat a line, sometimes with a trailing
        # space or dash; keep the first occurrence only.
        if not any(text.rstrip(" -") in seen for seen in group):
            group.append(text)
        last_y = y
    caption = _clean(" ".join(group))
    if not caption or len(caption) > TITLE_MAX_CHARS:
        return fallback
    return caption


def rasterise_page(pdf, doc_id: str, page: int, step_dir: Path) -> dict:
    pdf_page = pdf[page - 1]
    data, width, height = render_page(pdf_page)
    ident = asset_id(page)
    relative = f"assets/{doc_id}/{ident}.webp"
    target = step_dir / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return {
        "doc_id": doc_id,
        "page": page,
        "asset_id": ident,
        "asset": relative,
        "sha256": hashlib.sha256(data).hexdigest(),
        "width": width,
        "height": height,
        "caption": page_caption(pdf_page, page),
        "long_description": long_description(pdf_page),
    }


def clear_assets(assets_dir: Path) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    for stale in assets_dir.glob("*.webp"):
        stale.unlink()


def _error(step_dir, error_type: str, message: str, context: dict) -> None:
    append_error(step_dir, {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    })


def process(upstream_records, pdf_paths, step_dir, writer, doc_id=None, verbose=False):
    """Rasterise every document's `rasterise_pages`. `pdf_paths` maps doc id to PDF."""
    step_dir = Path(step_dir)
    errors_path = step_dir / "errors.json"
    previous_errors = read_json(errors_path) if errors_path.exists() else []
    input_keys = {r["doc_id"] for r in upstream_records}

    documents = upstream_records
    if doc_id is not None:
        documents = [r for r in documents if r["doc_id"] == doc_id]
    processed_keys = {r["doc_id"] for r in documents
                      if not writer.is_processed(r["doc_id"])}
    write_json(errors_path,
               retained_errors(previous_errors, input_keys, processed_keys,
                               document_key="doc_id"))

    for record in documents:
        did = record["doc_id"]
        if writer.is_processed(did):
            continue
        wanted = sorted(set(record.get("rasterise_pages") or []))
        if not wanted:
            # Nothing declared: a record with no pages, and no stale assets.
            clear_assets(step_dir / "assets" / did)
            writer.append([{"doc_id": did, "pages": []}])
            continue

        pdf_path = pdf_paths.get(did)
        if pdf_path is None or not Path(pdf_path).exists():
            _error(step_dir, "SourcePdfMissing",
                   f"No source PDF for {did!r}; run fetch_pdfs first.",
                   {"doc_id": did, "pdf_path": str(pdf_path) if pdf_path else None})
            writer.append([])
            continue

        clear_assets(step_dir / "assets" / did)
        pdf = None
        try:
            pdf = pymupdf.open(str(pdf_path))
            pages = []
            for page in wanted:
                try:
                    pages.append(rasterise_page(pdf, did, page, step_dir))
                except Exception as e:
                    _error(step_dir, "GraphicPageRenderFailed", str(e),
                           {"doc_id": did, "page": page})
        except Exception as e:
            _error(step_dir, "DocumentRasterisationFailed", str(e),
                   {"doc_id": did, "pdf_path": str(pdf_path)})
            writer.append([])
            continue
        finally:
            if pdf is not None:
                pdf.close()

        if len(pages) != len(wanted):
            # A declared page that did not render must not publish a partial
            # document as complete; leave it unprocessed so a re-run retries.
            writer.append([])
            continue
        writer.append([{"doc_id": did, "pages": pages}])
        if verbose:
            print(f"  {did}: {len(pages)} page(s)", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Render declared graphic pages to deterministic WebP with a "
                    "text-layer long description")
    parser.add_argument("--input", required=True,
                        help="Path to detect_graphic_pages/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true", help="Re-render every document")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    add_doc_arg(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    upstream_records = read_json(Path(args.input)).get("results", [])

    fetch_dir = step_dir.parent / "fetch_pdfs"
    fetch_output = fetch_dir / "output.json"
    pdf_paths = {}
    if fetch_output.exists():
        for record in read_json(fetch_output).get("results", []):
            if record.get("pdf_path"):
                pdf_paths[record["doc_slug"]] = fetch_dir / record["pdf_path"]

    writer = IncrementalWriter(output_path, STEP_NAME, key_field="doc_id",
                               force=args.force, target_key=args.doc, input_path=args.input)
    process(upstream_records, pdf_paths, step_dir, writer,
            doc_id=args.doc, verbose=args.verbose)
    count = writer.finalize()
    write_status(step_dir, count)
    print(f"Wrote {count} of {len(upstream_records)} document record(s) to {output_path}")


if __name__ == "__main__":
    main()
