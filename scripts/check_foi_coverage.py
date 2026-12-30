#!/usr/bin/env python3
"""Does each public body have an FOI disclosure log we have not processed?

A body is only "nothing new" on positive evidence: its page was read, it links a
log we hold rows for, and every link on it is one we know. Everything else needs
investigation. Read-only on the repository: writes only into --out. Plain GETs,
one retry later in the run, no paid calls.

    uv run python scripts/check_foi_coverage.py --year 2026 --out DIR
    uv run python scripts/check_foi_coverage.py --out DIR --public-body 1555
    uv run python scripts/check_foi_coverage.py --out DIR --claims claims.json

A file that states there were no requests (nil_log) is a read log for its period.
Only files that look like a log, or are on the manual override list, can fail a
body; the rest are listed apart, as are AIE logs and files plainly about other
things.

Exit 0 when every body is published, nothing_new or has a verified claim of
no_log_online (no_log_online_unquoted when the site has nothing to quote); 1
otherwise; 2 on bad input.
"""
import argparse
import datetime
import html as html_module
import io
import json
import re
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlparse

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from bs4 import BeautifulSoup  # noqa: E402

from lib.disclosure_link_utils import (  # noqa: E402
    FILE_EXTENSIONS,
    YEAR_PATTERN,
    _keep_www,
    _score_link,
    find_file_links,
)
from lib.foi_dataset import BODIES_RELPATH, load_parts  # noqa: E402
from lib.html_log_tables import (  # noqa: E402
    extract_page,
    key_rows,
    linked_log_pages,
    listed_entry,
    load_html_logs,
    log_table_text,
    normalise_page_url,
)
from lib.http_utils import fetch as http_fetch  # noqa: E402
from lib.http_utils import is_safe_url  # noqa: E402
from lib.log_period import (  # noqa: E402
    is_earlier_year,
    names_year,
    parse_log_period,
    years_named,
)

DONE = ("published", "nothing_new", "no_log_online", "no_log_online_unquoted")
FINDINGS = ("log_found", "nothing_new", "no_log_online", "blocked", "unsure")
WORKERS = 10
# Formats a log may be published in. Those in FILE_EXTENSIONS are read by the pipeline.
_DOCUMENTS = {".pdf", ".xlsx", ".xls", ".xlsm", ".xlsb", ".csv", ".docx", ".doc", ".odt",
              ".ods", ".rtf", ".zip", ".txt", ".jpg", ".jpeg", ".png", ".pptx"}
_LOG_LIKE = re.compile(
    r"disclosure|foi ?log|request ?log|log of (foi )?requests|foi requests|"
    r"freedom of information requests")
_NOT_A_LOG = re.compile(r"protected disclosure|\bform\b|\bguide|\bpolicy")
# Wider than _LOG_LIKE: used only to decide whether a file we hold no rows for is a log.
# Matched on lower-case words without accents, so the Irish forms have none.
_LOG_WORDS = re.compile(
    r"decision ?logs?\b|\b(foi|freedom of information)\b( \w+){0,4} requests?\b|"
    r"requests (submitted|received)|\blogs? of\b.*\b(requests|applications)\b|\bfoi 20\d\d\b|"
    r"\bloga?\b.*(nocht|saora)|\bnocht\w*\b.*\bloga?\b|\biarrata\w*\b.*(saorail|faisneis)")
_QUARTER_WORD = re.compile(r"(?<![a-z])(q|qtr|quarter|raithe) ?[1-4](?!\d)")
# Plainly something else, whatever period its name carries
_OTHER_KIND = re.compile(
    r"\bdiar(y|ies)\b|^minister\b.*\bq[1-4]\b|\bpayments?\b|purchase orders?|\bprocurement\b|"
    r"\baccounts\b|strategic plan|straiteiseach|publication scheme|(request|application) form|"
    r"\bhandbook\b|organisation(al)? ?chart|orgchart|competency framework")
_AIE = re.compile(r"\baie\b|access to information on the environment")
_FOI = re.compile(r"\bfoi\b|freedom of information")
_MONTH_QUARTERS = re.compile(
    r"\b(?:(jan)(?:uary)? (?:to )?mar(?:ch)?|(apr)(?:il)? (?:to )?june?|"
    r"(jul)y? (?:to )?sep(?:t|tember)?|(oct)(?:ober)? (?:to )?dec(?:ember)?)\b")
_MIN_PAGE_TEXT = 200  # visible characters; less than this is an empty shell


