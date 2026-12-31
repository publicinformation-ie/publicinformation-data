#!/usr/bin/env python3
"""Find each council's SPC page by crawling from its homepage. Makes no paid call.

Input: the local-authority list. Output: one record per council whose page was
confirmed. Every other council gets an error, and ``find_spc_pages_search``
takes it from there. Entries in ``override.json`` replace the crawl.
"""
import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlsplit

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import errors_outside_bodies, read_json, write_json, write_status
from lib.http_utils import fetch, is_safe_url

from steps.find_spc_minutes_files.discovery import error
from steps.find_spc_pages.discovery import (
    GENERAL_COMMITTEES,
    SPC_LANDING,
    Findings,
    PageUnreadable,
    is_document_url,
    load_page,
    make_record,
    mentions_spc,
    names_spcs_as_a_whole,
    normalise,
    on_own_site,
    page_key,
    page_links,
)

STEP_NAME = "find_spc_pages"
MAX_LEVEL = 3
MAX_PAGES = 30
# Large menus would otherwise use up the page limit before the crawl goes deeper.
MAX_GOVERNANCE_LINKS_PER_PAGE = 10
WORKERS = 8

_COMMITTEE = re.compile(r"\bcommittees?\b")
_GOVERNANCE = re.compile(
    r"\byour council\b|\belected\b|\bcouncillors?\b|\bmeetings\b|\bdemocracy\b|\bgovernance\b"
    r"|\babout (?:us|the council|council)\b|\bcouncil$")
_SKIPPED_PATH = re.compile(r"/(?:ga|ga-ie|gaeilge|news|latest-news|news-events)(?:/|$)", re.I)


class OverrideError(ValueError):
    """override.json has an entry that cannot be used."""


def link_priority(url: str, text: str, council_name: str) -> int | None:
    """0 and 1 for SPC links, 2 for committees, 3 for governance, None to skip."""
    path = unquote(urlsplit(url).path)
    if is_document_url(url) or _SKIPPED_PATH.search(path):
        return None
    if names_spcs_as_a_whole(text, council_name):
        return 0
    if mentions_spc(text) or mentions_spc(path):
        return 1
    # Only the last part of the path: every page under /your-council/ has that in its URL.
    last_part = normalise(path.rstrip("/").rsplit("/", 1)[-1])
    for priority, pattern in ((2, _COMMITTEE), (3, _GOVERNANCE)):
        if pattern.search(normalise(text)) or pattern.search(last_part):
            return priority
    return None


def _next_links(page, site_url: str, council_name: str) -> list[tuple[int, str]]:
    links, governance = [], 0
    for url, text in page_links(page):
        priority = link_priority(url, text, council_name)
        if priority is None or not on_own_site(url, site_url):
            continue
        if priority == 3:
            governance += 1
            if governance > MAX_GOVERNANCE_LINKS_PER_PAGE:
                continue
        links.append((priority, url))
    return links


def crawl_body(body: dict, fetcher=fetch, today=None) -> tuple[dict | None, list[dict]]:
    """Return ``(record or None, errors)`` for one council."""
    site_url, name = body.get("official_website_url") or "", body["name"]
    context = {"public_body_id": body["public_body_id"], "name": name}

    if not is_safe_url(site_url):
        return None, [error(STEP_NAME, "MissingWebsiteUrl",
                            f"no usable website address for {name}", **context)]

    findings = Findings(name, today)
    seen: set[str] = set()
    unreadable: list[str] = []
    fetched, limit_reached = 0, False
    level_links = [(0, site_url)]
    for level in range(MAX_LEVEL + 1):
        next_links: list[tuple[int, str]] = []
        for priority, url in sorted(level_links, key=lambda link: link[0]):
            if page_key(url) in seen:
                continue
            if fetched >= MAX_PAGES:
                limit_reached = True
                break
            seen.add(page_key(url))
            fetched += 1
            try:
                page = load_page(url, site_url, fetcher)
            except PageUnreadable as exc:
                if level == 0:
                    return None, [error(STEP_NAME, "HomepageFetchFailed",
                                        f"could not read {url}: {exc}", url=url, **context)]
                if priority <= 1:
                    unreadable.append(f"{url}: {exc}")
                continue
            seen.add(page_key(page.url))
            findings.read(page)
            next_links.extend(_next_links(page, site_url, name))
        if findings.confirmed[SPC_LANDING] or limit_reached:
            break
        level_links = next_links

    errors = []
    if unreadable:
        errors.append(error(STEP_NAME, "SpcLinkUnreadable",
                            "could not read these pages linked as SPC pages: "
                            + "; ".join(unreadable), **context))
    found = findings.preferred()
    if found:
        page_type, pages = found
        if len(pages) == 1:
            return make_record(body, pages[0][0], page_type, pages[0][1], "crawl"), errors
        urls = [url for url, _heading in pages]
        errors.append(error(STEP_NAME, "AmbiguousSpcPage",
                            f"{len(urls)} different {page_type} pages found: {', '.join(urls)}",
                            urls=urls, page_type=page_type, **context))
        return None, errors

    message = f"no SPC page confirmed after reading {fetched} page(s)"
    if limit_reached:
        message += f"; the limit of {MAX_PAGES} pages was reached"
    if findings.ended:
        message += "; rejected " + "; ".join(findings.ended)
    errors.append(error(STEP_NAME, "SpcPageNotFound", message, **context))
    return None, errors


