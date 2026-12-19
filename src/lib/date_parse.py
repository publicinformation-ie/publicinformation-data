"""The single deadline parser shared across the action pipelines.

`extract_actions` (plan target dates), `extract_action_status` (a report's
`SMP Deadline` column) and `resolve_action_identity` (a plan's fused
TIMELINE & OUTPUT cell) all parse deadlines. They must agree exactly:
`public-body-actions` publishes an original deadline and a reported deadline
side by side and invites consumers to subtract them, so two parsers that
disagreed on what `Q4 2024` means would manufacture slippage that never
happened. One module, one set of semantics.

Raw-plus-structured and fail-closed: the caller always keeps the raw text,
and structured fields are filled only when a pattern matches confidently.
There is no "best effort" branch — an unmatched cell returns None and the
caller logs a `DateParseError`. An entirely open-ended cell (`Ongoing`,
`Annual`) is a confident match with no date bounds, so it gets its own
precision rather than being treated as unparseable.
"""
import calendar
import re
from datetime import date

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

PRECISIONS = ("day", "month", "quarter", "year", "range", "annual", "ongoing")

OPEN_ENDED = frozenset({"annual", "ongoing"})

_DASH = r"[–—\-]"
_OPEN_ENDED_RE = re.compile(r"^(annual|ongoing)\b", re.IGNORECASE)
_QUARTER_RANGE_RE = re.compile(
    rf"^q([1-4])\s+(\d{{4}})\s*{_DASH}\s*q([1-4])\s+(\d{{4}})$", re.IGNORECASE)
# `Q 4 2024` (a space inside the quarter code) is the stated quarter, not a
# whole year; the space is optional so `Q4 2024` still matches.
_QUARTER_SINGLE_RE = re.compile(r"^q\s?([1-4])\s+(\d{4})$", re.IGNORECASE)
# `Q1 and Q3`, `Q2 and Q4 Annually`: a schedule of several quarters with no
# year. It is recurring, so it parses as an annual schedule: no date bounds.
_QUARTER_LIST_RE = re.compile(
    r"^q[1-4](?:\s*(?:,|and|&)\s*q[1-4])+(?:\s+annually)?$", re.IGNORECASE)
# `Q3 and Q4 2026`: two adjacent quarters in a stated year are one bounded
# delivery window (range), not a recurring schedule.
_ADJACENT_QUARTERS_YEAR_RE = re.compile(
    r"^q([1-4])\s*(?:and|&)\s*q([1-4])\s+(\d{4})$", re.IGNORECASE)
# `H1 2024` / `H2 2026`: a stated half-year is a bounded range.
_HALF_YEAR_RE = re.compile(r"^h([12])\s+(\d{4})$", re.IGNORECASE)
_QUARTER_SINGLE_YEAR_FIRST_RE = re.compile(r"^(\d{4})\s+q([1-4])$", re.IGNORECASE)
_YEAR_RANGE_RE = re.compile(rf"^(\d{{4}})\s*{_DASH}\s*(\d{{4}})$")
_YEAR_RE = re.compile(r"^(\d{4})$")
_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DAY_MONTH_YEAR_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$")
_MONTH_YEAR_RE = re.compile(r"^([A-Za-z]+)\s+(\d{4})$")


def _structured(precision, year=None, quarter=None, month=None, day=None,
                start=None, end=None) -> dict:
    return {"year": year, "quarter": quarter, "month": month, "day": day,
            "precision": precision, "start": start, "end": end}


def _quarter_bounds(year, quarter) -> tuple:
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    end_day = calendar.monthrange(year, end_month)[1]
    return (f"{year:04d}-{start_month:02d}-01",
            f"{year:04d}-{end_month:02d}-{end_day:02d}")


def _month_bounds(year, month) -> tuple:
    end_day = calendar.monthrange(year, month)[1]
    return (f"{year:04d}-{month:02d}-01",
            f"{year:04d}-{month:02d}-{end_day:02d}")


