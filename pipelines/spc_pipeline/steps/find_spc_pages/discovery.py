"""Decide whether a web page is where a council presents its SPCs.

Shared by the crawl step (``find_spc_pages``) and the search step
(``find_spc_pages_search``). A page is confirmed only by its own content, never
by the text or URL of a link to it.
"""
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

from lib.certs import requests_verify
from lib.http_utils import BROWSER_HEADERS, fetch, is_safe_url

SPC_LANDING = "spc_landing"
GENERAL_COMMITTEES = "general_committees"

# Applied to text already put through normalise().
_SPC = re.compile(r"\bstrategic policy (?:groups? and )?committees?\b|\bspcs?\b")
_TERM = re.compile(r"\b(20\d\d) (?:to )?(20\d\d|\d\d)\b")

# Words that do not change what a heading is about.
NEUTRAL_WORDS = {
    "a", "about", "and", "at", "for", "in", "of", "on", "our", "s", "the", "to", "your",
    "city", "council", "councils", "county",
    "home", "information", "overview", "support",
}
GENERAL_WORDS = NEUTRAL_WORDS | {
    "authority", "committee", "committees", "group", "groups", "local", "meetings", "policy",
}
# A section of a general page may cover only the SPCs' meetings or members.
SECTION_WORDS = NEUTRAL_WORDS | {"meetings", "members", "membership"}
# A list item with one of these words is a document or notice, not a committee.
_DOCUMENT_WORDS = {
    "agenda", "agendas", "docx", "download", "minutes", "notice", "pdf", "report",
    "reports", "scheme",
}
_LAYOUT_TAGS = ["nav", "header", "footer", "aside", "script", "style", "noscript", "template"]
_LAYOUT_ROLES = {"navigation", "banner", "contentinfo", "complementary", "menu", "menubar"}
_LAYOUT_CLASS = re.compile(
    r"(?:^|[-_ ])(?:menu|submenu|nav|navbar|navigation|sidebar|sidenav|breadcrumbs?|footer)"
    r"(?:$|[-_ ])", re.I)
_DOCUMENT_URL = re.compile(r"\.(?:pdf|docx?|xlsx?|pptx?|zip|jpe?g|png|gif|ics|mp4|csv)$", re.I)
_MAX_ITEM_LENGTH = 150


class PageUnreadable(Exception):
    """The page could not be fetched or is not an HTML page."""


class OffSite(PageUnreadable):
    """The page redirected to a host that is not the council's."""


@dataclass
class Page:
    url: str  # after redirects
    html: bytes | str


@dataclass
class Verdict:
    page_type: str | None
    heading: str
    reason: str = ""


def normalise(text: str) -> str:
    """Lower-case ASCII words separated by single spaces, without site names (``x.ie``)."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    text = re.sub(r"\b[\w-]+\.ie\b", " ", text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower().replace("&", " and ")).split())


def mentions_spc(text: str) -> bool:
    return bool(_SPC.search(normalise(text)))


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def on_own_site(url: str, site_url: str) -> bool:
    """True when ``url`` is on the council's host (ignoring www.) or a subdomain of it."""
    site, found = _host(site_url), _host(url)
    return bool(site) and (found == site or found.endswith("." + site))


def page_key(url: str) -> str:
    """Identity of a page: ignores the scheme, ``www.``, letter case, fragment and
    trailing slash. Some councils link one page with capitals and without."""
    parts = urlsplit(url)
    query = f"?{parts.query}" if parts.query else ""
    return f"{_host(url)}{unquote(parts.path).rstrip('/')}{query}".lower()


def is_document_url(url: str) -> bool:
    return bool(_DOCUMENT_URL.search(urlsplit(url).path))


def load_page(url: str, site_url: str, fetcher=fetch) -> Page:
    """Fetch one page with certificate checks on. Raises PageUnreadable."""
    try:
        response = fetcher("GET", url, headers=BROWSER_HEADERS, verify=requests_verify())
    except Exception as exc:  # network, TLS or a bot challenge, which is never bypassed
        raise PageUnreadable(f"{type(exc).__name__}: {exc}") from exc
    if response.status_code != 200:
        raise PageUnreadable(f"HTTP {response.status_code}")
    if not on_own_site(response.url, site_url):
        raise OffSite(f"redirected to another site: {response.url}")
    if "html" not in response.headers.get("Content-Type", "").lower():
        raise PageUnreadable("not an HTML page")
    return Page(response.url, response.content)


def _text(tag) -> str:
    return " ".join(tag.get_text(" ", strip=True).split())


def _title(soup) -> str:
    return _text(soup.title) if soup.title else ""


def _heading(soup) -> str:
    return next(filter(None, map(_text, soup.find_all("h1"))), "") or _title(soup)


def _leftover(text: str, council_name: str, neutral: set[str]) -> set[str]:
    """Words left once SPC words, the council's name and neutral words are removed."""
    words = set(_SPC.sub(" ", _TERM.sub(" ", normalise(text))).split())
    return words - set(normalise(council_name).split()) - neutral


def names_spcs_as_a_whole(text: str, council_name: str, neutral=NEUTRAL_WORDS) -> bool:
    return mentions_spc(text) and not _leftover(text, council_name, neutral)


def ended_term(text: str, today: date) -> str | None:
    """The term printed in ``text`` if its last year is over, such as "2019-2024"."""
    for start, end in _TERM.findall(normalise(text)):
        end_year = int(end) if len(end) == 4 else int(start[:2] + end)
        if int(start) < end_year < today.year:
            return f"{start}-{end_year}"
    return None


