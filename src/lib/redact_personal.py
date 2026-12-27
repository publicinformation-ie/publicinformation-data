"""Remove cells that hold someone's PPS number or date of birth.

Bodies sometimes publish a request with the requester's own details left in. Such a
cell usually names the person and gives an address too, so all of it is removed,
not only the number.
"""

import csv
import io
import re
import sys

csv.field_size_limit(sys.maxsize)

PLACEHOLDER = "[personal details removed]"

_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
# In JSON source a newline is the two characters backslash-n.
_GAP = r"(?:\s|\\n)*"
_DATE = (rf"\d{{1,2}}(?:st|nd|rd|th)?{_GAP}(?:[/.-]{_GAP}\d{{1,2}}{_GAP}[/.-]|(?:of{_GAP})?{_MONTH},?)"
         rf"{_GAP}\d{{2,4}}")
# One loop over what may stand between a label and its value, so that long runs
# of spaces cannot make the match slow.
_LINK = r"(?:\s|\\n|[:=(.-]|is\b|was\b|of\b)*"
# The n of an escaped newline is not part of the word after it.
_START = r"(?:(?<=\\n)|\b)"
_BIRTH = re.compile(rf"{_START}(?:D\.?\s?O\.?\s?B\b|date{_GAP}of{_GAP}birth\b){_LINK}{_DATE}", re.IGNORECASE)
_PPS = re.compile(rf"{_START}PPS(?:N\b|{_GAP}(?:No\b|Number\b))?{_LINK}\d{{7}}\s?[A-W][A-IW]?\b", re.IGNORECASE)


_LABEL = re.compile(r"PPS|birth|D\.?\s?O\.?\s?B", re.IGNORECASE)


def redact_personal(text: str) -> str:
    """Return ``text``, or a placeholder when it holds a PPS number or date of birth."""
    return PLACEHOLDER if _BIRTH.search(text) or _PPS.search(text) else text


def _is_escaped(source: str, quote: int) -> bool:
    start = quote
    while start and source[start - 1] == "\\":
        start -= 1
    return (quote - start) % 2 == 1


def _edge_before(source: str, at: int, edges: str) -> int:
    while at > 0 and (source[at - 1] not in edges or _is_escaped(source, at - 1)):
        at -= 1
    return at


def _edge_after(source: str, at: int, edges: str) -> int:
    while at < len(source) and (source[at] not in edges or _is_escaped(source, at)):
        at += 1
    return at


def redact_personal_json(source: str, cell_edges: str = '"') -> str:
    """Apply :func:`redact_personal` to each string in JSON source, keeping its layout.

    ``cell_edges`` are the characters that end a cell: pass ``'"|'`` for cached OCR,
    where one string holds a whole document as Markdown tables.
    """
    if not _LABEL.search(source):
        return source
    out, done = [], 0
    for start, end in sorted(m.span() for p in (_BIRTH, _PPS) for m in p.finditer(source)):
        if start < done:
            continue  # inside a cell that is already removed
        out += [source[done:_edge_before(source, start, cell_edges)], PLACEHOLDER]
        done = _edge_after(source, end, cell_edges)
    return "".join(out) + source[done:]


def redact_personal_csv(source: str) -> str:
    """Apply :func:`redact_personal` to each CSV cell, keeping the rest of the file."""
    if not _LABEL.search(source):
        return source
    for row in csv.reader(io.StringIO(source, newline="")):
        for cell in row:
            if redact_personal(cell) != cell:
                quoted = '"' + cell.replace('"', '""') + '"'
                source = source.replace(quoted if quoted in source else cell, PLACEHOLDER)
    return source
