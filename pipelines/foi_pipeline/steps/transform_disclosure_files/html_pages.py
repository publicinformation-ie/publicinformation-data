"""The ``html`` branch of transform_disclosure_files.

Each listed log page becomes one record read from the copy that
find_disclosure_files saved. The previous committed record is the reference: an
update that would remove or re-identify a row holds the page, which keeps that
record as it was until a reviewer edits html_logs.json.

Names are withheld before a row is keyed, stored or logged, and so is decision
text the pipeline does not recognise, which can name people.

Names inside other cells are removed by the body's ``redactions``. Rows are keyed
first, so adding an entry changes no key. No error carries row text for a body
that has any entry.
"""
import datetime
import hashlib
from pathlib import Path

from lib.file_utils import append_errors, read_json, write_json
from lib.html_log_tables import (
    FIELD_LABELS,
    extract_page,
    key_rows,
    listed_entry,
    normalise_decision,
    normalise_for_key,
    normalise_page_url,
    page_cache_path,
)
from lib.redact_emails import redact_emails
from lib.redact_personal import redact_personal
from lib.redaction_key import fingerprint
from lib.requester_type_map import is_wholly_requester_type
from lib.status_map import canonicalize_status

STEP_NAME = "transform_disclosure_files"
NAME_PLACEHOLDER = "[name removed]"
WITHHELD = "[withheld]"
# Marks this module's errors.json entries, which are replaced when a body is read again
ERROR_SOURCE = "html_log"

_REQUESTER = FIELD_LABELS["requester_type"]
_DECISION = FIELD_LABELS["decision_status"]
_REQUEST_FIELDS = tuple(FIELD_LABELS[f] for f in ("foi_reference_id", "date_received", "request_description"))
_DESCRIPTION = FIELD_LABELS["request_description"]


def redact_html_rows(header: list[str], rows: list[list], keep: list[str]) -> list[list]:
    """A requester value that is not wholly known categories, or allowed, is not stored."""
    allowed = {" ".join(v.split()) for v in keep}
    requester = header.index(_REQUESTER) if _REQUESTER in header else None

    def cell(index, value):
        if not isinstance(value, str):
            return value
        if index == requester:
            text = " ".join(value.split())
            if text and text not in allowed and not is_wholly_requester_type(text):
                return NAME_PLACEHOLDER
        return redact_emails(redact_personal(value))

    return [[cell(i, v) for i, v in enumerate(row)] for row in rows]


def apply_decisions(header: list[str], rows: list[list], decisions: dict[str, str]) -> None:
    """Replace, in place, each decision the body's list names with its status.

    The page's wording is not kept: later steps read the status as any other.
    """
    if _DECISION not in header:
        return
    column = header.index(_DECISION)
    wanted = {normalise_decision(text): status for text, status in decisions.items()}
    for row in rows:
        if row[column]:
            row[column] = wanted.get(normalise_decision(row[column]), row[column])


def withhold_decisions(header: list[str], rows: list[list]) -> set[int]:
    """Empty, in place, each decision canonicalize_status cannot map.

    Returns the ids of the rows emptied, so they can be found again after keying.
    """
    if _DECISION not in header:
        return set()
    column, emptied = header.index(_DECISION), set()
    for row in rows:
        if row[column] and row[column].strip() and not canonicalize_status(row[column]):
            row[column] = None
            emptied.add(id(row))
    return emptied


def _safe_cell(value: str, keep: set[str]) -> str:
    """One cell of a row whose columns cannot be told apart, so any could be the requester.

    Kept: categories, decisions, references and dates, and text too long to be a
    name (the description).
    """
    words = value.split()
    text = " ".join(words)
    if (not words or text in keep or is_wholly_requester_type(text) or canonicalize_status(text)
            or (len(words) <= 4 and any(c.isdigit() for c in text)) or len(words) >= 8):
        return redact_emails(redact_personal(value))
    return WITHHELD


