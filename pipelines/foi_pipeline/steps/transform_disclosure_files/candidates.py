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
    without_hidden_copy,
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
        for page in map(without_hidden_copy, pdf.pages):
            tables = page.extract_tables(table_settings=settings_for_page(page, settings))
            n_tables += len(tables)
            pages_rows.append(
                [[serialise_cell(c)[0] for c in row] for table in tables for row in table]
            )
    return _finish(name, pages_rows, n_tables, n_pages)


_QUARTER_LABEL = re.compile(r"(?:Q[1-4]\s*)*")


def _pdfplumber_visible(file_bytes: bytes) -> Candidate | None:
    """pdfplumber without text too small to see.

    Some files carry a second copy of the text at a size near zero, which mixes
    into every cell. A leading column that holds only quarter labels is dropped:
    it is on the first page alone. Used only when a file is configured for it.
    """
    import pdfplumber

    pages_rows: list[list[list]] = []
    n_tables = 0
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        n_pages = len(pdf.pages)
        for page in pdf.pages:
            page = page.filter(lambda o: o.get("object_type") != "char" or o["size"] >= 1)
            tables = page.extract_tables(
                table_settings=settings_for_page(page, _DEFAULT_PDF_TABLE_SETTINGS))
            n_tables += len(tables)
            rows = []
            for table in tables:
                cells = [[serialise_cell(c)[0] for c in row] for row in table]
                # The heading above the labels is blank.
                first = [str(row[0] or "").strip() for row in cells]
                if any(first) and all(_QUARTER_LABEL.fullmatch(v) for v in first):
                    cells = [row[1:] for row in cells]
                rows += cells
            pages_rows.append(rows)
    return _finish("pdfplumber_visible", pages_rows, n_tables, n_pages)


class _PyMuPDFImageBackend:
    """Camelot lattice image backend rendering with pymupdf.

    Camelot's own backends need the ``ghostscript`` python package or the
    ``pdftopng`` binary, neither of which is a pipeline dependency.
    """

    def convert(self, pdf_path, png_path, resolution=300):
        import pymupdf

        with _PYMUPDF_LOCK, pymupdf.open(pdf_path) as doc:
            doc[0].get_pixmap(dpi=resolution).save(png_path)


def _camelot(name: str, flavor: str, file_bytes: bytes,
             columns: list[float] | None = None) -> Candidate | None:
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
    elif columns:
        kwargs = {"columns": [",".join(str(x) for x in columns)], "split_text": True}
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


def _only_text(row: list) -> str | None:
    cells = [str(c) for c in row if c not in (None, "")]
    return cells[0] if len(cells) == 1 else None


def drop_running_titles(pages_rows: list[list[list]]) -> list[list[list]]:
    """Drop one-cell rows printed on three or more pages (a page title drawn
    inside the table's borders) and blank rows, which would otherwise take in
    the text that continues from the page before."""
    seen = Counter(
        text for rows in pages_rows for text in {_only_text(row) for row in rows} if text)
    titles = {text for text, n in seen.items() if n >= 3}
    return [[row for row in rows
             if _only_text(row) not in titles and any(c not in (None, "") for c in row)]
            for rows in pages_rows]


def _pymupdf(file_bytes: bytes, name: str = "pymupdf") -> Candidate | None:
    """``pymupdf_without_titles`` also applies drop_running_titles; it is used
    only when a file is configured for it."""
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
    if name == "pymupdf_without_titles":
        pages_rows = drop_running_titles(pages_rows)
    return _finish(name, pages_rows, n_tables, n_pages)


def _camelot_stream(file_bytes: bytes) -> Candidate | None:
    """Per-page stream extraction (the production helper flattens pages and swallows errors)."""
    return _camelot("camelot_stream", "stream", file_bytes)


def camelot_stream_columns(file_bytes: bytes, columns: list[float]) -> Candidate | None:
    """camelot_stream told where the columns part, for a file configured with them."""
    return _camelot("camelot_stream", "stream", file_bytes, columns)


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
    r"|FOI \d{4} ?[-–] ?\d{4}|\d\d-\s?\d{3,4}|\d\d/\d{3,4}|\d{4}[-/]\d{4}|\d{4}$|\d\d-$|[A-Z]{2,5}/FOI/\d\d/\d\d\.?|[A-Z]{2,5}-FOI-\d{4}-\d{4})(?=\s|$)")
_PAGE_NUMBER = re.compile(r"Page \d+ of \d+")
_TITLE_ZONE = 120
_MARGIN = 45  # running heads and page numbers sit within this of the page edge


