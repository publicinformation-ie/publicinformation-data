"""Image-coverage guard for assemble_html (design D5; audit in
openspec/changes/document-html-cleanup/image-audit.md).

For each page, embedded raster placements from the extract_pages cache are
accounted for by converter image blocks, by a non-furniture converter block
carrying text/table HTML that covers the image's bbox, by a declared graphic
page, or by an `accepted_image_loss` override (handled in process.py). Pages
whose image content is unaccounted beyond the configured tolerance are
returned for `ImageLoss` logging, mirroring the text-recall guard.

Metric (chosen from the audit evidence, thresholds in config.json):
- significant: an xref whose largest placement covers >= `image_min_fraction`
  of the page area on that page;
- per-image matching (follow-up D6, audit in
  openspec/changes/document-html-cleanup-fixes/image-audit.md): a significant
  placement is accounted by a converter image block only when their bboxes
  intersect by >= `image_match_fraction` of the smaller bbox area — an
  unrelated converter image elsewhere on the page accounts for nothing;
- excluded: full-page scans (>= `image_full_page_fraction`, the OCR-page
  precedent) and decorative repeats (same xref on >= `image_repeat_pages`
  pages with max fraction < `image_repeat_max_fraction`, e.g. a running logo);
- exempt pages: graphic pages, OCR pages (incl. force-OCR documents) and
  furniture pages;
- vector figures: >= `vector_min_drawings` drawings plus a "Figure <number>"
  caption at the start of a text-layer span, no converter table block on the
  page (a prose "Figure 5.1" mention inside a consultation table is not a
  lost chart), and no converter image / accounted raster. Placements thinner
  than `image_min_side_fraction` of the page in either dimension are design
  spines/rules, not figures.
"""
import re
from collections import Counter, defaultdict

_FIGURE_CAPTION_RE = re.compile(r"^\s*Figure\s+\d")
_TABLE_TYPES = frozenset({"Table", "TableGroup"})
_OVERLAP_ACCOUNTED = 0.8


def _area(bbox) -> float:
    if not bbox or len(bbox) < 4:
        return 0.0
    return max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])


def _intersection_area(a, b) -> float:
    if not b or len(b) < 4 or not a or len(a) < 4:
        return 0.0
    w = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return w * h


def _overlap_fraction(a, b) -> float:
    """Share of bbox `a` overlapped by bbox `b`."""
    area = _area(a)
    if not area:
        return 0.0
    return _intersection_area(a, b) / area


def _overlap_min_fraction(a, b) -> float:
    """Intersection as a share of the smaller bbox area (the per-image match
    metric, design D6): a converter crop lying wholly inside a larger
    placement scores 1.0, as does a placement inside a larger crop."""
    area = min(_area(a), _area(b))
    if not area:
        return 0.0
    return _intersection_area(a, b) / area


def image_loss_pages(page_data: dict, blocks: list, *, page_count: int,
                     exempt_pages: set, config: dict) -> dict:
    """{page: {"xrefs": [...], "vector": bool, "drawings": int}} for unaccounted pages.

    `page_data` is {page: {"spans": [...], "images": [{xref, bbox, width,
    height}], "drawings": int, "width": pt, "height": pt}} from
    `process.read_page_data`. `blocks` are the (graphic-substituted) converter
    blocks."""
    min_fraction = float(config.get("image_min_fraction", 0.01))
    repeat_pages = int(config.get("image_repeat_pages", 10))
    repeat_max = float(config.get("image_repeat_max_fraction", 0.02))
    full_page = float(config.get("image_full_page_fraction", 0.75))
    min_side = float(config.get("image_min_side_fraction", 0.02))
    vector_min = int(config.get("vector_min_drawings", 50))
    match_fraction = float(config.get("image_match_fraction", 0.5))

    xref_pages: Counter = Counter()
    for data in page_data.values():
        for xref in {int(i["xref"]) for i in data.get("images") or []}:
            xref_pages[xref] += 1

    conv_files: Counter = Counter()
    conv_boxes: defaultdict[int, list] = defaultdict(list)
    table_pages: set[int] = set()
    text_boxes: defaultdict[int, list] = defaultdict(list)
    for block in blocks:
        if block.get("furniture"):
            continue
        page = int(block["page"])
        if block.get("type") in _TABLE_TYPES:
            table_pages.add(page)
        if block.get("images"):
            conv_files[page] += len(block["images"])
            if block.get("bbox"):
                conv_boxes[page].append(block["bbox"])
        elif block.get("bbox") and (block.get("html") or "").strip() \
                and any(c.isalnum() for c in re.sub(r"<[^>]+>", " ", block["html"])):
            text_boxes[page].append(block["bbox"])

    losses: dict = {}
    for page in sorted(page_data):
        if page in exempt_pages or not 1 <= page <= page_count:
            continue
        data = page_data[page]
        page_w = float(data.get("width") or 0)
        page_h = float(data.get("height") or 0)
        page_area = page_w * page_h
        if not page_area:
            continue
        by_xref: dict[int, dict] = {}
        for img in data.get("images") or []:
            frac = _area(img.get("bbox")) / page_area
            entry = by_xref.setdefault(int(img["xref"]), {
                "xref": int(img["xref"]), "max_fraction": 0.0, "bbox": img.get("bbox"),
                "width": img.get("width"), "height": img.get("height")})
            if frac > entry["max_fraction"]:
                entry.update(max_fraction=frac, bbox=img.get("bbox"),
                             width=img.get("width"), height=img.get("height"))
        unaccounted = []
        for entry in by_xref.values():
            frac = entry["max_fraction"]
            if frac < min_fraction or frac >= full_page:
                continue
            bbox = entry["bbox"] or []
            if len(bbox) == 4 and ((bbox[2] - bbox[0]) / page_w < min_side
                                   or (bbox[3] - bbox[1]) / page_h < min_side):
                continue  # design spine/rule at the page edge, not a figure
            if xref_pages[entry["xref"]] >= repeat_pages and frac < repeat_max:
                continue
            if any(_overlap_min_fraction(entry["bbox"], box) >= match_fraction
                   for box in conv_boxes.get(page, [])):
                continue
            if any(_overlap_fraction(entry["bbox"], box) >= _OVERLAP_ACCOUNTED
                   for box in text_boxes.get(page, [])):
                continue
            unaccounted.append({
                "xref": entry["xref"], "max_fraction": round(frac, 4),
                "width": entry["width"], "height": entry["height"]})
        drawings = int(data.get("drawings") or 0)
        vector = False
        if (not unaccounted and not conv_files.get(page) and page not in table_pages
                and drawings >= vector_min):
            vector = any(_FIGURE_CAPTION_RE.match(s.get("text", ""))
                         for s in data.get("spans") or [])
        if unaccounted or vector:
            losses[page] = {"xrefs": sorted(unaccounted, key=lambda e: -e["max_fraction"]),
                            "vector": vector, "drawings": drawings}
    return losses
