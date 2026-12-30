"""Value-kind classifier: what kind of value is a cell, regardless of column.

Used to check that a cell chosen for a role (reference, date, status, ...) is
not positively something else (e.g. a requester type in the reference column).
Unknown values are never foreign.
"""
import re
from typing import Literal, Optional

Kind = Literal["date", "reference", "status", "requester", "header"]

ROLE_KIND: dict[str, Kind] = {
    "foi_reference_id": "reference",
    "date_received": "date",
    "decision_date": "date",
    "decision_status": "status",
    "requester_type": "requester",
}

_FOREIGN_ORDER: tuple[Kind, ...] = ("date", "status", "requester", "reference", "header")
_REF_CHARS_RE = re.compile(r"[A-Za-z/\-]")
_PREFIXED_REF_RE = re.compile(r"^[A-Za-z]{2,6}[ /-]?\d+([ /-]+\d+)*$")
_NUMERIC_DATE_RE = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})$")
# Mirrors _DATE_PATTERNS[1] in pipelines/foi_pipeline/steps/
# extract_disclosures_normalize_rows/process.py (src/lib cannot import from
# pipelines/). A parity test keeps the two in sync.
_D_MON_YY_RE = re.compile(
    r'^(\d{1,2})-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[-\s]+(\d{2,4})$',
    re.IGNORECASE,
)
# "04-Apr": a day and month whose year the log leaves out.
_D_MON_RE = re.compile(
    r'^\d{1,2}-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)$', re.IGNORECASE)
# A date behind the word that says what happened then: "Sent 23/01/2023".
_LABELLED_DATE_RE = re.compile(r"^(?:sent|issued)\s+(?=\d)", re.IGNORECASE)
# "31st January 2024 Requesting ...": a written date opening a merged cell.
_LEADING_WRITTEN_DATE_RE = re.compile(
    r"^\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\b",
    re.IGNORECASE)
# "Jan-22", "17-June-24": shaped as a date in a column, whatever the normalizer
# can read from it.
_MONTH_NAME_DATE_RE = re.compile(
    r"^(\d{1,2}-)?(Jan(uary)?|Feb(ruary)?|Mar(ch)?|Apr(il)?|May|June?|July?|Aug(ust)?"
    r"|Sep(t(ember)?)?|Oct(ober)?|Nov(ember)?|Dec(ember)?)-\d{2}$", re.IGNORECASE)
# Hyphens some PDFs print instead of "-".
_HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-"})
# Two numbers around a spaced hyphen: "0266- 2026", "17 - 093". Not a date.
_SPACED_REF_RE = re.compile(r"^\d{2,4}(\s+-\s*|-\s+)\d{2,4}$")
_DIGITS_RE = re.compile(r"^\d+\.?$")
# A year and a running number: "18.1", "FOI 26.04".
_DOTTED_REF_RE = re.compile(r"^(?:[A-Za-z]{2,6}[ /-]?)?\d{2}\.\d{1,2}$")
_PUNCT = ".,;:"
# A label some logs print under each reference: "FOI-017-2023 Non-Personal".
_REF_LABEL_RE = re.compile(r"\s+non[- ]personal$", re.IGNORECASE)


def _text(cell) -> str:
    return "" if cell is None else str(cell)


def strip_value_punctuation(text: str) -> str:
    collapsed = " ".join(_text(text).split())
    return collapsed.strip(_PUNCT + " ").strip().casefold()


def _is_numeric_date(text: str) -> bool:
    # parse_date targets deadline phrases and does not read dd/mm/yyyy.
    m = _NUMERIC_DATE_RE.match(text)
    if not m:
        return False
    # Some logs print the month first (2/28/2019); the normalizer works out which.
    first, second = int(m.group(1)), int(m.group(2))
    return 1 <= min(first, second) <= 12 and 1 <= max(first, second) <= 31


def _is_date(text: str) -> bool:
    from lib.date_parse import parse_date

    def one(t: str) -> bool:
        if _is_numeric_date(t) or _D_MON_YY_RE.match(t):
            return True
        # "Ongoing" is a deadline to parse_date, but here it is an outcome.
        return (parse_date(t) or {}).get("precision") not in (None, "ongoing", "annual")

    text = _LABELLED_DATE_RE.sub("", text)
    if one(text) or _D_MON_RE.match(text) or _LEADING_WRITTEN_DATE_RE.match(text):
        return True
    tokens = text.split()
    return len(tokens) >= 2 and one(tokens[0])


def is_full_date(cell) -> bool:
    """True when the cell opens with a day, month and year."""
    from lib.date_parse import parse_date

    text = " ".join(_text(cell).split())
    return any(
        _is_numeric_date(t) or bool(_D_MON_YY_RE.match(t))
        or (parse_date(t) or {}).get("precision") == "day"
        for t in (text, *text.split()[:1]))


def _is_reference(text: str) -> bool:
    if (len(text.split()) == 1 and any(c.isdigit() for c in text)
            and _REF_CHARS_RE.search(text)):
        return True
    return bool(_PREFIXED_REF_RE.match(text) or _DOTTED_REF_RE.match(text))


def _kinds(cell) -> tuple[frozenset[Kind], bool]:
    """Return (kinds, bare_digits)."""
    from lib.column_map import canonicalize_header
    from lib.requester_type_map import canonicalize_requester_type
    from lib.status_map import canonicalize_status

    text = " ".join(_text(cell).translate(_HYPHENS).split())
    if not text:
        return frozenset(), False
    unlabelled = _REF_LABEL_RE.sub("", text)
    if unlabelled != text and _is_reference(unlabelled):
        return frozenset({"reference"}), False
    kinds: set[Kind] = set()
    month_name_date = bool(_MONTH_NAME_DATE_RE.match(text))
    if (month_name_date or _is_date(text)) and not _SPACED_REF_RE.match(text):
        kinds.add("date")
    if not month_name_date and (_is_reference(text) or _SPACED_REF_RE.match(text)):
        kinds.add("reference")
    if canonicalize_status(text) is not None:
        kinds.add("status")
    if canonicalize_requester_type(text) is not None:
        kinds.add("requester")
    if canonicalize_header(text) is not None:
        kinds.add("header")
    return frozenset(kinds), bool(_DIGITS_RE.match(text))


def cell_kinds(cell) -> frozenset[Kind]:
    """Every kind the cell positively is; empty when empty or unknown."""
    return _kinds(cell)[0]


def foreign_kind(cell, role: str) -> Optional[Kind]:
    """A kind the cell is that is not the role's own, else None."""
    # "Unknown" is how a log says it does not know who asked, not a decision.
    if role == "requester_type" and str(cell).strip().lower() == "unknown":
        return None
    kinds, bare_digits = _kinds(cell)
    own = ROLE_KIND[role]
    if own in kinds or (own == "reference" and bare_digits):
        return None
    for kind in _FOREIGN_ORDER:
        if kind in kinds:
            return kind
    return None