def header_position(file_bytes: bytes, headers: list[str],
                    positions: list[float] | None = None,
                    titles: list[str] | tuple = ()) -> Candidate | None:
    """Read an unruled table by where its columns start.

    ``headers`` are the file's column headings, left to right. A word belongs to
    the last column starting at or before it; ``positions`` gives those starts
    when the headings are centred over their columns. A line that opens with a
    reference starts a row; other lines continue the row above. For files whose
    columns no table finder separates; used only when a file is configured for it.
    ``titles`` lists page title lines that are not table text.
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
                and _text_of(line) not in titles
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


def _column_edges(rects: list[dict]) -> list[float]:
    """The borders of the four columns: each cell's fill or rule ends where the next starts."""
    edges = [min(r["x0"] for r in rects)]
    while len(edges) < 5:
        ends = Counter(round(r["x1"]) for r in rects
                       if abs(r["x0"] - edges[-1]) <= 1.5 and r["width"] > 15)
        if not ends:
            raise ValueError(f"shaded_rows: {len(edges) - 1} column(s) found, not 4")
        edges.append(ends.most_common(1)[0][0])
    return edges


def _cell_text(words: list[dict]) -> str:
    """Words in reading order; a superscript stays on the line it overlaps."""
    lines: list[list[dict]] = []
    for word in sorted(words, key=lambda w: -w["bottom"] + w["top"]):
        for line in lines:
            if min(word["bottom"], line[0]["bottom"]) - max(word["top"], line[0]["top"]) > 3:
                line.append(word)
                break
        else:
            lines.append([word])
    out = []
    for line in sorted(lines, key=lambda line: line[0]["top"]):
        line.sort(key=lambda w: w["x0"])
        text = line[0]["text"]
        for before, word in zip(line, line[1:]):
            text += ("" if word["x0"] - before["x1"] < 1 else " ") + word["text"]
        out.append(text)
    return " ".join(out)


def _below_heading(words: list[dict], heading: str) -> float:
    """Where the heading line ends; ``heading`` is its first words run together."""
    for word in words:
        line = sorted((w for w in words if abs(w["top"] - word["top"]) <= 3),
                      key=lambda w: w["x0"])
        if "".join(w["text"] for w in line).lower().startswith(heading):
            return word["top"] + 3
    raise ValueError("shaded_rows: no heading row on page 1")


def shaded_rows(file_bytes: bytes, headers: list[str], reference: str) -> Candidate:
    """Read a four-column log whose rows are bordered by cell shading or thin rules.

    Word also shades each line of text in a cell, inset from the cell's sides, so
    only boxes as wide as the description column mark a row border. A white row
    lies between two shaded ones. Each band between borders is one request with
    one ``reference``; only the first band of a page may lack it, as the rest of
    the request above. Anything else raises ValueError and the file gives no rows.
    """
    import pdfplumber

    rows: list[list] = [list(headers)]
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        n_pages = len(pdf.pages)
        edges = _column_edges([r for page in pdf.pages for r in page.rects])
        heading = "".join(headers[:2]).replace(" ", "").lower()
        for page in pdf.pages:
            borders = sorted(
                y for r in page.rects
                if abs(r["x0"] - edges[2]) <= 1.5 and abs(r["x1"] - edges[3]) <= 1.5
                for y in (r["top"], r["bottom"]))
            merged: list[float] = []
            for y in borders:
                if not merged or y - merged[-1] > 3:
                    merged.append(y)
            footer = [w for line in _lines(page)
                      if _PAGE_NUMBER.fullmatch(_text_of(line))
                      and line[0]["top"] > page.height - 90 for w in line]
            words = [w for w in page.extract_words()
                     if w["bottom"] > 65 and w not in footer]
            # The first row can be white, with no border under the heading
            if page.page_number == 1:
                below = _below_heading(words, heading)
                words = [w for w in words if w["top"] > below]
            bands: dict[int, list] = {}
            for word in words:
                middle = (word["top"] + word["bottom"]) / 2
                bands.setdefault(bisect.bisect(merged, middle), []).append(word)
            texts = [bands[k] for k in sorted(bands)]
            for index, band in enumerate(texts):
                cells: list[list] = [[], [], [], []]
                for word in band:
                    column = bisect.bisect(edges, (word["x0"] + word["x1"]) / 2) - 1
                    if not (0 <= column < 4 and word["x0"] >= edges[column] - 1.5
                            and word["x1"] <= edges[column + 1] + 1.5):
                        raise ValueError(
                            f"shaded_rows: page {page.page_number} has text outside the columns")
                    cells[column].append(word)
                values = [_cell_text(c) for c in cells]
                if re.fullmatch(reference, values[0]):
                    rows.append(values)
                elif not values[0] and index == 0 and len(rows) > 1:
                    rows[-1] = [f"{a} {b}".strip() for a, b in zip(rows[-1], values)]
                else:
                    raise ValueError(
                        f"shaded_rows: page {page.page_number}, band {index + 1} "
                        "is not one request")
    if len(rows) < 2:
        raise ValueError("shaded_rows: no request found")
    return Candidate("shaded_rows", rows, f"pages 1-{n_pages}", {}, False)


