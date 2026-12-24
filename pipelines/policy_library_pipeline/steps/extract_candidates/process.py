#!/usr/bin/env python3
import argparse
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from domain_model import candidate_key, normalize_url

STEP_NAME = "extract_candidates"
_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
_DATE_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b")
_DOC_EXTENSIONS = (".pdf", ".doc", ".docx")
_FACET_SEGMENTS = {"year", "category", "categories", "tag", "tags",
                   "page", "author", "search"}
_NON_DOCUMENT_SLUG_PREFIXES = ("question-from-deputy-",)
_GENERIC_TITLES = {"download", "download pdf", "download file", "view",
                   "view pdf", "pdf", "read more", "read document", "more"}
_DOWNLOAD_SIZE_RE = re.compile(r"^download[\s\xa0]+[\d.,]+\s*(?:kb|mb)\b", re.I)
_ALT_TITLE_PREFIXES = (
    "front cover of report", "report cover", "cover of guidance document",
    "front cover of",
)


def _error(error_type, message, context):
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def _parse_listing_date(text: str):
    if not text:
        return None
    match = _DATE_RE.match(text.strip())
    if not match:
        return None
    day, month_name, year = match.groups()
    month = _MONTHS.get(month_name.lower())
    if month is None:
        return None
    try:
        return date(int(year), month, int(day)).isoformat()
    except ValueError:
        return None


