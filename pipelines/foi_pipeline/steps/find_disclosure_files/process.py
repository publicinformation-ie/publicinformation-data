#!/usr/bin/env python3
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.disclosure_link_utils import FILE_EXTENSIONS, find_file_links
from lib.file_utils import append_error, read_json, write_json, write_status, IncrementalWriter
from lib.html_log_tables import (
    extract_page,
    listed_entry,
    load_pipeline_html_logs,
    page_cache_path,
    read_log_pages,
)
from lib.http_utils import fetch

STEP_NAME = "find_disclosure_files"
CANDIDATES_FILE = "html_candidates.json"


def _page_records(item, entry, responses, previous, cache_dir):
    """(records, errors, fetch_failed) for a listed body's log pages.

    ``previous`` maps a page URL to the record it had. A page read before is
    never dropped unless the list retires it: if it cannot be read, or is no
    longer linked, its record and saved copy stay as they were.
    """
    pages = read_log_pages(entry, fetch, responses)
    previous = {url: r for url, r in previous.items() if url not in entry.get("retired_pages", [])}
    records, errors = [], []

    def problem(error_type, message, url):
        errors.append((error_type, message, url))

    for index, page in enumerate(pages):
        if page.html is None:
            problem(type(page.error).__name__, str(page.error), page.url)
            if page.url in previous:
                records.append(previous[page.url])
            continue
        # A start page that only lists the year pages is not a log page
        if (index == 0 and entry.get("year_page_pattern") and page.url not in previous
                and not extract_page(page.html, entry).tables):
            continue
        path = page_cache_path(cache_dir, page.url)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".tmp")
        partial.write_bytes(page.html.encode("utf-8"))
        partial.replace(path)
        records.append({
            "public_body_id": item["public_body_id"], "name": item.get("name", ""),
            "disclosure_page_url": item["disclosure_page_url"],
            "file_url": page.url, "file_type": "html", "link_text": page.link_text,
        })
    read = {page.url for page in pages}
    start_failed = pages[0].html is None
    for url, record in sorted(previous.items()):
        if url not in read:
            records.append(record)
            if not start_failed:
                problem("HtmlLogPageMissing", "Log page is no longer linked; record kept", url)
    fetch_failed = any(page.html is None for page in pages)
    return sorted(records, key=lambda r: r["file_url"]), errors, fetch_failed


def _fetch_one(item, html_logs, previous, cache_dir):
    """Fetch disclosure files for one body.

    Returns (body_id, name, url, items, errors, candidate, retry). ``retry`` is
    True when a page could not be read. The body's ``previous`` records
    ({file URL: record}) that were then not read again are kept. ``candidate`` is
    None when the start page was not looked at, else the number of log tables
    on the page of a body that is not on the list.
    """
    body_id = item["public_body_id"]
    url = item["disclosure_page_url"]
    name = item.get("name", "")
    items, errors, responses, candidate, retry = [], [], {}, None, False
    failed_pages: list = []
    # Web page records are kept by _page_records, and only for listed bodies
    previous_pages = {u: r for u, r in previous.items() if r.get("file_type") == "html"}
    previous_files = {u: r for u, r in previous.items() if r.get("file_type") != "html"}
    try:
        ext = Path(urlparse(url).path).suffix.lower()
        if ext in FILE_EXTENSIONS:
            items = [{
                "public_body_id": body_id,
                "name": name,
                "disclosure_page_url": url,
                "file_url": url,
                "file_type": FILE_EXTENSIONS[ext],
                "link_text": "",
            }]
        else:
            responses[url] = fetch("GET", url, allow_redirects=True)
            status = responses[url].status_code
            if status != 200:
                raise RuntimeError(f"HTTP {status} for {url}")
            items = [
                {"public_body_id": body_id, "name": name, "disclosure_page_url": url, **f}
                for f in find_file_links(responses[url].text, url, failed_pages=failed_pages)
            ]
    except Exception as e:
        errors.append((type(e).__name__, str(e), url))

    entry = listed_entry(html_logs, body_id)
    start_failed = bool(errors)
    errors += [(type(e).__name__, str(e), page_url) for page_url, e in failed_pages]
    retry = bool(errors)
    try:
        if entry:
            records, page_errors, fetch_failed = _page_records(
                item, entry, responses, previous_pages, cache_dir)
            retry = retry or fetch_failed
            items += records
            # A page whose fetch error is already logged is not logged again
            errors += [e for e in page_errors if e[2] not in {failed[2] for failed in errors}]
        elif body_id not in html_logs and responses and not start_failed:
            candidate = extract_page(responses[url].text, {"identity": "content"}).tables
    except Exception as e:
        errors.append((type(e).__name__, str(e), url))
        if entry:
            items += list(previous_pages.values())
            retry = True
    if start_failed or failed_pages:
        read = {i["file_url"] for i in items}
        items += [r for file_url, r in sorted(previous_files.items()) if file_url not in read]
    return body_id, name, url, items, errors, candidate, retry


