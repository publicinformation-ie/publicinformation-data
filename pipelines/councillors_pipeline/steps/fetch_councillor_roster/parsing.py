"""Pure parsers for contactyourtd.ie councillor pages.

No network access and no file I/O: each function takes page HTML (or text)
and returns plain data. Layout assumptions are narrow and deliberate — if
the site changes shape, `parse_index` fails loudly instead of returning an
empty roster.
"""
import csv
import html as html_lib
import io
import re
from datetime import date

from bs4 import BeautifulSoup

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
_LAST_UPDATE_RE = re.compile(
    r"Last update:\s*(\d{1,2})(?:st|nd|rd|th)\s+([A-Za-z]+),?\s+(\d{4})")
_COUNCIL_RE = re.compile(r'href="/councillors/council/([^"/]+)')
_COUNT_RE = re.compile(r"(\d+)\s+councillors")


class RosterLayoutChanged(Exception):
    """The index page yielded no council links; the site layout changed."""


def parse_index(html: str) -> list[str]:
    """Unique council slugs from the index, in page order."""
    slugs: list[str] = []
    seen: set[str] = set()
    for slug in _COUNCIL_RE.findall(html):
        if slug not in seen:
            seen.add(slug)
            slugs.append(slug)
    if not slugs:
        raise RosterLayoutChanged(
            "index page contains no /councillors/council/ links")
    return slugs


def parse_last_update(text: str) -> str | None:
    """`"Last update: 3rd September, 2026."` -> `"2026-09-03"`, else None.

    Only full month names are recognised; an abbreviated or unknown month
    form returns None rather than a guessed date.
    """
    m = _LAST_UPDATE_RE.search(text or "")
    if not m:
        return None
    month = _MONTHS.get(m.group(2).lower())
    if month is None:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    except ValueError:
        return None


def parse_council_page(html: str) -> dict:
    """`{"last_update": str | None, "leas": [{lea_slug, lea_name, count, kind}]}`.

    Council pages link both LEAs (`/district/lea/<slug>`) and municipal
    districts (`/district/municipal/<slug>`); both page types carry the
    same CSV + card layout. `kind` records which segment the slug came
    from so the fetch step can rebuild the URL.
    """
    soup = BeautifulSoup(html, "html.parser")
    leas = []
    seen: set[tuple[str, str]] = set()
    for a in soup.find_all(
            "a", href=re.compile(r"^/councillors/district/(lea|municipal)/")):
        href = str(a.get("href") or "")
        parts = [p for p in href.split("/") if p]
        kind = parts[-2] if len(parts) >= 2 else "lea"
        lea_slug = parts[-1] if parts else ""
        if not lea_slug or (kind, lea_slug) in seen:
            continue
        seen.add((kind, lea_slug))
        name_span = a.find("span", class_="text-xl")
        lea_name = name_span.get_text(" ", strip=True) if name_span else ""
        m = _COUNT_RE.search(a.get_text(" ", strip=True))
        leas.append({
            "lea_slug": lea_slug,
            "lea_name": lea_name,
            "count": int(m.group(1)) if m else 0,
            "kind": kind,
        })
    return {"last_update": parse_last_update(html), "leas": leas}


def parse_lea_page(html: str) -> dict:
    """`{"csv_rows": [{first_name, last_name}], "cards": [{name, party_code}]}`."""
    soup = BeautifulSoup(html, "html.parser")

    csv_rows: list[dict] = []
    textarea = soup.find("textarea", id="csvData")
    if textarea is not None:
        # bs4 does not decode entities inside <textarea>; do it explicitly.
        # The email column is deliberately discarded here.
        raw = html_lib.unescape(textarea.get_text())
        for row in csv.DictReader(io.StringIO(raw)):
            first = (row.get("first_name") or "").strip()
            last = (row.get("last_name") or "").strip()
            if first or last:
                csv_rows.append({"first_name": first, "last_name": last})

    cards: list[dict] = []
    for h2 in soup.find_all("h2", class_="text-gov-blue"):
        small = h2.find("small")
        if small is None or small.get_text(strip=True) != "Cllr.":
            continue
        small.decompose()
        name = re.sub(r"\s+", " ", h2.get_text(" ", strip=True)).strip()
        party_code = None
        badge = None
        # Scope the badge search to this card's container (the h2's parent
        # div holds the name and its party badge); searching the rest of
        # the document would steal the next councillor's badge when this
        # card has none.
        container = h2.parent
        candidates = (container.find_all("span") if container is not None
                      and getattr(container, "name", None) not in (None, "[document]")
                      else [])
        for cand in candidates:
            classes = cand.get("class") or []
            if "rounded-full" in classes and cand.find("span") is not None:
                badge = cand
                break
        if badge is not None:
            inner = badge.find("span")
            party_code = inner.get_text(strip=True) or None if inner else None
        cards.append({"name": name, "party_code": party_code})

    return {"csv_rows": csv_rows, "cards": cards}
