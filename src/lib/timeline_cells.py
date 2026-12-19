"""Shared narrow rules for quarter deadline cells.

`extract_actions` and `extract_annex_status` both see the CAP25 annex form
`Q3 2023 Delayed`: a single quarter whose cell carries the status annotation
`Delayed`. The rule lives here once so the two steps cannot drift; the raw
text is always kept by the caller, and the annotation word is only matched,
never used as a status value.
"""
import re

DASHES = frozenset({"-", "\u2013", "\u2014"})
STATUS_ANNOTATIONS = frozenset({"delayed"})

_DELAYED_QUARTER_RE = re.compile(
    r"^q\s?([1-4])\s+(\d{4})\s+delayed$", re.IGNORECASE)
_QUIET_QUARTER_DATE_RE = re.compile(
    r"^(?:q\s?[1-4]\s+\d{4})"
    r"(?:\s*[,;/]?\s*(?:q\s?[1-4]\s+\d{4}))*"
    r"\s*[,;]?"
    r"(?:\s+(?P<status>[A-Za-z]+))?$",
    re.IGNORECASE)


def parse_delayed_quarter(raw):
    """`(year, quarter)` for exactly `Q<n> <year> Delayed`, else None.

    Only that exact single-quarter form matches: extra words, a list of
    quarters, a bare status word or a range are all refused here.
    """
    if not raw:
        return None
    match = _DELAYED_QUARTER_RE.match(str(raw).strip())
    if match is None:
        return None
    return int(match.group(2)), int(match.group(1))


def is_quiet_date_cell(raw_date) -> bool:
    """True for a dash, or a quiet quarter cell `extract_actions` keeps raw.

    A quiet quarter cell is one or more `Qn YYYY` tokens separated only by
    whitespace or `, ; /` punctuation, with optional trailing `,`/`;` and an
    optional known status annotation (`Delayed`). Any other prose is logged.
    """
    cell = str(raw_date or "").strip()
    if cell in DASHES:
        return True
    if parse_delayed_quarter(cell) is not None:
        return True
    match = _QUIET_QUARTER_DATE_RE.match(cell)
    if match is None:
        return False
    status = match.group("status")
    return status is None or status.casefold() in STATUS_ANNOTATIONS