_CENTRE_SLACK = 4  # how far a cell's text may sit from its reference's line
_PAGE_OF = re.compile(r"(?:Page )?\d+ of \d+")


def _ligatures(text: str, spec: dict) -> str:
    """Put back the letters of glyphs the font does not map, as ``spec`` lists them.
    A glyph the list leaves out would silently lose letters, so it raises."""
    letters = spec.get("ligatures")
    if not letters:
        return text
    for glyph, value in letters.items():
        text = text.replace(f"(cid:{glyph})", value)
    if "(cid:" in text:
        raise ValueError("positioned_rows: a glyph that ligatures does not list")
    return text


def _column_borders(page, columns: int) -> list[float]:
    """Each column's left border on this page, from its upright rules."""
    edges: list[float] = []
    for x in sorted(e["x0"] for e in page.vertical_edges):
        if not edges or x - edges[-1] > 8:
            edges.append(x)
    if len(edges) != columns + 1:
        raise ValueError(f"positioned_rows: page {page.page_number} does not have "
                         f"the borders of {columns} columns")
    return edges[:-1]


def _centred_bands(page, body, chars_of, cells, reference, key_column):
    """The characters of each request on a page whose cells are vertically centred.

    Each request's lines are then centred on the line with its reference, rules
    or no rules. The page's lines are split into one run per reference on that
    footing. Unless exactly one split fits, ValueError is raised: a request that
    runs over the page, or a cell that is not centred, fails the file.
    """
    order = sorted(range(len(body)), key=lambda i: body[i]["top"])
    lines = [body[i] for i in order]
    keys = [n for n, i in enumerate(order) if reference.fullmatch(cells(chars_of[i])[key_column])]
    splits: dict = {}

    def split(start: int, key: int) -> list[list[int]]:
        """Up to two ways to share lines[start:] among keys[key:], as run ends."""
        if (start, key) not in splits:
            found: list[list[int]] = []
            if key == len(keys):
                found = [[]] if start == len(lines) else []
            elif start <= keys[key]:
                middle = (lines[keys[key]]["top"] + lines[keys[key]]["bottom"]) / 2
                limit = keys[key + 1] if key + 1 < len(keys) else len(lines)
                bottom = max(line["bottom"] for line in lines[start:keys[key] + 1])
                for end in range(keys[key] + 1, limit + 1):
                    bottom = max(bottom, lines[end - 1]["bottom"])
                    if abs((lines[start]["top"] + bottom) / 2 - middle) <= _CENTRE_SLACK:
                        found += [[end, *rest] for rest in split(end, key + 1)]
                    if len(found) > 1:
                        break
            splits[start, key] = found[:2]
        return splits[start, key]

    ways = split(0, 0)
    if len(ways) != 1:
        raise ValueError(f"positioned_rows: page {page.page_number}, lines are not one "
                         f"request each ({len(ways)} ways to share them)")
    bands, start = [], 0
    for end in ways[0]:
        bands.append([c for i in order[start:end] for c in chars_of[i]])
        start = end
    return bands


def _listed_bands(page, body, chars_of, starts: dict) -> list[list]:
    """The characters of each request, from the heights a person listed for it.

    ``starts`` gives, per page number, the top of each request's first line.
    Every line must fall under one of them and every height must have its line.
    """
    tops = starts.get(str(page.page_number), [])
    bands: list[list] = [[] for _ in tops]
    found = set()
    for line, chars in zip(body, chars_of):
        index = bisect.bisect(tops, line["top"] + 2) - 1
        if index < 0:
            raise ValueError(f"positioned_rows: page {page.page_number}, a line is in no request")
        if abs(line["top"] - tops[index]) <= 2:
            found.add(index)
        bands[index].extend(chars)
    if len(found) != len(tops):
        raise ValueError(f"positioned_rows: page {page.page_number}, no line starts "
                         "at a listed height")
    return bands


