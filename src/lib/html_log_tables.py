"""Read FOI disclosure logs published as HTML tables.

Only bodies listed in ``find_disclosure_files/html_logs.json`` are read this way.
Discovery steps use the page functions: which URLs hold the log, whether a
response may replace the saved copy, and whether the tables have changed.

Extraction is a pure function of the page and the body's entry. Nothing is
guessed: a page that cannot be read safely is returned as ``held`` with no rows,
and every problem is returned as an error for the calling step to log.

``extract_page`` gives one header and the rows under it; ``key_rows`` then gives
each row an identity that does not depend on where it sits on the page. Redact
names *between* the two calls, so an id cannot be used to test a guessed name.
"""

import hashlib
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from bs4.dammit import EncodingDetector
from bs4.element import CData, NavigableString, Tag

from lib.column_map import CANONICAL_COLUMNS, canonicalize_header, compute_row_id
from lib.status_map import CANONICAL_STATUSES
from lib.text_utils import normalize_header

# The one heading written for each mapped column, whatever the page calls it.
FIELD_LABELS: dict[str, str] = {
    "foi_reference_id": "Reference Number",
    "date_received": "Date Received",
    "decision_date": "Decision Date",
    "requester_type": "Requester Category",
    "decision_status": "Decision",
    "review_status": "Review Status",
    "related_request": "Related Request",
    "request_description": "Request Description",
}

AMBIGUOUS_DATE_LABEL = "Date (received or decided not stated)"
_BARE_DATE = ("date", "dáta")

_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")
_BLOCK_TAGS = frozenset({
    "address", "br", "caption", "dd", "div", "dl", "dt", "h1", "h2", "h3", "h4", "h5", "h6",
    "hr", "li", "ol", "p", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul",
})


# The reviewed list -------------------------------------------------------------

class HtmlLogConfigError(ValueError):
    """html_logs.json is invalid. The message names the entry."""


_EXTRACT_REQUIRED = ("page_url", "identity")
_EXTRACT_OPTIONAL = ("columns", "year_page_pattern", "requester_keep", "row_aliases",
                     "removed_rows", "retired_pages", "linked_files", "decisions", "redactions")
_REDACTION_KEYS = {"page_url", "row_key", "text_sha256", "spans", "reason"}
_IDENTITIES = ("reference", "content")
_LINKED_FILES = ("hold", "extract")


def normalise_decision(value: str) -> str:
    """How a decision cell is matched against the body's ``decisions``: the whole cell."""
    return " ".join(value.split()).casefold()


def _decisions_problem(decisions) -> str | None:
    if not isinstance(decisions, dict):
        return "decisions must be an object"
    seen: set[str] = set()
    for text, status in decisions.items():
        if status not in CANONICAL_STATUSES:
            return f"decisions: {text!r} must map to one of {', '.join(CANONICAL_STATUSES)}"
        norm = normalise_decision(text)
        if not norm or norm in seen:
            return f"decisions: {text!r} is blank or repeats another entry"
        seen.add(norm)
    return None


def _redaction_problem(redactions) -> str | None:
    """Shape only. Whether an entry fits its row is checked when the page is read."""
    if not isinstance(redactions, list):
        return "redactions must be a list"
    for number, item in enumerate(redactions, start=1):
        if not isinstance(item, dict) or set(item) != _REDACTION_KEYS:
            return f"redactions entry {number} must have exactly {', '.join(sorted(_REDACTION_KEYS))}"
        if not all(isinstance(item[k], str) and item[k].strip()
                   for k in ("page_url", "row_key", "reason")):
            return f"redactions entry {number}: page_url, row_key and reason must be text"
        if not isinstance(item["text_sha256"], str) \
                or not re.fullmatch("[0-9a-f]{64}", item["text_sha256"]):
            return f"redactions entry {number}: text_sha256 must be a sha256 hex digest"
        spans = item["spans"]
        if not isinstance(spans, list) or not spans or not all(
                isinstance(s, list) and len(s) == 2 and all(type(n) is int for n in s)
                for s in spans):
            return f"redactions entry {number}: spans must be a list of [start, end]"
    return None


