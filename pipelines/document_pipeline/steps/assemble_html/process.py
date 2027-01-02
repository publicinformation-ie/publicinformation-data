#!/usr/bin/env python3
"""Step: assemble_html — cut converter blocks into per-section sanitised HTML
along the detect_structure tree, and gate publication on coverage, text recall
and OCR labelling (spec: document-bundles; design D7, D8).

Per document it reads the convert_pdfs cache (blocks), detect_structure (the
tree), extract_pages (the text-layer reference for the recall guard),
detect_graphic_pages / rasterise_graphic_pages (graphic pages) and
documents.yml (`ocr_pages`). It writes
`bundles/<doc_slug>/sections/<chapter>/<section>.html` and
`bundles/<doc_slug>/assets/<asset-id>.webp`, plus one output record.

Gates (all set `publishable: false`; none aborts the run):
  * CoverageGap       a page with no non-furniture block, matched heading or graphic page
                      (furniture-only and blank pages included) unless override.json
                      lists it under `furniture_pages`;
  * TextLoss          text-layer word recall below `recall_threshold`, unless
                      override.json lists the page under `accepted_text_loss`;
  * ImageLoss         embedded/vector figure content on a page is not accounted
                      for by a converter image, a text/table block, or a graphic
                      page (see image_coverage.py), unless override.json lists
                      the page under `accepted_image_loss`;
  * UndeclaredOcrPage the converter OCR'd a page not listed under `ocr_pages`;
  * upstream failures (no conversion, structure, graphic pages not rendered).
Informational: BoundaryUnmatched, EmptySection, HeadingOnlySection,
StaleFurnitureOverride, StaleAcceptedTextLoss, DeclaredOcrPageNotOcred, OcrPageNotScanned,
StaleAcceptedImageLoss, EmptyArtefactRemoved, EscapedMarkupRepaired, CaptionBound.

override.json: {"<doc_slug>": {"accepted_text_loss": [{"page": N, "reason": "..."}],
                               "accepted_image_loss": [{"page": N, "reason": "..."}],
                               "furniture_pages": [N, ...]}}
"""
import argparse
import gzip
import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_doc_arg
from lib.file_utils import IncrementalWriter, read_json, retained_errors, write_json, write_status

from steps.assemble_html.headings import apply_ocr_corrections, restore_empty_headings
from steps.assemble_html.assets import (
    asset_src_for, assign_figure_ids, convert_to_webp, copy_graphic_assets,
    substitute_graphic_pages)
from steps.assemble_html.coverage import check_coverage
from steps.assemble_html.cut import (
    FRONT_MATTER_KEY, _chapter_node, cut_blocks, html_text)
from steps.assemble_html.image_coverage import image_loss_pages
from steps.assemble_html.recall import (
    margin_furniture_boxes, normalise_words, page_recall, published_text_by_page,
    reference_text)
from steps.assemble_html.alternatives import apply_infographic_subset, apply_text_alternatives
from steps.assemble_html.joins import join_split_tables
from steps.assemble_html.repair import ALL_FLAGS, RepairContext
from steps.assemble_html.sanitise import render_section

STEP_NAME = "assemble_html"
STEP_DIR = Path(__file__).resolve().parent
FRONT_MATTER_TITLE = "Front Matter"

BLOCKING = frozenset({
    "CoverageGap", "TextLoss", "ImageLoss", "UndeclaredOcrPage", "PageCountMismatch",
    "ConversionMissing", "StructureMissing", "StructureUnpublishable",
    "GraphicPagesUnpublishable", "GraphicPagesMissing", "ImageMissing",
    "AssembleHtmlFailed", "TextAlternativeUnmatched",
    "RepairLowersRecall"})
