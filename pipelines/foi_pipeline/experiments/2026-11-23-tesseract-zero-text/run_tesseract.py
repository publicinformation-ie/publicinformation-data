#!/usr/bin/env python3
"""OCR the zero-text population with Tesseract and reconstruct table rows.

For each file in `population.json` this renders every page at 300 dpi, runs
the shared `lib.ocr.ocr_words` helper (same Tesseract settings as the document
pipeline), and builds two row variants:

  tesseract_lines    one cell per visual line. Isolates character accuracy
                     from layout: if this is unreadable, OCR quality is the
                     problem; if it is readable but the table variant fails,
                     layout reconstruction is.
  tesseract_gutter   words assigned to columns found from document-wide
                     vertical whitespace gutters (projection profile over every
                     word box in the document), rows from visual bands. This is
                     the candidate that could actually replace an extractor.

Both go through `_merge_page_splits`, the same page-boundary repair the
production PDF path uses, so downstream steps see rows shaped the way they
expect.

Reconstruction is deliberately a plain heuristic, not a table model: Tesseract
returns word boxes only, and the hypothesis under test is whether that is
enough. Where it fails, that is the result.

Offline and free: reads cached bytes, never calls Mistral, never downloads.
Per-file output is cached under `results/tesseract/` so reruns are instant;
pass --force to redo.

Run from foi_pipeline/:
    uv run --with pymupdf --with pytesseract --with pillow python \
      experiments/2026-11-23-tesseract-zero-text/run_tesseract.py \
      --steps-dir /path/to/main/checkout/pipelines/foi_pipeline/steps
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import statistics
import sys
from pathlib import Path

_HERE = Path(__file__).parent
_FOI_PIPELINE = _HERE.parents[1]
_REPO_ROOT = _FOI_PIPELINE.parents[1]
sys.path.insert(0, str(_FOI_PIPELINE))
sys.path.insert(0, str(_REPO_ROOT / "src"))

from lib.ocr import ocr_words, mean_confidence  # noqa: E402
from steps.transform_disclosure_files.mistral_ocr import markdown_to_pages, read_cached_ocr  # noqa: E402
from steps.transform_disclosure_files.process import _merge_page_splits  # noqa: E402

_DPI = 300
# A gutter must be this wide to count as a column separator. 300 dpi A4 is
# ~2480 px, so 1.2% is ~30 px (~7 pt): wider than normal inter-word spacing,
# narrower than a real table gutter.
_MIN_GUTTER_RATIO = 0.012
_MIN_GUTTER_PX = 24
# Two lines belong to the same visual band when their centres are within this
# fraction of the median line height. Tesseract emits a separate "line" object
# for each cell, so a table row arrives as several lines on one baseline.
_BAND_TOLERANCE = 0.6
# Ruled-table detection: ink darker than this is table rule / text.
_INK_THRESHOLD = 170
# A horizontal rule covers at least this share of the page width...
_RULE_ROW_SHARE = 0.35
# ...and a vertical rule at least this share of the table's height.
_RULE_COL_SHARE = 0.5
_RULE_MAX_GAP_PX = 3


def _cached_bytes(cache_dir: Path, file_url: str) -> bytes:
    path = cache_dir / f"{hashlib.sha256(file_url.encode('utf-8')).hexdigest()}.bytes"
    return path.read_bytes()


def _render_gray(page, dpi: int):
    import numpy as np
    import pymupdf

    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(
        pix.height, pix.stride)[:, :pix.width].copy()


def _orient(image):
    """Correct page rotation with Tesseract's OSD, when it is confident."""
    import pytesseract

    try:
        osd = pytesseract.image_to_osd(image, output_type=pytesseract.Output.DICT)
        rotate = int(osd.get("rotate", 0) or 0)
        conf = float(osd.get("orientation_conf", 0) or 0)
        if rotate and conf >= 1.0:
            return image.rotate(-rotate, expand=True), {"rotate": rotate, "conf": conf}
    except Exception:
        pass
    return image, {"rotate": 0, "conf": 0.0}


def _group_runs(indices, max_gap: int) -> list[int]:
    runs: list[list[int]] = []
    for i in indices:
        if runs and i - runs[-1][-1] <= max_gap:
            runs[-1].append(i)
        else:
            runs.append([int(i)])
    return [int(round(sum(r) / len(r))) for r in runs]


