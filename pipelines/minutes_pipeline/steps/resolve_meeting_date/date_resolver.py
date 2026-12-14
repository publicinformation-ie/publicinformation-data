"""Pure meeting-date resolution for the resolve_meeting_date step.

Resolution order, fail-closed (never guess a year from the URL path):
  1. A deterministic ISO date already set by find_minutes_files.
  2. The LLM's stated_date, only if it parses to a full calendar day.
  3. A <day> <MonthName> from the document header, combined with either a
     year in that same header phrase or the year from the link text's
     "<MonthName> <YYYY>" — but only when the two month names agree.
  4. Otherwise unresolved: return an UnresolvedMeetingDate error when the
     document carried motions (real loss), or nothing when it did not.

A date from any of these is then checked, and held (not corrected) if it is in
the future (FutureMeetingDate) or its year appears in neither the link text nor
the file name (ContradictoryMeetingDate). Both must disagree because council
link texts are sometimes mislabelled; the link text alone decides when the file
name carries no year. The URL's upload folder is never read.

A date is also held (ConflictingMeetingDate) when the heading's own
"<weekday> <date>" is a real day and differs from it, or when the heading's
weekday is wrong for it but right for a date in the link text or file name.
Once checked by hand, the right date goes in override.json.
"""
import re
from datetime import date
from urllib.parse import unquote

from lib.date_parse import parse_date

_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")
_MONTH_ALT = "|".join(_MONTHS)
_MONTH_INDEX = {name: i + 1 for i, name in enumerate(_MONTHS)}

_LINK_YEAR_RE = re.compile(rf"\b({_MONTH_ALT})\s+((?:19|20)\d{{2}})\b", re.IGNORECASE)
_BODY_DAYMONTH_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_ALT})\b(?:\s+((?:19|20)\d{{2}}))?",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
_HEADER_LINES = 15


def _canon_month(raw: str) -> str:
    return raw[:1].upper() + raw[1:].lower()


def link_text_year_month(link_text):
    if not link_text:
        return None, None
    m = _LINK_YEAR_RE.search(link_text)
    if not m:
        return None, None
    return _canon_month(m.group(1)), int(m.group(2))


def body_header_daymonth(text):
    if not text:
        return None
    header = "\n".join(text.splitlines()[:_HEADER_LINES])
    found = {}                                   # (day, month) -> year | None
    for m in _BODY_DAYMONTH_RE.finditer(header):
        day = int(m.group(1))
        if not 1 <= day <= 31:
            continue
        month = _canon_month(m.group(2))
        year = int(m.group(3)) if m.group(3) else None
        key = (day, month)
        if key not in found or (found[key] is None and year is not None):
            found[key] = year
    if len(found) != 1:
        return None
    (day, month), year = next(iter(found.items()))
    return day, month, year


_HEADING_CHARS = 900
_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_WEEKDAY_DATE_RE = re.compile(
    rf"\b({'|'.join(_DAYS)})\W{{0,3}}(\d{{1,2}})\W{{0,2}}(?:st|nd|rd|th)?\W{{1,3}}({_MONTH_ALT})\W{{1,3}}((?:19|20)\d{{2}})\b",
    re.IGNORECASE)
