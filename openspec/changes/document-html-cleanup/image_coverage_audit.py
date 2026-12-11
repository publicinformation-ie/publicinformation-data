#!/usr/bin/env python3
"""Read-only image-coverage audit for the document-html-cleanup change (task 1.1).

For a fixed sample of documents spanning vector-chart, photo-plate and
graphic-page classes, compare per page:

- embedded raster placements from the extract_pages cache
  (``steps/extract_pages/pages/<slug>/<page>.json`` -> ``images[]``),
  deduplicated by xref;
- converter image blocks from the convert_pdfs cache
  (``blocks.json.gz`` -> non-furniture blocks with ``images[]``);
- declared graphic pages from ``documents.yml``.

Writes ``image-audit.json`` / ``image-audit.md`` next to this script (or to
``--out`` / ``--out-md``).  Reads no pipeline outputs other than the caches
above and writes nothing else.  Run from the repo root:

    uv run python openspec/changes/document-html-cleanup/image_coverage_audit.py
"""

from __future__ import annotations

import argparse
import collections
import gzip
import json
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[3]
DP = REPO / "pipelines/document_pipeline"
STORE = REPO / ".cache/document_pipeline"

SAMPLE = [
    # vector-heavy, declared graphic pages
    "gda-transport-strategy-2022-2042",
    "national-roads-2040-final-report",
    "climate-action-plan-2024",
    # photo / figure heavy, no declared graphic pages
    "all-island-strategic-rail-review-final-report",
    "nta-statement-of-strategy-2026-2030",
    # declared graphic pages, small / control
    "moving-together-strategy",
    "ev-infrastructure-strategy",
    "code-of-practice-recreational-craft",
]

THRESHOLDS = (0.001, 0.005, 0.01, 0.02)
REPEAT_MIN_PAGES = 10
REPEAT_MAX_FRACTION = 0.02


def declared_graphic_pages() -> dict[str, list[int]]:
    text = (DP / "documents.yml").read_text()
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        return {
            d["doc_slug"]: list(d.get("graphic_pages") or [])
            for d in data["documents"]
        }
    except Exception:
        import re

        out: dict[str, list[int]] = {}
        current = None
        for line in text.splitlines():
            m = re.search(r"doc_slug:\s*(\S+)", line)
            if m:
                current = m.group(1)
                out[current] = []
            m = re.search(r"graphic_pages:\s*\[([^\]]*)\]", line)
            if m and current:
                out[current] = [int(x) for x in re.findall(r"\d+", m.group(1))]
        return out


def converter_blocks(slug: str) -> tuple[list[dict], dict]:
    results = json.loads((DP / "steps/assemble_html/output.json").read_text())["results"]
    record = next(r for r in results if r["doc_slug"] == slug)
    cache = (
        STORE
        / "conversions"
        / record["source_sha256"]
        / f"{record['converter']}-{record['converter_version']}-"
        f"{record['converter_config_sha256'][:8]}"
    )
    payload = json.loads(gzip.open(cache / "blocks.json.gz", "rt").read())
    return payload["blocks"], record


def bbox_area(bbox) -> float:
    return max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])


