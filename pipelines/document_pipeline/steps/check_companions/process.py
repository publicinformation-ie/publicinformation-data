#!/usr/bin/env python3
"""Step: check_companions — watches the landing page of every pending
companion document declared in documents.yml (`companions`), and tells a
maintainer when that page's set of document links changes.

A companion is a separate document that a source document refers to (for
example the CAP 2026/2027 Annex of Actions) and that its publisher may not
have released yet. This step never adds a document, never edits
documents.yml and never changes a companion's `status`: the registry is
curated, so a person adds the new entry when the companion appears.

For each `status: pending` companion it makes one polite GET of
`landing_url` (20-second timeout, a generic client name in the User-Agent,
no retries, no browser impersonation). The page is reduced to the sorted
set of absolute links that point to document files, and that set is hashed
(the fingerprint). Dates, banners and tracking markup therefore never raise
an alert. Outcomes:

- `unchanged`: the fingerprint matches the last successful check, or this is
  the first successful check (which stores the baseline);
- `changed`: the set of document links differs; `new_links` lists the added
  links, and a `CompanionLandingChanged` entry goes to errors.json;
- `unreachable`: HTTP 4xx/5xx, a timeout, a DNS failure or a bot challenge;
  the stored baseline is kept, and an informational `CompanionUnreachable`
  entry goes to errors.json.

`published` companions are not fetched. The step always exits 0.

State: the baseline is this step's own previous output.json. It is state,
not a cache, so `--force` does not reset it. A companion is keyed by
`(kind, landing_url)` within its document; editing the URL starts a new
baseline. The step reads documents.yml directly, so it lists itself in
`always_run`.
"""
import argparse
import hashlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

from documents import load_documents
from lib.cli_utils import add_doc_arg
from lib.file_utils import append_error, read_json, retained_errors, write_json, write_status
from lib.http_utils import fetch

STEP_NAME = "check_companions"
TIMEOUT_SECONDS = 20
# A plain client name: no browser string, so a publisher that refuses
# automated clients refuses us honestly and the check reports `unreachable`.
USER_AGENT = "PublicInformation-CompanionCheck/1.0"
DOCUMENT_EXTENSIONS = (".pdf", ".xlsx", ".xls", ".docx", ".zip")
# gov.ie serves every published file from here, sometimes with no extension.
ASSETS_DOCUMENT_PREFIX = "assets.gov.ie/static/documents/"


class _AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for name, value in attrs:
                if name == "href" and value:
                    self.hrefs.append(value.strip())


