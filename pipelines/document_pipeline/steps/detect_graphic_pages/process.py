#!/usr/bin/env python3
"""Step: detect_graphic_pages — propose graphic pages, reconcile with the curator.

Infographics and vector maps are read correctly by no converter, so the
curator lists them under `graphic_pages` in documents.yml and a later step
rasterises exactly those pages. This step never decides: it scores every page
of every document from the drawings, images and spans `extract_pages` already
holds, reports the candidate set for review, and reconciles it with the
declarations.

A page is a candidate when it carries little real body text (the text gate)
AND is dominated by vector drawings. Scanned or raster-only infographics are not
detected; the curator declares them and they surface as GraphicPageNotCandidate.
Thresholds live in the committed `thresholds.json`.

Declarations alone decide what is rasterised: `rasterise_pages` is the declared
pages that exist. Reconciliation only logs errors (see README.md).
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path

from documents import load_documents
from lib.cli_utils import add_doc_arg
from lib.file_utils import (IncrementalWriter, append_errors, read_json, retained_errors,
                            write_json, write_status)

STEP_NAME = "detect_graphic_pages"
THRESHOLDS_PATH = Path(__file__).parent / "thresholds.json"


def load_thresholds(path=THRESHOLDS_PATH) -> dict:
    return read_json(path)


def _drawn_area_share(drawings: list, width: float, height: float, grid: int) -> float:
    """Share of the page covered by drawing bboxes, measured on a grid x grid
    occupancy raster (so overlapping shapes are not double counted)."""
    if width <= 0 or height <= 0:
        return 0.0
    cells = set()
    for d in drawings:
        x0, y0, x1, y1 = d["bbox"]
        i0, i1 = max(0, int(x0 / width * grid)), min(grid - 1, int(x1 / width * grid))
        j0, j1 = max(0, int(y0 / height * grid)), min(grid - 1, int(y1 / height * grid))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                cells.add((i, j))
    return len(cells) / (grid * grid)


def _largest_image_share(images: list, width: float, height: float) -> float:
    area = width * height
    if area <= 0:
        return 0.0
    best = 0.0
    for img in images:
        x0, y0, x1, y1 = img["bbox"]
        w = max(0.0, min(x1, width) - max(x0, 0.0))
        h = max(0.0, min(y1, height) - max(y0, 0.0))
        best = max(best, w * h / area)
    return best


def page_features(page: dict, thresholds: dict) -> dict:
    """Features of one `extract_pages` page. Pure function of the page JSON."""
    width, height = float(page["width"]), float(page["height"])
    words_by_block: dict = {}
    for span in page.get("spans", []):
        words_by_block[span["block"]] = (words_by_block.get(span["block"], 0)
                                         + len(span["text"].split()))
    total = sum(words_by_block.values())
    long_words = [n for n in words_by_block.values() if n >= thresholds["long_block_words"]]
    drawings = page.get("drawings", [])
    return {
        "drawing_items": len(drawings),
        "drawn_area_share": round(_drawn_area_share(
            drawings, width, height, thresholds["area_grid"]), 3),
        "text_blocks": len(long_words),
        "body_word_share": round(sum(long_words) / total, 3) if total else 0.0,
        "labels": sum(1 for n in words_by_block.values()
                      if 0 < n <= thresholds["label_max_words"]),
        "words": total,
        "image_share": round(_largest_image_share(page.get("images", []), width, height), 3),
    }


def classify(features: dict, thresholds: dict) -> "str | None":
    """Return "vector" when the page is a candidate, else None."""
    gate = thresholds["text_gate"]
    vec = thresholds["vector"]
    if (features["drawing_items"] >= vec["min_drawings"]
            and features["drawn_area_share"] >= vec["min_area_share"]
            and features["labels"] >= vec["min_labels"]
            and features["text_blocks"] <= gate["max_text_blocks"]
            and features["body_word_share"] <= gate["max_body_share"]):
        return "vector"
    return None


def _error(error_type: str, message: str, context: dict) -> dict:
    return {"step": STEP_NAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error_type": error_type,
            "error_message": message,
            "context": context}


def detect_document(record: dict, pages_base_dir, declared: "list | None", thresholds: dict):
    """Return `(output_record, errors)` for one extract_pages document record."""
    slug = record["doc_slug"]
    page_count = int(record["page_count"])
    declared = sorted(declared or [])
    candidates, scores = [], {}
    for entry in record["pages"]:
        page = read_json(Path(pages_base_dir) / entry["file"])
        features = page_features(page, thresholds)
        route = classify(features, thresholds)
        if route:
            candidates.append(entry["number"])
            scores[str(entry["number"])] = {"route": route, **features}
    candidates.sort()

    in_range = [p for p in declared if 1 <= p <= page_count]
    out_of_range = [p for p in declared if not 1 <= p <= page_count]
    errors = []
    for p in sorted(set(candidates) - set(declared)):
        errors.append(_error(
            "UndeclaredGraphicPage",
            f"Page {p} looks like a graphic page ({scores[str(p)]['route']} route) but is "
            "not listed under graphic_pages; it is not rasterised. Informational: "
            "declare it in documents.yml if it is an infographic or map.",
            {"doc_slug": slug, "page": p, "features": scores[str(p)]}))
    for p in in_range:
        if p not in candidates:
            errors.append(_error(
                "GraphicPageNotCandidate",
                f"graphic_pages lists page {p} but the classifier did not flag it; the page "
                "is still rasterised. Review the declaration.",
                {"doc_slug": slug, "page": p}))
    for p in out_of_range:
        errors.append(_error(
            "GraphicPageOutOfRange",
            f"graphic_pages lists page {p} but the document has only {page_count} pages. "
            "The document is not publishable until documents.yml is fixed.",
            {"doc_slug": slug, "page": p, "page_count": page_count}))

    result = {
        "doc_id": slug,
        "doc_slug": slug,
        "page_count": page_count,
        "candidates": candidates,
        "declared": declared,
        "rasterise_pages": in_range,
        "scores": scores,
        "publishable": not out_of_range,
        "blocking_errors": [{"error_type": "GraphicPageOutOfRange", "page": p}
                            for p in out_of_range],
    }
    return result, errors


def process(upstream_records, pages_base_dir, graphic_config, step_dir, writer,
            thresholds=None, doc_slug=None, verbose=False):
    """`graphic_config` maps doc_slug -> the curator's `graphic_pages` list."""
    step_dir = Path(step_dir)
    errors_path = step_dir / "errors.json"
    previous_errors = read_json(errors_path) if errors_path.exists() else []
    input_keys = {r["doc_slug"] for r in upstream_records}
    thresholds = thresholds or load_thresholds()
    documents = upstream_records
    if doc_slug is not None:
        documents = [r for r in documents if r["doc_slug"] == doc_slug]
    processed_keys = {r["doc_slug"] for r in documents
                      if not writer.is_processed(r["doc_slug"])}
    write_json(errors_path,
               retained_errors(previous_errors, input_keys, processed_keys))
    all_errors = []
    for record in documents:
        slug = record["doc_slug"]
        if writer.is_processed(slug):
            continue
        try:
            result, errors = detect_document(record, pages_base_dir,
                                             graphic_config.get(slug), thresholds)
        except Exception as e:
            all_errors.append(_error("GraphicDetectionFailed", str(e),
                                     {"doc_slug": slug, "page": 0}))
            writer.append([])
            continue
        all_errors.extend(errors)
        writer.append([result])
        if verbose:
            print(f"  {slug}: {len(result['candidates'])} candidate(s), "
                  f"{len(result['declared'])} declared", flush=True)
    append_errors(step_dir, all_errors)


def main():
    parser = argparse.ArgumentParser(
        description="Score every page for graphic-page candidacy and reconcile "
                    "with graphic_pages in documents.yml")
    parser.add_argument("--input", required=True, help="Path to extract_pages/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true", help="Re-process every document")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    add_doc_arg(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    input_path = Path(args.input)
    upstream_records = read_json(input_path).get("results", [])
    graphic_config = {d["doc_slug"]: d["graphic_pages"]
                      for d in load_documents() if d.get("graphic_pages")}

    writer = IncrementalWriter(output_path, STEP_NAME, key_field="doc_slug",
                               force=args.force, target_key=args.doc, input_path=args.input)
    process(upstream_records, input_path.parent, graphic_config, step_dir, writer,
            doc_slug=args.doc, verbose=args.verbose)
    count = writer.finalize()
    write_status(step_dir, count)
    print(f"Wrote {count} of {len(upstream_records)} document record(s) to {output_path}")


if __name__ == "__main__":
    main()