def _detect_rules(gray) -> tuple[list[int], list[int]]:
    """Horizontal and vertical rule positions, from the raster itself.

    The zero-text PDFs are scans or image-only exports, so there are no vector
    drawings to read. A rule is a row (or column) of pixels that is mostly ink;
    text rows never reach the threshold because of the word gaps.
    """
    import numpy as np

    ink = gray < _INK_THRESHOLD
    height, width = ink.shape
    row_counts = ink.sum(axis=1)
    h_rules = _group_runs(np.where(row_counts >= _RULE_ROW_SHARE * width)[0],
                          _RULE_MAX_GAP_PX)
    if len(h_rules) < 2:
        return h_rules, []
    top, bottom = h_rules[0], h_rules[-1]
    span = max(1, bottom - top)
    col_counts = ink[top:bottom + 1].sum(axis=0)
    v_rules = _group_runs(np.where(col_counts >= _RULE_COL_SHARE * span)[0],
                          _RULE_MAX_GAP_PX)
    return h_rules, v_rules


def _keep_word(w: dict) -> bool:
    """Drop words with no alphanumeric character.

    Tesseract reads a table rule as punctuation (`|` for a vertical rule,
    `_`/`~` for a horizontal one). Those tokens are layout, not content, and a
    leaked `|` prefix is enough to stop the header mapper recognising
    "| Date request received".
    """
    return any(ch.isalnum() for ch in w["text"])


def _clean_cell(parts: list[str]) -> str:
    """Join words into a cell and strip rule artefacts from its edges."""
    text = " ".join(parts)
    text = text.strip().strip("|¦![]{}_=~")
    return " ".join(text.split())


def _document_columns(pages_v_rules: list[list[int]], page_width: int) -> list[int]:
    """One column set for the whole document, so rows stay the same width.

    Each page detects its own rules; a shaded or cropped page can miss some.
    Cluster every page's vertical rules and keep the positions that appear on
    at least half the pages that found a grid, so a single bad page cannot
    change the table's shape.
    """
    ruled_pages = [vr for vr in pages_v_rules if len(vr) >= 2]
    if not ruled_pages:
        return []
    tolerance = max(8, int(page_width * 0.012))
    clusters: list[list[int]] = []
    for value in sorted(x for vr in ruled_pages for x in vr):
        if clusters and value - clusters[-1][-1] <= tolerance:
            clusters[-1].append(value)
        else:
            clusters.append([value])
    kept = []
    for cluster in clusters:
        centre = sum(cluster) / len(cluster)
        present = sum(1 for vr in ruled_pages
                      if any(abs(x - centre) <= tolerance for x in vr))
        if present >= max(1, len(ruled_pages) * 0.5):
            kept.append(int(round(centre)))
    return kept


def _rows_from_rules(words: list[dict], h_rules: list[int],
                     v_rules: list[int]) -> list[list[str]]:
    """Words into the grid formed by detected rules; empty cells stay ""."""
    if len(h_rules) < 2 or len(v_rules) < 2:
        return []
    n_cols = len(v_rules) - 1
    rows = []
    for j in range(len(h_rules) - 1):
        top, bottom = h_rules[j], h_rules[j + 1]
        cells: list[list[str]] = [[] for _ in range(n_cols)]
        for w in words:
            if not _keep_word(w):
                continue
            cy = w["top"] + w["height"] / 2
            if not (top <= cy < bottom):
                continue
            cx = w["left"] + w["width"] / 2
            for i in range(n_cols):
                if v_rules[i] <= cx < v_rules[i + 1]:
                    cells[i].append(w["text"])
                    break
        if any(cells):
            rows.append([_clean_cell(c) for c in cells])
    return rows


def _lines(words: list[dict]) -> list[dict]:
    """Group Tesseract words into (block, par, line) lines, in reading order."""
    grouped: dict[tuple, list[dict]] = {}
    for w in words:
        grouped.setdefault((w["block"], w["par"], w["line"]), []).append(w)
    lines = []
    for ws in grouped.values():
        ws.sort(key=lambda w: w["left"])
        lines.append({
            "top": min(w["top"] for w in ws),
            "bottom": max(w["top"] + w["height"] for w in ws),
            "left": ws[0]["left"],
            "right": max(w["left"] + w["width"] for w in ws),
            "words": ws,
        })
    return lines


def _bands(lines: list[dict]) -> list[list[dict]]:
    """Merge lines that sit on the same visual baseline into row bands.

    Tesseract treats each table cell as its own line, so a single table row
    arrives as several lines with near-identical vertical centres. Sorting by
    centre and clustering within a fraction of the median line height puts them
    back together.
    """
    if not lines:
        return []
    heights = [ln["bottom"] - ln["top"] for ln in lines]
    tol = max(1.0, statistics.median(heights)) * _BAND_TOLERANCE
    ordered = sorted(lines, key=lambda ln: ((ln["top"] + ln["bottom"]) / 2, ln["left"]))
    bands: list[list[dict]] = []
    band: list[dict] = []
    band_centre = None
    for ln in ordered:
        centre = (ln["top"] + ln["bottom"]) / 2
        if band_centre is None or abs(centre - band_centre) <= tol:
            band.append(ln)
            band_centre = statistics.mean(
                (x["top"] + x["bottom"]) / 2 for x in band
            )
        else:
            bands.append(band)
            band = [ln]
            band_centre = centre
    if band:
        bands.append(band)
    for b in bands:
        b.sort(key=lambda ln: ln["left"])
    return bands