def url_key(url: str) -> str:
    """For comparing URLs: no scheme, www, fragment, doubled slashes or %-encoding."""
    parsed = urlparse(url.strip())
    path = re.sub(r"/{2,}", "/", unquote(parsed.path))
    query = f"?{unquote(parsed.query)}" if parsed.query else ""
    return f"{parsed.netloc.lower().removeprefix('www.')}{path}{query}"


def _words(url: str, text: str | None) -> str:
    """File name and link text as lower-case words without accents."""
    name = PurePosixPath(unquote(urlparse(url).path)).name
    joined = unicodedata.normalize("NFKD", f"{name} | {text or ''}")
    joined = "".join(c for c in joined if not unicodedata.combining(c))
    return " ".join(re.sub(r"[_\-.+‐–—]", " ", joined).lower().split())


def _is_log(url: str, text: str | None) -> bool:
    """A log by its own words or, failing that, named for a period and nothing else."""
    words = _words(url, text)
    if _NOT_A_LOG.search(words):
        return False
    if _LOG_LIKE.search(words) or _LOG_WORDS.search(words):
        return True
    return not _OTHER_KIND.search(words) and bool(
        _QUARTER_WORD.search(words) or _MONTH_QUARTERS.search(words)
        or "-" in (parse_log_period(url, text) or ""))


def _is_aie(url: str, text: str | None) -> bool:
    words = _words(url, text)
    return bool(_AIE.search(words)) and not _FOI.search(words)


def _month_quarter(url: str) -> str | None:
    """"YYYY-Qn" for a file named for a quarter's first and last months. A name
    without the year takes it from its upload date prefix (YYYYMMDD)."""
    words = _words(url, None)
    match = _MONTH_QUARTERS.search(words)
    if not match:
        return None
    quarter = next(i for i, month in enumerate(match.groups(), start=1) if month)
    years = years_named(url, None)
    if len(years) == 1:
        return f"{years.pop()}-Q{quarter}"
    uploaded = re.match(r"(20\d\d)(\d\d)\d\d ", words)
    if years or not uploaded:
        return None
    year, month = int(uploaded[1]), int(uploaded[2])
    return f"{year if month > quarter * 3 else year - 1}-Q{quarter}"


def _covered_period(url: str, text: str | None) -> str | None:
    return parse_log_period(url, text) or _month_quarter(url)


def _looks_like_log(url: str, text: str | None) -> bool:
    words = _words(url, text)
    return bool(_LOG_LIKE.search(words)) and not _NOT_A_LOG.search(words)