def _safe_context(context: dict, entry: dict) -> dict:
    if "cells" not in context:
        return context
    if entry.get("redactions"):
        # Any cell may hold a listed name, so only categories and single tokens with a digit stay
        return {**context, "cells": [c if is_wholly_requester_type(c)
                                     or (len(c.split()) == 1 and any(x.isdigit() for x in c))
                                     else WITHHELD if c.strip() else c for c in context["cells"]]}
    keep = {" ".join(v.split()) for v in entry.get("requester_keep", [])}
    return {**context, "cells": [_safe_cell(c, keep) for c in context["cells"]]}


def _key_problem_context(context: dict, header: list, entry: dict) -> dict:
    if "row" not in context or not entry.get("redactions"):
        return context
    reference, received, _ = _REQUEST_FIELDS
    return {"reference": _field(header, context["row"], reference),
            "date_received": _field(header, context["row"], received)}


# Redactions --------------------------------------------------------------------

def _collapsed(value: str | None) -> str:
    return " ".join((value or "").split())


def _fingerprint(text: str) -> str:
    """Keyed: the text holds the names, so a plain hash of it could be guessed."""
    return fingerprint(hashlib.sha256(text.encode("utf-8")).hexdigest())


def _spans_fit(spans: list, length: int) -> bool:
    """In bounds, in order and not overlapping."""
    end = 0
    for start, stop in spans:
        if not end <= start < stop <= length:
            return False
        end = stop
    return True


def _cut(text: str, spans: list) -> str:
    if spans == [[0, len(text)]]:  # the text identifies someone without a name
        return WITHHELD
    for start, stop in reversed(spans):
        text = text[:start] + NAME_PLACEHOLDER + text[stop:]
    return text


def _marker(entry: dict, header: list, row: list) -> dict:
    """What a record keeps about a redacted row. ``request`` is taken before the name goes."""
    return {"text_fingerprint": entry["text_fingerprint"], "spans": entry["spans"],
            "request": _request(header, row)}


def _by_hash(redactions: list[dict]) -> dict[str, dict]:
    return {e["text_fingerprint"]: e for e in redactions}


def _redact_rows(header: list, keys: list[str], rows: list[list], url: str,
                 redactions: list[dict]) -> tuple[dict, list[str]]:
    """Redact rows read from a page, in place. Returns (markers by key, problems).

    A row whose text is listed for another row of the body is redacted too, so
    the same text cannot be published from a second page.
    """
    listed: dict[str, list[dict]] = {}
    for item in redactions:
        if normalise_page_url(item["page_url"], item["page_url"]) == url:
            listed.setdefault(item["row_key"], []).append(item)
    by_hash = _by_hash(redactions)
    column = header.index(_DESCRIPTION) if _DESCRIPTION in header else None
    markers, problems = {}, []

    def problem(key, what):
        problems.append(f"redaction for row {key} on {url}: {what}")

    for key in sorted(set(listed) - set(keys)):
        problem(key, "no row has this key")
    for key, row in zip(keys, rows):
        text = _collapsed(row[column]) if column is not None else ""
        items = listed.get(key, [])
        if len(items) > 1:
            problem(key, "more than one entry")
        item = items[0] if items else by_hash.get(_fingerprint(text))
        if item is None:
            continue
        if column is None or _fingerprint(text) != item["text_fingerprint"]:
            problem(key, "text_fingerprint does not match the description")
        elif not _spans_fit(item["spans"], len(text)):
            problem(key, "spans are out of bounds, out of order or overlap")
        else:
            markers[key] = _marker(item, header, row)
            row[column] = _cut(text, item["spans"])
    return markers, problems


