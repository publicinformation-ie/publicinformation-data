"""Candidate PDF table extractors for the structure-based extraction bake-off.

Each candidate returns per-page rows that are passed through
``process._merge_page_splits`` so that page-split and repeated-header handling
is identical across extractors. No candidate makes a network or paid call:
``mistral_cache`` only reads the on-disk OCR cache.
"""
from __future__ import annotations

import bisect
import io
import os
import tempfile
import re
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from steps.transform_disclosure_files.mistral_ocr import markdown_to_pages, read_cached_ocr
from steps.transform_disclosure_files.process import (
    _DEFAULT_PDF_TABLE_SETTINGS,
    _merge_page_splits,
    serialise_cell,
    settings_for_page,
)

CANDIDATE_NAMES = (
    "pdfplumber",
    "camelot_lattice",
    "pymupdf",
    "camelot_stream",
    "mistral_cache",
)


# PyMuPDF (fitz) is not thread-safe: concurrent use gave different row counts on
# identical input. Every fitz object is opened, used and closed under this lock.
_PYMUPDF_LOCK = threading.Lock()


@dataclass
class Candidate:
    name: str
    rows: list[list]
    sheet_name: str
    merge_stats: dict
    has_multiple: bool


def _sheet_name(n_pages: int) -> str:
    return "page 1" if n_pages == 1 else f"pages 1-{n_pages}"


def _finish(name: str, pages_rows: list[list[list]], n_tables: int, n_pages: int) -> Candidate | None:
    if n_tables == 0 or not any(pages_rows):
        return None
    rows, stats = _merge_page_splits(pages_rows)
    return Candidate(name, rows, _sheet_name(n_pages), stats, n_tables > 1)


def _pdfplumber(name: str, file_bytes: bytes, settings: dict) -> Candidate | None:
    import pdfplumber

    pages_rows: list[list[list]] = []
    n_tables = 0
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        n_pages = len(pdf.pages)
        for page in pdf.pages:
            tables = page.extract_tables(table_settings=settings_for_page(page, settings))
            n_tables += len(tables)
            pages_rows.append(
                [[serialise_cell(c)[0] for c in row] for table in tables for row in table]
            )
    return _finish(name, pages_rows, n_tables, n_pages)


class _PyMuPDFImageBackend:
    """Camelot lattice image backend rendering with pymupdf.

    Camelot's own backends need the ``ghostscript`` python package or the
    ``pdftopng`` binary, neither of which is a pipeline dependency.
    """

    def convert(self, pdf_path, png_path, resolution=300):
        import pymupdf

        with _PYMUPDF_LOCK, pymupdf.open(pdf_path) as doc:
            doc[0].get_pixmap(dpi=resolution).save(png_path)


def _camelot(name: str, flavor: str, file_bytes: bytes) -> Candidate | None:
    import camelot  # type: ignore[import-untyped]
    import pymupdf

    with _PYMUPDF_LOCK, pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
        n_pages = doc.page_count
    kwargs = {}
    if flavor == "lattice":
        # pdfminer's vertical grouping joins the first letters of a cell's
        # paragraphs into one "vertical line" and moves them to its start.
        kwargs = {"backend": _PyMuPDFImageBackend(),
                  "layout_kwargs": {"detect_vertical": False}}
    fd, path = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(file_bytes)
        tables = camelot.read_pdf(path, flavor=flavor, pages="all", **kwargs)
        by_page: dict[int, list[list]] = {}
        for t in tables:
            rows = by_page.setdefault(int(t.page), [])
            for row in t.df.values.tolist():
                rows.append([serialise_cell(c if c != "" else None)[0] for c in row])
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    pages_rows = [by_page.get(p, []) for p in range(1, n_pages + 1)]
    return _finish(name, pages_rows, len(tables), n_pages)


def _camelot_lattice(file_bytes: bytes) -> Candidate | None:
    return _camelot("camelot_lattice", "lattice", file_bytes)


