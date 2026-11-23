#!/usr/bin/env python3
"""Build the population for the Tesseract zero-text experiment.

The hypothesis only applies to PDFs that have **no usable text layer**, i.e.
where both text extractors the pipeline uses return zero characters. pymupdf
alone is not enough: several PDFs pymupdf reports as empty are read fine by
pdfplumber, so "pymupdf zero" over-counts.

For every PDF in `verify_disclosure_files/output.json` this script records:

  * pages, pymupdf characters, pdfplumber characters (pdfplumber is only run
    for pymupdf-zero files, for speed)
  * whether the file reached `transform_disclosure_files`, and if so what the
    current extraction produced (rows, non-empty cells, extractor)
  * whether a Mistral OCR cache entry exists (the paid fallback that rescued
    some of these files)

Files with zero characters under both extractors are split into two strata:

  in_transform          verified, not excluded, reached transform (N is small;
                        these are the files Tesseract would actually replace)
  excluded_at_verify    unverified/rejected, so transform never sees them
                        (mostly non-log scans; listed for completeness)

Reads only cached bytes; makes no network calls and no paid OCR calls.

Run from foi_pipeline/:
    uv run --with pymupdf --with pdfplumber python \
      experiments/2026-11-23-tesseract-zero-text/population.py \
      --steps-dir ../..  # noqa -- see --steps-dir

`--steps-dir` points at the directory holding the live step outputs. It
defaults to this worktree's `steps/`, but the cached PDFs and the current
step outputs are gitignored/generated, so in a fresh worktree point it at the
main checkout:

    --steps-dir /path/to/main/checkout/pipelines/foi_pipeline/steps
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).parent
_FOI_PIPELINE = _HERE.parents[1]
_OUT = _HERE / "population.json"


def _read_json(path: Path):
    return json.loads(path.read_text())


def _cached_bytes(cache_dir: Path, file_url: str) -> bytes | None:
    path = cache_dir / f"{hashlib.sha256(file_url.encode('utf-8')).hexdigest()}.bytes"
    return path.read_bytes() if path.exists() else None


def _text_counts(pdf_bytes: bytes) -> dict:
    """Characters per extractor, plus page count. -1 means the tool failed."""
    import pymupdf
    import pdfplumber

    with pymupdf.open(stream=pdf_bytes) as doc:
        pages = doc.page_count
        pymupdf_chars = sum(len(page.get_text().strip()) for page in doc)

    pdfplumber_chars: int
    if pymupdf_chars:
        # No need to spend the (slow) pdfplumber pass: a present text layer
        # already disqualifies the file from the OCR hypothesis.
        pdfplumber_chars = -2  # not measured
    else:
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                pdfplumber_chars = sum(
                    len((page.extract_text() or "").strip()) for page in pdf.pages
                )
        except Exception:  # pdfplumber raises a wide range of parse errors
            pdfplumber_chars = -1

    if pymupdf_chars == 0 and pdfplumber_chars == 0:
        text_layer = "zero_both"
    elif pymupdf_chars == 0 and pdfplumber_chars == -2:
        text_layer = "unknown"  # cannot happen, kept explicit
    elif pymupdf_chars == 0:
        text_layer = "zero_pymupdf_only"
    else:
        text_layer = "present"
    return {
        "pages": pages,
        "pymupdf_chars": pymupdf_chars,
        "pdfplumber_chars": pdfplumber_chars,
        "text_layer": text_layer,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--steps-dir", type=Path,
                    default=_FOI_PIPELINE / "steps",
                    help="Directory holding the live step outputs and caches")
    ap.add_argument("--out", type=Path, default=_OUT)
    args = ap.parse_args()

    steps = args.steps_dir.resolve()
    verify = _read_json(steps / "verify_disclosure_files" / "output.json")["results"]
    transform = _read_json(steps / "transform_disclosure_files" / "output.json")["results"]
    excluded: dict = {}
    excl_path = steps / "verify_disclosure_files" / "excluded_files.json"
    if excl_path.exists():
        excluded = _read_json(excl_path)

    pdf_cache = steps / "verify_disclosure_files" / "cache"
    ocr_cache = steps / "transform_disclosure_files" / "ocr_cache"
    transform_by_url = {r["file_url"]: r for r in transform}

    pdfs = [r for r in verify if r.get("file_type") == "pdf"]
    summary: Counter = Counter()
    files: list[dict] = []

    for i, rec in enumerate(pdfs, 1):
        url = rec["file_url"]
        data = _cached_bytes(pdf_cache, url)
        if data is None:
            summary["cache_miss"] += 1
            continue
        try:
            counts = _text_counts(data)
        except Exception as exc:
            summary["unopenable"] += 1
            files.append({
                "public_body_id": rec.get("public_body_id"),
                "name": rec.get("name"),
                "file_url": url,
                "error": f"{type(exc).__name__}: {exc}",
                "text_layer": "unopenable",
            })
            continue

        summary[counts["text_layer"]] += 1
        if counts["text_layer"] != "zero_both":
            continue

        current = transform_by_url.get(url)
        excluded_entry = excluded.get(url)
        in_transform = current is not None
        sha = hashlib.sha256(url.encode("utf-8")).hexdigest()
        rows = (current or {}).get("rows") or []
        nonempty = sum(1 for row in rows for cell in row if cell not in (None, ""))

        files.append({
            "public_body_id": rec.get("public_body_id"),
            "name": rec.get("name"),
            "link_text": rec.get("link_text"),
            "file_url": url,
            "sha256": sha,
            "verification_status": rec.get("verification_status"),
            "verification_signal": rec.get("verification_signal"),
            "excluded": excluded_entry,
            "stratum": "in_transform" if in_transform else "excluded_at_verify",
            **counts,
            "current": {
                "in_transform": in_transform,
                "row_count": len(rows),
                "nonempty_cells": nonempty,
                "pdf_extractor": (current or {}).get("pdf_extractor"),
                "mistral_cached": (ocr_cache / f"{sha}.json").exists(),
            },
        })
        if i % 200 == 0:
            print(f"  scanned {i}/{len(pdfs)} PDFs, zero-text so far: {len(files)}",
                  file=sys.stderr)

    zero_files = [f for f in files if "stratum" in f]
    strata: Counter = Counter(f["stratum"] for f in zero_files)
    payload = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "steps_dir": str(steps),
        "corpus": {
            "verify_pdf_records": len(pdfs),
            "text_layer": dict(summary),
        },
        "summary": {
            "zero_text_files": len(zero_files),
            "unopenable_pdfs": sum(1 for f in files if f.get("text_layer") == "unopenable"),
            "by_stratum": dict(strata),
            "in_transform_with_usable_rows": sum(
                1 for f in zero_files
                if f["stratum"] == "in_transform" and f["current"]["nonempty_cells"] > 0
            ),
            "in_transform_with_no_cells": sum(
                1 for f in zero_files
                if f["stratum"] == "in_transform" and f["current"]["nonempty_cells"] == 0
            ),
            "in_transform_mistral_cached": sum(
                1 for f in zero_files
                if f["stratum"] == "in_transform" and f["current"]["mistral_cached"]
            ),
        },
        "files": sorted(files, key=lambda f: (f.get("stratum", "unopenable"),
                                              f["public_body_id"] or 0)),
    }
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(payload["summary"], indent=2))
    print(f"\nWrote {args.out} ({len(zero_files)} zero-text files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