def _is_document_link(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.netloc.lower()
    path = parts.path.lower()
    if path.endswith(_DOC_EXTENSIONS):
        return True
    # gov.ie publication item pages are listing documents; press releases,
    # navigation/filter links and pagination are not.
    segments = [s for s in parts.path.rstrip("/").split("/") if s]
    if "publications" not in segments:
        return False
    idx = segments.index("publications")
    if host == "www.gov.ie" or host.endswith(".gov.ie"):
        if idx + 1 >= len(segments):
            return False
        slug = segments[idx + 1].lower()
        if slug in _FACET_SEGMENTS or re.fullmatch(r"\d{4}", slug):
            return False
        return True
    # Other hosts: only an exact /publications/<slug> item page, never
    # facet/category/year/pagination routes or known non-document routes.
    if idx != len(segments) - 2:
        return False
    slug = segments[-1].lower()
    if slug in _FACET_SEGMENTS or re.fullmatch(r"\d{4}", slug):
        return False
    if re.fullmatch(r"p\d+", slug):
        return False
    if slug.startswith(_NON_DOCUMENT_SLUG_PREFIXES):
        return False
    return True


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _is_generic_title(text: str) -> bool:
    t = _collapse(text).lower()
    if not t:
        return True
    if t in _GENERIC_TITLES:
        return True
    if _DOWNLOAD_SIZE_RE.match(t):
        return True
    if t.startswith(("download ", "view ")):
        return True
    if t.startswith(_ALT_TITLE_PREFIXES):
        return True
    return False


def _card_ancestor(link):
    for node in link.parents:
        if node.name in ("main", "body", "html"):
            break
        if node.name in ("article", "li", "tr") or any(
                token in cls
                for cls in node.get("class") or []
                for token in ("card", "item", "publication")):
            return node
    return None


def _card_title(card, link, listing_url):
    """First non-generic title found inside the link's own card."""
    for heading in card.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        text = _collapse(heading.get_text(" ", strip=True))
        if not _is_generic_title(text):
            return text
    key_url = normalize_url(urljoin(listing_url, link["href"].strip()))
    for other in card.find_all("a", href=True):
        text = _collapse(other.get_text(" ", strip=True))
        if (not _is_generic_title(text) and normalize_url(
                urljoin(listing_url, other["href"].strip())) == key_url):
            return text
    for img in link.find_all("img") or card.find_all("img"):
        text = _collapse(img.get("alt") or "")
        if not _is_generic_title(text):
            return text
    return None


def _nearby_heading(link, allow_previous=True):
    """Heading lookup for links that are not inside a card."""
    node = link
    for _ in range(4):
        node = node.parent
        if node is None or getattr(node, "name", None) in ("main", "body", "html", None):
            break
        headings = node.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        if len(headings) == 1:
            return headings[0]
        if len(headings) > 1:
            break
    if allow_previous:
        return link.find_previous(["h2", "h3", "h4", "h5", "h6"])
    return None


def _link_title(link, listing_url):
    raw = _collapse(link.get_text(" ", strip=True))
    if raw and not _is_generic_title(raw):
        return raw
    card = _card_ancestor(link)
    if card is not None:
        card_title = _card_title(card, link, listing_url)
        if card_title:
            return card_title
    else:
        heading = _nearby_heading(
            link, allow_previous=not _DOWNLOAD_SIZE_RE.match(raw.lower()))
        if heading is not None:
            heading_text = _collapse(heading.get_text(" ", strip=True))
            if heading_text and not _is_generic_title(heading_text):
                return heading_text
    for attr in ("aria-label", "title"):
        value = link.get(attr)
        if value:
            attr_text = _collapse(str(value))
            if attr_text and not _is_generic_title(attr_text):
                return attr_text
    lower = raw.lower()
    if raw and lower not in _GENERIC_TITLES and not _DOWNLOAD_SIZE_RE.match(lower):
        return raw
    return None


def extract_from_html(html: str, source: dict, accessed_on: str) -> list:
    soup = BeautifulSoup(html, "html.parser")
    mains = soup.find_all("main")
    if mains:
        regions = mains
    else:
        articles = soup.find_all("article")
        if articles:
            regions = articles
        else:
            raise ValueError("no main/article listing region found")
    listing_url = source["listing_url"]
    seen_urls = set()

    def collect(from_regions):
        found = []
        for region in from_regions:
            for link in region.find_all("a", href=True):
                if link.find_parent(["header", "nav", "footer"]) is not None:
                    continue
                href = link["href"].strip()
                if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                    continue
                url = urljoin(listing_url, href)
                if urlsplit(url).scheme not in ("http", "https"):
                    continue
                if not _is_document_link(url):
                    continue
                title = _link_title(link, listing_url)
                if not title:
                    continue
                key_url = normalize_url(url)
                if key_url in seen_urls:
                    continue
                seen_urls.add(key_url)
                published_date = None
                card = link.find_parent("div", class_="gi-card")
                if card is not None:
                    subheading = card.select_one(".gi-card-subheading")
                    if subheading is not None:
                        published_date = _parse_listing_date(
                            subheading.get_text(" ", strip=True))
                found.append({
                    "candidate_id": candidate_key({"url": url}),
                    "source_kind": "listing",
                    "title_as_listed": title,
                    "url": url,
                    "publisher_name": source["public_body_name"],
                    "published_date": published_date,
                    "date_evidence": "listing" if published_date else "not_stated",
                    "lifecycle_stage": None,
                    "document_type": None,
                    "geographic_scope": None,
                    "origins": [{
                        "source_url": listing_url,
                        "accessed_on": accessed_on,
                        "note": None,
                    }],
                    "policy_title": None,
                    "reports_on_candidate": None,
                    "supersedes_candidate": None,
                    "eu_linkage_as_stated": None,
                    "domain_hint": source.get("domain_hint"),
                })
        return found

    candidates = collect(regions)
    if not candidates:
        body = soup.find("body")
        if body is not None:
            candidates = collect([body])
    return candidates


def extract_candidates(fetch_rows: list, seed_candidates: list, cache_root) -> tuple:
    cache_root = Path(cache_root)
    listing_candidates, errors = [], []
    for row in fetch_rows:
        if not row.get("fetch_ok"):
            continue
        source_id = row.get("source_id")
        cache_rel = row.get("cache_path")
        if not cache_rel:
            errors.append(_error(
                "CacheMissing",
                f"No cache_path recorded for source {source_id!r}",
                {"source_id": source_id, "listing_url": row.get("listing_url")},
            ))
            continue
        cache_file = cache_root / cache_rel
        try:
            html = cache_file.read_text(encoding="utf-8")
        except OSError as e:
            errors.append(_error(
                "CacheMissing",
                f"Could not read cached listing for source {source_id!r}: {e}",
                {"source_id": source_id, "listing_url": row.get("listing_url"),
                 "cache_path": cache_rel},
            ))
            continue
        try:
            found = extract_from_html(html, row, row.get("accessed_on") or date.today().isoformat())
        except Exception as e:
            errors.append(_error(
                "ListingParseFailed",
                f"Could not parse listing page for source {source_id!r}: {e}",
                {"source_id": source_id, "listing_url": row.get("listing_url"),
                 "cache_path": cache_rel, "error": str(e)},
            ))
            continue
        if not found:
            errors.append(_error(
                "NoCandidatesFound",
                f"Listing page for source {source_id!r} yielded no document-like links",
                {"source_id": source_id, "listing_url": row.get("listing_url"),
                 "cache_path": cache_rel},
            ))
        listing_candidates.extend(found)
    return listing_candidates + list(seed_candidates), errors


def main():
    parser = argparse.ArgumentParser(
        description="Extract policy/document candidates from cached listing pages"
    )
    add_common_args(parser)
    parser.add_argument("--cache-root", default=None,
                        help="Directory containing cache/<source>.html "
                             "(defaults to the fetch_listings step directory)")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    cache_root = Path(args.cache_root) if args.cache_root else pipeline_dir / "steps" / "fetch_listings"

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    fetch_rows = input_data.get("results", [])
    seed_candidates = input_data.get("seed_candidates", [])
    candidates, errors = extract_candidates(fetch_rows, seed_candidates, cache_root)
    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "results": candidates,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(candidates))
    print(f"Wrote {len(candidates)} candidates to {output_path} ({len(errors)} errors)")


if __name__ == "__main__":
    main()
