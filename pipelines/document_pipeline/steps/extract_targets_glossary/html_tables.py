"""Small deterministic HTML table reader for targets and glossaries.

Reads the published section HTML (contract 3.x) without rewriting it. Cell
text keeps its printed wording; inline tags are concatenated as rendered and
`<br>` becomes a line break. The nearest preceding heading is recorded for
tables that have no `<caption>`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

_WS_RE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    return _WS_RE.sub(" ", str(text or "")).strip()


def normalize_cell_lines(lines: list[str]) -> str:
    return clean_text(" ".join(line.strip() for line in lines if line and line.strip()))


@dataclass
class Cell:
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return normalize_cell_lines(self.lines)


@dataclass
class Table:
    page: int
    caption: str
    heading: str
    ordinal: int
    rows: list[list[Cell]]
    row_pages: list[int]

    def row_texts(self) -> list[list[str]]:
        return [[cell.text for cell in row] for row in self.rows]


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[Table] = []
        self.blocks: list[dict] = []
        self._last_heading = ""
        self._heading_parts: list[str] | None = None
        self._table: dict | None = None
        self._caption_parts: list[str] | None = None
        self._row: list[Cell] | None = None
        self._row_page: int | None = None
        self._cell: Cell | None = None
        self._cell_parts: list[str] = []
        self._cell_colspan = 1
        self._cell_rowspan = 1
        self._col = 0
        self._rowspans: dict[int, int] = {}
        self._rowspans_start: dict[int, int] = {}
        self._figure_page: int | None = None
        self._figure: dict | None = None
        self._in_details = False
        self._detail_paragraph: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._heading_parts = []
        elif tag == "figure":
            self._figure_page = int(attrs.get("data-page") or 0)
            self._figure = {"kind": "details", "page": self._figure_page, "paragraphs": []}
        elif tag == "details" and self._figure is not None:
            self._in_details = True
        elif tag == "p" and self._in_details:
            self._detail_paragraph = []
        elif tag == "table":
            self._rowspans = {}
            self._rowspans_start = {}
            self._table = {
                "page": int(attrs.get("data-page") or 0),
                "caption": "",
                "heading": self._last_heading,
                "rows": [],
                "row_pages": [],
                "ordinal": len(self.tables) + 1,
            }
        elif self._table is not None:
            if tag == "caption":
                self._caption_parts = []
            elif tag == "tr":
                self._row = []
                self._col = 0
                self._rowspans_start = dict(self._rowspans)
                self._row_page = (int(attrs["data-page"]) if "data-page" in attrs
                                  and str(attrs["data-page"]).isdigit() else None)
            elif tag in {"td", "th"} and self._row is not None:
                while self._rowspans_start.get(self._col, 0) > 0:
                    self._row.append(Cell())
                    self._col += 1
                self._cell = Cell()
                self._cell_parts = []
                def _span(name):
                    raw = attrs.get(name)
                    try:
                        return max(1, int(str(raw))) if raw is not None else 1
                    except ValueError:
                        return 1
                self._cell_colspan = _span("colspan")
                self._cell_rowspan = _span("rowspan")
            elif tag == "br" and self._cell is not None:
                self._cell.lines.append("".join(self._cell_parts))
                self._cell_parts = []
            elif tag in {"p", "div", "li"} and self._cell is not None and self._cell_parts:
                self._cell.lines.append("".join(self._cell_parts))
                self._cell_parts = []

    def handle_endtag(self, tag):
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._heading_parts is not None:
            text = clean_text("".join(self._heading_parts))
            if text:
                self._last_heading = text
            self._heading_parts = None
        elif self._table is not None:
            if tag == "caption" and self._caption_parts is not None:
                self._table["caption"] = clean_text("".join(self._caption_parts))
                self._caption_parts = None
            elif tag in {"td", "th"} and self._cell is not None and self._row is not None:
                self._cell.lines.append("".join(self._cell_parts))
                self._cell_parts = []
                self._row.append(self._cell)
                if self._cell_rowspan > 1:
                    for offset in range(self._cell_colspan):
                        self._rowspans[self._col + offset] = self._cell_rowspan - 1
                for _offset in range(self._cell_colspan - 1):
                    self._row.append(Cell())
                self._col += self._cell_colspan
                self._cell = None
            elif tag == "tr" and self._row is not None:
                if self._rowspans_start:
                    max_active = max(self._rowspans_start)
                    while self._col <= max_active:
                        self._row.append(Cell())
                        self._col += 1
                for col in list(self._rowspans_start):
                    remaining = self._rowspans.get(col, 0) - 1
                    if remaining > 0:
                        self._rowspans[col] = remaining
                    else:
                        self._rowspans.pop(col, None)
                if any(c.text for c in self._row):
                    self._table["rows"].append(self._row)
                    self._table["row_pages"].append(
                        self._row_page if self._row_page is not None
                        else self._table["page"])
                self._row = None
                self._row_page = None
                self._rowspans_start = {}
            elif tag == "table":
                table = Table(
                    page=self._table["page"], caption=self._table["caption"],
                    heading=self._table["heading"],
                    ordinal=self._table["ordinal"],
                    rows=self._table["rows"],
                    row_pages=self._table["row_pages"],
                )
                self.tables.append(table)
                self.blocks.append({"kind": "table", "page": table.page, "table": table})
                self._table = None
        elif self._figure is not None:
            if tag == "p" and self._detail_paragraph is not None:
                text = clean_text("".join(self._detail_paragraph))
                if text:
                    self._figure["paragraphs"].append(text)
                self._detail_paragraph = None
            elif tag == "details":
                self._in_details = False
            elif tag == "figure":
                self.blocks.append(self._figure)
                self._figure = None
                self._figure_page = None

    def handle_data(self, data):
        if self._heading_parts is not None:
            self._heading_parts.append(data)
        if self._caption_parts is not None:
            self._caption_parts.append(data)
        if self._cell is not None:
            self._cell_parts.append(data)
        if self._detail_paragraph is not None:
            self._detail_paragraph.append(data)


def parse_tables(html: str) -> list[Table]:
    parser = _Parser()
    parser.feed(html or "")
    parser.close()
    return parser.tables


class _DetailsParser(HTMLParser):
    """Read `<figure data-page>` paragraphs inside `<details>`."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pages: list[dict] = []
        self._figure_page: int | None = None
        self._in_details = False
        self._paragraph: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "figure":
            self._figure_page = int(attrs.get("data-page") or 0)
        elif tag == "details" and self._figure_page is not None:
            self._in_details = True
        elif tag == "p" and self._in_details:
            self._paragraph = []

    def handle_endtag(self, tag):
        if tag == "p" and self._paragraph is not None:
            text = clean_text("".join(self._paragraph))
            if text:
                self.pages.append({"page": self._figure_page, "text": text})
            self._paragraph = None
        elif tag == "details":
            self._in_details = False
        elif tag == "figure":
            self._figure_page = None

    def handle_data(self, data):
        if self._paragraph is not None:
            self._paragraph.append(data)


def parse_details_paragraphs(html: str) -> list[dict]:
    parser = _DetailsParser()
    parser.feed(html or "")
    parser.close()
    return parser.pages


def parse_blocks(html: str) -> list[dict]:
    """Tables and `<figure><details>` blocks in source order."""
    parser = _Parser()
    parser.feed(html or "")
    parser.close()
    return parser.blocks