_NAME_WORD_DATE_RE = re.compile(
    rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\W{{0,3}}({_MONTH_ALT})\W{{0,3}}((?:19|20)\d{{2}})(?!\d)", re.IGNORECASE)
_NAME_NUMBER_DATE_RE = re.compile(r"(?<!\d)(\d{2})([.\-/_ ]?)(\d{2})\2((?:19|20)\d{2})(?!\d)")


def _heading_weekday_date(text, resolved):
    """(weekday, date) of the first "Monday 11 May 2026" in the heading, or
    None. Once the heading has given the resolved date, a later one is
    another meeting's."""
    heading = " ".join((text or "")[:_HEADING_CHARS].split())
    m = _WEEKDAY_DATE_RE.search(heading)
    iso = _safe_iso(int(m.group(4)), _canon_month(m.group(3)), int(m.group(2))) if m else None
    if not iso:
        return None
    for d, month, y in _NAME_WORD_DATE_RE.findall(heading[:m.start()]):
        if _safe_iso(int(y), _canon_month(month), int(d)) == resolved.isoformat():
            return None
    return m.group(1).lower(), date.fromisoformat(iso)


def _named_dates(record):
    """Full dates written in the link text or the file name."""
    name = unquote((record.get("file_url") or "").rsplit("/", 1)[-1])
    found = []
    for source in (record.get("link_text") or "", name):
        found += [_safe_iso(int(y), _canon_month(m), int(d))
                  for d, m, y in _NAME_WORD_DATE_RE.findall(source)]
        found += [_safe_iso(int(y), _MONTHS[int(m) - 1], int(d))
                  for d, _, m, y in _NAME_NUMBER_DATE_RE.findall(source) if 1 <= int(m) <= 12]
    return {date.fromisoformat(iso) for iso in found if iso}


def _conflict(record, iso):
    """Why the heading casts doubt on a resolved date, or None."""
    resolved = date.fromisoformat(iso)
    heading = _heading_weekday_date(record.get("text"), resolved)
    if heading is None:
        return None
    weekday, written = heading
    real = _DAYS[written.weekday()] == weekday
    if real and written != resolved:
        return f"meeting date {iso} disagrees with the heading's {weekday} {written}"
    if not real and written == resolved:
        fits = sorted(d.isoformat() for d in _named_dates(record)
                      if d != resolved and _DAYS[d.weekday()] == weekday)
        if fits:
            return f"{iso} was not a {weekday}, but {fits[0]} in the link text or file name was"
    return None


def _safe_iso(year: int, month: str, day: int):
    try:
        return date(year, _MONTH_INDEX[month], day).isoformat()
    except (ValueError, KeyError):
        return None


def _is_full_day(raw):
    parsed = parse_date(raw) if raw else None
    if parsed and parsed.get("precision") == "day":
        return parsed["start"]
    return None


def _date_error(record, error_type, message):
    return {
        "error_type": error_type,
        "error_message": message,
        "context": {
            "public_body_id": record.get("public_body_id"),
            "file_url": record.get("file_url"),
        },
    }


def _implausible(record, iso, today):
    """(error_type, message) when a resolved date cannot be trusted, else None."""
    if date.fromisoformat(iso) > today:
        return "FutureMeetingDate", f"meeting date {iso} is in the future"
    conflict = _conflict(record, iso)
    if conflict:
        return "ConflictingMeetingDate", conflict
    year = iso[:4]
    link_years = _YEAR_RE.findall(record.get("link_text") or "")
    name = unquote((record.get("file_url") or "").rsplit("/", 1)[-1])
    name_years = _YEAR_RE.findall(name)
    if link_years and year not in link_years and year not in name_years:
        return "ContradictoryMeetingDate", (
            f"meeting date {iso} disagrees with link text year(s) {link_years} "
            f"and file name year(s) {name_years}")
    return None


def resolve(record, today=None):
    """(iso_date | None, error_dict | None). See module docstring."""
    iso, error = _resolve_stated(record)
    if iso is None:
        return None, error
    problem = _implausible(record, iso, today or date.today())
    if problem is None:
        return iso, None
    if not record.get("motions"):
        return None, None
    return None, _date_error(record, *problem)


def _resolve_stated(record):
    # 1. Deterministic upstream date.
    upstream = _is_full_day(record.get("meeting_date"))
    if upstream:
        return upstream, None

    # 2. LLM stated a full calendar date.
    stated = _is_full_day(record.get("stated_date"))
    if stated:
        return stated, None

    # 3. Merge header day+month with a corroborated year.
    header = body_header_daymonth(record.get("text"))
    link_month, link_year = link_text_year_month(record.get("link_text"))
    if header:
        day, body_month, body_year = header
        if body_year is not None:
            iso = _safe_iso(body_year, body_month, day)
            if iso:
                return iso, None
        if link_year is not None and link_month == body_month:
            iso = _safe_iso(link_year, body_month, day)
            if iso:
                return iso, None

    # 4. Unresolved.
    if record.get("motions"):
        return None, _date_error(record, "UnresolvedMeetingDate", (
            f"no full meeting date: header day/month {header!r}, "
            f"link-text {link_month} {link_year}, "
            f"llm stated_date {record.get('stated_date')!r}"))
    return None, None