def _scrub(record: dict, redactions: list[dict], errors: "_Errors") -> dict:
    """A stored record that is kept as it was, without any name listed since it was written.

    Where the stored text is not the text an entry was made from, the name cannot
    be located, so the whole description is withheld.
    """
    if not redactions:
        return record
    body_id, url = record["public_body_id"], record["file_url"]
    header, keys = record["rows"][0], record["row_keys"]
    listed = {e["row_key"]: e for e in redactions
              if normalise_page_url(e["page_url"], e["page_url"]) == url}
    by_hash = _by_hash(redactions)
    for key in sorted(set(listed) - set(keys[1:])):
        errors.add("HtmlRedactionNotInStoredRecord",
                   "The stored record has no row with this key; check that it does not hold "
                   "the name under another key", body_id, url, key=key)
    if _DESCRIPTION not in header:
        return record
    column = header.index(_DESCRIPTION)
    rows, markers = [header], dict(record.get("redactions", {}))
    for key, row in zip(keys[1:], record["rows"][1:]):
        row = list(row)
        rows.append(row)
        text = _collapsed(row[column])
        item = listed.get(key) or by_hash.get(_fingerprint(text))
        done = markers.get(key)
        if item is None or not text or (
                done and (done["text_fingerprint"], done["spans"]) == (item["text_fingerprint"], item["spans"])):
            continue
        marker = _marker(item, header, row)
        if done:
            marker["request"] = done["request"]
        markers[key] = marker
        if _fingerprint(text) == item["text_fingerprint"] and _spans_fit(item["spans"], len(text)):
            row[column] = _cut(text, item["spans"])
        else:
            row[column] = NAME_PLACEHOLDER
            errors.add("HtmlRedactionWithheldCell",
                       "Stored text does not fit the redaction; the whole description is withheld",
                       body_id, url, key=key)
    return {**record, "rows": rows, **({"redactions": markers} if markers else {})}


def _field(header: list, row: list, label: str) -> str | None:
    return row[header.index(label)] if label in header else None


def _describe(record: dict, keys: list[str], with_text: bool) -> list[dict]:
    """The rows behind ``keys``, for the reviewer. Stored rows hold no requester names."""
    header = record["rows"][0]
    by_key = dict(zip(record["row_keys"][1:], record["rows"][1:]))
    reference, received, description = _REQUEST_FIELDS
    return [{
        "key": key,
        "reference": _field(header, by_key[key], reference),
        "date_received": _field(header, by_key[key], received),
        **({"description": (_field(header, by_key[key], description) or "")[:200]}
           if with_text else {}),
    } for key in keys]


def _request(header: list, row: list) -> str | None:
    """What makes two rows on different pages the same request. None: cannot tell."""
    request = tuple(normalise_for_key(_field(header, row, label)) for label in _REQUEST_FIELDS)
    return _fingerprint("\x1f".join(request)) if any(request[1:]) else None


def _identity(record: dict, key: str, row: list) -> str | None:
    """``_request`` of the row as it was before any redaction."""
    marker = record.get("redactions", {}).get(key)
    return marker["request"] if marker else _request(record["rows"][0], row)


def _redact_repeats(records: list[dict], errors: "_Errors") -> None:
    """A repeat of a redacted request is redacted too, whichever copy is published."""
    redacted: dict[str, tuple] = {}
    for record in records:
        header = record["rows"][0]
        for key, row in zip(record["row_keys"][1:], record["rows"][1:]):
            marker = record.get("redactions", {}).get(key)
            if marker and marker["request"]:
                redacted.setdefault(marker["request"], (_field(header, row, _DESCRIPTION), marker))
    for record in records:
        header = record["rows"][0]
        for key, row in zip(record["row_keys"][1:], record["rows"][1:]):
            if key in record.get("redactions", {}):
                continue
            found = redacted.get(_request(header, row) or "")
            if found:
                row[header.index(_DESCRIPTION)] = found[0]
                record.setdefault("redactions", {})[key] = found[1]
                errors.add("HtmlRedactionFromRepeat",
                           "Row repeats a redacted request and has no entry of its own; redacted",
                           record["public_body_id"], record["file_url"], key=key)