def _pymupdf(file_bytes: bytes) -> Candidate | None:
    import pymupdf

    pages_rows: list[list[list]] = []
    n_tables = 0
    with _PYMUPDF_LOCK, pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
        n_pages = doc.page_count
        for page in doc:
            found = page.find_tables(strategy="lines").tables
            n_tables += len(found)
            pages_rows.append(
                [[serialise_cell(c)[0] if c is not None else None for c in row]
                 for t in found for row in t.extract()]
            )
    return _finish("pymupdf", pages_rows, n_tables, n_pages)


def _camelot_stream(file_bytes: bytes) -> Candidate | None:
    """Per-page stream extraction (the production helper flattens pages and swallows errors)."""
    return _camelot("camelot_stream", "stream", file_bytes)


def _mistral_cache(file_bytes: bytes, file_url: str, ocr_cache_dir: Path) -> Candidate | None:
    markdown = read_cached_ocr(file_url, ocr_cache_dir)
    if markdown is None:
        return None
    pages = markdown_to_pages(markdown)
    if not pages:
        return None
    # Markdown "pages" are OCR table chunks, not PDF pages or pdfplumber tables;
    # report like the live Mistral path: sheet "page 1", no multiple tables.
    return _finish("mistral_cache", pages, 1, 1)


# A request reference as the first thing on a line starts a new row.
_ROW_START = re.compile(
    r"^(To be assigned|FOI/\d{7}|FOI/Req/\d\d/\d+|FOI-\d+-\d{4}|FOI/\d{4}/\d+|AIE-\d+-\d+-\d{4}|FOI[-/ ]?\d{2,4}[-/]\d+"
    r"|FOI \d{4} ?[-–] ?\d{4}|\d\d-\s?\d{3,4}|\d\d/\d{3,4}|\d{4}[-/]\d{4}|\d{4}$|\d\d-$)(?=\s|$)")
_PAGE_NUMBER = re.compile(r"Page \d+ of \d+")
_TITLE_ZONE = 120
_MARGIN = 45  # running heads and page numbers sit within this of the page edge


def header_position(file_bytes: bytes, headers: list[str],
                    positions: list[float] | None = None) -> Candidate | None:
    """Read an unruled table by where its columns start.

    ``headers`` are the file's column headings, left to right. A word belongs to
    the last column starting at or before it; ``positions`` gives those starts
    when the headings are centred over their columns. A line that opens with a
    reference starts a row; other lines continue the row above. For files whose
    columns no table finder separates; used only when a file is configured for it.
    """
    import pdfplumber

    starts = [h.split()[0].lower() for h in headers]
    rows: list[list] = []
    xs: list[float] = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        n_pages = len(pdf.pages)
        pages = [(page, _lines(page)) for page in pdf.pages]
        running = _running_titles(pages)
        for page, lines in pages:
            found = [_heading_positions(line, starts) for line in lines]
            # Anything above a page's heading is a title, not part of a row.
            first = next((i for i, f in enumerate(found) if f), None)
            if first is not None:
                xs = list(positions or found[first])
                lines = lines[first + 1:]
                if not rows:
                    rows.append(list(headers))
            if not xs:
                continue
            body = [
                line for line in lines
                if _MARGIN <= line[0]["top"] <= page.height - _MARGIN
                and not _PAGE_NUMBER.fullmatch(_text_of(line))
                and not _heading_positions(line, starts)
                and not (line[0]["top"] < _TITLE_ZONE and _text_of(line) in running)
            ]
            for cells in _table_rows(body, xs, _row_rules(page)):
                start = _ROW_START.match(cells[0])
                # "23-" with its number on the next line is one reference.
                wrapped = len(rows) > 1 and rows[-1][0].endswith("-") and cells[0].isdigit()
                if start and not wrapped:
                    # Text of the next column can begin left of where it should.
                    rest = cells[0][start.end():].strip()
                    cells[0] = re.sub(r"(?<! )-\s+", "-", start.group(0))
                    cells[1] = f"{rest} {cells[1]}".strip()
                    rows.append(cells)
                elif len(rows) > 1:
                    if wrapped:
                        rows[-1][0], cells[0] = rows[-1][0] + cells[0], ""
                    rows[-1] = _join(rows[-1], cells)
    if len(rows) < 2:
        return None
    return _finish("header_position", [rows], 1, n_pages)