def _entry_problem(entry) -> str | None:
    if not isinstance(entry, dict):
        return "entry must be an object"
    action = entry.get("action")
    if action not in ("extract", "ignore"):
        return "action must be 'extract' or 'ignore'"
    allowed = {"action", "reason"} if action == "ignore" else \
        {"action", *_EXTRACT_REQUIRED, *_EXTRACT_OPTIONAL}
    unknown = sorted(set(entry) - allowed)
    if unknown:
        return f"unknown setting(s) {', '.join(unknown)}"
    if action == "ignore":
        reason = entry.get("reason")
        return None if isinstance(reason, str) and reason.strip() else "ignore needs a reason"

    missing = [k for k in _EXTRACT_REQUIRED if not entry.get(k)]
    if missing:
        return f"missing {', '.join(missing)}"
    url = entry["page_url"]
    if not isinstance(url, str) or urlparse(url).scheme not in ("http", "https") or "#" in url:
        return "page_url must be an http(s) URL without a fragment"
    if entry["identity"] not in _IDENTITIES:
        return f"identity must be one of {', '.join(_IDENTITIES)}"
    columns = entry.get("columns", {})
    if not isinstance(columns, dict):
        return "columns must be an object"
    bad = sorted(str(v) for v in columns.values() if v is not None and v not in CANONICAL_COLUMNS)
    if bad:
        return f"unknown field(s) in columns: {', '.join(bad)}"
    if entry.get("linked_files", "hold") not in _LINKED_FILES:
        return f"linked_files must be one of {', '.join(_LINKED_FILES)}"
    for key in ("requester_keep", "removed_rows", "retired_pages"):
        value = entry.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return f"{key} must be a list of strings"
    aliases = entry.get("row_aliases", {})
    if not isinstance(aliases, dict) or not all(isinstance(v, str) for v in aliases.values()):
        return "row_aliases must map a new key to an old key"
    problem = _decisions_problem(entry.get("decisions", {})) \
        or _redaction_problem(entry.get("redactions", []))
    if problem:
        return problem
    try:
        re.compile(entry.get("year_page_pattern", ""))
    except (re.error, TypeError) as error:
        return f"year_page_pattern is not a valid pattern: {error}"
    return None


def load_html_logs(path: str | Path, known_body_ids: Collection[int]) -> dict[int, dict]:
    """The entries of html_logs.json keyed by public_body_id, validated."""

    def unique(pairs):
        repeated = [k for k, n in Counter(k for k, _ in pairs).items() if n > 1]
        if repeated:
            raise HtmlLogConfigError(f"{path}: repeated key(s) {', '.join(repeated)}")
        return dict(pairs)

    data = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise HtmlLogConfigError(f"{path}: must be an object keyed by public_body_id")
    entries = {}
    for key, entry in data.items():
        if not key.isdigit() or int(key) not in known_body_ids:
            raise HtmlLogConfigError(f"{path}: entry '{key}': unknown public body id")
        problem = _entry_problem(entry)
        if problem:
            raise HtmlLogConfigError(f"{path}: entry '{key}': {problem}")
        entries[int(key)] = entry
    return entries


def load_pipeline_html_logs(steps_dir: str | Path) -> dict[int, dict]:
    """The FOI pipeline's list, checked against its public bodies. No file is an empty list."""
    steps_dir = Path(steps_dir)
    path = steps_dir / "find_disclosure_files" / "html_logs.json"
    if not path.exists() or json.loads(path.read_text(encoding="utf-8")) == {}:
        return {}
    bodies = json.loads((steps_dir / "find_public_bodies" / "output.json").read_text(encoding="utf-8"))
    return load_html_logs(path, {body["public_body_id"] for body in bodies["public_bodies"]})


def listed_entry(html_logs: Mapping[int, dict] | None, public_body_id: int) -> dict | None:
    """The body's entry when its pages are to be extracted, else None."""
    entry = (html_logs or {}).get(public_body_id)
    return entry if entry and entry["action"] == "extract" else None


# Pages -------------------------------------------------------------------------

class InvalidPage(ValueError):
    """A response that must not replace the saved copy of a log page."""


def _bare_host(netloc: str) -> str:
    return netloc.lower().removeprefix("www.")