class _Errors(list):
    def add(self, error_type: str, message: str, body_id: int, url: str | None = None, **context):
        context = {"source": ERROR_SOURCE, "public_body_id": body_id, **context}
        if url:
            context["file_url"] = url
        self.append({
            "step": STEP_NAME,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "error_type": error_type,
            "error_message": message,
            "context": context,
        })


class _Held(Exception):
    """The page must keep its previous record.

    ``record`` and ``computed`` hold what was read, when the page could be read.
    """

    def __init__(self, reason: str, missing: list[str] = (), record: dict | None = None,
                 computed: list[str] | None = None):
        super().__init__(reason)
        self.reason, self.missing, self.record = reason, list(missing), record
        self.computed = computed


def _read_page(item: dict, entry: dict, path: Path, previous: dict | None,
               body_keys: set, errors: _Errors) -> tuple[dict, list[str]]:
    """(new record, keys as computed before aliases). Raises _Held."""
    body_id, url = item["public_body_id"], item["file_url"]
    if not path.exists():
        raise _Held("CachedPageMissing: no saved copy of the page")
    try:
        extract = extract_page(path.read_text(encoding="utf-8"), entry)
    except Exception as error:
        raise _Held(f"{type(error).__name__}: {error}") from error
    redactions = entry.get("redactions", [])
    for problem in extract.errors:
        errors.add(problem["error_type"], problem["error_message"], body_id, url,
                   **_safe_context(problem["context"], entry))
    if extract.held:
        raise _Held("The page cannot be read safely: "
                    + ", ".join(sorted({e["error_type"] for e in extract.errors})))

    rows = redact_html_rows(extract.header, extract.rows, entry.get("requester_keep", []))
    apply_decisions(extract.header, rows, entry.get("decisions", {}))
    withheld = withhold_decisions(extract.header, rows)
    rows, computed, problems = key_rows(extract.header, rows, entry["identity"])
    for problem in problems:
        errors.add(problem["error_type"], problem["error_message"], body_id, url,
                   **_key_problem_context(problem["context"], extract.header, entry))

    old_keys = previous["row_keys"][1:] if previous else []
    # An alias points at a published key: of this page, or anything when nothing is published
    aliases = {new: old for new, old in entry.get("row_aliases", {}).items()
               if old in old_keys or not body_keys}
    keys = [aliases.get(key, key) for key in computed]
    if len(set(keys)) != len(keys):
        raise _Held("row_aliases would give two rows the same key")

    # Keys are settled; only now do listed names go
    distinct = {tuple(map(normalise_for_key, row)) for row in rows}
    markers, problems = _redact_rows(extract.header, keys, rows, url, redactions)
    if len({tuple(map(normalise_for_key, row)) for row in rows}) < len(distinct):
        problems.append(f"redaction on {url} would make different rows identical: "
                        + ", ".join(sorted(markers)))

    # Reviewed rows that repeat a request published under another key
    repeats = {e["row_key"] for e in entry.get("repeat_rows", [])
               if normalise_page_url(e["page_url"], e["page_url"]) == url}
    for key in sorted(repeats - set(keys)):
        errors.add("HtmlRepeatRowUnmatched", "repeat_rows entry matches no row", body_id, url, key=key)

    pairs = sorted((key, row) for key, row in zip(keys, rows) if key not in repeats)
    markers = {k: v for k, v in markers.items() if k not in repeats}
    removed = set(entry.get("removed_rows", [])) | repeats
    record = {**item, "sheet_name": None,
              "rows": [extract.header, *(row for _, row in pairs)],
              "row_keys": [None, *(key for key, _ in pairs)]}
    if markers:
        record["redactions"] = markers
    emptied = [(key, row) for key, row in pairs if id(row) in withheld]
    if emptied:
        record["withheld_decision_keys"] = [key for key, _ in emptied]
    for key, row in emptied:
        errors.add("HtmlDecisionWithheld",
                   "Decision is not a recognised status; left empty. Check the page",
                   body_id, url, key=key,
                   reference=_field(extract.header, row, FIELD_LABELS["foi_reference_id"]))
    gone = set((previous or {}).get("removed_row_keys", [])) | (removed & set(old_keys))
    if gone - set(keys):
        record["removed_row_keys"] = sorted(gone - set(keys))

    missing = [key for key in old_keys if (key not in set(keys) or key in repeats) and key not in removed]
    if missing:
        problems.insert(0, "Published rows are missing from the page")
    if problems:
        raise _Held("; ".join(problems), missing, record, computed)
    return record, computed