def load_overrides(path: Path, bodies: dict[int, dict]) -> dict[int, dict]:
    """Validated override records by council. Raises OverrideError."""
    records: dict[int, dict] = {}
    for entry in read_json(path):
        bid = entry.get("public_body_id")
        where = f"override.json entry for public_body_id {bid}"
        if bid not in bodies:
            raise OverrideError(f"{where}: not a local authority")
        if bid in records:
            raise OverrideError(f"{where}: more than one entry")
        if entry.get("page_type") not in (SPC_LANDING, GENERAL_COMMITTEES):
            raise OverrideError(f"{where}: page_type must be spc_landing or general_committees")
        if entry.get("source_method") != "manual" or entry.get("overridden") is not True:
            raise OverrideError(f"{where}: needs source_method \"manual\" and overridden true")
        url, body = entry.get("spc_page_url"), bodies[bid]
        if not is_safe_url(url) or not on_own_site(url, body.get("official_website_url") or ""):
            raise OverrideError(f"{where}: spc_page_url is not on the council's own site")
        records[bid] = {**make_record(body, url, entry["page_type"],
                                      entry.get("page_heading"), "manual"), "overridden": True}
    return records


def run(bodies: list[dict], overrides: dict[int, dict], existing: list[dict] = (),
        fetcher=fetch, today=None) -> tuple[list[dict], list[dict]]:
    """Return ``(records, errors)`` for ``bodies``; never writes files.

    ``existing`` holds earlier crawl records to keep. One is kept only while the
    council's website address is unchanged.
    """
    kept = {r["public_body_id"]: r for r in existing if r.get("source_method") == "crawl"}

    def one(body):
        bid = body["public_body_id"]
        if bid in overrides:
            return overrides[bid], []
        record = kept.get(bid)
        if record and record["official_website_url"] == body.get("official_website_url"):
            return record, []
        return crawl_body(body, fetcher, today)

    with ThreadPoolExecutor(WORKERS) as pool:
        outcomes = list(pool.map(one, bodies))
    return ([record for record, _ in outcomes if record],
            [entry for _, errors in outcomes for entry in errors])


def write_outcome(step_name: str, step_dir: Path, output_path: Path, all_bodies: list[dict],
                  records: list[dict], errors: list[dict], public_body=None) -> None:
    """Write output.json and errors.json; a scoped run keeps every other council's entries."""
    errors_path = step_dir / "errors.json"
    if public_body is not None:
        errors = errors_outside_bodies(errors_path, {public_body}) + errors
        records = [r for r in existing_results(output_path)
                   if r["public_body_id"] != public_body] + records
    order = {body["public_body_id"]: i for i, body in enumerate(all_bodies)}
    records = sorted(records, key=lambda r: order.get(r["public_body_id"], len(order)))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Not append_error(): it cuts a URL down to its domain, and a person needs the page.
    write_json(errors_path, errors)
    write_json(output_path, {"metadata": {"step": step_name}, "results": records})
    write_status(step_dir, len(records))
    print(f"{step_name}: {len(records)} SPC page(s) recorded, {len(errors)} error(s)")


def existing_results(output_path: Path) -> list[dict]:
    return read_json(output_path)["results"] if output_path.exists() else []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_args(parser)
    args = parser.parse_args()
    step_dir, output_path = Path(__file__).parent, Path(args.output)

    data = read_json(args.input)
    all_bodies = data["results"]
    bodies = filter_by_public_body(data, args.public_body)["results"]
    try:
        overrides = load_overrides(step_dir / "override.json",
                                   {b["public_body_id"]: b for b in all_bodies})
    except OverrideError as exc:
        sys.exit(f"Fatal: {exc}")
    # A scoped run always reads its council again.
    keep = [] if args.force or args.public_body is not None else existing_results(output_path)
    records, errors = run(bodies, overrides, keep)
    write_outcome(STEP_NAME, step_dir, output_path, all_bodies, records, errors, args.public_body)


if __name__ == "__main__":
    main()