def _gutter_boundaries(all_words: list[dict], page_width: int) -> list[int]:
    """Column boundaries from vertical whitespace across the whole document.

    Every word box is projected onto the x axis. A run of x positions that no
    word covers, wider than the gutter threshold and inside the text area, is a
    column separator; the boundary is its midpoint.
    """
    if not all_words:
        return [0, page_width]
    diff = [0] * (page_width + 2)
    for w in all_words:
        left = max(0, w["left"])
        right = min(page_width, w["left"] + w["width"])
        if right > left:
            diff[left] += 1
            diff[right] -= 1
    coverage = [0] * page_width
    running = 0
    for x in range(page_width):
        running += diff[x]
        coverage[x] = running

    covered = [x for x, c in enumerate(coverage) if c > 0]
    if not covered:
        return [0, page_width]
    lo, hi = covered[0], covered[-1] + 1
    min_gutter = max(_MIN_GUTTER_PX, int(page_width * _MIN_GUTTER_RATIO))

    boundaries = [lo]
    run_start = None
    for x in range(lo, hi):
        if coverage[x] == 0:
            if run_start is None:
                run_start = x
        else:
            if run_start is not None and x - run_start >= min_gutter:
                boundaries.append((run_start + x) // 2)
            run_start = None
    boundaries.append(hi)
    return boundaries


def _rows_from_bands(bands: list[list[dict]], boundaries: list[int]) -> list[list[str]]:
    """Assign each word to a column by its centre x; empty cells stay ""."""
    n_cols = len(boundaries) - 1
    rows: list[list[str]] = []
    for band in bands:
        cells: list[list[str]] = [[] for _ in range(n_cols)]
        for ln in band:
            for w in ln["words"]:
                if not _keep_word(w):
                    continue
                centre = w["left"] + w["width"] / 2
                col = 0
                for i in range(n_cols):
                    if boundaries[i] <= centre < boundaries[i + 1]:
                        col = i
                        break
                else:
                    col = n_cols - 1
                cells[col].append(w["text"])
        row = [" ".join(parts).strip() for parts in cells]
        if any(row):
            rows.append(row)
    return rows


def _rows_from_lines(bands: list[list[dict]]) -> list[list[str]]:
    rows = []
    for band in bands:
        text = " ".join(w["text"] for ln in band for w in ln["words"]
                        if _keep_word(w)).strip()
        if text:
            rows.append([text])
    return rows


def _ocr_file(file_url: str, pdf_bytes: bytes, dpi: int) -> dict:
    import pymupdf
    from PIL import Image

    pages_words: list[list[dict]] = []
    pages_bands: list[list[list[dict]]] = []
    pages_rules: list[dict] = []
    pages_images: list[tuple[int, int]] = []
    per_page = []
    page_text = []

    with pymupdf.open(stream=pdf_bytes) as doc:
        for idx, page in enumerate(doc, 1):
            osd = {"rotate": 0, "conf": 0.0}
            words: list[dict] = []
            h_rules: list[int] = []
            v_rules: list[int] = []
            size = (0, 0)
            try:
                image = Image.fromarray(_render_gray(page, dpi))
                image, osd = _orient(image)
                import numpy as np
                gray = np.asarray(image)
                size = (image.width, image.height)
                h_rules, v_rules = _detect_rules(gray)
                words = ocr_words(image)
            except Exception as exc:  # one unreadable page must not kill the file
                print(f"    page {idx} OCR failed: {type(exc).__name__}: {exc}",
                      file=sys.stderr)

            bands = _bands(_lines(words))
            pages_words.append(words)
            pages_bands.append(bands)
            pages_rules.append({"h": h_rules, "v": v_rules, "osd": osd})
            pages_images.append(size)
            per_page.append({
                "page": idx,
                "words": len(words),
                "mean_conf": mean_confidence(words),
                "bands": len(bands),
                "h_rules": len(h_rules),
                "v_rules": len(v_rules),
                "rotate": osd["rotate"],
            })
            page_text.append("\n".join(
                " | ".join(w["text"] for ln in band for w in ln["words"])
                for band in bands
            ))

    page_width = max((s[0] for s in pages_images), default=0)
    all_words = [w for words in pages_words for w in words]
    boundaries = _gutter_boundaries(all_words, page_width)
    doc_columns = _document_columns([r["v"] for r in pages_rules], page_width)

    gutter_pages: list[list[list[str]]] = []
    line_pages: list[list[list[str]]] = []
    ruled_pages: list[list[list[str]]] = []
    ruled_used = 0
    for bands, rules in zip(pages_bands, pages_rules):
        gutter_rows = _rows_from_bands(bands, boundaries)
        gutter_pages.append(gutter_rows)
        line_pages.append(_rows_from_lines(bands))
        ruled_rows = _rows_from_rules(
            [w for band in bands for ln in band for w in ln["words"]],
            rules["h"], doc_columns)
        if ruled_rows:
            ruled_used += 1
            ruled_pages.append(ruled_rows)
        else:
            ruled_pages.append(gutter_rows)

    gutter_rows, gutter_stats = _merge_page_splits(gutter_pages)
    line_rows, line_stats = _merge_page_splits(line_pages)
    ruled_rows, ruled_stats = _merge_page_splits(ruled_pages)

    return {
        "pages": len(pages_words),
        "page_width_px": page_width,
        "column_boundaries": boundaries,
        "document_columns": doc_columns,
        "n_columns": max(0, len(boundaries) - 1),
        "rules_pages_used": ruled_used,
        "ocr": {
            "total_words": len(all_words),
            "mean_conf": mean_confidence(all_words),
            "per_page": per_page,
        },
        "variants": {
            "tesseract_ruled": {"rows": ruled_rows, "merge_stats": ruled_stats},
            "tesseract_gutter": {"rows": gutter_rows, "merge_stats": gutter_stats},
            "tesseract_lines": {"rows": line_rows, "merge_stats": line_stats},
        },
        "page_text": page_text,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--steps-dir", type=Path,
                    default=_FOI_PIPELINE / "steps",
                    help="Directory holding the live step outputs and caches")
    ap.add_argument("--population", type=Path, default=_HERE / "population.json")
    ap.add_argument("--out-dir", type=Path, default=_HERE / "results" / "tesseract")
    ap.add_argument("--dpi", type=int, default=_DPI)
    ap.add_argument("--force", action="store_true", help="Redo files already cached")
    ap.add_argument("--only", action="append", default=None,
                    help="Limit to these public_body_ids (repeatable)")
    args = ap.parse_args()

    steps = args.steps_dir.resolve()
    pdf_cache = steps / "verify_disclosure_files" / "cache"
    ocr_cache = steps / "transform_disclosure_files" / "ocr_cache"
    population = json.loads(args.population.read_text())
    files = [f for f in population["files"] if "stratum" in f]
    if args.only:
        wanted = {int(x) for x in args.only}
        files = [f for f in files if f["public_body_id"] in wanted]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    summary = []
    for i, entry in enumerate(files, 1):
        sha = entry["sha256"]
        out_path = args.out_dir / f"{sha}.json"
        if out_path.exists() and not args.force:
            print(f"[{i}/{len(files)}] cached body={entry['public_body_id']} {sha[:8]}")
            cached = json.loads(out_path.read_text())
            summary.append({k: cached.get(k) for k in
                            ("file_url", "sha256", "stratum", "pages",
                             "n_columns", "ocr", "variants")})
            continue

        print(f"[{i}/{len(files)}] body={entry['public_body_id']} "
              f"pages={entry['pages']} {entry['file_url'][-60:]}", flush=True)
        result = {
            "file_url": entry["file_url"],
            "sha256": sha,
            "stratum": entry["stratum"],
            "public_body_id": entry["public_body_id"],
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "dpi": args.dpi,
        }
        try:
            result.update(_ocr_file(entry["file_url"], _cached_bytes(pdf_cache, entry["file_url"]), args.dpi))
        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
            print(f"    FAILED: {result['error']}", file=sys.stderr)

        markdown = read_cached_ocr(entry["file_url"], ocr_cache)
        if markdown is not None:
            mistral_rows, mistral_stats = _merge_page_splits(markdown_to_pages(markdown))
            result["variants"]["mistral_cache"] = {
                "rows": mistral_rows, "merge_stats": mistral_stats,
            }
        out_path.write_text(json.dumps(result, ensure_ascii=False) + "\n")
        summary.append({k: result.get(k) for k in
                        ("file_url", "sha256", "stratum", "pages", "n_columns",
                         "ocr", "variants")})

    index = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "dpi": args.dpi,
        "n_files": len(files),
        "files": [
            {**{k: v for k, v in item.items() if k != "variants"},
             "row_counts": {name: len(v.get("rows") or [])
                            for name, v in (item.get("variants") or {}).items()},
             "n_columns": item.get("n_columns")}
            for item in summary
        ],
    }
    (args.out_dir / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n")
    print(f"\nWrote {args.out_dir} ({len(files)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