# render_section cleanup kinds -> (error_type, counter key in record["html_cleanup"])
_CLEANUP_KINDS = {
    "empty_paragraph": ("EmptyArtefactRemoved", "empty_paragraphs"),
    "empty_table": ("EmptyArtefactRemoved", "empty_tables"),
    "empty_list_item": ("EmptyArtefactRemoved", "empty_list_items"),
    "empty_list": ("EmptyArtefactRemoved", "empty_lists"),
    "empty_figure": ("EmptyArtefactRemoved", "empty_figures"),
    "escaped_markup_repair": ("EscapedMarkupRepaired", "escaped_markup_repairs"),
    "caption_bound": ("CaptionBound", "captions_bound"),
    "inline_merge": ("InlineMarkupMerged", "inline_merges"),
    "empty_table_row": ("EmptyArtefactRemoved", "empty_table_rows"),
    "cell_span_trimmed": ("CellSpanTrimmed", "cell_spans_trimmed"),
    "footnote_marker_restored": ("FootnoteMarkerRestored", "footnote_markers_restored"),
    "footnote_marker_skipped": ("FootnoteMarkerSkipped", "footnote_markers_skipped"),
    "hyphen_restored": ("HyphenRestored", "hyphens_restored"),
    "continuation_row_merged": ("ContinuationRowMerged", "continuation_rows_merged"),
    "heading_renumbered": ("HeadingRenumbered", "headings_renumbered"),
    "table_joined": ("TableJoined", "tables_joined"),
    "footnote_moved": ("FootnoteMoved", "footnotes_moved"),
    "status_glyph_replaced": ("StatusGlyphReplaced", "status_glyphs_replaced"),
    "unmapped_status_glyph": ("UnmappedStatusGlyph", "unmapped_status_glyphs"),
    "kpi_cell_ambiguous": ("KpiCellAmbiguous", "kpi_cells_ambiguous"),
    "key_id_normalised": ("ActionIdNormalised", "key_ids_normalised"),
    "prose_id_normalised": ("ActionIdNormalised", "prose_ids_normalised"),
}
_NEW_COUNTERS = ("inline_merges", "empty_table_rows", "cell_spans_trimmed",
                 "footnote_markers_restored", "footnote_markers_skipped", "hyphens_restored",
                 "tables_joined", "footnotes_moved", "headings_renumbered", "continuation_rows_merged", "key_ids_normalised", "prose_ids_normalised",
                 "status_glyphs_replaced", "unmapped_status_glyphs", "kpi_cells_ambiguous")
# artefact context value per empty kind (EmptyArtefactRemoved errors)
_EMPTY_ARTEFACT = {"empty_paragraph": "paragraph", "empty_table": "table",
                   "empty_list_item": "list_item", "empty_list": "list",
                   "empty_figure": "figure", "empty_table_row": "table_row"}
UPSTREAM_FAILURES = frozenset({
    "ConversionMissing", "StructureMissing", "StructureUnpublishable",
    "GraphicPagesUnpublishable", "GraphicPagesMissing"})
_ASSET_RE = re.compile(r'src="assets/([^"/]+)\.webp"')


