#!/usr/bin/env python3
"""Check every feed in the consultation-feeds register still loads.

Run by hand, never in CI: it makes live network requests to 26 council
sites. For each feed it reports whether the URL loads, whether the body
parses as RSS with a channel, and how many items it carries.

An empty feed is reported as EMPTY, not a failure: a council may genuinely
have nothing open (several did on 2026-12-12). Empty means "look at the
council's consultation page before trusting this address". FAIL means the
feed did not load or is not RSS and needs fixing in the register.

Exit code is 1 only if any feed FAILs.

Usage: uv run python scripts/check_consultation_feeds.py
"""
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from scripts.transform_consultation_feeds import load_register

USER_AGENT = "publicinformation.ie consultation-feeds check (feed health check)"


def check_feed(url, timeout=30):
    """Return (status, detail): status is 'ok', 'empty' or 'fail'."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            status_code = response.status
    except urllib.error.HTTPError as exc:
        return "fail", f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return "fail", f"{type(exc).__name__}: {exc}"
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        return "fail", f"not XML/RSS: {exc}"
    channel = root.find("channel") if root.tag == "rss" else None
    if channel is None:
        return "fail", f"not an RSS document (root element <{root.tag}>)"
    count = len(channel.findall("item"))
    if count == 0:
        return "empty", "0 items - check the council's page shows nothing open, too"
    return "ok", f"HTTP {status_code}, {count} item{'s' if count != 1 else ''}"


def main(argv=None):
    rows = load_register(REPO_ROOT / "reference/consultation-feeds/feeds.csv")
    failures = 0
    for row in rows:
        status, detail = check_feed(row["feed_url"])
        if status == "fail":
            failures += 1
        print(f"{status.upper():5} {row['public_body_slug']:38} {detail}  {row['feed_url']}")
    print(f"\n{len(rows)} feeds checked, {failures} failing")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
