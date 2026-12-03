"""Pure helpers for the Granite Docling V2 rows (compare-granite-docling-v2).

Imported by `worker_docling_vlm.py` (runs in results/envs/docling_vlm) and by
`run.py` (system python, so this module must not import docling at top level).
"""
from __future__ import annotations

import html
import re

# Page-set syntax: "1-5" or "3,4,188" or "1-3,7,10-12". Pages are 1-based PDF indexes.


def parse_page_set(spec: str) -> list[int]:
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"bad page-set element {part!r}")
        a = int(m.group(1))
        b = int(m.group(2) or a)
        if a < 1 or b < a:
            raise ValueError(f"bad page range {part!r}")
        pages.update(range(a, b + 1))
    if not pages:
        raise ValueError("empty page set")
    return sorted(pages)


def contiguous_runs(pages: list[int]) -> list[tuple[int, int]]:
    """[3,4,5,9,10] -> [(3,5),(9,10)]. Docling page_range takes one contiguous range."""
    runs: list[tuple[int, int]] = []
    for p in sorted(set(pages)):
        if runs and p == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], p)
        else:
            runs.append((p, p))
    return runs


def is_truncated(reply_text: str | None, stop_reason: str | None = None) -> bool:
    """A reply that never closed `</doclang>` hit max_new_tokens (or failed)."""
    if reply_text is None or "</doclang>" not in reply_text:
        return True
    return bool(stop_reason) and "length" in str(stop_reason).lower()


def headings_from_doc(doc, pages: list[int] | None = None) -> list[dict]:
    """TitleItem plus every SectionHeaderItem level, in reading order.

    DocLang level-1 headings become TitleItem in docling-core, so collecting
    only SectionHeaderItem would lose the chapters.
    """
    out = []
    for item, _ in doc.iterate_items():
        kind = type(item).__name__
        if kind not in ("TitleItem", "SectionHeaderItem"):
            continue
        prov_pages = [p.page_no for p in (getattr(item, "prov", None) or [])]
        if pages is not None and prov_pages and not set(prov_pages) & set(pages):
            continue
        level = 0 if kind == "TitleItem" else int(getattr(item, "level", 1) or 1)
        out.append({"level": level, "kind": kind, "text": item.text, "pages": prov_pages})
    return out


_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?", re.UNICODE)


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def html_text(fragment: str) -> str:
    no_tags = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    no_tags = re.sub(r"<[^>]+>", " ", no_tags)
    return html.unescape(no_tags)


def invented_words(output_html: str, pdf_page_text: str) -> list[str]:
    """Words in the converter output that are not in the PDF text layer of the page.

    Evidence for rubric item 4, not a verdict: ligatures and hyphenation also differ.
    The result keeps first-seen order and lists each word once.
    """
    layer = set(_words(pdf_page_text))
    seen: list[str] = []
    for w in _words(html_text(output_html)):
        if w not in layer and w not in seen:
            seen.append(w)
    return seen


RUN_FIELDS = [
    "tool", "doc_slug", "pages", "preset", "repo_id", "engine", "device", "scale", "max_new_tokens",
    "batch_size", "doclang_tasks", "force_backend_text", "do_char_normalization",
    "versions", "model_load_s", "convert_s", "per_page", "peak_memory_mb", "started", "finished",
]
PER_PAGE_FIELDS = ["page", "seconds", "errors", "truncated", "stop_reason"]


def build_run_json(*, tool, doc_slug, pages, preset, repo_id, engine, device, scale, max_new_tokens,
                   batch_size, doclang_tasks, force_backend_text, do_char_normalization, versions,
                   model_load_s, convert_s, per_page, peak_memory_mb, started, finished,
                   images=None) -> dict:
    run = {
        "tool": tool, "doc_slug": doc_slug, "pages": list(pages), "preset": preset, "repo_id": repo_id,
        "engine": engine, "device": device, "scale": scale, "max_new_tokens": max_new_tokens,
        "batch_size": batch_size, "doclang_tasks": doclang_tasks,
        "force_backend_text": force_backend_text, "do_char_normalization": do_char_normalization,
        "versions": versions, "model_load_s": model_load_s, "convert_s": convert_s,
        "per_page": per_page, "peak_memory_mb": peak_memory_mb, "started": started, "finished": finished,
        "timing_note": "one DocumentConverter per contiguous run; per-page seconds are the model "
                       "generation time of that page, or the run time divided by its pages when absent",
    }
    if images:  # only when the harness crop fallback ran (design D5)
        run["images"] = images
    for f in PER_PAGE_FIELDS:
        for pp in per_page:
            if f not in pp:
                raise ValueError(f"per_page entry lacks {f!r}")
    return run


BORN_DIGITAL_MIN_WORDS = 20


def is_born_digital(pdf_page_text: str) -> bool:
    """A page with a real text layer. Scanned pages have none and are n/a for the invented-text signal."""
    return len(_words(pdf_page_text)) >= BORN_DIGITAL_MIN_WORDS


def crop_pictures(pdf_path, doc, out_dir, scale=2.0) -> list[str]:
    """Harness fallback (design D5): crop each PictureItem bbox from the source PDF with PyMuPDF."""
    import fitz
    from pathlib import Path
    out = Path(out_dir) / "images"
    out.mkdir(parents=True, exist_ok=True)
    src = fitz.open(pdf_path)
    written = []
    for n, pic in enumerate(doc.pictures):
        for prov in pic.prov[:1]:
            page = src[prov.page_no - 1]
            height = doc.pages[prov.page_no].size.height
            bb = prov.bbox.to_top_left_origin(height)
            rect = fitz.Rect(bb.l, bb.t, bb.r, bb.b)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=rect)
            name = f"p{prov.page_no:03d}_pic{n:03d}.png"
            pix.save(out / name)
            written.append(name)
    return written