def _drop_repeats(fresh: list[dict], previous: dict, unchanged: list[dict], errors: _Errors) -> None:
    """A request is published from one page: the one that had it first.

    Only rows new to their page are dropped, so nothing published can go. Rows
    are compared as they were before redaction.
    """
    claimed: dict[tuple, str] = {}
    published = {url: set(r["row_keys"][1:]) for url, r in previous.items()}
    for record in unchanged:
        for key, row in zip(record["row_keys"][1:], record["rows"][1:]):
            claimed.setdefault(_identity(record, key, row), record["file_url"])
    for record in fresh:
        for key, row in zip(record["row_keys"][1:], record["rows"][1:]):
            if key in published.get(record["file_url"], ()):
                claimed.setdefault(_identity(record, key, row), record["file_url"])
    for record in fresh:
        url, header = record["file_url"], record["rows"][0]
        kept = [(None, header)]
        for key, row in zip(record["row_keys"][1:], record["rows"][1:]):
            request = _identity(record, key, row)
            first = claimed.setdefault(request, url) if request else url
            if first == url or key in published.get(url, ()):
                kept.append((key, row))
            else:
                errors.add("DuplicateAcrossHtmlPages",
                           "Request is already published from another page; left out",
                           record["public_body_id"], url, first_file_url=first, key=key,
                           reference=_field(header, row, FIELD_LABELS["foi_reference_id"]),
                           date_received=_field(header, row, FIELD_LABELS["date_received"]))
        record["row_keys"] = [key for key, _ in kept]
        record["rows"] = [row for _, row in kept]
        markers = {k: v for k, v in record.pop("redactions", {}).items() if k in record["row_keys"]}
        if markers:
            record["redactions"] = markers


