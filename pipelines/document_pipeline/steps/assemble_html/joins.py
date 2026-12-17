"""Join tables split by a page break (design D1, D4, D6).

Runs on a section's ordered block list after the cut and before render. Two
tables on consecutive pages join when only furniture and converter `Footnote`
blocks stand between them, they have the same column count, and the second
either repeats the first's header row, starts with an empty-key (continuation)
row, or is keyed by the same identifier prefix. The repeated header rows (all
leading header rows of the first part) are dropped.
Each row from a later page carries its own `data-page`; footnotes between the
parts move after the joined table. Nothing else is touched.
"""
import re

from steps.assemble_html import repair

_TABLE_RE = re.compile(r"^\s*<table\b[^>]*>.*</table>\s*$", re.S | re.I)
_ROW_RE = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S | re.I)
_CELL_RE = re.compile(r"<(t[dh])\b([^>]*)>(.*?)</\1>", re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")


def _is_table(block: dict) -> bool:
    html = block.get("html") or ""
    return (block.get("type") == "Table" and bool(_TABLE_RE.match(html))
            and len(re.findall(r"<table\b", html, re.I)) == 1)


def _rows(html: str) -> list:
    return _ROW_RE.findall(html)


def _cells(row: str) -> list:
    """[(tag, attrs, inner)] for a row string."""
    return _CELL_RE.findall(row)


def _text(inner: str) -> str:
    return " ".join(_TAG_RE.sub(" ", inner).replace("&nbsp;", " ").split())


def _width(row: str) -> int:
    total = 0
    for _tag, attrs, _inner in _cells(row):
        m = re.search(r'colspan="?(\d+)', attrs)
        total += int(m.group(1)) if m else 1
    return total


def _row_key(row: str) -> str:
    """The non-empty cell texts in order. A header repeated on the next page may
    split its blank or spanned cells differently (the converter moves a span), so
    only the texts are compared; the caller checks the widths match."""
    return "|".join(t for t in (_text(inner).casefold() for _t, _a, inner in _cells(row)) if t)


def _first_cell(row: str) -> str:
    cells = _cells(row)
    return _text(cells[0][2]) if cells else ""


def _prefix(ident: str) -> str | None:
    ident = ident.strip()
    if repair.ACTION_ID_RE.match(ident):
        return re.sub(r"\s", "", ident).rsplit("/", 1)[0]
    return None


def _keyed_prefix(rows: list) -> str | None:
    firsts = [_first_cell(r) for r in rows]
    if not repair.is_keyed(firsts):
        return None
    prefixes = {_prefix(f) for f in firsts if f.strip()}
    prefixes.discard(None)
    return prefixes.pop() if len(prefixes) == 1 else None


def _all_th(row: str) -> bool:
    cells = _cells(row)
    return bool(cells) and all(t.lower() == "th" for t, _a, _i in cells)


def _blank_top_left_header(row: str) -> bool:
    return _all_th(row) and not _first_cell(row)


def _signal(a_rows: list, b_rows: list) -> str | None:
    """Which join signal holds, or None."""
    if not a_rows or not b_rows:
        return None
    if _width(a_rows[0]) != _width(b_rows[0]) or not _width(a_rows[0]):
        return None
    if _row_key(b_rows[0]) == _row_key(a_rows[0]) and _row_key(a_rows[0]).strip("|"):
        if _blank_top_left_header(b_rows[0]):
            # A multi-row header: every leading all-th row must repeat, or this
            # is a new table that merely shares its first header row.
            lead = 0
            while lead < len(b_rows) and _all_th(b_rows[lead]):
                lead += 1
            head = 0
            while head < len(a_rows) and _all_th(a_rows[head]):
                head += 1
            if _repeated_header_rows(a_rows, b_rows) < min(lead, head):
                return None
        return "repeated_header"
    # An all-`th` row is a new table's own header, not a continuation row.
    all_th = all(t.lower() == "th" for t, _a, _i in _cells(b_rows[0]))
    first = _first_cell(b_rows[0])
    if not all_th and not first and any(_text(i) for _t, _a, i in _cells(b_rows[0])[1:]):
        return "continuation"
    pa, pb = _keyed_prefix(a_rows[1:]), _keyed_prefix(b_rows)
    if pa and pa == pb:
        return "same_prefix"
    return None


def _repeated_header_rows(a_rows: list, b_rows: list) -> int:
    """How many leading rows of b repeat the header rows of a. A header spans
    the leading rows of a that hold a `<th>`; at least the first row repeats."""
    head = 0
    while head < len(a_rows) and re.search(r"<th\b", a_rows[head], re.I):
        head += 1
    n = 0
    for i in range(max(head, 1)):
        if i < len(b_rows) and i < len(a_rows) and _row_key(b_rows[i]) == _row_key(a_rows[i]):
            n += 1
        else:
            break
    return n


def _stamp_row(row: str, page: int) -> str:
    return re.sub(r"^<tr\b", f'<tr data-page="{page}"', row, count=1, flags=re.I)


def join_split_tables(blocks: list, on_event=None, on_dropped=None) -> list:
    """The block list with split tables joined. `on_event(kind, page, count)`
    reports `table_joined` / `footnote_moved` (page = the first part's page).
    `on_dropped(page, text)` gets the text of a dropped repeated header row, with
    the page it was printed on, so recall can credit it: the words are published
    once, on the first part's page."""
    out: list = []
    pending: list = []          # footnotes held between the current table and what follows
    last: dict | None = None    # index into `out` of the table being extended
    last_page = 0
    header_rows: list = []
    counted = 0
    for block in blocks:
        if block.get("furniture"):
            out.append(block)
            continue
        if last is not None and block.get("type") == "Footnote":
            pending.append(block)
            continue
        if last is not None and _is_table(block) and int(block["page"]) == last_page + 1:
            a = out[last]
            a_rows = header_rows
            b_rows = _rows(block["html"])
            signal = _signal(a_rows, b_rows)
            if signal:
                drop = _repeated_header_rows(a_rows, b_rows) if signal == "repeated_header" else 0
                if drop and on_dropped:
                    on_dropped(int(block["page"]), " ".join(_text(r) for r in b_rows[:drop]))
                add = "".join(_stamp_row(r, int(block["page"])) for r in b_rows[drop:])
                html = a["html"]
                cut = html.lower().rfind("</tbody>")
                if cut < 0:
                    cut = html.lower().rfind("</table>")
                out[last] = {**a, "html": html[:cut] + add + html[cut:]}
                last_page = int(block["page"])
                if on_event:
                    on_event("table_joined", int(a["page"]), 1)
                    if len(pending) > counted:
                        on_event("footnote_moved", int(a["page"]), len(pending) - counted)
                        counted = len(pending)
                continue
        # anything else ends the run: flush held footnotes after the table
        if pending:
            out.extend(pending)
            pending = []
            counted = 0
        if _is_table(block):
            out.append(block)
            last = len(out) - 1
            last_page = int(block["page"])
            header_rows = _rows(block["html"])
        else:
            out.append(block)
            last = None
    if pending:
        out.extend(pending)
    return out
