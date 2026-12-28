#!/usr/bin/env python3
"""Survey for FOI disclosure logs published as HTML tables. Report only.

``find_disclosure_files`` checks only the start page it already has. This looks
wider: from each disclosure page, links up to two clicks away on the same site,
18 pages per body at most. Bodies already in html_logs.json are left out. Plain
GETs, no paid calls, nothing written. A body listed in the report is a candidate
for a person to check before it is added to the list.

    uv run python scripts/find_html_logs.py
    uv run python scripts/find_html_logs.py --public-body 1643 --public-body 1238
    uv run python scripts/find_html_logs.py --saved DIR   # *.html files, no network
"""
import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from bs4 import BeautifulSoup  # noqa: E402

from lib.html_log_tables import (  # noqa: E402
    extract_page,
    load_pipeline_html_logs,
    normalise_page_url,
    page_text,
)
from lib.http_utils import fetch as http_fetch  # noqa: E402

STEPS = REPO / "pipelines" / "foi_pipeline" / "steps"
MAX_PAGES, MAX_CLICKS = 18, 2
_WORTH_FOLLOWING = re.compile(r"disclosure|foi|freedom.of.information|\b20\d\d\b", re.IGNORECASE)
_FILES = (".pdf", ".xlsx", ".xls", ".docx", ".doc", ".csv", ".ods", ".zip", ".jpg", ".png")


def _log_tables(html: str) -> tuple[int, int]:
    """(log tables, rows read from them) on one page."""
    result = extract_page(html, {"identity": "content"})
    return result.tables, len(result.rows)


def _links(html: str, page_url: str):
    for link in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = normalise_page_url(str(link["href"]), page_url)
        parsed = urlparse(url)
        if (parsed.scheme in ("http", "https") and parsed.netloc == urlparse(page_url).netloc
                and not parsed.path.lower().endswith(_FILES)
                and _WORTH_FOLLOWING.search(f"{url} {link.get_text(' ')}")):
            yield url


def _survey_body(body_id: int, name: str, start: str, fetch) -> list[dict]:
    queue = [(normalise_page_url(start, start), 0)]
    seen = {queue[0][0]}
    hits = []
    for url, clicks in queue:  # grows while it is read; never past MAX_PAGES
        try:
            html = page_text(fetch("GET", url, allow_redirects=True))
            tables, rows = _log_tables(html)
        except Exception as error:
            print(f"  {body_id} {url}: {type(error).__name__}: {error}", file=sys.stderr)
            continue
        if tables:
            hits.append({"public_body_id": body_id, "name": name, "url": url,
                         "tables": tables, "rows": rows})
        if clicks < MAX_CLICKS:
            for link in _links(html, url):
                if link not in seen and len(queue) < MAX_PAGES:
                    seen.add(link)
                    queue.append((link, clicks + 1))
    return hits


def survey(bodies, fetch=http_fetch, workers: int = 8) -> list[dict]:
    """``bodies`` is (public_body_id, name, start page URL)."""
    with ThreadPoolExecutor(max_workers=workers) as executor:
        found = executor.map(lambda body: _survey_body(*body, fetch), bodies)
        return [hit for hits in found for hit in hits]


def survey_saved(folder: Path) -> list[dict]:
    hits = []
    for path in sorted(Path(folder).glob("*.html")):
        tables, rows = _log_tables(path.read_text(encoding="utf-8", errors="replace"))
        if tables:
            hits.append({"page": path.name, "tables": tables, "rows": rows})
    return hits


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--public-body", type=int, action="append", help="only this body (repeatable)")
    parser.add_argument("--saved", type=Path, help="read *.html files in this folder instead")
    args = parser.parse_args(argv)

    if args.saved:
        hits = survey_saved(args.saved)
    else:
        pages = json.loads((STEPS / "find_disclosure_pages" / "output.json").read_text())["results"]
        listed = load_pipeline_html_logs(STEPS)
        hits = survey([
            (p["public_body_id"], p.get("name", ""), p["disclosure_page_url"]) for p in pages
            if (p["public_body_id"] in args.public_body if args.public_body
                else p["public_body_id"] not in listed)
        ])
    for hit in hits:
        print(json.dumps(hit, ensure_ascii=False))
    print(f"{len(hits)} page(s) with a log table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
