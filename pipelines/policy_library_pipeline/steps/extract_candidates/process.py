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
    path = parts.path.lower()
    if path.endswith(_DOC_EXTENSIONS):
        return True
    # gov.ie publication item pages are listing documents; press releases,
    # navigation/filter links and pagination are not.
    segments = [s for s in parts.path.rstrip("/").split("/") if s]
    if "publications" in segments:
        idx = segments.index("publications")
        return idx + 1 < len(segments)
    return False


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
                href = link["href"].strip()
                if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                    continue
                url = urljoin(listing_url, href)
                if urlsplit(url).scheme not in ("http", "https"):
                    continue
                if not _is_document_link(url):
                    continue
                title = " ".join(link.get_text(" ", strip=True).split())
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