def audit_doc(slug: str, graphic: list[int]) -> dict:
    pages_dir = DP / "steps/extract_pages/pages" / slug
    page_files = sorted(pages_dir.glob("*.json"), key=lambda p: int(p.stem))
    blocks, record = converter_blocks(slug)

    conv_images: collections.Counter[int] = collections.Counter()
    conv_files: collections.Counter[int] = collections.Counter()
    for block in blocks:
        if block.get("furniture"):
            continue
        files = block.get("images") or []
        if files:
            conv_images[int(block["page"])] += 1
            conv_files[int(block["page"])] += len(files)

    # xref -> pages it is placed on (decorative/repeat detection)
    xref_pages: collections.defaultdict[int, set[int]] = collections.defaultdict(set)
    per_page: dict[int, dict] = {}
    for path in page_files:
        page = json.loads(path.read_text())
        number = int(page["number"])
        page_area = float(page["width"]) * float(page["height"]) or 1.0
        by_xref: dict[int, dict] = {}
        for img in page.get("images") or []:
            xref = int(img["xref"])
            xref_pages[xref].add(number)
            frac = bbox_area(img["bbox"]) / page_area
            entry = by_xref.setdefault(
                xref,
                {"xref": xref, "max_fraction": 0.0, "placements": 0,
                 "width": img.get("width"), "height": img.get("height")},
            )
            entry["max_fraction"] = max(entry["max_fraction"], frac)
            entry["placements"] += 1
        per_page[number] = {
            "page": number,
            "drawings": len(page.get("drawings") or []),
            "xrefs": sorted(by_xref.values(), key=lambda e: -e["max_fraction"]),
            "converter_image_blocks": conv_images.get(number, 0),
            "converter_image_files": conv_files.get(number, 0),
            "graphic": number in graphic,
        }

    def is_repeat(entry: dict) -> bool:
        return (
            len(xref_pages[entry["xref"]]) >= REPEAT_MIN_PAGES
            and entry["max_fraction"] < REPEAT_MAX_FRACTION
        )

    summary: dict = {
        "doc_slug": slug,
        "page_count": record["page_count"],
        "declared_graphic_pages": graphic,
        "pages_with_drawings": sum(1 for p in per_page.values() if p["drawings"]),
        "total_drawings": sum(p["drawings"] for p in per_page.values()),
        "embedded_placements": sum(
            e["placements"] for p in per_page.values() for e in p["xrefs"]
        ),
        "distinct_xrefs": len(xref_pages),
        "converter_image_files": sum(conv_files.values()),
        "unaccounted": {},
        "vector_candidates": [],
        "repeat_xrefs_top": [],
    }

    for threshold in THRESHOLDS:
        unaccounted = []
        for page in per_page.values():
            if page["graphic"] or page["converter_image_files"]:
                continue
            bad = [
                e for e in page["xrefs"]
                if e["max_fraction"] >= threshold and not is_repeat(e)
            ]
            if bad:
                unaccounted.append({
                    "page": page["page"],
                    "xrefs": [
                        {"xref": e["xref"], "max_fraction": round(e["max_fraction"], 5),
                         "width": e["width"], "height": e["height"],
                         "placements": e["placements"]}
                        for e in bad
                    ],
                })
        summary["unaccounted"][str(threshold)] = unaccounted

    for page in per_page.values():
        if (
            page["drawings"] >= 50
            and not page["graphic"]
            and not page["converter_image_files"]
            and not page["xrefs"]
        ):
            summary["vector_candidates"].append(
                {"page": page["page"], "drawings": page["drawings"]}
            )

    top_repeats = sorted(
        xref_pages.items(), key=lambda kv: -len(kv[1])
    )[:10]
    summary["repeat_xrefs_top"] = [
        {"xref": xref, "pages": len(pages)} for xref, pages in top_repeats
    ]
    summary["_per_page"] = per_page  # stripped before writing json
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=pathlib.Path,
                    default=pathlib.Path(__file__).with_name("image-audit.json"))
    ap.add_argument("--out-md", type=pathlib.Path,
                    default=pathlib.Path(__file__).with_name("image-audit.md"))
    args = ap.parse_args()

    graphic = declared_graphic_pages()
    docs = [audit_doc(slug, graphic.get(slug, [])) for slug in SAMPLE]
    for doc in docs:
        doc.pop("_per_page", None)

    payload = {"sample": SAMPLE, "thresholds": THRESHOLDS, "documents": docs}
    args.out.write_text(json.dumps(payload, indent=2) + "\n")

    lines = ["# Image-coverage audit (task 1.1)", "",
             "Read-only. Per page: embedded placements deduplicated by xref, "
             "non-furniture converter image blocks, declared graphic pages.", ""]
    for doc in docs:
        lines.append(f"## {doc['doc_slug']}")
        lines.append(
            f"- pages {doc['page_count']}, declared graphic {doc['declared_graphic_pages']} "
            f"(or none), embedded placements {doc['embedded_placements']} "
            f"({doc['distinct_xrefs']} distinct xrefs), "
            f"converter image files {doc['converter_image_files']}, "
            f"drawings {doc['total_drawings']} on {doc['pages_with_drawings']} pages"
        )
        for threshold in THRESHOLDS:
            pages = [u["page"] for u in doc["unaccounted"][str(threshold)]]
            shown = ", ".join(str(p) for p in pages[:25])
            lines.append(
                f"- unaccounted at >={threshold}: {len(pages)} pages"
                + (f" [{shown}{', ...' if len(pages) > 25 else ''}]" if pages else "")
            )
        vec = [v["page"] for v in doc["vector_candidates"]]
        lines.append(
            f"- vector candidates (>=50 drawings, no embedded/converter image, "
            f"not graphic): {len(vec)} pages"
            + (f" [{', '.join(str(p) for p in vec[:25])}]" if vec else "")
        )
        top = doc["repeat_xrefs_top"][:3]
        if top:
            lines.append(
                "- most repeated xrefs: "
                + ", ".join(f"xref {t['xref']} on {t['pages']}p" for t in top)
            )
        lines.append("")
    args.out_md.write_text("\n".join(lines))
    print(f"wrote {args.out} and {args.out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
