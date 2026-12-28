"""Reduce saved gov.ie pages to committed JSON that holds no personal data.

Officials' names, photos and biography links are read only to keep them out.
Anything that names an official is held back and counted, never written.
"""
import hashlib
import json
import re
import unicodedata
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

SITE = "https://www.gov.ie"
_HEADINGS = ("h2", "h3", "h4", "h5", "h6")
_MARKER = re.compile(r"^direct reports?(\s+to\s+.+?)?\s*:?$", re.IGNORECASE)
_END_HEADINGS = ("part of", "related pages")
_HONORIFIC = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Dr|Prof|Professor)\b\.?\s+[A-ZÁÉÍÓÚ]")
# Some posts show a job title or "Vacant" where the holder's name goes.
_NOT_A_NAME = re.compile(
    r"\b(?:vacant|officer|director|secretary|inspector|principal|assistant|counsell?or|adviser|advisor|"
    r"head|manager|chief|deputy|unit|division)\b", re.IGNORECASE)
_EMAIL = re.compile(r"\S+@\S+")
_SENTENCE_END = re.compile(r"(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bMrs\.)(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚ])")


class CaptureError(ValueError):
    """The saved page is not a usable gov.ie page."""


def _text(element):
    """Visible text, without the icon ligatures gov.ie puts inside headings."""
    parts = [
        s for s in element.find_all(string=True)
        if not s.find_parent(class_=["govie-icon", "material-symbols-outlined"])
    ]
    return " ".join("".join(parts).split())


def _source_updated(soup):
    for label in soup.find_all(string=re.compile("Last updated on")):
        time = label.parent.find("time")
        if time and time.get("datetime"):
            return time["datetime"][:10]
    raise CaptureError("no 'Last updated on' date")


def _official_names(soup):
    names = set()
    for element in soup.select('.bio-block-name, #holders li, a[href*="/biographies/"]'):
        names.add(_text(element))
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        member = data.get("member") if isinstance(data, dict) else None
        person = member.get("member") if isinstance(member, dict) else None
        if isinstance(person, dict) and person.get("name"):
            names.add(" ".join(person["name"].split()))
    cleaned = {_HONORIFIC.sub(lambda m: m.group(0)[-1], n).strip() for n in names}
    return {n for n in cleaned if len(n) >= 3 and not _NOT_A_NAME.search(n)}


def _has_word(text, word, flags=0):
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, flags) is not None


def _names_official(text, names, parts=False):
    if _HONORIFIC.search(text) or _EMAIL.search(text):
        return True
    if any(_has_word(text, n, re.IGNORECASE) for n in names):
        return True
    # In prose a first name or surname alone identifies someone.
    return parts and any(
        _has_word(text, p) for n in names for p in n.split() if len(p) >= 3
    )


def _fold(text):
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def _public_url(url, names):
    """The URL, or "" when its path spells out an official's name."""
    path = f"-{_fold(url)}-"
    named = any(f"-{_fold(n)}-" in path for n in names if "-" in _fold(n))
    return "" if named else url


def _envelope(html, url_key, url, soup, retrieved):
    return {
        url_key: url,
        "source_updated": _source_updated(soup),
        "retrieved": retrieved,
        "html_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
    }


def capture_department_page(html: str, page_url: str, retrieved: str) -> dict:
    """Headings, 'direct reports' markers and role links, in page order."""
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    if heading is None:
        raise CaptureError(f"no page heading: {page_url}")
    capture = _envelope(html, "page_url", page_url, soup, retrieved)
    names = _official_names(soup)
    blocks, held_back = [], []
    marker_seen = None  # the element already recorded, so its children are skipped

    for element in heading.find_all_next(True):
        if not isinstance(element, Tag):
            continue
        if element.name == "form":
            break
        classes = element.get("class") or []
        if "bio-block-container" in classes:
            role = element.select_one(".bio-block-role")
            posted = [(_text(a), _public_url(urljoin(SITE, str(a["href"])), names)) for a in role.find_all("a", href=True)] if role else []
            posted = [(title, url) for title, url in posted if title]
            if not posted:
                held_back.append({"reason": "no_role_title", "role_url": None})
            for title, url in posted:  # one holder can have several posts
                if _names_official(title, names):
                    held_back.append({"reason": "names_official", "role_url": url})
                else:
                    blocks.append({"kind": "role", "title": title, "role_url": url})
            continue
        if element.find_parent(class_="bio-block-container"):
            continue
        if element.name not in _HEADINGS + ("p", "strong", "b"):
            continue
        if marker_seen is not None and marker_seen in element.parents:
            continue
        text = _text(element)
        if _MARKER.match(text):
            marker_seen = element
            blocks.append({"kind": "direct_reports"})
        elif element.name in _HEADINGS and text:
            if text.lower() in _END_HEADINGS:
                break
            if _names_official(text, names):
                held_back.append({"reason": "names_official", "role_url": None})
            else:
                blocks.append({"kind": "heading", "level": int(element.name[1]), "text": text})

    if not any(b["kind"] == "role" for b in blocks):
        raise CaptureError(f"no role links: {page_url}")
    return {**capture, "blocks": blocks, "held_back": held_back}


def _term_flags(term):
    # Short names ("EPA", "Tusla") must not match ordinary words.
    return 0 if " " not in term and (term.isupper() or len(term) <= 5) else re.IGNORECASE


def capture_role_page(html: str, role_url: str, retrieved: str, terms: list[str]) -> dict:
    """The role title and only the sentences that mention one of ``terms``."""
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    if heading is None:
        raise CaptureError(f"no page heading: {role_url}")
    capture = _envelope(html, "role_url", role_url, soup, retrieved)
    names = _official_names(soup)
    title = _text(heading)
    sentences, held_back = [], []
    role_url = _public_url(role_url, names)
    if _names_official(title, names):
        title = ""
        held_back.append({"reason": "names_official"})

    for body in soup.select("main .rich-text"):
        for block in body.find_all(["p", "li"]):
            if block.name == "li" and block.find("p"):
                continue
            for sentence in _SENTENCE_END.split(_text(block)):
                if not any(_has_word(sentence, t, _term_flags(t)) for t in terms):
                    continue
                if _names_official(sentence, names, parts=True):
                    held_back.append({"reason": "names_official"})
                elif sentence not in sentences:
                    sentences.append(sentence)

    return {
        "role_url": role_url, "title": title,
        "source_updated": capture["source_updated"], "retrieved": retrieved,
        "html_sha256": capture["html_sha256"],
        "sentences": sentences, "held_back": held_back,
    }
