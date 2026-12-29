#!/usr/bin/env python3
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from lib.apify_search import batch_search
from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import append_error, read_json, write_json, write_status, IncrementalWriter
from lib.http_utils import is_safe_url, validate_url_or_raise

STEP_NAME = "find_foi_pages_search"
FOI_URL_KEYWORDS = [
    "foi", "freedom-of-information", "freedom_of_information",
    "freedom-information", "access-to-information",
]
FOI_PAGE_BLOCKLIST = {
    "https://www.gov.ie/en/topics/freedom-of-information",
    "https://www.gov.ie/en/topics/freedom-of-information/",
}


def _site_url(context: dict) -> str | None:
    """The body's website from a find_foi_pages error, or None if the error
    does not identify it. `website_url` is the full URL; `url` is cut down to
    its host by the error writer (older errors have nothing else). On gov.ie
    the host alone does not say which pages are the body's."""
    url = context.get("website_url") or context.get("url") or ""
    if url.endswith("..."):  # truncated by the error writer
        return None
    if "://" not in url:
        url = f"https://{url}"
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if not is_safe_url(url):
        return None
    if _host(url) == "gov.ie" and not parsed.path.strip("/"):
        return None
    return url


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").removeprefix("www.")


def _on_own_site(link: str, website_url: str) -> bool:
    """True if link is on the body's host, ignoring "www.", or on a subdomain
    either way. gov.ie is shared, so there the body's path must match too."""
    site, found = _host(website_url), _host(link)
    if not site or not found:
        return False
    if site == "gov.ie":
        prefix = urlparse(website_url).path.rstrip("/")
        path = urlparse(link).path
        return found == site and (path == prefix or path.startswith(prefix + "/"))
    if found == "gov.ie":
        return False
    return found == site or found.endswith("." + site) or site.endswith("." + found)


def _build_query(website_url: str, name: str) -> str:
    domain = urlparse(website_url).netloc
    return f"site:{domain} {name} freedom of information"


def _pick_foi_url(results: list, website_url: str) -> tuple[str | None, list[str]]:
    """The first FOI-looking result on the body's own site, and the FOI-looking
    results passed over because they are not on it."""
    off_site = []
    for r in results:
        link = r.get("link", "")
        if not link:
            continue
        try:
            validate_url_or_raise(link, context="apify_result")
        except ValueError:
            continue
        if not any(kw in urlparse(link).path.lower() for kw in FOI_URL_KEYWORDS):
            continue
        if _on_own_site(link, website_url):
            return link, off_site
        off_site.append(link)
    return None, off_site


def _log(step_dir, error_type, message, context):
    append_error(step_dir, {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    })


def current_sites(bodies, validated) -> dict:
    """public_body_id -> the website the body has now: a hand-set one in
    validate_websites, else the body list's, else the validated one."""
    sites = {}
    for records in (validated, bodies, [r for r in validated if r.get("overridden")]):
        for r in records:
            if r.get("official_website_url"):
                sites[r["public_body_id"]] = r["official_website_url"]
    return sites


def _drop_off_site_results(step_dir, writer, sites):
    """Remove search results cached before results had to be on the body's own
    site. Their bodies are searched again if the crawl still finds nothing."""
    for r in list(writer.results):
        if r.get("source_method") != "apify" or r.get("overridden"):
            continue
        current = sites.get(r["public_body_id"])
        site = current or r.get("official_website_url") or ""
        if "://" not in site:
            site = f"https://{site}"
        if _on_own_site(r["foi_page_url"], site):
            if current:
                r["official_website_url"] = current
            continue
        writer.results.remove(r)
        writer.processed_keys.discard(r["public_body_id"])
        _log(step_dir, "OffHostResult",
             f"Cached search result is not on the body's own site: {r['foi_page_url']}",
             {"public_body_id": r["public_body_id"], "name": r.get("name", ""),
              "website_url": site, "foi_page_url": r["foi_page_url"]})


def process(input_data, step_dir, writer, crawl_errors=None, verbose=False,
            current_sites=None):
    if crawl_errors is None:
        crawl_errors = []

    errors_path = Path(step_dir) / "errors.json"
    write_json(errors_path, [])
    _drop_off_site_results(step_dir, writer, current_sites or {})

    for body in input_data.get("results", []):
        body_id = body["public_body_id"]
        if writer.is_processed(body_id):
            continue
        writer.append([body])

    query_map = {}
    for e in crawl_errors:
        ctx = e["context"]
        if writer.is_processed(ctx["public_body_id"]) or e.get("error_type") == "WebsiteMissing":
            continue  # no website: no domain to search
        url = _site_url(ctx)
        if url is None:
            _log(step_dir, "UnusableWebsiteUrl",
                 f"Cannot tell which site belongs to {ctx['name']}; not searched", ctx)
            continue
        query_map[_build_query(url, ctx["name"])] = (ctx, url)

    if not query_map:
        return

    search_results = batch_search(list(query_map.keys()))

    for query, (ctx, url) in query_map.items():
        body_id = ctx["public_body_id"]
        name = ctx["name"]

        foi_url, off_site = _pick_foi_url(search_results.get(query, []), url)

        if foi_url is None and off_site:
            _log(step_dir, "OffHostResult",
                 f"Search results for {name} are not on its own site ({url})",
                 {**ctx, "rejected_urls": off_site})
            continue
        if foi_url is None or foi_url in FOI_PAGE_BLOCKLIST:
            _log(step_dir, "FoiPageNotFound",
                 f"No FOI page found via Apify search for {name} ({url})", ctx)
            continue

        writer.append([{
            "public_body_id": body_id,
            "name": name,
            "official_website_url": url,
            "foi_page_url": foi_url,
            "source_method": "apify",
        }])


def main():
    parser = argparse.ArgumentParser(description="Search for FOI pages using Apify batch search")
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)
    override_path = step_dir / "override.json"

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)
    input_data = filter_by_public_body(input_data, args.public_body)

    errors_src = step_dir.parent / "find_foi_pages" / "errors.json"
    crawl_errors = read_json(errors_src) if errors_src.exists() else []
    if args.public_body is not None:
        crawl_errors = [
            e for e in crawl_errors
            if e.get("context", {}).get("public_body_id") == args.public_body
        ]

    writer = IncrementalWriter(
        output_path, STEP_NAME,
        force=args.force,
        override_path=override_path,
        target_public_body=args.public_body,
        input_path=args.input,
    )

    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    def read_records(step, key):
        path = step_dir.parent / step / "output.json"
        return read_json(path).get(key, []) if path.exists() else []

    sites = current_sites(
        read_records("find_public_bodies_subject_to_foi", "public_bodies"),
        read_records("validate_websites", "results"))

    process(input_data, step_dir, writer, crawl_errors=crawl_errors, verbose=args.verbose,
            current_sites=sites)
    count = writer.finalize()
    write_status(step_dir, count)
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
