#!/usr/bin/env python3
import argparse
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import append_error, read_json, write_json, write_status, IncrementalWriter
from lib.http_utils import fetch, is_safe_url, validate_url_or_raise
from lib.step_journal import partial_path

STEP_NAME = "find_foi_pages"
FOI_KEYWORDS = ["foi", "freedom of information", "freedom-of-information", "freedom_of_information"]
FOI_URL_KEYWORDS = [
    "foi", "freedom-of-information", "freedom_of_information",
    "freedom-information", "access-to-information",
]
FOI_PAGE_BLOCKLIST = {
    "https://www.gov.ie/en/topics/freedom-of-information",
    "https://www.gov.ie/en/topics/freedom-of-information/",
}


def find_foi_link_on_page(html, base_url):
    soup = BeautifulSoup(html, "html.parser")
    
    # Check if current page IS a dedicated FOI page: body text contains FOI keywords
    # AND the URL path itself contains an FOI keyword (prevents about/general pages
    # that merely mention FOI from being mistaken for the FOI page).
    soup_no_links = BeautifulSoup(html, "html.parser")
    for a in soup_no_links.find_all("a"):
        a.decompose()
    page_text = soup_no_links.get_text().lower()
    page_path = urlparse(base_url).path.lower()
    if any(kw in page_text for kw in FOI_KEYWORDS) and any(kw in page_path for kw in FOI_URL_KEYWORDS):
        return base_url

    # Otherwise, try to find FOI links (Problem 1: filter non-http(s))
    for link in soup.find_all("a", href=True):
        href = link["href"]
        if href.startswith("#"):
            continue  # in-page anchor, not a navigable FOI page
        parsed = urlparse(href)

        if parsed.scheme and parsed.scheme not in ('http', 'https'):
            continue

        if "/ga/" in urlparse(urljoin(base_url, href)).path:
            continue
        href_lower = href.lower()
        text = link.get_text(strip=True).lower()
        if any(kw in href_lower or kw in text for kw in FOI_KEYWORDS):
            full_url = urljoin(base_url, href)
            if is_safe_url(full_url):
                return full_url
    
    return None


SECONDARY_CRAWL_KEYWORDS = ["contact", "about", "our-organisation", "organisation-information"]


def find_secondary_crawl_url(html, base_url):
    """Find a contact/about page URL from the homepage for secondary crawl."""
    soup = BeautifulSoup(html, "html.parser")
    for link in soup.find_all("a", href=True):
        href = link["href"].lower()
        if href.startswith("mailto:") or href.startswith("javascript:"):
            continue
        if any(kw in href for kw in SECONDARY_CRAWL_KEYWORDS):
            return urljoin(base_url, link["href"])
    return None



def process(input_data, step_dir, writer, verbose=False):
    errors_path = Path(step_dir) / "errors.json"
    write_json(errors_path, [])

    for body in input_data["results"]:
        body_id = body["public_body_id"]
        if writer.is_processed(body_id):
            continue
        if not body["is_reachable"]:
            url = body.get("official_website_url")
            name = body.get("name", "")
            append_error(step_dir, {
                "step": STEP_NAME,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error_type": "WebsiteUnreachable" if url else "WebsiteMissing",
                "error_message": (f"Website unreachable for {name} ({url})" if url
                                  else f"No website URL for {name}"),
                "context": {"url": url, "website_url": url, "public_body_id": body_id, "name": name},
            })
            writer.append([])
            continue
        url = body["official_website_url"]
        name = body.get("name", "")
        try:
            validate_url_or_raise(url, context=f"process_{body_id}")
            response = fetch("GET", url, allow_redirects=True)
            foi_url = find_foi_link_on_page(response.text, url)
            source_method = "crawl"

            if foi_url is None:
                secondary_url = find_secondary_crawl_url(response.text, url)
                if secondary_url:
                    try:
                        secondary_response = fetch("GET", secondary_url, allow_redirects=True)
                        foi_url = find_foi_link_on_page(secondary_response.text, secondary_url)
                    except Exception:
                        pass

            if foi_url is None:
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "error_type": "FoiPageNotFound",
                    "error_message": f"No FOI page found via crawl for {name} ({url})",
                    "context": {"url": url, "website_url": url, "public_body_id": body_id, "name": name},
                })
                writer.append([])
                continue

            validate_url_or_raise(foi_url, context=f"foi_url_{body_id}")

            if foi_url in FOI_PAGE_BLOCKLIST:
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "error_type": "BlocklistedFoiPageUrl",
                    "error_message": f"FOI page URL is blocklisted for {name}: {foi_url}",
                    "context": {"url": url, "website_url": url, "public_body_id": body_id, "name": name, "foi_page_url": foi_url},
                })
                writer.append([])
                continue

            writer.append([{
                "public_body_id": body_id,
                "name": name,
                "official_website_url": url,
                "foi_page_url": foi_url,
                "source_method": source_method,
            }])
        except Exception as e:
            append_error(step_dir, {
                "step": STEP_NAME,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error_type": type(e).__name__,
                "error_message": str(e),
                "context": {"url": url, "website_url": url, "public_body_id": body_id, "name": name},
            })
            writer.append([])
        if verbose:
            print(".", end="", flush=True)

    # Uniqueness pass: drop automated results that share foi_page_url with another record.
    # Override records (overridden=True) always win — conflicting automated results are dropped.
    url_counts = Counter(r["foi_page_url"] for r in writer.results)
    filtered = []
    for r in writer.results:
        if url_counts[r["foi_page_url"]] <= 1:
            filtered.append(r)
        elif r.get("overridden"):
            filtered.append(r)  # override always survives a URL collision
        else:
            append_error(step_dir, {
                "step": STEP_NAME,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error_type": "DuplicateFoiPageUrl",
                "error_message": f"foi_page_url appears for multiple bodies: {r['foi_page_url']}",
                "context": {
                    "url": r.get("official_website_url", ""),
                    "website_url": r.get("official_website_url", ""),
                    "public_body_id": r["public_body_id"],
                    "name": r.get("name", ""),
                    "foi_page_url": r["foi_page_url"],
                },
            })
    writer.results = filtered