def _visible_texts(markup) -> tuple[str, str]:
    """Visible text joined without and with spaces, whitespace collapsed."""
    soup = BeautifulSoup(markup, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return " ".join(soup.get_text("").split()), " ".join(soup.get_text(" ").split())


# Fetching ----------------------------------------------------------------------

def _get(url, fetch):
    try:
        return fetch("GET", url, allow_redirects=True)
    except Exception as error:
        return error


def _failed(result) -> bool:
    return isinstance(result, Exception) or result.status_code not in (200, 404, 410)


def _fetch_all(urls, fetch, cache, workers):
    """Add each URL's response (or exception) to ``cache``; failures are tried once more
    after all the others."""
    todo = [u for u in dict.fromkeys(urls) if u not in cache]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        cache.update(zip(todo, executor.map(lambda u: _get(u, fetch), todo)))
        again = [u for u in todo if _failed(cache[u])]
        cache.update(zip(again, executor.map(lambda u: _get(u, fetch), again)))


def _describe(result) -> str:
    if isinstance(result, Exception):
        return f"{type(result).__name__}: {result}"[:200]
    return f"HTTP {result.status_code}"


def _is_file_response(response) -> bool:
    kind = response.headers.get("Content-Type", "").lower()
    return any(k in kind for k in ("pdf", "spreadsheet", "excel", "word", "octet-stream", "zip")) \
        or response.content[:4] in (b"%PDF", b"PK\x03\x04")


def _anchors(markup, page_url):
    for link in BeautifulSoup(markup, "html.parser").find_all("a", href=True):
        url = _keep_www(urljoin(page_url, str(link["href"])), page_url)
        if is_safe_url(url):
            yield url, link.get_text(" ", strip=True)


def _year_pages(markup, page_url):
    """The links find_file_links would follow. Listed here so a failure is seen:
    it swallows them."""
    for url, text in _anchors(markup, page_url):
        suffix = PurePosixPath(urlparse(url).path).suffix.lower()
        if (suffix not in _DOCUMENTS and suffix not in FILE_EXTENSIONS
                and YEAR_PATTERN.search(text) and _score_link(url, text) >= 0
                and url_key(url) != url_key(page_url)):
            yield url, text


def _other_format_links(markup, page_url):
    for url, text in _anchors(markup, page_url):
        suffix = PurePosixPath(urlparse(url).path).suffix.lower()
        if suffix in _DOCUMENTS and suffix not in FILE_EXTENSIONS and _looks_like_log(url, text):
            yield {"file_url": url, "link_text": text}


def _page_url(url: str) -> str:
    return url if "://" in url else f"https://{url}"


def _html_urls(body, markup):
    """The log pages of a listed body: start page, year pages we know, year pages linked."""
    entry = body["html_entry"]
    retired = {url_key(u) for u in entry.get("retired_pages", [])}
    urls = [normalise_page_url(entry["page_url"], entry["page_url"]), *body.get("html_pages", [])]
    if markup is not None:
        urls += [u for u, _ in linked_log_pages(markup, entry)]
    return [u for u in dict.fromkeys(urls) if url_key(u) not in retired]


def _read_html_log(body, page, cache):
    entry = body["html_entry"]
    start = cache[normalise_page_url(entry["page_url"], entry["page_url"])]
    markup = None if _failed(start) or start.status_code != 200 else start.text
    for url in _html_urls(body, markup):
        response = cache[url]
        if isinstance(response, Exception) or response.status_code != 200:
            page["problems"].append(f"log page {url}: {_describe(response)}")
            page["status"] = "unreadable"
            continue
        extract = extract_page(response.text, entry)
        key = url_key(url)
        if not extract.tables and key not in body.get("html_rows", {}):
            continue  # a start page that only lists the year pages
        if extract.held:
            page["problems"].append(f"log page {url}: table could not be read")
            page["status"] = "unreadable"
            continue
        rows = len(key_rows(extract.header, extract.rows, entry["identity"])[0])
        ours = body.get("html_rows", {}).get(key, 0)
        if rows > ours:
            page["new_links"].append(url)
            page["problems"].append(f"{url} has {rows} rows, we read {ours}")
        elif rows:
            page["html_logs"].append(url)
            page["html_years"] |= {int(y) for y in YEAR_PATTERN.findall(
                log_table_text(response.text, entry).replace("_", " "))}


def _blank_page(status="read", problem=None):
    return {"status": status, "links": [], "other_links": [], "html_logs": [],
            "html_years": set(), "new_links": [], "unread_tables": [],
            "problems": [problem] if problem else []}


def _read_page(body, cache):
    page = _blank_page()
    if not body.get("page_url"):
        page["status"] = "no_page"
        return page
    url = _page_url(body["page_url"])
    if PurePosixPath(urlparse(url).path).suffix.lower() in FILE_EXTENSIONS:
        page.update(status="file", links=[{"file_url": url, "link_text": ""}])
        return page
    response = cache[url]
    if isinstance(response, Exception) or response.status_code != 200:
        page["status"] = "unreadable"
        page["problems"].append(f"page: {_describe(response)}")
    elif _is_file_response(response):
        page.update(status="file", links=[{"file_url": url, "link_text": ""}])
    else:
        sources = [(url, response.text)]
        for year_url, text in _year_pages(response.text, url):
            sub = cache[year_url]
            if isinstance(sub, Exception) or sub.status_code not in (200, 404, 410):
                page["problems"].append(f"year page {year_url}: {_describe(sub)}")
                page["status"] = "unreadable"
            elif sub.status_code != 200:
                continue
            elif _is_file_response(sub):
                if _looks_like_log(year_url, text):
                    page["other_links"].append({"file_url": year_url, "link_text": text})
            else:
                sources.append((year_url, sub.text))
        links = {}
        for source_url, markup in sources:
            for link in find_file_links(markup, source_url, follow_year_pages=False):
                links.setdefault(link["file_url"], link)
            page["other_links"] += _other_format_links(markup, source_url)
            if not (body.get("html_listed") or body.get("html_entry")) and extract_page(markup, {"identity": "content"}).rows:
                page["unread_tables"].append(source_url)
        page["links"] = list(links.values())
        if (not links and not page["other_links"] and not page["unread_tables"]
                and len(_visible_texts(response.text)[1]) < _MIN_PAGE_TEXT
                and not body.get("html_entry")):
            page["status"] = "unreadable"
            page["problems"].append("page: empty shell (no links and hardly any text)")
    if body.get("html_entry"):
        _read_html_log(body, page, cache)
    return page


def read_bodies(bodies, fetch=http_fetch, workers=WORKERS):
    """{body id: what its disclosure page showed}."""
    cache: dict = {}
    pages = [_page_url(b["page_url"]) for b in bodies if b.get("page_url")
             and PurePosixPath(urlparse(b["page_url"]).path).suffix.lower() not in FILE_EXTENSIONS]
    starts = [normalise_page_url(b["html_entry"]["page_url"], b["html_entry"]["page_url"])
              for b in bodies if b.get("html_entry")]
    _fetch_all(pages + starts, fetch, cache, workers)

    later = []
    for body in bodies:
        response = cache.get(_page_url(body["page_url"])) if body.get("page_url") else None
        if response is not None and not _failed(response) and response.status_code == 200 \
                and not _is_file_response(response):
            later += [u for u, _ in _year_pages(response.text, _page_url(body["page_url"]))]
        entry = body.get("html_entry")
        if entry:
            start = cache[normalise_page_url(entry["page_url"], entry["page_url"])]
            markup = None if _failed(start) or start.status_code != 200 else start.text
            later += _html_urls(body, markup)
    _fetch_all(later, fetch, cache, workers)

    results = {}
    for body in bodies:
        try:
            results[body["id"]] = _read_page(body, cache)
        except Exception as error:  # one odd page must not stop the run
            results[body["id"]] = _blank_page(
                "unreadable", f"page: {type(error).__name__}: {error}"[:200])
    return results


# Classifying -------------------------------------------------------------------

def _period_order(period: str) -> tuple[int, int]:
    year, _, part = period.partition("-")
    month = int(part[1]) * 3 if part.startswith("Q") else int(part or 0)
    return int(year), month


def _rolling_log(logs, periods, on_page) -> str | None:
    """A linked log with no year in its name may be replaced under the same URL.
    Return its URL when nothing with a dated name on the page is newer."""
    labelled, undated = [], []
    for f, period in zip(logs, periods):
        link = on_page.get(url_key(f["file_url"]))
        if not link:
            continue
        if years_named(link["file_url"], link["link_text"]) \
                or years_named(f["file_url"], f.get("link_text")):
            if period:
                labelled.append(_period_order(period))
        else:
            undated.append((f["file_url"], period))
    newest = max(labelled, default=None)
    return next((url for url, period in undated
                 if newest is None or period is None or _period_order(period) >= newest), None)


def _file_period(url, text, row_dates) -> str | None:
    """The log's own label first; only a log that does not say uses its rows."""
    period = parse_log_period(url, text)
    if period:
        return period
    years = years_named(url, text)
    if len(years) == 1:
        return str(years.pop())
    today = datetime.date.today().isoformat()
    return max((d[:7] for d in row_dates if d and d <= today), default=None)


def classify(body: dict, page: dict, year: int) -> dict:
    """The body's state from what we hold (``body``) and what its page showed."""
    files: dict[str, dict] = {}
    for f in body["files"]:
        files.setdefault(url_key(f["file_url"]), f)
    known = body["known"]
    on_page = {url_key(link["file_url"]): link for link in page["links"]}

    other_new, aie, new_links = [], [], []
    for key, link in on_page.items():
        if key in known:
            continue
        url, text = link["file_url"], link["link_text"]
        if _is_aie(url, text):
            aie.append(url)
        elif _OTHER_KIND.search(_words(url, text)) and not _is_log(url, text):
            other_new.append(url)
        else:
            new_links.append(url)
    new_links += page["new_links"] + body.get("unprocessed_manual", [])

    # A file that says there were no requests has been read
    read = {key for key, f in files.items() if f["rows"] or f.get("nil_log")
            and f["status"] not in ("rejected", "excluded")}
    read_periods = {_covered_period(f["file_url"], f.get("link_text"))
                    for key, f in files.items()
                    if key in read or f["status"] == "duplicate"} - {None}
    unsupported = []
    for link in page["other_links"]:
        url, text = link["file_url"], link["link_text"]
        if url_key(url) in known or _covered_period(url, text) in read_periods:
            continue
        (aie if _is_aie(url, text) else unsupported).append(url)
    unsupported += page["unread_tables"]
    new_links, unsupported = list(dict.fromkeys(new_links)), list(dict.fromkeys(unsupported))

    empty = [f for key, f in files.items()
             if key not in read and f["status"] not in ("rejected", "excluded", "duplicate")]
    failed, older_failed, other_empty, lost, lost_logs = [], [], [], [], []
    for f in empty:
        url, text = f["file_url"], f.get("link_text")
        if not f.get("manual") and _is_aie(url, text):
            aie.append(url)
        elif not (f.get("manual") or _is_log(url, text)):
            (lost if f.get("download_404") else other_empty).append(url)
        elif is_earlier_year(url, text, year):
            older_failed.append(url)
        else:
            failed.append(url)
            if f.get("download_404"):
                lost_logs.append(url)
    aie = list(dict.fromkeys(aie))

    logs = [f for key, f in files.items() if key in read]
    periods = [_file_period(f["file_url"], f.get("link_text"), f["row_dates"]) for f in logs]
    # Their rows are held under another file, so their own label still counts
    copies = [_file_period(f["file_url"], f.get("link_text"), [])
              for f in files.values() if f["status"] == "duplicate"]
    newest = [p for p in periods + copies if p] + [
        p for p in (parse_log_period(u, None) for u in new_links + unsupported) if p]
    today = datetime.date.today().isoformat()
    in_year = any(d and d.startswith(str(year)) and d <= today for d in body["row_dates"]) or any(
        (p or "").startswith(str(year)) for p in periods + copies)
    linked = [key for key in read if key in on_page]
    rejected_logs = [
        link["file_url"] for key, link in on_page.items()
        if key in files and files[key]["status"] == "rejected"
        and names_year(link["file_url"], link["link_text"], year)
        and _looks_like_log(link["file_url"], link["link_text"])
    ]

    nil_periods = [p for f, p in zip(logs, periods) if f.get("nil_log") and not f["rows"]
                   and (p or "").startswith(str(year))]

    reasons = list(page["problems"])
    if new_links:
        reasons.append(f"{len(new_links)} link(s) or log page(s) not processed")
    if unsupported:
        reasons.append(f"{len(unsupported)} possible log(s) in a format we do not read")
    if failed:
        reasons.append(f"{len(failed)} known file(s) with no published rows: {', '.join(failed[:3])}")
    if lost_logs:
        reasons.append(f"download failed (HTTP 404): {', '.join(lost_logs[:3])}")
    if nil_periods:
        reasons.append(f"the log for {', '.join(sorted(set(nil_periods)))} states there were "
                       f"no requests")
    if older_failed:
        reasons.append(f"{len(older_failed)} file(s) from before {year} with no published rows "
                       f"(not counted): {', '.join(older_failed[:3])}")
    if empty and not body.get("dedup_checked"):
        reasons.append("files emptied by de-duplication could not be told from failures "
                       "(no canonicalize_rows output)")

    if new_links or unsupported:
        state = "unprocessed"
    elif failed:
        state = "failed_files"
    elif page["status"] == "no_page":
        state = "no_page"
        reasons.append("no disclosure page known")
    elif page["status"] == "unreadable":
        state = "unreadable"
    else:
        state = "unconfirmed"
        if page["status"] == "file":
            reasons.append("the page is a single file, so there is no list to check")
        elif not on_page and not page["html_logs"]:
            reasons.append("page read but it has no file links")
        elif not linked and not page["html_logs"]:
            reasons.append("page links none of the logs we hold rows for")
        elif in_year:
            state = "published"
            reasons.append(f"{year} log or rows held; every link on the page is known")
        elif rejected_logs:
            reasons.append(f"a {year} log on the page was rejected by verify: {rejected_logs[0]}")
        elif None in periods or not periods:
            reasons.append("newest period cannot be determined for every log")
        elif year in page["html_years"]:
            reasons.append(f"the log table on the page mentions {year} but no row we hold is "
                           f"dated {year}")
        elif rolling := _rolling_log(logs, periods, on_page):
            reasons.append(f"newest log has no date in its name and may be updated in place: "
                           f"{rolling}")
        else:
            state = "nothing_new"
            reasons.append(f"every link is known and no log or row is from {year}")
    return {
        "state": state, "new_links": new_links, "unsupported_links": unsupported,
        "failed_files": failed, "older_failed": older_failed,
        "other_files_without_rows": other_empty, "download_failed": lost,
        "other_new_links": other_new, "aie_links": aie,
        "newest_period": max(newest, key=_period_order, default=None),
        "reason": "; ".join(reasons),
    }


# Claims ------------------------------------------------------------------------

def load_claims(paths) -> dict[int, dict]:
    """{body id: claim}. A directory means its *.json files. A later claim wins."""
    claims = {}
    for path in map(Path, paths):
        for file in sorted(path.glob("*.json")) if path.is_dir() else [path]:
            data = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                raise ValueError(f"{file}: must be a list of claims")
            for claim in data:
                if not isinstance(claim, dict) or not isinstance(claim.get("public_body_id"), int) \
                        or claim.get("finding") not in FINDINGS \
                        or not isinstance(claim.get("files") or [], list) \
                        or not all(isinstance(f, dict) and isinstance(f.get("file_url"), str)
                                   for f in claim.get("files") or []):
                    raise ValueError(f"{file}: invalid claim: {claim!r}"[:300])
                claims[claim["public_body_id"]] = claim
    return claims


def _download(url, fetch):
    response = fetch("GET", url, allow_redirects=True)
    if response.status_code != 200:
        raise ValueError(f"HTTP {response.status_code}")
    return response


def _squash(text: str) -> str:
    return " ".join(text.split()).casefold()


def _quote_problem(url, quote, fetch) -> str | None:
    response = _download(url, fetch)
    if response.content[:4] == b"%PDF" \
            or "pdf" in response.headers.get("Content-Type", "").lower():
        import pdfplumber
        with pdfplumber.open(io.BytesIO(response.content)) as pdf:
            texts = ("\n".join(p.extract_text() or "" for p in pdf.pages),)
    else:
        texts = _visible_texts(response.content)
    wanted = _squash(html_module.unescape(quote))
    if any(wanted in _squash(t) for t in texts):
        return None
    return "quote is not on the evidence page"


def verify_claim(claim: dict, fetch=http_fetch) -> dict:
    """{"verified": bool, "problem": str | None}. Every file downloads and is not
    HTML, and the quote is on the cited page."""
    try:
        quote, url = claim.get("evidence_quote"), claim.get("evidence_url")
        note = claim.get("notes") or claim.get("note")
        # A site with no FOI page has nothing to quote: a loading page and a note will do
        unquoted = claim["finding"] == "no_log_online" and not (quote or "").strip() \
            and isinstance(note, str) and bool(note.strip())
        if not isinstance(url, str) or not url.strip() \
                or not (unquoted or isinstance(quote, str) and quote.strip()):
            raise ValueError("no evidence quote and URL")
        files = claim.get("files") or []
        if claim["finding"] == "log_found" and not files:
            raise ValueError("log_found lists no files")
        problem = None
        if unquoted:
            _download(url, fetch)
        else:
            problem = _quote_problem(url, quote, fetch)
        if problem:
            raise ValueError(problem)
        for entry in files:
            response = _download(entry["file_url"], fetch)
            if "html" in response.headers.get("Content-Type", "").lower() \
                    or not response.content or response.content.lstrip()[:1] == b"<":
                raise ValueError(f"{entry['file_url']} is not a file")
    except Exception as error:
        return {"verified": False, "problem": f"{type(error).__name__}: {error}"[:200]}
    return {"verified": True, "problem": None, **({"unquoted": True} if unquoted else {})}


def apply_claim(result: dict, claim: dict, check: dict, body: dict, year: int) -> dict:
    """The result with the claim applied. Live evidence of unprocessed links, or of
    files we failed to read, is never overridden."""
    finding = claim["finding"]
    out = dict(result)

    def settle(state, why):
        out.update(state=state, reason=f"{why}; live: {result['state']}: {result['reason']}")
        return out

    if result["state"] in ("unprocessed", "failed_files"):
        return out
    if not check["verified"]:
        return settle("needs_user", f"claim failed: {check['problem']}")
    if finding in ("blocked", "unsure"):
        return settle("needs_user", f"research says {finding}: {claim.get('evidence_quote')}")
    if finding == "log_found":
        held = {url_key(f["file_url"]) for f in body["files"]
                if f["rows"] or f.get("nil_log") or f["status"] in ("rejected", "excluded")}
        held |= body.get("excluded", set())
        missing = [f["file_url"] for f in claim["files"] if url_key(f["file_url"]) not in held]
        if missing:
            out["new_links"] = list(dict.fromkeys(out["new_links"] + missing))
            return settle("unprocessed", "verified claim lists files that are not in our data")
        if result["state"] not in DONE and any(
                d and d.startswith(str(year)) for d in body["row_dates"]):
            return settle("published", f"verified claim: its files and {year} rows are in our data")
        return out
    if finding == "nothing_new":
        if str(claim.get("newest_period") or "").startswith(str(year)):
            return settle("needs_user", f"claim says nothing_new but its newest period is {year}")
        if result["state"] == "published":
            return out
    if check.get("unquoted"):
        return settle("no_log_online_unquoted", "claim with a note but no quote")
    return settle(finding, "verified claim")


# Data --------------------------------------------------------------------------

def load_bodies(repo: Path = REPO) -> list[dict]:
    steps = repo / "pipelines" / "foi_pipeline" / "steps"

    def read(path):
        return json.loads((steps / path).read_text(encoding="utf-8"))

    def by_body(records):
        grouped: dict = {}
        for record in records:
            grouped.setdefault(record["public_body_id"], []).append(record)
        return grouped

    exported = read("export_status/output.json")["public_bodies"]
    pages = by_body(read("find_disclosure_pages/output.json")["results"])
    page_overrides = by_body(read("find_disclosure_pages/override.json"))
    manual = by_body(read("find_disclosure_files/override.json"))
    found = read("find_disclosure_files/output.json")["results"]
    verified = read("verify_disclosure_files/output.json")["results"]
    excluded = {url_key(u) for u in read("verify_disclosure_files/excluded_files.json")}
    transformed = read("transform_disclosure_files/output.json")["results"]
    rows = load_parts(repo / "public" / BODIES_RELPATH)
    # Gitignored. Rows here but none published means de-duplication removed them all
    canonical = steps / "extract_disclosures_canonicalize_rows" / "output.json"
    dedup_checked = canonical.exists()
    had_rows = {(r["public_body_id"], url_key(r["file_url"])) for r in read(
        "extract_disclosures_canonicalize_rows/output.json")["results"]} if dedup_checked else set()
    assessed = steps / "assess_table_structure" / "output.json"
    nil_logs = {(r["public_body_id"], url_key(r["file_url"])) for r in read(
        "assess_table_structure/output.json")["results"] if r.get("nil_log")} \
        if assessed.exists() else set()
    errors = steps / "verify_disclosure_files" / "errors.json"
    missing = {url_key(e["context"]["file_url"]) for e in read("verify_disclosure_files/errors.json")
               if "HTTP 404" in str(e.get("error_message")) and e.get("context", {}).get("file_url")
               } if errors.exists() else set()
    html_logs = load_html_logs(steps / "find_disclosure_files" / "html_logs.json",
                               {b["public_body_id"] for b in exported})

    known = {url_key(r["file_url"]) for r in [*found, *verified, *rows]} | excluded
    found_by, verified_by, rows_by = by_body(found), by_body(verified), by_body(rows)
    transformed_by = by_body(transformed)

    bodies = []
    for record in exported:
        body_id = record["public_body_id"]
        mine = rows_by.get(body_id, [])
        counts, dates = Counter(), {}
        for row in mine:
            key = url_key(row["file_url"])
            counts[key] += 1
            dates.setdefault(key, []).extend(
                d for d in (row.get("date_received"), row.get("decision_date")) if d)
        files = {}
        # verify last: its status is the one that counts
        for source, status in ((mine, "verified"), (found_by.get(body_id, []), "found"),
                               (verified_by.get(body_id, []), None)):
            for item in source:
                key = url_key(item["file_url"])
                files[key] = {
                    "file_url": item["file_url"],
                    "link_text": item.get("link_text") or files.get(key, {}).get("link_text", ""),
                    "status": "excluded" if key in excluded
                    else status or item["verification_status"],
                    "rows": counts[key], "row_dates": dates.get(key, []),
                }
        for key, f in files.items():
            if f["status"] == "verified" and not f["rows"] and (body_id, key) in had_rows:
                f["status"] = "duplicate"
        overridden = {url_key(m["file_url"]) for m in manual.get(body_id, [])}
        for key, f in files.items():
            f.update(nil_log=(body_id, key) in nil_logs, manual=key in overridden,
                     download_404=key in missing)
        entry = listed_entry(html_logs, body_id)
        page = next((p.get("disclosure_page_url") for p in page_overrides.get(body_id, [])
                     if p.get("disclosure_page_url")), None) \
            or record["status"]["disclosures_page"]["url"] \
            or next((p.get("disclosure_page_url") for p in pages.get(body_id, [])), None) \
            or (entry or {}).get("page_url")
        bodies.append({
            "id": body_id, "name": record["public_body_name"], "page_url": page,
            "files": list(files.values()), "known": known, "excluded": excluded,
            "dedup_checked": dedup_checked,
            "row_dates": [d for ds in dates.values() for d in ds],
            "unprocessed_manual": [m["file_url"] for m in manual.get(body_id, [])
                                   if url_key(m["file_url"]) not in known],
            "html_entry": entry, "html_listed": body_id in html_logs,
            "html_pages": [f["file_url"] for f in found_by.get(body_id, [])
                           if f.get("file_type") == "html"],
            "html_rows": {url_key(t["file_url"]): max(len(t.get("rows") or []) - 1, 0)
                          for t in transformed_by.get(body_id, [])
                          if t.get("file_type") == "html"},
        })
    return bodies


# Output ------------------------------------------------------------------------

def write_ledger(records, out_dir, year) -> int:
    """Write ledger.json and ledger.md; return the exit code."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = dict(sorted(Counter(r["state"] for r in records).items()))
    (out_dir / "ledger.json").write_text(json.dumps(
        {"year": year, "counts": counts, "bodies": records}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8")

    def cell(value):
        return " ".join(str(value or "").split()).replace("|", "\\|")

    def tally(key):
        with_files = [r[key] for r in records if r.get(key)]
        return f"{sum(map(len, with_files))} file(s) in {len(with_files)} bodies"

    lines = [f"# FOI coverage {year}", "", f"{len(records)} bodies.", "",
             f"Failed files that may hold {year}: {tally('failed_files')}. "
             f"Older failed files (not counted): {tally('older_failed')}.", "",
             f"Listed apart in ledger.json, not counted: files without rows that are not logs "
             f"{tally('other_files_without_rows')}; failed downloads {tally('download_failed')}; "
             f"new links about other things {tally('other_new_links')}; "
             f"AIE {tally('aie_links')}.", "",
             "| State | Bodies |", "|---|---:|",
             *(f"| {s} | {n} |" for s, n in counts.items()), "",
             "| ID | Body | State | Newest | New | Unread | Failed | Older failed | Page | Reason |",
             "|---:|---|---|---|---:|---:|---:|---:|---|---|"]
    for r in sorted(records, key=lambda r: (r["state"], r["id"])):
        lines.append(
            f"| {r['id']} | {cell(r['name'])} | {r['state']} | {cell(r['newest_period'])} "
            f"| {len(r['new_links'])} | {len(r['unsupported_links'])} "
            f"| {len(r['failed_files'])} | {len(r['older_failed'])} | {cell(r['page_url'])} "
            f"| {cell(r['reason'][:250])} |")
    (out_dir / "ledger.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all(r["state"] in DONE for r in records) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--year", type=int, default=datetime.date.today().year)
    parser.add_argument("--public-body", type=int, action="append", help="repeatable")
    parser.add_argument("--claims", action="append", default=[], metavar="FILE",
                        help="research claims: a JSON list, or a directory of them; repeatable, "
                             "a later claim for a body wins")
    parser.add_argument("--out", required=True, type=Path, help="folder for ledger.json and .md")
    args = parser.parse_args(argv)

    try:
        claims = load_claims(args.claims)
        bodies = load_bodies()
        ids = {b["id"] for b in bodies}
        unknown = sorted((set(claims) | set(args.public_body or [])) - ids)
        if unknown:
            raise ValueError(f"unknown public body id(s): {unknown}")
    except (OSError, ValueError) as error:
        print(f"Fatal: {error}", file=sys.stderr)
        return 2
    if args.public_body:
        bodies = [b for b in bodies if b["id"] in args.public_body]

    pages = read_bodies(bodies)
    mine = [claims[b["id"]] for b in bodies if b["id"] in claims]
    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        checks = {c["public_body_id"]: r for c, r in zip(mine, executor.map(verify_claim, mine))}
        again = [c for c in mine if not checks[c["public_body_id"]]["verified"]]
        checks.update({c["public_body_id"]: r
                       for c, r in zip(again, executor.map(verify_claim, again))})

    records = []
    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    for body in bodies:
        result = classify(body, pages[body["id"]], args.year)
        claim = claims.get(body["id"])
        if claim:
            check = checks[body["id"]]
            result = apply_claim(result, claim, check, body, args.year)
            claim = {"finding": claim["finding"], **check}
        records.append({"id": body["id"], "name": body["name"], "page_url": body["page_url"],
                        "checked_at": checked_at, **result, "claim": claim})
    code = write_ledger(records, args.out, args.year)
    for state, count in sorted(Counter(r["state"] for r in records).items()):
        print(f"{state}: {count}")
    print(f"Wrote {args.out / 'ledger.json'} and ledger.md")
    return code


if __name__ == "__main__":
    sys.exit(main())
