"""Graphic-page substitution and figure assets (design D4, D6, D7; task 5.3).

Pure helpers around `cut_blocks` / `render_section`:

* `substitute_graphic_pages` swaps every converter block on a rasterised page
  for ONE synthetic `GraphicPage` block (rendered by sanitise.render_section).
* `assign_figure_ids` gives each figure image `p{page:03d}-f{n:02d}`.
* `convert_to_webp` writes a deterministic WebP (same settings as 1.x
  extract_figures: quality 85, Pillow defaults otherwise).
* `copy_graphic_assets` byte-copies the already-WebP `-g` rasters.
"""
import shutil
from pathlib import Path

from PIL import Image

# Mirrors steps/extract_figures/process.py WEBP_QUALITY (pixmap.pil_save(format="WEBP",
# quality=85)); Pillow's default method (4) and lossy mode, no metadata written.
WEBP_QUALITY = 85
ASSET_ID_PATTERN = r"^p\d{3,4}-[ftg]\d{2}$"
GRAPHIC_TYPE = "GraphicPage"


def _pages_of(graphic_records) -> list:
    """Accept per-page dicts, or rasterise_graphic_pages document records
    (`{"doc_id", "pages": [...]}`)."""
    pages = []
    for rec in graphic_records or []:
        pages.extend(rec["pages"]) if "pages" in rec else pages.append(rec)
    return pages


def substitute_graphic_pages(blocks: list, graphic_records) -> list:
    """Replace each rasterised page's blocks with one `GraphicPage` block.

    Non-furniture blocks on the page are dropped. Furniture blocks are kept
    (still flagged `furniture`, so cut_blocks files them under
    furniture_by_page and coverage bookkeeping sees them; they never render).
    The synthetic block's bbox top is the first dropped block's top (reading
    order: top, then input order), or 0 for a page with no body blocks, so
    cut_blocks puts it exactly where that page's content began. Its page text
    is carried in `long_description` for the `<details>`; `html` is empty.
    A heading dropped this way no longer matches its detect_structure node:
    cut_blocks cuts by position (BoundaryUnmatched is logged) and the figure
    opens the section."""
    pages = {int(p["page"]): p for p in _pages_of(graphic_records)}
    if not pages:
        return list(blocks)
    first_top: dict = {}
    for order, b in sorted(enumerate(blocks), key=lambda t: (float(t[1]["bbox"][1]), t[0])):
        page = int(b["page"])
        if page in pages and not b.get("furniture"):
            first_top.setdefault(page, (float(b["bbox"][0]), float(b["bbox"][1]),
                                        float(b["bbox"][2]), float(b["bbox"][3])))
    out = [b for b in blocks if b.get("furniture") or int(b["page"]) not in pages]
    for page, rec in sorted(pages.items()):
        x0, top, x1, y1 = first_top.get(page, (0.0, 0.0, 0.0, 0.0))
        out.append({
            "id": f"graphic-p{page:03d}", "page": page, "bbox": [x0, top, x1, y1],
            "type": GRAPHIC_TYPE, "html": "", "images": [], "ocr": False,
            "furniture": False, "level": None, "asset_id": rec["asset_id"],
            "caption": rec.get("caption") or "",
            "long_description": rec.get("long_description") or ""})
    return out


def assign_figure_ids(blocks: list) -> dict:
    """Map (block id, image path) -> `p{page:03d}-f{n:02d}`; n counts from 01
    per page over non-furniture blocks in reading order (top, input order)."""
    ids: dict = {}
    counters: dict = {}
    ordered = sorted(enumerate(blocks),
                     key=lambda t: (int(t[1]["page"]), float(t[1]["bbox"][1]), t[0]))
    for _, b in ordered:
        if b.get("furniture") or b.get("type") == GRAPHIC_TYPE:
            continue
        for path in b.get("images") or []:
            key = (b["id"], path)
            if key in ids:
                continue
            page = int(b["page"])
            counters[page] = counters.get(page, 0) + 1
            ids[key] = f"p{page:03d}-f{counters[page]:02d}"
    return ids


def asset_src_for(ids: dict):
    """`asset_src` callback for render_section: bundle-relative WebP path."""
    def asset_src(block: dict, path: str):
        asset_id = ids.get((block.get("id"), path))
        return f"assets/{asset_id}.webp" if asset_id else None
    return asset_src


def convert_to_webp(src: Path, dst: Path) -> tuple:
    """Write `src` as lossy WebP at `dst` (no metadata); return (width, height).
    Deterministic for a given Pillow build."""
    with Image.open(src) as im:
        im.load()
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "transparency" in im.info or im.mode in ("LA", "PA")
                            else "RGB")
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, format="WEBP", quality=WEBP_QUALITY)
        return im.size


def copy_graphic_assets(graphic_records, src_root: Path, dst_dir: Path) -> list:
    """Byte-copy rasterise_graphic_pages images (`<src_root>/<doc_id>/<asset_id>.webp`,
    already WebP) into the bundle assets dir unchanged. Returns the asset ids."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for rec in graphic_records or []:
        for page in rec.get("pages", [rec]):
            doc_id = page.get("doc_id") or rec.get("doc_id")
            shutil.copyfile(Path(src_root) / doc_id / f"{page['asset_id']}.webp",
                            dst_dir / f"{page['asset_id']}.webp")
            copied.append(page["asset_id"])
    return copied