def _without_covering_spaces(chars: list[dict]) -> list[dict]:
    """Drop spaces drawn over a letter, which would cut its word in two."""
    letters: dict = {}
    for c in chars:
        if c["text"].strip():
            letters.setdefault(round(c["top"]), []).append(c)

    def covers(space: dict) -> bool:
        width = space["x1"] - space["x0"]
        return any(min(space["x1"], c["x1"]) - max(space["x0"], c["x0"]) > width / 2
                   for c in letters.get(round(space["top"]), []))

    return [c for c in chars if c["text"].strip() or not covers(c)]


def positioned_rows(file_bytes: bytes, spec: dict) -> Candidate:
    """Read a log whose columns are marked by position only, with no column borders.

    ``spec`` gives ``headers``, ``positions`` (the left edge of each column) and
    a ``reference`` pattern for the first column. ``rows`` is "rules" when a rule
    closes each row (the reference may sit on any line of it) or "references"
    when each request starts on the line that holds its reference, "centred" when
    every cell is vertically centred on the reference line (``reference_column``
    names its column), "starts" when ``starts`` lists, per page, the top of each
    request's first line, checked by a person. Characters
    are cut into columns one by one, so text touching the next column stays in
    its own. ``positions`` may be "borders", to take them from each page's upright
    rules; ``pages`` ([first, last]) leaves covers out. ``header_height`` covers a heading printed over several lines and
    ``footer`` is a pattern for footer lines. ``ligatures`` ({glyph number: letters})
    puts back glyphs the font leaves unmapped. Anything that is not one request
    raises ValueError and the file gives no rows.
    """
    import pdfplumber

    headers, positions = spec["headers"], spec["positions"]
    reference = re.compile(spec["reference"])
    footer = re.compile(spec["footer"]) if spec.get("footer") else _PAGE_OF
    by_rules = spec["rows"] == "rules"
    centred = spec["rows"] == "centred"
    key_column = spec.get("reference_column", 0)
    heading = headers[0].split()[0]
    rows: list[list] = [list(headers)]
    carried: list[dict] = []  # text of a request that ends on the next page

    by_borders = positions == "borders"

    def cells(chars: list[dict]) -> list[str]:
        columns: list[list] = [[] for _ in positions]
        for char in chars:
            middle = (char["x0"] + char["x1"]) / 2
            column = bisect.bisect(positions, middle + 2) - 1
            if column < 0:
                if char["text"].strip():
                    raise ValueError("positioned_rows: text outside the columns")
                continue
            columns[column].append(char)
        return [_ligatures(" ".join(pdfplumber.utils.extract_text(c).split()), spec)
                if c else "" for c in columns]

    def add(values: list[str], where: str) -> None:
        if not reference.fullmatch(values[key_column]):
            raise ValueError(f"positioned_rows: {where} is not one request")
        rows.append(values)

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        n_pages = len(pdf.pages)
        first, last = spec.get("pages", [1, n_pages])
        for page in pdf.pages[first - 1:last]:
            if by_borders:
                positions = _column_borders(page, len(headers))
            lines = page.extract_text_lines(return_chars=False)
            top = next((line["top"] for line in lines
                        if line["text"].startswith(heading)), None)
            body = [line for line in lines
                    if not footer.fullmatch(line["text"].strip())
                    and (top is None or line["top"] >= top + spec.get("header_height", 8))]
            # The page's own characters (a line's list leaves out its spaces),
            # each given to one line: lines can overlap in height
            chars_of: list[list] = [[] for _ in body]
            for char in _without_covering_spaces(page.chars):
                middle = (char["top"] + char["bottom"]) / 2
                inside = [i for i, line in enumerate(body)
                          if line["top"] <= middle <= line["bottom"]]
                if inside:
                    chars_of[min(inside, key=lambda i: abs(
                        body[i]["top"] + body[i]["bottom"] - 2 * middle))].append(char)
            if spec["rows"] == "starts":
                for number, chars in enumerate(_listed_bands(
                        page, body, chars_of, spec["starts"]), start=1):
                    add(cells(chars), f"page {page.page_number}, band {number}")
                continue
            if centred:
                for number, chars in enumerate(_centred_bands(
                        page, body, chars_of, cells, reference, key_column), start=1):
                    add(cells(chars), f"page {page.page_number}, band {number}")
                continue
            if not by_rules:
                for index, chars in enumerate(chars_of):
                    values = cells(chars)
                    if reference.fullmatch(values[0]):
                        rows.append(values)
                    elif values[0] or len(rows) == 1:
                        raise ValueError(
                            f"positioned_rows: page {page.page_number}, line {index + 1} "
                            "is not part of a request")
                    else:
                        rows[-1] = [f"{a} {b}".strip() for a, b in zip(rows[-1], values)]
                continue
            rules = _row_rules(page)
            bands: dict[int, list] = {}
            for line, chars in zip(body, chars_of):
                middle = (line["top"] + line["bottom"]) / 2
                bands.setdefault(bisect.bisect(rules, middle), []).extend(chars)
            keys = sorted(bands)
            for index, key in enumerate(keys):
                chars = bands[key]
                values = cells(chars)
                if not values[0] and index == len(keys) - 1 and page.page_number < last:
                    carried = chars
                    continue
                if carried:
                    values = [f"{a} {b}".strip() for a, b in zip(cells(carried), values)]
                    carried = []
                add(values, f"page {page.page_number}, band {index + 1}")
    if carried or len(rows) < 2:
        raise ValueError("positioned_rows: text left over or no request found")
    return Candidate("positioned_rows", rows, f"pages 1-{n_pages}", {}, False)