def normalise_page_url(url: str, page_url: str) -> str:
    """``url`` without a fragment; on the listed site, with that scheme and host."""
    base = urlparse(page_url)
    parsed = urlparse(urljoin(page_url, url.strip()))._replace(fragment="")
    if _bare_host(parsed.netloc) == _bare_host(base.netloc):
        parsed = parsed._replace(scheme=base.scheme, netloc=base.netloc)
    return parsed.geturl()


def linked_log_pages(html: str, entry: Mapping) -> list[tuple[str, str]]:
    """(url, link text) of the start page's links that match ``year_page_pattern``."""
    pattern = entry.get("year_page_pattern")
    if not pattern:
        return []
    page_url = entry["page_url"]
    site = urlparse(page_url).netloc
    seen = {normalise_page_url(u, page_url) for u in (page_url, *entry.get("retired_pages", []))}
    pages = []
    for link in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = normalise_page_url(str(link["href"]), page_url)
        if url not in seen and urlparse(url).netloc == site and re.search(pattern, url):
            seen.add(url)
            pages.append((url, " ".join(link.get_text(" ").split())))
    return pages


def page_text(response) -> str:
    """The text of a complete HTML response, decoded as the page declares."""
    if response.status_code != 200:
        raise InvalidPage(f"HTTP {response.status_code}")
    content_type = next((v for k, v in response.headers.items() if k.lower() == "content-type"), "")
    if content_type and "html" not in content_type.lower():
        raise InvalidPage(f"not an HTML page: {content_type}")
    header = re.search(r"charset=[\"']?([\w.:-]+)", content_type, re.IGNORECASE)
    encoding = (header[1] if header
                else EncodingDetector.find_declared_encoding(response.content, is_html=True) or "utf-8")
    try:
        text = response.content.decode(encoding)
    except (LookupError, UnicodeDecodeError) as error:
        raise InvalidPage(f"cannot decode the page as {encoding}: {error}") from error
    if "<" not in text:
        raise InvalidPage("empty or not an HTML page")
    return text


@dataclass
class LogPage:
    url: str
    link_text: str
    html: str | None = None
    error: Exception | None = None


def read_log_pages(entry: Mapping, fetch, responses: dict | None = None) -> list[LogPage]:
    """The start page and then its year pages, each fetched once.

    ``responses`` maps a URL to a response the caller already has. A page that
    cannot be read carries its error; a failed start page gives no year pages.
    """

    def read(url, link_text):
        try:
            response = (responses or {}).get(url) or fetch("GET", url, allow_redirects=True)
            return LogPage(url, link_text, html=page_text(response))
        except Exception as error:
            return LogPage(url, link_text, error=error)

    start = read(normalise_page_url(entry["page_url"], entry["page_url"]), "")
    if start.html is None:
        return [start]
    return [start, *(read(url, text) for url, text in linked_log_pages(start.html, entry))]


def page_cache_path(cache_dir: str | Path, url: str) -> Path:
    """Where verify_disclosure_files and transform_disclosure_files keep this URL."""
    return Path(cache_dir) / f"{hashlib.sha256(url.encode('utf-8')).hexdigest()}.bytes"


# Reading tables ----------------------------------------------------------------

@dataclass
class PageExtract:
    """What one page gave. ``rows`` sit under ``header`` and are empty when held."""

    header: list[str] = field(default_factory=list)
    rows: list[list[str | None]] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    held: bool = False
    tables: int = 0  # number of log tables recognised


def _error(error_type: str, message: str, **context) -> dict:
    return {"error_type": error_type, "error_message": message, "context": context}


def _text(cell: Tag) -> str:
    """A cell's text. Inline tags join their text; blocks and <br> separate it."""
    parts: list[str] = []

    def walk(node: Tag):
        for child in node.children:
            if isinstance(child, Tag):
                if child.name in ("script", "style"):
                    continue
                block = child.name in _BLOCK_TAGS
                if block:
                    parts.append(" ")
                walk(child)
                if block:
                    parts.append(" ")
            elif type(child) in (NavigableString, CData):
                parts.append(str(child))

    walk(cell)
    return " ".join(_ZERO_WIDTH.sub("", "".join(parts)).split())


