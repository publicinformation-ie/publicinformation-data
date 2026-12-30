"""The period a disclosure log covers, read from its file name and link text.

Folder names are never read (``/uploads/2026/05/`` is an upload date). Anything
unclear gives None: a range, two periods, or a name and link text that disagree.
"""
import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse

# Column that transform adds when each sheet of a workbook is named after its year
LOG_PERIOD_HEADER = "__sheet_log_period"

_YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
_MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july",
                "august", "september", "october", "november", "december")
_MONTHS = {name: n for n, name in enumerate(_MONTH_NAMES, start=1)}
_MONTHS.update({name[:3]: n for n, name in enumerate(_MONTH_NAMES, start=1)})
_MONTHS["sept"] = 9
_MONTH = re.compile(r"(?<![a-z])(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")(?![a-z])")
_QUARTER = re.compile(r"(?<![a-z])(?:q|qtr|quarter) ?([1-4])(?!\d)")
_ORDINAL = re.compile(r"(?<![a-z\d])([1-4])(?:st|nd|rd|th)(?![a-z])")
# "Q1 and 2", "Q1 3", "2025 26"
_QUARTER_RANGE = re.compile(
    r"(?<![a-z])(?:q|qtr|quarters?) ?[1-4] ?(?:and|&|to)? ?(?:q|qtr|quarter)? ?(?<!\d)[1-4](?!\d)")
_SHORT_RANGE = re.compile(r"(?<!\d)20\d\d[ /]\d\d(?!\d)")
_OPEN_ENDED = re.compile(r"\b(from|since|onwards?|to date|present|current)\b")


def _sources(file_url: str, link_text: str | None) -> list[str]:
    name = PurePosixPath(unquote(urlparse(file_url).path)).name
    name = re.sub(r"\.[A-Za-z]{3,4}$", "", name)
    return [" ".join(re.sub(r"[_\-.+–—]", " ", s).lower().split())
            for s in (name, link_text or "")]


def years_named(file_url: str, link_text: str | None) -> set[int]:
    return {int(y) for s in _sources(file_url, link_text) for y in _YEAR.findall(s)}


def names_year(file_url: str, link_text: str | None, year: int) -> bool:
    """True when the only year in the file name and link text is ``year``."""
    return years_named(file_url, link_text) == {year}


def is_earlier_year(file_url: str, link_text: str | None, year: int) -> bool:
    """True when the name and link text place the log wholly before ``year``.
    A short range ("2025-26") or an open one ("from 2019") may reach it."""
    years = years_named(file_url, link_text)
    return bool(years) and max(years) < year and not any(
        _SHORT_RANGE.search(s) or _OPEN_ENDED.search(s) for s in _sources(file_url, link_text))


def parse_log_period(file_url: str, link_text: str | None) -> str | None:
    """``YYYY``, ``YYYY-Qn`` or ``YYYY-MM``, or None when unclear."""
    years = years_named(file_url, link_text)
    if len(years) != 1:
        return None
    periods = set()
    for source in _sources(file_url, link_text):
        if _QUARTER_RANGE.search(source) or _SHORT_RANGE.search(source):
            return None
        found = {f"Q{q}" for q in _QUARTER.findall(source)}
        if "quarter" in source:
            found |= {f"Q{q}" for q in _ORDINAL.findall(source)}
        found |= {f"{_MONTHS[m]:02d}" for m in _MONTH.findall(source)}
        if len(found) > 1:
            return None
        periods |= found
    if len(periods) > 1:
        return None
    year = str(years.pop())
    return f"{year}-{periods.pop()}" if periods else year
