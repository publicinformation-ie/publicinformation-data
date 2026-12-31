#!/usr/bin/env python3
"""Search Google (Apify, paid) for the SPC pages the crawl did not find.

Input: ``find_spc_pages/output.json``, whose records pass through unchanged.
Only councils the crawl failed on are searched. All searches that are not in
the cache go in one Actor run, after a budget check. A result is recorded only
if the page itself passes the same checks as in the crawl.
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import requests

from lib.apify_search import cached_search
from lib.cli_utils import add_common_args
from lib.file_utils import read_json
from lib.http_utils import fetch, is_safe_url
from lib.response_cache import ResponseCache

from steps.find_spc_minutes_files.discovery import error
from steps.find_spc_pages.discovery import (
    Findings,
    OffSite,
    PageUnreadable,
    is_document_url,
    load_page,
    make_record,
    on_own_site,
)
from steps.find_spc_pages.process import existing_results, write_outcome

STEP_NAME = "find_spc_pages_search"
MAX_RESULTS = 5
WORKERS = 8
# Crawl outcomes a search cannot settle: carried forward without paying.
NOT_SEARCHED = {"AmbiguousSpcPage", "MissingWebsiteUrl"}
# Crawl errors that do not mean the council is unresolved.
_NOTES = {"SpcLinkUnreadable"}

PIPELINE_DIR = Path(__file__).resolve().parents[2]
BODIES_PATH = (PIPELINE_DIR.parent / "minutes_pipeline" / "steps" / "find_local_authorities"
               / "output.json")
CACHE_DIR = PIPELINE_DIR / "cache" / "apify"


def build_query(website_url: str) -> str:
    host = (urlsplit(website_url).hostname or "").removeprefix("www.")
    return f'site:{host} "strategic policy committees"'


def confirm_results(body: dict, item: dict | None, crawl_error: dict,
                    fetcher=fetch, today=None) -> tuple[dict | None, list[dict]]:
    """Read one council's search results and return ``(record or None, errors)``."""
    site_url, name = body["official_website_url"], body["name"]
    context = {"public_body_id": body["public_body_id"], "name": name}
    eligible, off_host = [], []
    for result in (item or {}).get("organicResults") or []:
        url = result.get("url")
        if not is_safe_url(url) or is_document_url(url):
            continue
        (eligible if on_own_site(url, site_url) else off_host).append(url)

    findings, unreadable, pages_read = Findings(name, today), [], 0
    for url in eligible[:MAX_RESULTS]:
        try:
            findings.read(load_page(url, site_url, fetcher))
            pages_read += 1
        except OffSite:
            off_host.append(url)
        except PageUnreadable as exc:
            unreadable.append((url, str(exc)))

    found = findings.preferred()
    if found:
        page_type, pages = found
        if len(pages) == 1:
            return make_record(body, pages[0][0], page_type, pages[0][1], "apify"), []
        urls = [url for url, _heading in pages]
        return None, [error(STEP_NAME, "AmbiguousSpcPage",
                            f"{len(urls)} different {page_type} pages found: {', '.join(urls)}",
                            urls=urls, page_type=page_type, **context)]
    if unreadable:
        return None, [error(STEP_NAME, "SpcPageUnverified",
                            f"search found {url} but it could not be read ({reason}); "
                            "open it and add an override if it is right",
                            url=url, **context) for url, reason in unreadable]
    if off_host and not pages_read:
        return None, [error(STEP_NAME, "OffHostResult",
                            f"every search result is on another site: {', '.join(off_host)}",
                            urls=off_host, **context)]
    message = f"none of {pages_read} search result(s) is an SPC page"
    if findings.ended:
        message += "; rejected " + "; ".join(findings.ended)
    return None, [error(STEP_NAME, "SpcPageNotFound",
                        f"{message}. Crawl: {crawl_error['error_message']}",
                        checked_urls=eligible[:MAX_RESULTS], **context)]


def run(bodies: list[dict], crawl_records: list[dict], crawl_errors: list[dict],
        existing: list[dict] = (), search=None, fetcher=fetch,
        today=None) -> tuple[list[dict], list[dict], int]:
    """Return ``(records, errors, paid queries)`` for ``bodies``; never writes files."""
    crawled = {r["public_body_id"]: r for r in crawl_records}
    failed = {e["context"]["public_body_id"]: e for e in crawl_errors
              if e["error_type"] not in _NOTES}
    kept = {r["public_body_id"]: r for r in existing if r.get("source_method") == "apify"}

    records, errors, to_search = [], [], []
    for body in bodies:
        bid = body["public_body_id"]
        earlier = kept.get(bid)
        if bid in crawled:
            records.append(crawled[bid])
        elif bid not in failed:
            errors.append(error(STEP_NAME, "CrawlMissing",
                                f"{body['name']} has not been crawled; run find_spc_pages first",
                                public_body_id=bid, name=body["name"]))
        elif failed[bid]["error_type"] in NOT_SEARCHED:
            errors.append({**failed[bid], "step": STEP_NAME})
        elif earlier and earlier["official_website_url"] == body["official_website_url"]:
            records.append(earlier)
        else:
            to_search.append(body)

    paid = 0
    if to_search:
        search = search or (lambda qs: cached_search(qs, ResponseCache(CACHE_DIR)))
        items, paid = search([build_query(b["official_website_url"]) for b in to_search])
        with ThreadPoolExecutor(WORKERS) as pool:
            outcomes = pool.map(lambda b: confirm_results(
                b, items.get(build_query(b["official_website_url"])),
                failed[b["public_body_id"]], fetcher, today), to_search)
            for record, body_errors in outcomes:
                records.extend([record] if record else [])
                errors.extend(body_errors)
    return records, errors, paid


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_args(parser)
    args = parser.parse_args()
    step_dir, output_path = Path(__file__).parent, Path(args.output)

    all_bodies = read_json(BODIES_PATH)["results"]
    bodies = [b for b in all_bodies if args.public_body in (None, b["public_body_id"])]
    crawl_errors_path = Path(args.input).parent / "errors.json"
    keep = [] if args.force or args.public_body is not None else existing_results(output_path)
    try:
        records, errors, paid = run(bodies, read_json(args.input)["results"],
                                    read_json(crawl_errors_path), keep)
    except requests.RequestException as exc:
        # The message can hold the request URL, and Apify URLs carry the token.
        status = getattr(exc.response, "status_code", None)
        sys.exit(f"Fatal: Apify request failed: {type(exc).__name__} (HTTP status {status})")
    except RuntimeError as exc:  # no token, budget too low or a failed Actor run
        sys.exit(f"Fatal: {type(exc).__name__}: {exc}")
    write_outcome(STEP_NAME, step_dir, output_path, all_bodies, records, errors, args.public_body)
    print(f"{paid} paid search(es)")


if __name__ == "__main__":
    main()