def _own_rows(table: Tag) -> list[Tag]:
    return [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]


def _cells(tr: Tag) -> list[Tag]:
    return tr.find_all(["td", "th"], recursive=False)


def _is_merged(cell: Tag) -> bool:
    for name in ("colspan", "rowspan"):
        value = str(cell.get(name, "1")).strip()
        # rowspan="0" spans to the end of the table
        if value.isdigit() and int(value) != 1:
            return True
    return False


def _has_stray_markup(table: Tag, cell: Tag) -> bool:
    """True if an unclosed tag put later rows or cells of this table inside a cell."""
    return any(t.find_parent("table") is table for t in cell.find_all(["tr", "td", "th"]))


def _column_fields(headings: list[str], columns: Mapping[str, str | None]) -> list[tuple]:
    """(canonical field or None, output label, is an ambiguous date) for each heading."""
    listed = {normalize_header(k): v for k, v in columns.items()}
    out = []
    for index, heading in enumerate(headings):
        norm = normalize_header(heading)
        ambiguous = False
        if norm in listed:
            name = listed[norm]
        elif norm in _BARE_DATE:
            name = "date_received" if index == 0 else None
            ambiguous = name is None
        else:
            name = canonicalize_header(heading)
        if name:
            label = FIELD_LABELS[name]
        elif ambiguous:
            label = AMBIGUOUS_DATE_LABEL
        else:
            label = heading or "Unnamed column"
            if canonicalize_header(label):
                # A later step must not map a column that was left out on purpose
                label = "Not used: " + label.replace("/", " or ")
        out.append((name, label, ambiguous))
    return out


def _named_tables(html: str, columns: Mapping):
    """(number, table, rows, texts from the header, mapped columns, is a log)."""
    soup = BeautifulSoup(html, "html.parser")
    log_tables: list[Tag] = []
    for number, table in enumerate(soup.find_all("table"), start=1):
        if any(parent is log for parent in table.parents for log in log_tables):
            continue  # text of the cell that holds it
        rows = [(tr, _cells(tr)) for tr in _own_rows(table)]
        texts = [[_text(c) for c in cells] for _, cells in rows]
        start = next((i for i, row in enumerate(texts) if any(row)), None)
        if start is None:
            continue
        mapped = _column_fields(texts[start], columns)
        fields = {name for name, _, _ in mapped if name}
        is_log = "request_description" in fields and len(fields) >= 3
        if is_log:
            log_tables.append(table)
        yield number, table, rows, texts[start:], mapped, is_log


def log_table_text(html: str, entry: Mapping) -> str:
    """The text of the page's log tables, for change detection."""
    tables = _named_tables(html, entry.get("columns") or {})
    return json.dumps([texts for *_, texts, _, is_log in tables if is_log], ensure_ascii=False)


