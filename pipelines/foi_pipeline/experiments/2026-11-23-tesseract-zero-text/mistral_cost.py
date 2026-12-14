#!/usr/bin/env python3
"""Measure what Mistral OCR costs, and how much of it Tesseract could displace.

`transform_disclosure_files/ocr_cache/` holds one entry per paid OCR call
(written once and reused forever), so it is an accurate record of the API
spend. Joining it with the PDF cache and the current transform output answers
three questions the experiment depends on:

  * how many pages have been paid for, in total?
  * of those, how many were on PDFs with no text layer — the only ones an
    OCR engine can improve on — and how many of *those* are image-only under
    both pymupdf and pdfplumber, which is the pipeline's definition of
    zero-text?
  * how many files currently *select* Mistral, and how many pages is that?

Prices are list prices read on 2026-11-23; `mistral-ocr-latest` currently maps
to OCR 4.1 at $4 per 1,000 pages (OCR 3 is $2). The page counts are the
historical record and the dollar figures are derived from them, so a later
price change does not silently rewrite what was measured.

Read-only, offline. Run from foi_pipeline/:

    uv run --with pymupdf --with pdfplumber python \
      experiments/2026-11-23-tesseract-zero-text/mistral_cost.py \
      --steps-dir /path/to/main/checkout/pipelines/foi_pipeline/steps

Without pdfplumber the image-only split is skipped and only pymupdf is
reported.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

_HERE = Path(__file__).parent
_FOI_PIPELINE = _HERE.parents[1]

_PRICES_PER_1000_PAGES = {"OCR 4.1 (list)": 4.0, "OCR 3 (list)": 2.0}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--steps-dir", type=Path, default=_FOI_PIPELINE / "steps")
    ap.add_argument("--out", type=Path, default=_HERE / "findings.json")
    args = ap.parse_args()

    import pymupdf
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None

    steps = args.steps_dir.resolve()
    verify = json.loads((steps / "verify_disclosure_files" / "output.json").read_text())
    record_by_sha = {
        hashlib.sha256(r["file_url"].encode("utf-8")).hexdigest(): r
        for r in verify["results"]
    }
    transform = json.loads(
        (steps / "transform_disclosure_files" / "output.json").read_text())["results"]
    pdf_cache = steps / "verify_disclosure_files" / "cache"
    ocr_cache = steps / "transform_disclosure_files" / "ocr_cache"

    info_by_sha: dict[str, tuple[int, bool]] = {}

    def pdf_info(sha: str) -> tuple[int, bool] | None:
        """(page_count, has_text_layer) for a cached PDF, or None if unreadable."""
        if sha in info_by_sha:
            return info_by_sha[sha]
        path = pdf_cache / f"{sha}.bytes"
        if not path.exists():
            return None
        try:
            with pymupdf.open(path) as doc:
                info_by_sha[sha] = (
                    doc.page_count,
                    any(page.get_text().strip() for page in doc),
                )
        except Exception:
            return None
        return info_by_sha[sha]

    def page_count(sha: str) -> int | None:
        info = pdf_info(sha)
        return info[0] if info else None

    entries = sorted(ocr_cache.glob("*.json")) if ocr_cache.exists() else []
    counted = unknown = pages_total = 0
    text_files = zero_files = 0
    zero_pages = 0
    image_only_pages = 0
    image_only: list[dict] = []
    zero_examples = []
    for entry in entries:
        sha = entry.stem
        info = pdf_info(sha)
        if info is None:
            unknown += 1
            continue
        pages, has_text = info
        counted += 1
        pages_total += pages
        if has_text:
            text_files += 1
        else:
            zero_files += 1
            zero_pages += pages
            record = record_by_sha.get(sha)
            example = {
                "public_body_id": (record or {}).get("public_body_id"),
                "pages": pages,
                "file_url": (record or {}).get("file_url"),
            }
            # A PDF with no pymupdf text is not necessarily image-only: the
            # pipeline's zero-text definition requires pdfplumber to be empty too.
            if pdfplumber is not None:
                try:
                    with pdfplumber.open(pdf_cache / f"{sha}.bytes") as doc:
                        example["pdfplumber_chars"] = sum(
                            len((page.extract_text() or "").strip())
                            for page in doc.pages)
                except Exception:
                    example["pdfplumber_chars"] = None
                if example["pdfplumber_chars"] == 0:
                    image_only.append(example)
                    image_only_pages += pages
            if record:
                zero_examples.append(example)

    selected = [r for r in transform if r.get("pdf_extractor") == "mistral_cache"]
    selected_pages = sum(
        page_count(hashlib.sha256(r["file_url"].encode("utf-8")).hexdigest()) or 0
        for r in selected)

    in_output = [e.stem for e in entries if e.stem in record_by_sha]
    result = {
        "paid_ocr_calls_ever": len(entries),
        "paid_pages_total": pages_total,
        "page_counted": counted,
        "page_count_unknown": unknown,
        "paid_calls_in_current_output": len(in_output),
        "paid_pages_in_current_output": sum(page_count(s) or 0 for s in in_output),
        "paid_calls_text_layer": text_files,
        "paid_calls_no_pymupdf_text": zero_files,
        "paid_pages_no_pymupdf_text": zero_pages,
        "paid_calls_image_only": len(image_only),
        "paid_pages_image_only": image_only_pages,
        "image_only_paid_files": image_only,
        "zero_text_paid_files": zero_examples,
        "files_selecting_mistral": len(selected),
        "pages_selecting_mistral": selected_pages,
        "estimated_spend": {
            name: round(pages_total / 1000 * rate, 2)
            for name, rate in _PRICES_PER_1000_PAGES.items()
        },
        "estimated_spend_zero_pymupdf": {
            name: round(zero_pages / 1000 * rate, 4)
            for name, rate in _PRICES_PER_1000_PAGES.items()
        },
        "estimated_spend_image_only": {
            name: round(image_only_pages / 1000 * rate, 4)
            for name, rate in _PRICES_PER_1000_PAGES.items()
        },
    }
    print(json.dumps(result, indent=2))

    if args.out.exists():
        findings = json.loads(args.out.read_text())
        findings["mistral_cost"] = {
            "measured_at": datetime.datetime.now(
                datetime.timezone.utc).isoformat(),
            **result,
        }
        args.out.write_text(json.dumps(findings, indent=2, ensure_ascii=False) + "\n")
        print(f"\nUpdated {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