def _read_candidates(step_dir, html_logs):
    """{body id: candidate} from the last run, less any body since put on the list."""
    path = Path(step_dir) / CANDIDATES_FILE
    return {c["public_body_id"]: c for c in (read_json(path) if path.exists() else [])
            if c["public_body_id"] not in html_logs}


def _write_candidates(step_dir, candidates):
    """Unlisted start pages that hold a log table. Bodies not read this run are kept."""
    write_json(Path(step_dir) / CANDIDATES_FILE, [candidates[k] for k in sorted(candidates)])


def process(input_data, step_dir, writer, verbose=False, max_workers=10,
            html_logs=None, previous=(), cache_dir=None):
    """``previous`` is this step's last committed records, read before the writer evicts any."""
    errors_path = Path(step_dir) / "errors.json"
    html_logs = html_logs or {}
    cache_dir = cache_dir or Path(step_dir).parent / "verify_disclosure_files" / "cache"
    previous_by_body: dict = {}
    for record in previous:
        previous_by_body.setdefault(record["public_body_id"], {})[record["file_url"]] = record

    pending = [item for item in input_data["results"]
               if not writer.is_processed(item["public_body_id"])]
    # A listed body not read this run (a scoped run) keeps its errors
    unread = set(html_logs) - {item["public_body_id"] for item in pending}
    previous_errors = read_json(errors_path) if errors_path.exists() else []
    write_json(errors_path, [e for e in previous_errors
                             if e.get("context", {}).get("public_body_id") in unread])
    candidates = _read_candidates(step_dir, html_logs)
    _write_candidates(step_dir, candidates)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_fetch_one, item, html_logs,
                                   previous_by_body.get(item["public_body_id"], {}), cache_dir): item
                   for item in pending}
        for future in as_completed(futures):
            body_id, name, url, items, errors, candidate, retry = future.result()
            if retry:
                writer.keep_pending(body_id)
            for error_type, message, page_url in errors:
                context = {"url": url, "public_body_id": body_id, "name": name}
                if page_url != url:
                    context["page_url"] = page_url
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "error_type": error_type,
                    "error_message": message,
                    "context": context,
                })
            # Saved before append(): a resumed run does not read this body again.
            # Only a few bodies are candidates, so the file is rarely rewritten.
            if candidate is not None:
                before = candidates.pop(body_id, None)
                if candidate:
                    candidates[body_id] = {"public_body_id": body_id, "name": name, "url": url,
                                           "tables": candidate}
                if candidates.get(body_id) != before:
                    _write_candidates(step_dir, candidates)
            writer.append(items)
            if verbose:
                print(".", end="", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Find disclosure log files on disclosure pages")
    add_common_args(parser)
    parser.add_argument("--workers", type=int, default=10)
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
    if args.public_body is not None and not (
        input_data.get("results") or input_data.get("public_bodies")
    ):
        print(f"No input record for public_body_id={args.public_body}", file=sys.stderr)
        sys.exit(0)

    html_logs = load_pipeline_html_logs(step_dir.parent)
    previous = read_json(output_path).get("results", []) if output_path.exists() else []

    writer = IncrementalWriter(output_path, STEP_NAME, force=args.force,
                               override_path=override_path,
                               upstream_dirty_path=Path(args.input).parent / "dirty_ids.json",
                               target_public_body=args.public_body, input_path=args.input)

    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    process(input_data, step_dir, writer, verbose=args.verbose, max_workers=args.workers,
            html_logs=html_logs, previous=previous)
    count = writer.finalize()
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