def retry(input_path, output_path, step_dir):
    """Re-process bodies listed in errors.json and merge into existing output.json."""
    errors_path = Path(step_dir) / "errors.json"

    # The retry would replace output.json and errors.json under the unfinished run.
    if partial_path(output_path).exists():
        sys.exit(f"Error: {partial_path(output_path)} is from an interrupted run. "
                 f"Finish it, or run --force, before --retry.")

    if not errors_path.exists():
        print("No errors to retry")
        return

    errors = read_json(errors_path)
    if not errors:
        print("No errors to retry")
        return

    failed_ids = {e["context"]["public_body_id"] for e in errors}
    input_data = read_json(input_path)
    retry_input = {
        **input_data,
        "results": [r for r in input_data["results"] if r["public_body_id"] in failed_ids],
    }

    existing_results = [r for r in read_json(output_path)["results"] if not r.get("overridden")]

    # Process retry subset using a temporary writer
    tmp_output = output_path.with_suffix(".retry.tmp.json")
    retry_writer = None
    try:
        override_path = Path(step_dir) / "override.json"
        retry_writer = IncrementalWriter(tmp_output, STEP_NAME, force=True,
                                         override_path=override_path, input_path=None)
        process(retry_input, step_dir, retry_writer)
        new_results = retry_writer.results
    finally:
        if retry_writer is not None:
            retry_writer.discard()  # keeps its errors, drops its partial files
        if tmp_output.exists():
            tmp_output.unlink()

    # Merge and re-check uniqueness across combined set.
    # Override records survive URL collisions; automated duplicates are dropped.
    all_candidates = existing_results + new_results
    url_counts = Counter(r["foi_page_url"] for r in all_candidates)
    merged = []
    for r in all_candidates:
        if url_counts[r["foi_page_url"]] <= 1:
            merged.append(r)
        elif r.get("overridden"):
            merged.append(r)
        else:
            append_error(step_dir, {
                "step": STEP_NAME,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error_type": "DuplicateFoiPageUrl",
                "error_message": f"foi_page_url appears for multiple bodies: {r['foi_page_url']}",
                "context": {
                    "url": r.get("official_website_url", ""),
                    "website_url": r.get("official_website_url", ""),
                    "public_body_id": r["public_body_id"],
                    "name": r.get("name", ""),
                    "foi_page_url": r["foi_page_url"],
                },
            })

    output = {
        "metadata": {"step": STEP_NAME, "completed_at": datetime.now(timezone.utc).isoformat()},
        "results": merged,
    }
    write_json(output_path, output)
    write_status(step_dir, len(merged))
    print(f"Retry: merged {len(merged)} records to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Find FOI pages for public bodies")
    add_common_args(parser)
    parser.add_argument("--retry", action="store_true")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)
    override_path = step_dir / "override.json"

    if args.retry:
        retry(args.input, output_path, step_dir)
        sys.exit(0)

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)
    input_data = filter_by_public_body(input_data, args.public_body)
    if args.public_body is not None and not (
        input_data.get("results") or input_data.get("public_bodies")
    ):
        print(f"No input record for public_body_id={args.public_body}", file=sys.stderr)
        sys.exit(0)

    writer = IncrementalWriter(output_path, STEP_NAME, force=args.force,
                               override_path=override_path,
                               target_public_body=args.public_body, input_path=args.input)

    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    process(input_data, step_dir, writer, verbose=args.verbose)
    count = writer.finalize()
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