def parse_date(raw):
    """Parse a normalized deadline cell into structured fields, or None.

    Returns the full `year`/`quarter`/`month`/`day`/`precision`/`start`/`end`
    dict when a pattern matches confidently, else None (the caller keeps the
    raw text and logs a `DateParseError` — nothing is silently dropped). For
    `range` precision a single `year`/`quarter` is undefined, so those stay
    null and `start`/`end` carry the span. An entirely open-ended cell
    (`ongoing`, `annual`) gets that precision with every date field null; the
    digit guard keeps a milestone list such as
    `Annual: … 2022: …` from being mistaken for an open-ended span.
    """
    if not raw:
        return None
    text = " ".join(str(raw).split())

    open_ended = _OPEN_ENDED_RE.match(text)
    if open_ended and not re.search(r"\d", text):
        return _structured(open_ended.group(1).lower())

    if _QUARTER_LIST_RE.match(text):
        return _structured("annual")

    match = _HALF_YEAR_RE.match(text)
    if match:
        half, year = int(match[1]), int(match[2])
        start_month = 1 if half == 1 else 7
        end_month = 6 if half == 1 else 12
        start, end = _month_bounds(year, start_month)[0], _month_bounds(year, end_month)[1]
        return _structured("range", start=start, end=end)

    match = _ADJACENT_QUARTERS_YEAR_RE.match(text)
    if match:
        first, second, year = (int(match[i]) for i in range(1, 4))
        if second == first + 1:
            start, _ = _quarter_bounds(year, first)
            _, end = _quarter_bounds(year, second)
            return _structured("range", start=start, end=end)
        return None

    match = _QUARTER_RANGE_RE.match(text)
    if match:
        q1, y1, q2, y2 = (int(match[i]) for i in range(1, 5))
        start, _ = _quarter_bounds(y1, q1)
        _, end = _quarter_bounds(y2, q2)
        return _structured("range", start=start, end=end)

    match = _QUARTER_SINGLE_RE.match(text)
    if match:
        quarter, year = int(match[1]), int(match[2])
        start, end = _quarter_bounds(year, quarter)
        return _structured("quarter", year=year, quarter=quarter,
                           start=start, end=end)

    match = _QUARTER_SINGLE_YEAR_FIRST_RE.match(text)
    if match:
        year, quarter = int(match[1]), int(match[2])
        start, end = _quarter_bounds(year, quarter)
        return _structured("quarter", year=year, quarter=quarter,
                           start=start, end=end)

    match = _ISO_RE.match(text)
    if match:
        year, month, day = (int(match[i]) for i in range(1, 4))
        try:
            parsed = date(year, month, day)
        except ValueError:
            return None
        iso = parsed.isoformat()
        return _structured("day", year=year, month=month, day=day,
                           start=iso, end=iso)

    match = _DAY_MONTH_YEAR_RE.match(text)
    if match:
        day, name, year = int(match[1]), match[2].lower(), int(match[3])
        month = MONTHS.get(name)
        if month is None:
            return None
        try:
            parsed = date(year, month, day)
        except ValueError:
            return None
        iso = parsed.isoformat()
        return _structured("day", year=year, month=month, day=day,
                           start=iso, end=iso)

    match = _MONTH_YEAR_RE.match(text)
    if match:
        name, year = match[1].lower(), int(match[2])
        month = MONTHS.get(name)
        if month is None:
            return None
        start, end = _month_bounds(year, month)
        return _structured("month", year=year, month=month, start=start, end=end)

    match = _YEAR_RANGE_RE.match(text)
    if match:
        start_year, end_year = int(match[1]), int(match[2])
        return _structured("range", start=f"{start_year:04d}-01-01",
                           end=f"{end_year:04d}-12-31")

    match = _YEAR_RE.match(text)
    if match:
        year = int(match[1])
        return _structured("year", year=year, start=f"{year:04d}-01-01",
                           end=f"{year:04d}-12-31")

    return None


EMPTY_STRUCTURED = _structured(None)


def structured_fields(parsed) -> dict:
    """`parsed`, or a fresh all-null dict. Fresh, not the shared constant —
    callers merge it into a record and would otherwise alias one dict across
    every undated row."""
    return parsed if parsed is not None else dict(EMPTY_STRUCTURED)


def is_recurring(parsed) -> bool:
    """True when the parsed deadline is a repeating schedule (`Annual`,
    `Q1 and Q3`, `Q2 and Q4 Annually`). `Ongoing` is not a schedule."""
    return bool(parsed) and parsed.get("precision") == "annual"