def _is_document_link(url: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return False
    if f"{parts.netloc}{parts.path}".lower().startswith(ASSETS_DOCUMENT_PREFIX):
        return True
    return parts.path.lower().endswith(DOCUMENT_EXTENSIONS)


def extract_document_links(html: str, base_url: str) -> list:
    """The sorted, de-duplicated absolute links in `html` that point to
    document files. Fragments are dropped; queries are kept, because they can
    name a different file."""
    parser = _AnchorParser()
    parser.feed(html)
    links = set()
    for href in parser.hrefs:
        url = urldefrag(urljoin(base_url, href)).url
        if _is_document_link(url):
            links.add(url)
    return sorted(links)


def fingerprint(links) -> str:
    """sha256 over the sorted set of links: the same set in any order gives
    the same fingerprint."""
    return hashlib.sha256("\n".join(sorted(set(links))).encode("utf-8")).hexdigest()


def fetch_page(url: str) -> str:
    """One GET of `url`; raises on any failure. The seam tests replace."""
    response = fetch("GET", url, headers={"User-Agent": USER_AGENT},
                     timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.text


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _prior_records(output_path: Path) -> dict:
    """doc_slug -> previous record from this step's own output.json."""
    try:
        results = read_json(output_path).get("results", [])
    except (OSError, ValueError):
        return {}
    return {r["doc_slug"]: r for r in results if isinstance(r, dict) and "doc_slug" in r}


def _check(doc_slug: str, companion: dict, prior: dict | None, now: str,
           fetch_page, step_dir: Path) -> dict:
    """Check one pending companion; return its state record."""
    prior = prior or {}
    state = {
        "kind": companion["kind"],
        "title": companion["title"],
        "landing_url": companion["landing_url"],
        "fingerprint": prior.get("fingerprint"),
        "links": list(prior.get("links") or []),
        "last_checked_at": now,
        "last_success_at": prior.get("last_success_at"),
        "check_outcome": None,
        "new_links": [],
    }
    try:
        html = fetch_page(companion["landing_url"])
    except Exception as e:
        state["check_outcome"] = "unreachable"
        append_error(step_dir, {
            "step": STEP_NAME,
            "timestamp": now,
            "error_type": "CompanionUnreachable",
            "error_message": (f"{doc_slug}: could not check {companion['title']!r} at "
                              f"{companion['landing_url']}: {type(e).__name__}: {e}"),
            "context": {"doc_slug": doc_slug, "kind": companion["kind"],
                        "title": companion["title"],
                        "landing_url": companion["landing_url"]},
        })
        return state

    links = extract_document_links(html, companion["landing_url"])
    current = fingerprint(links)
    baseline = prior.get("fingerprint")
    state.update({"fingerprint": current, "links": links, "last_success_at": now})
    if baseline is None or baseline == current:
        state["check_outcome"] = "unchanged"
        return state

    new_links = sorted(set(links) - set(prior.get("links") or []))
    removed = sorted(set(prior.get("links") or []) - set(links))
    state["check_outcome"] = "changed"
    state["new_links"] = new_links
    summary = (f"{doc_slug}: the landing page of {companion['title']!r} changed "
               f"({companion['landing_url']}); new links: "
               f"{', '.join(new_links) or 'none'}; removed links: {len(removed)}")
    print(f"ALERT CompanionLandingChanged — {summary}")
    append_error(step_dir, {
        "step": STEP_NAME,
        "timestamp": now,
        "error_type": "CompanionLandingChanged",
        "error_message": summary,
        "context": {"doc_slug": doc_slug, "kind": companion["kind"],
                    "title": companion["title"],
                    "landing_url": companion["landing_url"],
                    "new_links": new_links, "removed_links": removed},
    })
    return state


def process(documents, step_dir, output_path, fetch_page=fetch_page, now=None,
            doc_slug=None, verbose=False) -> list:
    """Check every pending companion of `documents` (only `doc_slug`'s when
    scoped) and write output.json and errors.json. Returns the records."""
    step_dir = Path(step_dir)
    output_path = Path(output_path)
    errors_path = step_dir / "errors.json"
    previous_errors = read_json(errors_path) if errors_path.exists() else []
    input_keys = {doc["doc_slug"] for doc in documents}
    eligible = {
        doc["doc_slug"] for doc in documents
        if any(c["status"] == "pending" for c in doc.get("companions") or [])}
    in_scope = input_keys if doc_slug is None else ({doc_slug} & input_keys)
    processed_keys = (input_keys - eligible) | (eligible & in_scope)
    write_json(errors_path,
               retained_errors(previous_errors, input_keys, processed_keys))
    now = now or _now()
    prior_by_doc = _prior_records(output_path)

    records = {}
    if doc_slug is not None:
        # A scoped run replaces only its own document's record.
        records = {slug: r for slug, r in prior_by_doc.items() if slug != doc_slug}

    for doc in documents:
        slug = doc["doc_slug"]
        if doc_slug is not None and slug != doc_slug:
            continue
        pending = [c for c in doc.get("companions") or [] if c["status"] == "pending"]
        if not pending:
            continue
        prior_by_key = {(c["kind"], c["landing_url"]): c
                        for c in (prior_by_doc.get(slug) or {}).get("companions") or []}
        states = []
        for companion in pending:
            if verbose:
                print(f"  {slug} {companion['kind']} ...", end=" ", flush=True)
            state = _check(slug, companion,
                           prior_by_key.get((companion["kind"], companion["landing_url"])),
                           now, fetch_page, step_dir)
            states.append(state)
            if verbose:
                print(state["check_outcome"], flush=True)
        records[slug] = {"doc_slug": slug, "companions": states}

    results = [records[slug] for slug in sorted(records)]
    write_json(output_path, {"metadata": {"step": STEP_NAME}, "results": results})
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Check the landing page of each pending companion document")
    parser.add_argument("--input", default=None, help="Ignored: reads only documents.yml")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true",
                        help="Accepted for the runner; the stored baseline is kept")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    add_doc_arg(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    results = process(load_documents(), step_dir, output_path,
                      doc_slug=args.doc, verbose=args.verbose)
    count = sum(len(r["companions"]) for r in results)
    write_status(step_dir, count)
    outcomes = [c["check_outcome"] for r in results for c in r["companions"]]
    print(f"Checked {count} pending companion(s): "
          + ", ".join(f"{o} {outcomes.count(o)}" for o in sorted(set(outcomes)))
          if outcomes else "No pending companions to check")


if __name__ == "__main__":
    main()