def _main_content(soup):
    """The page body without its navigation, header, footer and sidebars."""
    for tag in soup(_LAYOUT_TAGS):
        tag.decompose()
    for tag in soup.find_all(True):
        if tag.decomposed or tag.name in ("html", "body", "main", "article") or tag.find("h1"):
            continue
        names = [*(tag.get("class") or []), tag.get("id") or ""]
        if tag.get("role") in _LAYOUT_ROLES or any(_LAYOUT_CLASS.search(n) for n in names):
            tag.decompose()
    return soup.find("main") or soup.find(attrs={"role": "main"}) or soup.body or soup


def _is_section_heading(tag) -> bool:
    """h2 to h6, or the control that opens an accordion section."""
    return (re.fullmatch(r"h[2-6]|summary", tag.name) is not None
            or (tag.name == "button" and tag.has_attr("aria-expanded")))


def _has_spc_section(content, council_name: str) -> bool:
    for heading in content.find_all(_is_section_heading):
        if not names_spcs_as_a_whole(heading.get_text(" "), council_name, SECTION_WORDS):
            continue
        level = heading.name if heading.name.startswith("h") else "h6"
        inside = {id(node) for node in heading.descendants}
        for node in heading.next_elements:
            if id(node) in inside:
                continue
            name = getattr(node, "name", None)
            if name and (name <= level if re.fullmatch(r"h[1-6]", name)
                         else heading.name == name and _is_section_heading(node)):
                break
            if name is None and str(node).strip():
                return True
    return False


def _listed_spcs(content, council_name: str) -> set[frozenset]:
    """The different SPCs named in list items, table rows and links."""
    found = set()
    for item in content.find_all(["li", "tr", "a"]):
        text = item.get_text(" ", strip=True)
        if len(text) > _MAX_ITEM_LENGTH or not mentions_spc(text):
            continue
        name = frozenset(_leftover(text, council_name, NEUTRAL_WORDS))
        if name and not name & _DOCUMENT_WORDS:
            found.add(name)
    return found


def classify_page(html, council_name: str, today: date | None = None) -> Verdict:
    """Confirm a page as one of the two types, or say why it is neither."""
    soup = BeautifulSoup(html, "html.parser")
    heading, title = _heading(soup), _title(soup)
    content = _main_content(soup)
    is_landing = names_spcs_as_a_whole(heading, council_name)
    if not is_landing and names_spcs_as_a_whole(title, council_name):
        # Some sites put the section's name in the h1. The title alone could be a
        # template, so a heading in the content has to agree with it.
        own = next((text for text in map(_text, content.find_all(re.compile(r"^h[2-4]$")))
                    if names_spcs_as_a_whole(text, council_name)), None)
        if own:
            heading, is_landing = own, True
    is_general = (not is_landing and "committees" in normalise(heading).split()
                  and not _leftover(heading, council_name, GENERAL_WORDS))
    if not (is_landing or is_general):
        return Verdict(None, heading, "the heading does not name SPCs or committees as a whole")
    ended = ended_term(heading, today or date.today())
    if ended:
        return Verdict(None, heading, f"the heading is for a term that has ended ({ended})")
    if is_landing:
        return Verdict(SPC_LANDING, heading)
    if _has_spc_section(content, council_name) or len(_listed_spcs(content, council_name)) >= 2:
        return Verdict(GENERAL_COMMITTEES, heading)
    return Verdict(None, heading, "the committee page has no SPC section or list of SPCs")


def page_links(page: Page) -> list[tuple[str, str]]:
    """Every safe link on the page as ``(url, text)``, in page order."""
    links = {}
    for anchor in BeautifulSoup(page.html, "html.parser").find_all("a", href=True):
        try:
            url = urljoin(page.url, str(anchor["href"]).strip()).split("#")[0]
        except ValueError:
            continue
        if is_safe_url(url):
            links[(url, " ".join(anchor.get_text(" ", strip=True).split()))] = None
    return list(links)


class Findings:
    """The pages read for one council, and the outcome they support."""

    def __init__(self, council_name: str, today: date | None = None):
        self.council_name = council_name
        self.today = today
        self.confirmed: dict[str, dict[str, tuple[str, str]]] = {
            SPC_LANDING: {}, GENERAL_COMMITTEES: {}}
        self.ended: list[str] = []

    def read(self, page: Page) -> Verdict:
        verdict = classify_page(page.html, self.council_name, self.today)
        if verdict.page_type:
            self.confirmed[verdict.page_type].setdefault(
                page_key(page.url), (page.url, verdict.heading))
        elif "term that has ended" in verdict.reason:
            self.ended.append(f"{page.url}: {verdict.reason}")
        return verdict

    def preferred(self) -> tuple[str, list[tuple[str, str]]] | None:
        """The preferred page type found and its pages. More than one page is ambiguous."""
        for page_type in (SPC_LANDING, GENERAL_COMMITTEES):
            if self.confirmed[page_type]:
                return page_type, list(self.confirmed[page_type].values())
        return None


def make_record(body: dict, url: str, page_type: str, heading: str | None, method: str) -> dict:
    return {
        "public_body_id": body["public_body_id"],
        "name": body["name"],
        "official_website_url": body.get("official_website_url"),
        "spc_page_url": url,
        "page_type": page_type,
        "page_heading": heading,
        "source_method": method,
    }