def _lines(page) -> list[list[dict]]:
    """The page's words as lines, top to bottom and left to right."""
    grouped: dict[int, list] = {}
    for word in page.extract_words():
        grouped.setdefault(round(word["top"] / 3), []).append(word)
    return [sorted(grouped[k], key=lambda w: w["x0"]) for k in sorted(grouped)]


def _text_of(line: list[dict]) -> str:
    return " ".join(w["text"] for w in line)


def _running_titles(pages: list) -> set[str]:
    """Lines repeated near the top of most pages: titles, not table text."""
    if len(pages) < 3:
        return set()
    seen = Counter(
        text for _, lines in pages
        for text in {_text_of(line) for line in lines if line[0]["top"] < _TITLE_ZONE})
    return {text for text, n in seen.items() if n > len(pages) / 2}


def _row_rules(page) -> list[float]:
    """Heights of the horizontal rules on a page, closest duplicates merged."""
    rules: list[float] = []
    for top in sorted(e["top"] for e in page.horizontal_edges if e["x1"] - e["x0"] > 100):
        if not rules or top - rules[-1] > 3:
            rules.append(top)
    return rules


def _join(above: list[str], below: list[str]) -> list[str]:
    return [f"{a} {b}".strip() for a, b in zip(above, below)]


def _table_rows(lines: list[list[dict]], xs: list[float], rules: list[float]) -> list[list[str]]:
    """The cells of each table row on a page.

    With ruled rows, the lines between two rules are one row wherever its
    reference sits. Text outside the outer rules is kept: a table split over
    pages often has no rule at the break. Without rules each line is returned
    on its own.
    """
    ruled = len(rules) > 1
    groups: list[tuple[int, list[str]]] = []
    for line in lines:
        cells = [""] * len(xs)
        for word in line:
            col = max([i for i, x in enumerate(xs) if word["x0"] >= x - 12] or [0])
            cells[col] = f"{cells[col]} {word['text']}".strip()
        band = bisect.bisect(rules, (line[0]["top"] + line[0]["bottom"]) / 2) if ruled else len(groups)
        # A second reference between the same rules means a rule is missing.
        if (groups and groups[-1][0] == band
                and not (_ROW_START.match(cells[0]) and _ROW_START.match(groups[-1][1][0]))):
            groups[-1] = (band, _join(groups[-1][1], cells))
        else:
            groups.append((band, cells))
    return [cells for _, cells in groups]


def _heading_positions(line: list[dict], starts: list[str]) -> list[float]:
    """Left edge of each heading when the line holds them all in order, else []."""
    xs: list[float] = []
    words = iter(line)
    for start in starts:
        word = next((w for w in words if w["text"].lower().startswith(start)), None)
        if word is None:
            return []
        xs.append(word["x0"])
    return xs


def extract_candidate(
    name: str, file_bytes: bytes, *, file_url: str, ocr_cache_dir: Path
) -> Candidate | None:
    """Run one named extractor. None when it finds no table; raises on failure."""
    if name == "pdfplumber":
        return _pdfplumber(name, file_bytes, _DEFAULT_PDF_TABLE_SETTINGS)
    if name == "camelot_lattice":
        return _camelot_lattice(file_bytes)
    if name == "pymupdf":
        return _pymupdf(file_bytes)
    if name == "camelot_stream":
        return _camelot_stream(file_bytes)
    if name == "mistral_cache":
        return _mistral_cache(file_bytes, file_url, ocr_cache_dir)
    raise ValueError(f"unknown candidate: {name!r}")