def _error(error_type: str, message: str, context: dict) -> dict:
    return {"step": STEP_NAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error_type": error_type, "error_message": message, "context": context}


def load_config(path: Path = STEP_DIR / "config.json") -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_override(path: Path = STEP_DIR / "override.json") -> dict:
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def read_conversion(store_root: Path, convert_record: dict) -> tuple:
    """(blocks payload, conversion dir) from a convert_pdfs record's cache dir.

    Block image paths are relative to the conversion dir ("images/<name>"), as
    the converter normalisers write them, so the dir itself is returned."""
    cache = Path(store_root) / convert_record["cache_dir"]
    with gzip.open(cache / "blocks.json.gz", "rt", encoding="utf-8") as fh:
        return json.load(fh), cache


def read_page_data(extract_record: dict, pages_base_dir: Path) -> dict:
    """{page number: {spans, images, drawings (count), width, height}} from an
    extract_pages document record (one read per page; the image-coverage guard
    needs images/drawings that the recall guard alone did not)."""
    out = {}
    for e in extract_record["pages"]:
        page = read_json(Path(pages_base_dir) / e["file"])
        out[int(e["number"])] = {
            "spans": page.get("spans", []),
            "images": page.get("images", []),
            "drawings": len(page.get("drawings") or []),
            "width": page.get("width"), "height": page.get("height")}
    return out


def read_text_pages(extract_record: dict, pages_base_dir: Path) -> dict:
    """{page number: spans} from an extract_pages document record."""
    return {n: d["spans"] for n, d in read_page_data(extract_record, pages_base_dir).items()}


@dataclass
class Built:
    record: dict
    errors: list = field(default_factory=list)
    files: dict = field(default_factory=dict)             # bundle-relative path -> html
    figure_assets: dict = field(default_factory=dict)     # asset id -> source image path
    graphic_assets: list = field(default_factory=list)    # asset ids copied from rasterise


def _blocking(errors: list) -> list:
    out = []
    for e in errors:
        t = e["error_type"]
        ctx = e["context"]
        if t not in BLOCKING or (t in ("TextLoss", "ImageLoss") and ctx.get("accepted")):
            continue
        item = {"error_type": t}
        if "page" in ctx:
            item["page"] = ctx["page"]
        out.append(item)
    return out


def unpublishable_record(slug: str, errors: list, **extra) -> dict:
    blocking = _blocking(errors)
    return {"doc_slug": slug, **extra, "sections": [], "furniture_pages": [],
            "coverage": {"accepted_text_loss": [], "accepted_image_loss": [],
                         "accepted_ocr_pages": []},
            "html_cleanup": {"empty_paragraphs": 0, "empty_tables": 0,
                             "empty_list_items": 0, "empty_lists": 0,
                             "empty_figures": 0,
                             "escaped_markup_repairs": 0, "captions_bound": 0,
                      **{k: 0 for k in _NEW_COUNTERS}},
            "recall": {}, "ocr_pages": [],
            "upstream_failed": any(e["error_type"] in UPSTREAM_FAILURES for e in errors),
            "publishable": False, "blocking_errors": blocking}


def build_document(slug: str, *, convert_record: dict, blocks_payload: dict,
                   conversion_dir: Path, structure: dict, text_pages: dict, page_count: int,
                   page_sizes: dict, graphic_pages: list, ocr_declared, override: dict,
                   config: dict, force_ocr: bool = False, page_data: dict | None = None,
                   text_alternatives: list | None = None,
                   status_glyphs: dict | None = None,
                   infographic_subset: dict | None = None) -> Built:
    """Pure assembly of one document (no filesystem writes; reads only
    `conversion_dir` to confirm referenced images, "images/<name>", exist)."""
    errors: list = []
    ctx = {"doc_slug": slug}
    blocks = list(blocks_payload["blocks"])
    gpages = {int(p["page"]) for p in graphic_pages}
    declared = sorted({int(p) for p in ocr_declared or []})
    if force_ocr:
        # documents.yml declares the document's converter OCRs every page, so the
        # whole page range is declared: per-page declarations would restate it.
        declared = list(range(1, page_count + 1))
    accepted = {int(a["page"]): a.get("reason", "")
                for a in override.get("accepted_text_loss", [])}
    accepted_image = {int(a["page"]): a.get("reason", "")
                      for a in override.get("accepted_image_loss", [])}
    accepted_ocr = {int(a["page"]): a.get("reason", "")
                    for a in override.get("accepted_ocr_pages", [])}
    override_furniture = [int(p["page"] if isinstance(p, dict) else p)
                          for p in override.get("furniture_pages", [])]

    if int(blocks_payload.get("page_count", page_count)) != int(page_count):
        errors.append(_error(
            "PageCountMismatch",
            f"Converter reports {blocks_payload.get('page_count')} pages but extract_pages "
            f"has {page_count}; the conversion is stale or from a different PDF.",
            {**ctx, "converter_pages": blocks_payload.get("page_count"),
             "page_count": page_count}))

    # --- OCR labelling ---
    # A converter may run its recogniser on pages that already have a good text layer
    # (Marker does this on many typeset pages). That is converter behaviour, not a
    # coverage decision, so a declaration is required only where the page's text layer
    # is too thin to stand on its own; there, OCR is the page's primary text and a human
    # must confirm it.
    ocr_min_words = int(config.get("ocr_declaration_min_words", 0))
    actual_ocr = sorted({int(b["page"]) for b in blocks
                         if b.get("ocr") and not b.get("furniture")
                         and int(b["page"]) not in gpages})
    if force_ocr:
        # The document's converter OCRs every page by declaration, so every page's
        # published text is OCR-derived whether or not a block marks it so.
        actual_ocr = list(range(1, page_count + 1))
    accepted_ocr_used: list = []
    for page in actual_ocr:
        if page in declared:
            continue
        text_words = len(normalise_words(
            reference_text(text_pages.get(page, []), [], config["furniture_margin_pt"])))
        if text_words >= ocr_min_words:
            continue
        if page in accepted_ocr:
            accepted_ocr_used.append({"page": page, "reason": accepted_ocr[page]})
            continue
        errors.append(_error(
            "UndeclaredOcrPage",
            f"The converter OCR'd page {page}, which has little or no text layer, but "
            "documents.yml does not list it under ocr_pages. List the page after review; "
            "the document is not publishable until then.", {**ctx, "page": page}))
    for page in sorted(set(accepted_ocr) - {a["page"] for a in accepted_ocr_used}):
        errors.append(_error(
            "StaleAcceptedOcrPage",
            f"override.json accepts OCR on page {page} but the page is declared, is not "
            "OCR'd, or now has a usable text layer. Informational: remove the entry.",
            {**ctx, "page": page}))
    for page in ([] if force_ocr else declared):
        if not 1 <= page <= page_count:
            errors.append(_error(
                "OcrPageNotScanned", f"ocr_pages lists page {page}, which does not exist.",
                {**ctx, "page": page}))
        elif page not in actual_ocr and page not in gpages:
            errors.append(_error(
                "DeclaredOcrPageNotOcred",
                f"ocr_pages lists page {page} but the converter did not OCR it. "
                "Informational: review the declaration.", {**ctx, "page": page}))
            if len(normalise_words(reference_text(text_pages.get(page, []), []))) \
                    >= config["recall_min_words"]:
                errors.append(_error(
                    "OcrPageNotScanned",
                    f"ocr_pages lists page {page} but it has a real text layer. "
                    "Informational: review the declaration.", {**ctx, "page": page}))
    ocr_pages_all = set(actual_ocr) | {p for p in declared if 1 <= p <= page_count}

    # --- cut ---
    restore_pages = {int(a["page"]) for a in override.get("restore_heading_pages", [])}
    blocks, restored = restore_empty_headings(blocks, text_pages, restore_pages)
    for page, text in restored:
        errors.append(_error(
            "HeadingTextRestored",
            f"The converter returned an empty heading on page {page}; its text was taken "
            "from the PDF's text layer. Informational.", {**ctx, "page": page, "text": text}))
    for page in sorted(restore_pages - {p for p, _ in restored}):
        errors.append(_error(
            "StaleHeadingRestore",
            f"override.json lists page {page} under restore_heading_pages but it has no "
            "empty heading. Informational: remove the entry.", {**ctx, "page": page}))
    blocks, unused = apply_ocr_corrections(
        blocks, text_pages, override.get("ocr_corrections", []),
        bool(override.get("literal_newlines")))
    for fix in unused:
        errors.append(_error(
            "StaleOcrCorrection",
            f"override.json corrects {fix['from']!r} on page {fix['page']} but it was not "
            "applied. Informational: check the entry.", {**ctx, "page": fix["page"]}))
    blocks = substitute_graphic_pages(blocks, graphic_pages)
    blocks, alt_errors = apply_text_alternatives(blocks, text_alternatives, page_count)
    blocks, subset_errors = apply_infographic_subset(blocks, infographic_subset, page_count)
    alt_errors = alt_errors + subset_errors
    for error_type, message, context in alt_errors:
        errors.append(_error(error_type, message, {**ctx, **context}))
    cut = cut_blocks(blocks, structure, doc_slug=slug,
                     tolerance_pt=config["tolerance_pt"], window_pt=config["window_pt"],
                     window_blocks=config["window_blocks"])
    for e in cut.errors:
        e = {"step": STEP_NAME, "timestamp": datetime.now(timezone.utc).isoformat(), **e}
        if e["error_type"] == "BoundaryUnmatched" and int(e["context"]["page"]) in gpages:
            e["context"] = {**e["context"], "graphic_page": True}
        errors.append(e)

    # --- render ---
    ids = assign_figure_ids(blocks)
    reverse = {asset: key for key, asset in ids.items()}
    asset_src = asset_src_for(ids)
    nodes = list(structure.get("nodes") or []) if isinstance(structure, dict) else list(structure)
    by_slug = {n["slug"]: n for n in nodes}
    files, sections, pages_by_section, rendered = {}, [], {}, []
    figure_assets: dict = {}
    graphic_ids = {p["asset_id"] for p in graphic_pages}
    graphic_used: set = set()
    heading_text_by_page: dict = {}
    dropped_text_by_page: dict = {}   # repeated table headers dropped by a join
    cleanup_counts = {"empty_paragraphs": 0, "empty_tables": 0,
                      "empty_list_items": 0, "empty_lists": 0, "empty_figures": 0,
                      "escaped_markup_repairs": 0, "captions_bound": 0,
                      **{k: 0 for k in _NEW_COUNTERS}}
    page_text: dict = {}
    for sblocks in cut.sections.values():
        for b in sblocks:
            if not b.get("furniture"):
                page_text[int(b["page"])] = page_text.get(int(b["page"]), "") + " " + html_text(
                    b.get("html", ""))
    repair_ctx = RepairContext(text_pages, page_text, config.get("repairs"), status_glyphs)
    # Design D5: each section is also rendered with every repair off, so a repair
    # that lowers a page's recall is caught. Skipped when nothing is switched on.
    any_repair = any(repair_ctx.on(f) for f in ALL_FLAGS)
    repair_off = RepairContext(text_pages, page_text, {f: False for f in ALL_FLAGS})
    rendered_off: list = []
    repair_names = [f for f in ALL_FLAGS if repair_ctx.on(f)]
    for key, sblocks in cut.sections.items():
        chapter, section = key.split("/", 1)
        heading = cut.heading_blocks.get(key)

        def on_cleanup(kind, page, count, _key=key):
            error_type, counter = _CLEANUP_KINDS[kind]
            cleanup_counts[counter] += count
            extra = {"artefact": _EMPTY_ARTEFACT[kind]} if kind in _EMPTY_ARTEFACT else {}
            if kind in ("key_id_normalised", "prose_id_normalised"):
                extra = {"where": kind.split("_")[0]}
            what = {"empty_paragraph": "empty paragraph", "empty_table": "empty table",
                    "empty_list_item": "empty list item", "empty_list": "empty list",
                    "empty_figure": "empty figure",
                    "escaped_markup_repair": "double-escaped inline markup",
                    "caption_bound": "table caption",
                    "inline_merge": "split or empty inline element",
                    "empty_table_row": "empty table row",
                    "cell_span_trimmed": "cell overhanging the table edge",
                    "footnote_marker_restored": "footnote marker wrapped in superscript",
                    "footnote_marker_skipped": "ambiguous footnote marker left unchanged",
                    "hyphen_restored": "hyphen restored at a line break",
                    "heading_renumbered": "heading level set from its printed number",
                    "status_glyph_replaced": "status glyph written as text",
                    "unmapped_status_glyph": "status glyph with no mapping in documents.yml",
                    "kpi_cell_ambiguous": "KPI cell with two possible readings",
                    "table_joined": "table part joined across a page break",
                    "footnote_moved": "footnote moved after a joined table",
                    "continuation_row_merged": "wrapped table row merged into its action row",
                    "key_id_normalised": "action ID in a key cell without internal spaces",
                    "prose_id_normalised": "action ID in prose without internal spaces"}[kind]
            errors.append(_error(
                error_type,
                f"{count} x {what} on page {page} in section {_key}. Informational: "
                + ("removed before publishing." if kind.startswith("empty_")
                   else "repaired while publishing." if kind not in ("caption_bound",)
                   else "bound to its table while publishing."),
                {**ctx, "section": _key, "page": page, "count": count, **extra}))

        orig_sblocks = sblocks
        if repair_ctx.on("page_joins"):
            sblocks = join_split_tables(
                sblocks, on_cleanup,
                lambda page, text: dropped_text_by_page.setdefault(page, []).append(text))
        html = render_section(sblocks, asset_src=asset_src, on_cleanup=on_cleanup,
                              repair=repair_ctx)
        html_off = (render_section(orig_sblocks, asset_src=asset_src, repair=repair_off)
                    if any_repair and html.strip() else None)
        pages = {int(b["page"]) for b in orig_sblocks if not b.get("furniture")}
        # A heading printed with nothing under it keeps its heading, so the
        # section (and its route) still exists.
        heading_only = False
        if heading is not None:
            pages.add(int(heading["page"]))
            if not html.strip():
                html = render_section([heading], asset_src=asset_src, on_cleanup=on_cleanup,
                                      repair=repair_ctx)
                heading_only = bool(html.strip())
            if not heading_only:  # a written heading is already in `rendered`
                heading_text_by_page.setdefault(int(heading["page"]), []).append(
                    html_text(heading.get("html", "")))
        pages_by_section[key] = pages
        if heading_only:
            errors.append(_error(
                "HeadingOnlySection",
                "Section has no content under its heading. Informational: written "
                "with the heading only.", {**ctx, "section": key}))
        if not html.strip():
            errors.append(_error(
                "EmptySection", "Section has no rendered content. Informational: not written.",
                {**ctx, "section": key}))
            continue
        rendered.append(html)
        rendered_off.append(html if html_off is None or heading_only else html_off)
        node = cut.section_nodes.get(key, {})
        if key == FRONT_MATTER_KEY:
            title, order, chapter_title = FRONT_MATTER_TITLE, 0, FRONT_MATTER_TITLE
        else:
            title, order = node["title"], node.get("order", 0)
            chapter_title = _chapter_node(node, by_slug)["title"]
        used = sorted(set(_ASSET_RE.findall(html)))
        for asset_id in used:
            if asset_id in graphic_ids:
                graphic_used.add(asset_id)
            elif asset_id in reverse:
                block_id, rel = reverse[asset_id]
                src = Path(conversion_dir) / rel
                if not src.is_file():
                    errors.append(_error(
                        "ImageMissing", f"Converter image {rel!r} is missing from the cache.",
                        {**ctx, "section": key, "image": rel}))
                else:
                    figure_assets[asset_id] = src
        published_blocks = [heading] if heading_only else orig_sblocks
        ocr_in_section = sorted({int(b["page"]) for b in published_blocks
                                 if b.get("ocr") and not b.get("furniture")})
        entry = {"key": key, "chapter": chapter, "chapter_title": chapter_title,
                 "slug": section, "title": title, "order": order,
                 "file": f"sections/{chapter}/{section}.html",
                 "source_pages": sorted(pages), "word_count": len(html_text(html).split()),
                 "assets": [f"{a}.webp" for a in used]}
        if ocr_in_section:
            entry["ocr_pages"] = ocr_in_section
        sections.append(entry)
        files[entry["file"]] = html + "\n"
    sections.sort(key=lambda s: (s["order"], s["key"]))

    # --- coverage ---
    cov = check_coverage(page_count, pages_by_section, cut.furniture_by_page,
                         override_furniture)
    for page in cov["gaps"]:
        extra = {"ocr_declared": True} if page in declared else {}
        what = ("furniture only" if cut.furniture_by_page.get(page)
                else "no blocks at all" if page not in declared
                else "an OCR page that returned no text")
        errors.append(_error(
            "CoverageGap",
            f"Page {page} contributes no content to any section ({what}). Not publishable "
            "unless the page is listed under furniture_pages in override.json.",
            {**ctx, "page": page, **extra}))
    for page in cov["stale_override"]:
        errors.append(_error(
            "StaleFurnitureOverride",
            f"override.json lists page {page} as furniture but it is covered (or out of "
            "range). Informational: remove the entry.", {**ctx, "page": page}))

    # --- recall ---
    published = published_text_by_page(rendered)
    for page, texts in heading_text_by_page.items():
        published[page] = published.get(page, "") + " " + " ".join(texts)
    for page, texts in dropped_text_by_page.items():
        published[page] = published.get(page, "") + " " + " ".join(texts)
    published_off = None
    if any_repair:
        published_off = published_text_by_page(rendered_off)
        for page, texts in heading_text_by_page.items():
            published_off[page] = published_off.get(page, "") + " " + " ".join(texts)
    recall: dict = {}
    accepted_loss: list = []
    skip = gpages | ocr_pages_all
    margin_boxes = margin_furniture_boxes(
        {n: {"height": h, "spans": text_pages.get(n, [])} for n, h in page_sizes.items()})
    # Text the converter kept as an image is present in the published figure, even
    # though it is not selectable. Exclude those spans from the reference, or every
    # labelled chart would read as text loss.
    image_boxes: dict = {}
    for b in blocks:
        if b.get("images") and not b.get("furniture"):
            image_boxes.setdefault(int(b["page"]), []).append(b["bbox"])
    for page in sorted(text_pages):
        if page in skip or not 1 <= page <= page_count:
            continue
        boxes = ([b["bbox"] for b in cut.furniture_by_page.get(page, [])]
                 + margin_boxes.get(page, [])
                 + image_boxes.get(page, []))
        res = page_recall(reference_text(text_pages[page], boxes, config["furniture_margin_pt"]),
                          published.get(page, ""), min_words=config["recall_min_words"],
                          max_missing=config["recall_missing_words"])
        if res is None:
            continue
        recall[str(page)] = round(res["recall"], 4)
        if published_off is not None:
            before = page_recall(
                reference_text(text_pages[page], boxes, config["furniture_margin_pt"]),
                published_off.get(page, ""), min_words=config["recall_min_words"],
                max_missing=config["recall_missing_words"])
            if before is not None and res["recall"] < before["recall"] - 1e-9:
                errors.append(_error(
                    "RepairLowersRecall",
                    f"Page {page}: recall is {res['recall']:.4f} with repairs on and "
                    f"{before['recall']:.4f} with every repair off. A repair removed text. "
                    "Switch repairs off one at a time in config.json to find it.",
                    {**ctx, "page": page, "recall_before": round(before["recall"], 4),
                     "recall_after": round(res["recall"], 4), "repairs": repair_names}))
        if res["recall"] < config["recall_threshold"]:
            ok = page in accepted
            tctx = {**ctx, "page": page, "recall": round(res["recall"], 4),
                    "threshold": config["recall_threshold"], "missing_words": res["missing"]}
            if ok:
                tctx.update(accepted=True, reason=accepted[page])
                accepted_loss.append({"page": page, "reason": accepted[page],
                                      "recall": round(res["recall"], 4)})
            errors.append(_error(
                "TextLoss",
                f"Page {page}: {res['recall']:.1%} of the text-layer words appear in the "
                "published blocks" + (" (accepted in override.json)." if ok else
                                      ". Not publishable until reviewed or accepted."), tctx))
    for page in sorted(set(accepted) - {a["page"] for a in accepted_loss}):
        errors.append(_error(
            "StaleAcceptedTextLoss",
            f"override.json accepts a text loss on page {page} but it has none now. "
            "Informational: remove the entry.", {**ctx, "page": page}))

    # --- image coverage ---
    if page_data is None:
        page_data = {n: {"spans": s, "images": [], "drawings": 0,
                         "width": 612, "height": 792}
                     for n, s in text_pages.items()}
    losses = image_loss_pages(
        page_data, blocks, page_count=page_count,
        exempt_pages=gpages | ocr_pages_all | set(cov["furniture_pages"]),
        config=config)
    accepted_image_loss: list = []
    for page in sorted(losses):
        loss = losses[page]
        ok = page in accepted_image
        ictx = {**ctx, "page": page, "xrefs": loss["xrefs"],
                "vector": loss["vector"], "drawings": loss["drawings"]}
        if ok:
            ictx.update(accepted=True, reason=accepted_image[page])
            accepted_image_loss.append(
                {"page": page, "reason": accepted_image[page],
                 "xrefs": loss["xrefs"], "vector": loss["vector"]})
        what = ("vector figure content (drawings with a Figure caption, no image)"
                if loss["vector"] and not loss["xrefs"]
                else f"{len(loss['xrefs'])} embedded image(s) (xrefs "
                     f"{[x['xref'] for x in loss['xrefs']]})")
        errors.append(_error(
            "ImageLoss",
            f"Page {page}: {what} is not accounted for by a converter image, "
            "converter text/table block or graphic page"
            + (" (accepted in override.json)." if ok
               else ". Not publishable until reviewed or accepted."),
            ictx))
    for page in sorted(set(accepted_image) - {a["page"] for a in accepted_image_loss}):
        errors.append(_error(
            "StaleAcceptedImageLoss",
            f"override.json accepts an image loss on page {page} but it has none now. "
            "Informational: remove the entry.", {**ctx, "page": page}))

    blocking = _blocking(errors)
    record = {
        "doc_slug": slug,
        "converter": convert_record.get("converter"),
        "converter_version": convert_record.get("converter_version"),
        "converter_config_sha256": convert_record.get("converter_config_sha256"),
        "source_sha256": convert_record.get("source_sha256"),
        "page_count": int(page_count),
        "bundle_dir": f"bundles/{slug}",
        "sections": sections,
        "furniture_pages": cov["furniture_pages"],
        "coverage": {"covered": cov["covered"], "gaps": cov["gaps"],
                     "overlaps": cov["overlaps"], "accepted_text_loss": accepted_loss,
                     "accepted_image_loss": accepted_image_loss,
                     "accepted_ocr_pages": accepted_ocr_used},
        "html_cleanup": cleanup_counts,
        "graphic_pages": sorted(gpages),
        "ocr_pages": actual_ocr,
        "recall": recall,
        "recall_threshold": config["recall_threshold"],
        "upstream_failed": False,
        "publishable": not blocking,
        "blocking_errors": blocking,
    }
    return Built(record=record, errors=errors, files=files, figure_assets=figure_assets,
                 graphic_assets=sorted(graphic_used))


def write_bundle(step_dir: Path, slug: str, built: Built | None, graphic_pages: list,
                 rasterise_root: Path) -> None:
    """Replace `bundles/<slug>` (never leave stale files)."""
    bundle = Path(step_dir) / "bundles" / slug
    if bundle.exists():
        shutil.rmtree(bundle)
    if built is None:
        return
    for rel, html in built.files.items():
        target = bundle / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
    assets = bundle / "assets"
    for asset_id, src in sorted(built.figure_assets.items()):
        convert_to_webp(src, assets / f"{asset_id}.webp")
    wanted = set(built.graphic_assets)
    records = [p for p in graphic_pages if p["asset_id"] in wanted]
    if records:
        copy_graphic_assets(records, rasterise_root, assets)


def _read_errors(step_dir: Path) -> list:
    try:
        data = read_json(Path(step_dir) / "errors.json")
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _index(records, key="doc_slug") -> dict:
    return {r[key]: r for r in records if key in r}


def _graphic_pages(slug, detect, rasterised, declared_graphic) -> tuple:
    """(graphic page records, error or None)."""
    d = detect.get(slug)
    expected = (set(d.get("rasterise_pages") or []) if d is not None
                else set(declared_graphic or []))
    if d is not None and d.get("publishable") is False:
        return [], _error("GraphicPagesUnpublishable",
                          "detect_graphic_pages marked this document unpublishable "
                          "(see its errors.json).", {"doc_slug": slug})
    pages = list((rasterised.get(slug) or {}).get("pages") or [])
    missing = sorted(expected - {int(p["page"]) for p in pages})
    if missing:
        return [], _error("GraphicPagesMissing",
                          f"Graphic page(s) {missing} are declared but not rasterised; run "
                          "rasterise_graphic_pages.", {"doc_slug": slug, "pages": missing})
    return [p for p in pages if int(p["page"]) in expected], None


def process(slugs, *, converts, structures, extracts, detect, rasterised, declared_ocr,
            declared_graphic, override, config, store_root, pages_base_dir,
            rasterise_root, step_dir, writer, doc_slug=None, verbose=False,
            read_blocks=read_conversion, force_ocr=None, text_alternatives=None,
            status_glyphs=None, infographic_subset=None) -> None:
    """Assemble each document and write its bundle, record and errors."""
    step_dir = Path(step_dir)
    targets = [s for s in slugs if doc_slug is None or s == doc_slug]
    # Records from an upstream failure are retried every run.
    for r in [r for r in writer.results if r.get("upstream_failed")]:
        writer.results.remove(r)
        writer.processed_keys.discard(r["doc_slug"])
    todo = [s for s in targets if not writer.is_processed(s)]
    # errors.json keeps entries for documents this run skips; processed
    # documents' entries are replaced below.
    write_json(step_dir / "errors.json",
               retained_errors(_read_errors(step_dir), set(slugs), set(todo)))

    for slug in todo:
        if verbose:
            print(f"  {slug} ...", end=" ", flush=True)
        errors: list = []
        built: Built | None = None
        graphic: list = []
        try:
            extract = extracts.get(slug)
            convert = converts.get(slug)
            structure = structures.get(slug)
            if extract is None:
                raise ValueError("no extract_pages record for this document")
            if convert is None:
                errors.append(_error("ConversionMissing",
                                     "convert_pdfs produced no conversion for this document.",
                                     {"doc_slug": slug}))
            if structure is None:
                errors.append(_error("StructureMissing",
                                     "no detect_structure record; sections cannot be cut.",
                                     {"doc_slug": slug}))
            elif structure.get("publishable") is False:
                errors.append(_error("StructureUnpublishable",
                                     "detect_structure marked this document unpublishable.",
                                     {"doc_slug": slug}))
            graphic, gerr = _graphic_pages(slug, detect, rasterised, declared_graphic.get(slug))
            if gerr:
                errors.append(gerr)
            if errors or convert is None or structure is None:
                record = unpublishable_record(slug, errors,
                                              page_count=int(extract["page_count"]))
            else:
                payload, conversion_dir = read_blocks(store_root, convert)
                page_data = read_page_data(extract, pages_base_dir)
                built = build_document(
                    slug, convert_record=convert, blocks_payload=payload,
                    conversion_dir=conversion_dir, structure=structure,
                    text_pages={n: d["spans"] for n, d in page_data.items()},
                    page_data=page_data,
                    page_count=int(extract["page_count"]),
                    page_sizes={int(p["number"]): p.get("height") for p in extract["pages"]},
                    graphic_pages=graphic,
                    ocr_declared=declared_ocr.get(slug), override=override.get(slug, {}),
                    config=config, force_ocr=bool((force_ocr or {}).get(slug)),
                    text_alternatives=(text_alternatives or {}).get(slug),
                    status_glyphs=(status_glyphs or {}).get(slug),
                    infographic_subset=(infographic_subset or {}).get(slug))
                record, errors = built.record, built.errors
            write_bundle(step_dir, slug, built, graphic, rasterise_root)
        except Exception as e:
            errors = [_error("AssembleHtmlFailed", f"{type(e).__name__}: {e}",
                             {"doc_slug": slug})]
            write_bundle(step_dir, slug, None, [], rasterise_root)
            record = unpublishable_record(slug, errors)
            record["upstream_failed"] = True     # retried on the next run
        _append_errors(step_dir, errors)
        writer.append([record])
        if verbose:
            print("publishable" if record["publishable"] else "NOT publishable", flush=True)


def _append_errors(step_dir: Path, errors: list) -> None:
    if errors:
        write_json(Path(step_dir) / "errors.json", _read_errors(step_dir) + errors)


def main():
    parser = argparse.ArgumentParser(
        description="Cut converter blocks into per-section HTML bundles and gate "
                    "publication on coverage, text recall and OCR labelling")
    parser.add_argument("--input", required=True, help="Path to convert_pdfs/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true", help="Re-assemble every document")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    add_doc_arg(parser)
    args = parser.parse_args()

    sys.path.insert(0, str(STEP_DIR.parents[1] / "converters"))
    import common  # type: ignore  # noqa: E402  # pyright: ignore[reportMissingImports]
    from documents import load_documents

    output_path = Path(args.output) if args.output else STEP_DIR / "output.json"
    input_path = Path(args.input)
    steps_dir = input_path.resolve().parents[1]

    def results(step):
        path = steps_dir / step / "output.json"
        return read_json(path).get("results", []) if path.exists() else []

    converts = _index(read_json(input_path).get("results", []))
    extracts = _index(results("extract_pages"))
    documents = load_documents()
    writer = IncrementalWriter(output_path, STEP_NAME, key_field="doc_slug",
                               force=args.force, target_key=args.doc,
                               record_completed_at=False, input_path=args.input)
    process(sorted(extracts), converts=converts, structures=_index(results("detect_structure")),
            extracts=extracts, detect=_index(results("detect_graphic_pages")),
            rasterised=_index(results("rasterise_graphic_pages"), "doc_id"),
            declared_ocr={d["doc_slug"]: d["ocr_pages"] for d in documents if d.get("ocr_pages")},
            declared_graphic={d["doc_slug"]: d["graphic_pages"]
                              for d in documents if d.get("graphic_pages")},
            force_ocr={d["doc_slug"]: bool((d.get("converter_options") or {})
                                           .get("force_ocr"))
                       for d in documents if d.get("converter_options")},
            text_alternatives={d["doc_slug"]: d["text_alternatives"] for d in documents
                               if d.get("text_alternatives")},
            status_glyphs={d["doc_slug"]: d["status_glyphs"] for d in documents
                           if d.get("status_glyphs")},
            infographic_subset={d["doc_slug"]: d["infographic_subset"] for d in documents
                                if d.get("infographic_subset")},
            override=load_override(), config=load_config(), store_root=common.store_root(),
            pages_base_dir=steps_dir / "extract_pages",
            rasterise_root=steps_dir / "rasterise_graphic_pages" / "assets",
            step_dir=STEP_DIR, writer=writer, doc_slug=args.doc, verbose=args.verbose)
    count = writer.finalize()
    write_status(STEP_DIR, count)
    bad = [r["doc_slug"] for r in read_json(output_path).get("results", [])
           if not r.get("publishable")]
    print(f"Wrote {count} document record(s) to {output_path}")
    if bad:
        print(f"NOT publishable ({len(bad)}): {', '.join(bad)} — see errors.json")


if __name__ == "__main__":
    main()