def _body_records(body_id: int, entry: dict | None, items: list[dict], carried: list[dict],
                  previous: dict, untouched: list[dict], known_pages: set, cache_dir: Path,
                  errors: _Errors) -> list[dict]:
    """The records of one body's pages. ``previous`` maps URL to its committed record."""
    if entry is None:
        for url in sorted({i["file_url"] for i in items} | {r["file_url"] for r in carried}):
            errors.add("HtmlLogNotListed", "Body is not listed; page not published", body_id, url)
        return []

    body_keys = {key for r in previous.values() for key in r["row_keys"][1:]}
    fresh, unchanged, computed = [], [], set()
    all_read = not carried and not untouched

    redactions = entry.get("redactions", [])
    # An entry for no page of the body (a mistyped URL) must not let its name through
    pages = known_pages | set(entry.get("retired_pages", []))
    stray = [f"redaction for row {e['row_key']} on {e['page_url']}: no such page"
             for e in redactions
             if normalise_page_url(e["page_url"], e["page_url"]) not in pages]

    for record in carried:
        if record["file_url"] in entry.get("retired_pages", []):
            continue
        errors.add("HtmlLogPageMissing", "Page is not in the input; published record kept",
                   body_id, record["file_url"])
        unchanged.append(_scrub(record, redactions, errors))

    for item in sorted(items, key=lambda i: i["file_url"]):
        url, before = item["file_url"], previous.get(item["file_url"])
        path = page_cache_path(cache_dir, url)
        try:
            record, keys = _read_page(item, entry, path, before, body_keys, errors)
            if stray:
                raise _Held("; ".join(stray), record=record, computed=keys)
            fresh.append(record)
            computed.update(keys)
        except _Held as held:
            context = {"reason": held.reason}
            if held.missing:
                with_text = not redactions
                context["missing"] = _describe(before, held.missing, with_text)
                known = set(before["row_keys"])
                context["new"] = _describe(held.record, [k for k in held.record["row_keys"][1:]
                                                         if k not in known], with_text)
            if held.computed is not None:
                computed.update(held.computed)
            else:
                all_read = False
            errors.add("HtmlLogHeld", "Page held; its published rows are unchanged",
                       body_id, url, **context)
            if before:
                unchanged.append({**_scrub(before, redactions, errors), "held": True})

    # A list entry can only be judged against every page of the body
    if all_read:
        seen = body_keys | {k for r in previous.values() for k in r.get("removed_row_keys", [])}
        for new, old in entry.get("row_aliases", {}).items():
            if (body_keys and old not in body_keys) or new not in computed:
                errors.add("HtmlRowAliasUnmatched", "row_aliases entry matches no row",
                           body_id, new_key=new, old_key=old)
        for key in entry.get("removed_rows", []):
            if previous and key not in seen:
                errors.add("HtmlRemovedRowUnmatched", "removed_rows entry matches no row",
                           body_id, key=key)

    _redact_repeats(unchanged + fresh, errors)
    _drop_repeats(fresh, previous, untouched + unchanged, errors)
    return fresh + unchanged


def drops_all_pages(previous: list[dict], html_logs: dict, public_body_id: int) -> bool:
    """True when everything this step holds for the body is pages it may no longer publish.

    Such a body can have no input at all, and must still be processed to be dropped.
    """
    return (bool(previous) and listed_entry(html_logs, public_body_id) is None
            and all(r.get("file_type") == "html" for r in previous))


def _forget_errors(step_dir: Path, body_ids: set) -> None:
    """Drop earlier HTML errors of bodies read again, so a released page stops reporting."""
    path = step_dir / "errors.json"
    old = read_json(path)
    kept = [e for e in old
            if not (e.get("context", {}).get("source") == ERROR_SOURCE
                    and e["context"].get("public_body_id") in body_ids)]
    if kept != old:
        write_json(path, kept)


def html_records(items: list[dict], previous: list[dict], html_logs: dict, cache_dir: Path,
                 step_dir: Path, writer) -> list[dict]:
    """Records for the HTML pages this run has to read, sorted by body and URL.

    ``items`` are all HTML records of the input, ``previous`` this step's
    committed records. Pages the writer already holds are left alone.
    """
    previous = [r for r in previous if r.get("file_type") == "html"]
    in_input = {i["file_url"] for i in items}
    pending = [i for i in items
               if i.get("verification_status") not in ("rejected", "unverified")
               and not writer.is_processed(i["file_url"])]
    carried = [r for r in previous
               if r["file_url"] not in in_input and not writer.is_processed(r["file_url"])]
    bodies = {r["public_body_id"] for r in pending + carried}
    if not bodies:
        return []

    errors = _Errors()
    records = []
    for body_id in sorted(bodies):
        def of_body(rows):
            return [r for r in rows if r.get("public_body_id") == body_id]

        untouched = [r for r in of_body(writer.results) if r.get("file_type") == "html"]
        records += sorted(_body_records(
            body_id, listed_entry(html_logs, body_id), of_body(pending), of_body(carried),
            {r["file_url"]: r for r in of_body(previous)}, untouched,
            {r["file_url"] for r in of_body(items) + of_body(previous) + untouched},
            cache_dir, errors),
            key=lambda r: r["file_url"])

    _forget_errors(step_dir, bodies)
    append_errors(step_dir, errors)
    return records