def extract_candidate(
    name: str, file_bytes: bytes, *, file_url: str, ocr_cache_dir: Path
) -> Candidate | None:
    """Run one named extractor. None when it finds no table; raises on failure."""
    if name == "pdfplumber":
        return _pdfplumber(name, file_bytes, _DEFAULT_PDF_TABLE_SETTINGS)
    if name == "pdfplumber_visible":
        return _pdfplumber_visible(file_bytes)
    if name == "camelot_lattice":
        return _camelot_lattice(file_bytes)
    if name in ("pymupdf", "pymupdf_without_titles"):
        return _pymupdf(file_bytes, name)
    if name == "camelot_stream":
        return _camelot_stream(file_bytes)
    if name == "mistral_cache":
        return _mistral_cache(file_bytes, file_url, ocr_cache_dir)
    raise ValueError(f"unknown candidate: {name!r}")


def labelled_blocks(file_bytes: bytes, spec: dict) -> Candidate:
    """Read a log printed as one block of "Label: value" lines per request.

    ``spec`` gives the ``labels`` in order (the last one heads the free text, the
    first one opens a block), the first and last of the ``pages`` holding the log,
    the ``end`` line that closes it and the ``footer`` line of each page. A block
    that does not have every label, in order, raises ValueError. A long value may
    run over onto the lines before the next label.
    """
    import pdfplumber

    labels, (first, last) = spec["labels"], spec["pages"]
    lines: list[str] = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for number, page in enumerate(pdf.pages[first - 1:last], start=first):
            text = [" ".join(line.split()) for line in (page.extract_text() or "").split("\n")]
            while text and text[-1] in (str(number), spec["footer"], ""):
                text.pop()
            lines += text
    if spec["end"] in lines:
        lines = lines[:lines.index(spec["end"])]

    opening = f"{labels[0]}:"
    # A year on its own above a block is a section heading
    lines = [line for i, line in enumerate(lines)
             if not (re.fullmatch(r"20\d\d", line)
                     and i + 1 < len(lines) and lines[i + 1].startswith(opening))]
    starts = [i for i, line in enumerate(lines) if line.startswith(opening)]
    if not starts:
        raise ValueError("labelled_blocks: no block found")

    rows: list[list] = [list(labels)]
    for start, end in zip(starts, starts[1:] + [len(lines)]):
        block = lines[start:end]
        # Each label's line; a long value runs on until the next label
        at = [0]
        for label in labels[1:]:
            found = next((i for i in range(at[-1] + 1, len(block))
                          if block[i].startswith(f"{label}:")), None)
            if found is None:
                raise ValueError(f"labelled_blocks: block {len(rows)} has no '{label}' line")
            at.append(found)
        values = [" ".join([block[i][len(label) + 1:], *block[i + 1:j]]).strip() or None
                  for label, i, j in zip(labels, at, at[1:])]
        rest = block[at[-1]:]
        text = "\n".join([rest[0][len(labels[-1]) + 1:].strip(), *rest[1:]]).strip()
        if not text:
            raise ValueError(f"labelled_blocks: block {len(rows)} has no text")
        rows.append([*values, text])
    return Candidate("labelled_blocks", rows, f"pages {first}-{last}", {}, False)