def extract_page(html: str, entry: Mapping) -> PageExtract:
    """All log tables on one page, combined under one header."""
    result = PageExtract()
    records: list[dict[str, str]] = []
    labels_seen: dict[str, str | None] = {}
    ambiguous = False

    for number, table, rows, texts, mapped, is_log in _named_tables(html, entry.get("columns") or {}):
        headings = texts[0]
        fields = [name for name, _, _ in mapped if name]
        if not is_log:
            if len(set(fields)) >= 2:
                result.errors.append(_error(
                    "NearLogTable", "Table names log columns but is not a log; left out",
                    table=number, header=headings))
            continue

        result.tables += 1
        cells = [c for _, row_cells in rows for c in row_cells]
        if any(_has_stray_markup(table, c) for c in cells):
            result.held = True
            result.errors.append(_error(
                "MalformedTable", "A cell holds rows of its own table (unclosed tags)",
                table=number, header=headings))
            continue
        if any(_is_merged(c) for c in cells):
            result.held = True
            result.errors.append(_error(
                "MergedCells", "Log table has merged cells", table=number, header=headings))
            continue
        clashes = sorted(name for name, n in Counter(fields).items() if n > 1)
        if clashes:
            result.held = True
            result.errors.append(_error(
                "ConflictingColumns", f"Two columns claim {', '.join(clashes)}",
                table=number, header=headings))
            continue

        body = []
        for row in texts[1:]:
            if not any(row) or list(map(normalize_header, row)) == list(map(normalize_header, headings)):
                continue  # blank, or the header printed again
            if len(row) != len(headings):
                result.errors.append(_error(
                    "RowLengthMismatch",
                    f"Row has {len(row)} cells but header has {len(headings)}; left out",
                    table=number, cells=row))
                continue
            body.append(row)

        # Spacer columns have neither a heading nor a value
        keep = [i for i, heading in enumerate(headings) if heading or any(r[i] for r in body)]
        repeats: Counter = Counter()
        labels = []
        for i in keep:
            name, label, is_ambiguous = mapped[i]
            repeats[label] += 1
            if repeats[label] > 1:
                label = f"{label} ({repeats[label]})"
            labels.append(label)
            labels_seen[label] = name
            ambiguous = ambiguous or is_ambiguous
        records += [{label: row[i] for label, i in zip(labels, keep)} for row in body]

    if not result.tables:
        result.held = True
        result.errors.append(_error("NoLogTable", "No log table found on the page"))
    if ambiguous:
        result.errors.append(_error(
            "AmbiguousDateColumn", "Column 'Date' could be the date received or decided; left out"))
    if result.held:
        return result

    # Fixed order, so the order of the tables on the page changes nothing
    result.header = [FIELD_LABELS[name] for name in CANONICAL_COLUMNS if name in labels_seen.values()]
    result.header += sorted(label for label, name in labels_seen.items() if not name)
    result.rows = [[record.get(label) or None for label in result.header] for record in records]
    return result


# Row identity ------------------------------------------------------------------

def normalise_for_key(value: str | None) -> str:
    """NFKC, no invisible characters, no whitespace, case folded."""
    text = _ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", value or ""))
    return "".join(text.split()).casefold()


def _digest(*parts: str) -> str:
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def key_rows(header: list[str], rows: list[list], identity: str) -> tuple[list[list], list[str], list[dict]]:
    """(rows, keys, errors): rows sorted by key, exact repeats collapsed.

    ``identity`` is 'reference' or 'content' (date received and description).
    Rows that share a reference each add a digest of their date received and
    description; rows that are still alike add a digest of the whole row.
    """
    if identity not in _IDENTITIES:
        raise ValueError(f"unknown identity {identity!r}")

    def value(row, name):
        label = FIELD_LABELS[name]
        return normalise_for_key(row[header.index(label)]) if label in header else ""

    def whole(row):
        # Empty cells are left out, so a new column elsewhere on the page changes nothing
        pairs = sorted((label, normalise_for_key(cell)) for label, cell in zip(header, row))
        return _digest(*(part for pair in pairs if pair[1] for part in pair))

    errors: list[dict] = []
    unique: dict[str, list] = {}
    for row in sorted(rows, key=lambda r: [c or "" for c in r]):
        digest = whole(row)
        if digest in unique:
            errors.append(_error("DuplicateHtmlRow", "Row appears more than once; one kept", row=row))
        else:
            unique[digest] = row

    keyed = []
    for digest, row in unique.items():
        request = _digest(value(row, "date_received"), value(row, "request_description"))
        reference = value(row, "foi_reference_id") if identity == "reference" else ""
        if reference:
            key = f"ref:{reference}"
        else:
            key = f"content:{request}"
            if identity == "reference":
                errors.append(_error("MissingReference", "Row has no reference; keyed by content", row=row))
        keyed.append((key, request, digest, row))

    # A shared reference is told apart by what does not change after publication
    shared = {key for key, n in Counter(k for k, *_ in keyed).items() if n > 1}
    keyed = [(f"{key}|{request}" if key in shared and key.startswith("ref:") else key, digest, row)
             for key, request, digest, row in keyed]
    # Only rows still alike need the whole row
    shared = {key for key, n in Counter(k for k, *_ in keyed).items() if n > 1}
    final = sorted((f"{key}|{digest}" if key in shared else key, row) for key, digest, row in keyed)
    return [row for _, row in final], [key for key, _ in final], errors


def html_row_id(page_url: str, key: str) -> str:
    """Published row_id of an HTML row."""
    return compute_row_id(page_url, f"html:{key}")
