#!/usr/bin/env python3
import argparse
import csv
import datetime
import fcntl
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import append_error, read_json, write_json, write_status, IncrementalWriter
from lib.html_log_tables import listed_entry, load_pipeline_html_logs
from lib.http_utils import fetch
from lib.tabular_files import read_csv, read_ods

STEP_NAME = "verify_disclosure_files"
EXCLUSION_SIGNAL = "manual_exclusion"
EXCLUSIONS_FILE = "excluded_files.json"

TIER_A = [
    "disclosure log",
    "foi log",
    "foi disclosure",
    "non-personal foi",
    "freedom of information disclosure",
]

TIER_B = [
    "freedom of information",
    "date received",
    "date of decision",
    "decision",
    "request reference",
    "foi",
]

NON_FOI_URL_PATTERNS: list[str] = [
    "calendar",
    "visitor number",
    "faq",
    "frequently asked questions",
]

# Matched against the file name and link text only: in a document's own text these
# phrases also appear in guides on how to make a request. For logs whose text holds
# too few keywords: the Department of Health names its logs "freedom of information
# requests quarter N", Coimisiún na Meán "FOILOG", Grangegorman and the Digital Hub
# "FOI request log", the Medical Council "Q1 quarterly log", and Údarás na Gaeltachta
# "Loga Nochta" (disclosure log).
LOG_NAME_PATTERN = re.compile(
    r"freedom of information requests quarter [1-4]\b|\bfoilog\b"
    r"|\bfoi request logs?\b|\bq[1-4] quarterly log\b|\bloga nochta(dh)?\b", re.IGNORECASE)

# Each tuple: ALL phrases must appear in content (lowercased) to trigger rejection.
# Used for document types that can't be reliably identified by URL alone.
NON_FOI_CONTENT_PATTERNS: list[tuple[str, ...]] = [
    ("relevant sections of foi acts", "reason for decision", "decision maker"),
]


def _is_non_foi_document(file_url: str, link_text: str | None, text: str | None) -> bool:
    """Return True if URL/filename or content patterns indicate a non-FOI disclosure document.

    Checked before _score_text so that non-FOI files cannot be rescued by the URL fallback.
    """
    url_text = _normalize_url_text(file_url, link_text or "").lower()
    for pattern in NON_FOI_URL_PATTERNS:
        if pattern in url_text:
            return True
    if text:
        text_lower = text.lower()
        for required_phrases in NON_FOI_CONTENT_PATTERNS:
            if all(phrase in text_lower for phrase in required_phrases):
                return True
    return False


class DisclosureFileCache:
    """Thread-safe download cache keyed by SHA256(url), shared with transform_disclosure_files."""

    def __init__(self, cache_dir):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _url_hash(self, file_url):
        return hashlib.sha256(file_url.encode("utf-8")).hexdigest()

    def _get_cache_path(self, file_url):
        return self.cache_dir / f"{self._url_hash(file_url)}.bytes"

    def _get_lock_path(self, file_url):
        return self.cache_dir / f"{self._url_hash(file_url)}.lock"

    def _acquire_lock(self, lock_path, timeout=300):
        lock_file = open(lock_path, "w")
        start = time.time()
        while time.time() - start < timeout:
            try:
                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return lock_file
            except (IOError, OSError):
                time.sleep(0.1)
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lock_file
        except (IOError, OSError):
            lock_file.close()
            return None

    def _release_lock(self, lock_file):
        try:
            fcntl.flock(lock_file, fcntl.LOCK_UN)
            lock_file.close()
        except Exception:
            pass

    def get_file_path(self, file_url, step_dir):
        """Return path to cached file, downloading if not present."""
        cache_path = self._get_cache_path(file_url)

        if cache_path.exists():
            try:
                with open(cache_path, "rb") as f:
                    f.read(1)
                return cache_path
            except (IOError, OSError):
                cache_path.unlink(missing_ok=True)

        lock_file = self._acquire_lock(self._get_lock_path(file_url))
        if lock_file is None:
            raise RuntimeError(f"Could not acquire lock for {file_url} after timeout")
        try:
            if cache_path.exists():
                try:
                    with open(cache_path, "rb") as f:
                        f.read(1)
                    return cache_path
                except (IOError, OSError):
                    cache_path.unlink(missing_ok=True)

            temp_fd, temp_path = tempfile.mkstemp(dir=str(self.cache_dir))
            try:
                response = fetch("GET", file_url, allow_redirects=True)
                if not response.ok:
                    raise DownloadError(f"HTTP {response.status_code} for {file_url}")
                with os.fdopen(temp_fd, "wb") as f:
                    f.write(response.content)
                os.replace(temp_path, str(cache_path))
                return cache_path
            except Exception as e:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                    "context": {"file_url": file_url},
                })
                raise DownloadError(str(e)) from e
        finally:
            self._release_lock(lock_file)


class DownloadError(Exception):
    pass


def _extract_text_pdf(file_bytes):
    """Extract first-page text via pdfplumber text layer. Returns str or None."""
    import pdfplumber
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            if not pdf.pages:
                return None
            return pdf.pages[0].extract_text() or ""
    except Exception:
        return None


def _extract_text_xlsx(file_bytes):
    """Collect up to 100 cell values from first sheet of an XLSX. Returns str or None."""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        cells = []
        for row in ws.iter_rows(values_only=True):
            for cell in row:
                if cell is not None:
                    cells.append(str(cell))
                    if len(cells) >= 100:
                        break
            if len(cells) >= 100:
                break
        return " ".join(cells)
    except Exception:
        return None


def _extract_text_xls(file_bytes):
    """Collect up to 100 cell values from first sheet of an XLS. Returns str or None."""
    import xlrd
    try:
        try:
            wb = xlrd.open_workbook(file_contents=file_bytes)
        except xlrd.XLRDError as e:
            # Some bodies save a CSV export with an .xls extension.
            if "Expected BOF record" in str(e):
                return _extract_text_csv(file_bytes)
            raise
        ws = wb.sheets()[0]
        cells = []
        for row_idx in range(ws.nrows):
            for col_idx in range(ws.ncols):
                val = ws.cell_value(row_idx, col_idx)
                if val is not None and str(val).strip():
                    cells.append(str(val))
                    if len(cells) >= 100:
                        break
            if len(cells) >= 100:
                break
        return " ".join(cells)
    except Exception:
        return None


def _extract_text_csv(file_bytes):
    """Collect up to 100 cell values from CSV bytes. Returns str or None."""
    if b"\x00" in file_bytes:
        return None
    text = file_bytes.decode("utf-8", errors="replace")
    cells = [c for row in csv.reader(io.StringIO(text)) for c in row if c.strip()]
    return " ".join(cells[:100])


def _extract_text_docx(file_bytes):
    """Collect up to 100 non-empty paragraphs of a DOCX, table cells included. Returns str or None."""
    import docx
    from docx.oxml.ns import qn
    from lib.docx_text import paragraph_text
    try:
        body = docx.Document(io.BytesIO(file_bytes)).element.body
        texts = []
        for p in body.iter(qn("w:p")):
            text = paragraph_text(p).strip()
            if text:
                texts.append(text)
                if len(texts) >= 100:
                    break
        return " ".join(texts)
    except Exception:
        return None


# A Word request form uses the same wording as a log, so it would score as one
_REQUEST_FORM_PATTERN = re.compile(r"\b(application|request) form\b", re.IGNORECASE)


def _is_docx_request_form(file_url, link_text, file_bytes):
    """True if the name, the link or the title of a DOCX says it is a request form.

    The title is the paragraphs above the first table and that table's first row:
    further down, a log may mention a form in a request's description.
    """
    if _REQUEST_FORM_PATTERN.search(_normalize_url_text(file_url, link_text or "")):
        return True
    import docx
    from docx.oxml.ns import qn
    from lib.docx_text import paragraph_text
    try:
        body = docx.Document(io.BytesIO(file_bytes)).element.body
    except Exception:
        return False  # not readable here: scored, and logged by the transform
    title = []
    for child in body.iterchildren():
        if child.tag == qn("w:tbl"):
            first = child.find(qn("w:tr"))
            if first is not None:
                title.extend(paragraph_text(p) for p in first.iter(qn("w:p")))
            break
        title.extend(paragraph_text(p) for p in child.iter(qn("w:p")))
    return bool(_REQUEST_FORM_PATTERN.search(" ".join(" ".join(title).split())))


def _score_text(text):
    """Returns (verification_status, verification_signal).

    Tier A: one strong phrase → "verified"
    Tier B: two or more weak phrases → "verified"
    No text: "unverified"
    Text present, no match: "rejected"
    """
    if not text or not text.strip():
        return "unverified", None
    text_lower = text.lower()
    # Find the longest matching Tier A phrase
    tier_a_matches = [phrase for phrase in TIER_A if phrase in text_lower]
    if tier_a_matches:
        # Return the longest match to prioritize more specific phrases
        longest = max(tier_a_matches, key=len)
        return "verified", longest
    tier_b_matches = [phrase for phrase in TIER_B if phrase in text_lower]
    if len(tier_b_matches) >= 2:
        return "verified", ", ".join(tier_b_matches[:2])
    return "rejected", None


def _normalize_url_text(file_url, link_text):
    """Normalize URL path + link_text for keyword scanning.

    Replaces URL separators with spaces so "foi-disclosure-log" → "foi disclosure log",
    making it easier to match against keyword lists.
    """
    import urllib.parse
    parsed = urllib.parse.urlparse(file_url)
    path = parsed.path
    # Replace common separators with spaces
    path = urllib.parse.unquote(path)
    for ch in ["-", "_", "."]:
        path = path.replace(ch, " ")
    combined = f"{path} {link_text or ''}".strip()
    return combined


def load_exclusions(step_dir) -> dict[str, dict]:
    """Read excluded_files.json ({file_url: {reason, class, date}}). Missing file is {}."""
    path = Path(step_dir) / EXCLUSIONS_FILE
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise ValueError(f"{EXCLUSIONS_FILE} is not valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"{EXCLUSIONS_FILE} must be a JSON object keyed by file URL")
    for url, entry in data.items():
        if not isinstance(entry, dict):
            raise ValueError(f"{EXCLUSIONS_FILE}: entry for {url} must be an object")
        reason = entry.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{EXCLUSIONS_FILE}: entry for {url} needs a non-empty reason")
        if entry.get("class") != "not_foi_log":
            raise ValueError(f"{EXCLUSIONS_FILE}: entry for {url} must have class 'not_foi_log'")
        date = entry.get("date")
        try:
            if not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
                raise ValueError
            datetime.date.fromisoformat(date)
        except ValueError:
            raise ValueError(f"{EXCLUSIONS_FILE}: entry for {url} needs a date as YYYY-MM-DD") from None
    return data


def _sync_exclusions(writer, exclusions, input_urls, public_body=None):
    """Apply the exclusion list to records already in writer.results.

    Listed URLs become rejected/manual_exclusion; records carrying that signal
    whose URL is no longer listed are deleted so they are verified again. Other
    records are untouched. Changed bodies are marked dirty.

    On a scoped run (public_body set) only that body's records may change and
    the unknown-URL warning is skipped: input_urls is a one-body subset, so a
    URL for another body cannot be told apart from a typo.
    """
    known = set()
    kept = []
    for rec in writer.results:
        url = rec.get("file_url")
        known.add(url)
        in_scope = public_body is None or rec.get("public_body_id") == public_body
        if in_scope and url in exclusions and rec.get("verification_signal") != EXCLUSION_SIGNAL:
            rec["verification_status"] = "rejected"
            rec["verification_signal"] = EXCLUSION_SIGNAL
            writer.dirty_body_ids.add(rec.get("public_body_id"))
        elif (in_scope and url not in exclusions
              and rec.get("verification_signal") == EXCLUSION_SIGNAL):
            writer.processed_keys.discard(url)
            writer.dirty_body_ids.add(rec.get("public_body_id"))
            continue
        kept.append(rec)
    writer.results[:] = kept
    if public_body is None:
        for url in exclusions:
            if url not in known and url not in input_urls:
                print(f"WARNING: excluded_files.json lists a URL not in the input: {url}")


def _log(step_dir, error_type, message, item):
    append_error(step_dir, {
        "step": STEP_NAME,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": {"file_url": item["file_url"], "public_body_id": item.get("public_body_id")},
    })


def _verify_listed(item, step_dir, entry, before):
    """The record for a page, or for a file the list keeps out; None to verify as usual."""
    if item["file_type"] == "html":
        if entry:
            return {**item, "verification_status": "verified", "verification_signal": "html_listed"}
        _log(step_dir, "HtmlLogNotListed", "Page record of a body not on the HTML log list", item)
        return {**item, "verification_status": "unverified",
                "verification_signal": "html_log_not_listed"}
    if not entry or entry.get("linked_files", "hold") == "extract":
        return None
    if (before and before.get("verification_status") == "rejected"
            and before.get("verification_signal") != EXCLUSION_SIGNAL):
        return {**item, "verification_status": "rejected",
                "verification_signal": before.get("verification_signal")}
    _log(step_dir, "HtmlLogLinkedFile",
         "File linked from a body read from HTML; not extracted, needs review", item)
    return {**item, "verification_status": "unverified", "verification_signal": "html_log_listed"}


def _verify_one(item, cache, step_dir, exclusions=None, entry=None, before=None):
    """Download and verify a single file. Returns None on download failure, result record on success."""
    file_url = item["file_url"]
    file_type = item["file_type"]

    if exclusions and file_url in exclusions:
        return {**item, "verification_status": "rejected", "verification_signal": EXCLUSION_SIGNAL}

    listed = _verify_listed(item, step_dir, entry, before)
    if listed:
        return listed

    try:
        cached_path = cache.get_file_path(file_url, step_dir)
        file_bytes = cached_path.read_bytes()
    except DownloadError:
        # Download failures are not marked as processed; they will be retried
        return None

    try:
        if file_type == "pdf":
            text = _extract_text_pdf(file_bytes)
        elif file_type == "xlsx":
            text = _extract_text_xlsx(file_bytes)
        elif file_type == "xls":
            text = _extract_text_xls(file_bytes)
        elif file_type == "docx":
            text = _extract_text_docx(file_bytes)
        elif file_type == "csv":
            rows, _ = read_csv(file_bytes)
            text = " ".join([c for row in rows for c in row if c][:100])
        elif file_type == "ods":
            sheets = read_ods(file_bytes)
            cells = [str(c) for row in (sheets[0][2] if sheets else []) for c in row if c is not None]
            text = " ".join(cells[:100])
        else:
            text = None

        if _is_non_foi_document(file_url, item.get("link_text"), text) or (
                file_type == "docx"
                and _is_docx_request_form(file_url, item.get("link_text"), file_bytes)):
            return {**item, "verification_status": "rejected", "verification_signal": "non_foi_pattern"}

        status, signal = _score_text(text)

        # If content scoring is rejected or unverified, try URL/link_text as fallback
        if status in ("rejected", "unverified"):
            url_text = _normalize_url_text(file_url, item.get("link_text", ""))
            url_status, url_signal = _score_text(url_text)
            if url_status == "verified":
                status, signal = url_status, f"url:{url_signal}"
            elif LOG_NAME_PATTERN.search(url_text):
                status, signal = "verified", f"url:{LOG_NAME_PATTERN.search(url_text)[0].lower()}"

        return {**item, "verification_status": status, "verification_signal": signal}
    except Exception as e:
        append_error(step_dir, {
            "step": STEP_NAME,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "error_type": type(e).__name__,
            "error_message": str(e),
            "context": {"file_url": file_url},
        })
        # Extraction errors return unverified record (we know file exists, just can't read it)
        return {**item, "verification_status": "unverified", "verification_signal": None}


def process(input_data, step_dir, writer, verbose=False, max_workers=4, public_body=None,
            html_logs=None, previous=()):
    """``previous`` is this step's last records, read before the writer evicts any."""
    errors_path = Path(step_dir) / "errors.json"
    if not errors_path.exists():
        write_json(errors_path, [])

    cache = DisclosureFileCache(Path(step_dir) / "cache")

    exclusions = load_exclusions(step_dir)
    _sync_exclusions(writer, exclusions, {i["file_url"] for i in input_data["results"]},
                     public_body=public_body)

    pending = [
        item for item in input_data["results"]
        if not writer.is_processed(item["file_url"])
    ]

    if not pending:
        return

    before = {r["file_url"]: r for r in previous}
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(
            _verify_one, item, cache, step_dir, exclusions,
            listed_entry(html_logs, item.get("public_body_id")), before.get(item["file_url"]),
        ): item for item in pending}
        for future in as_completed(futures):
            result = future.result()
            if result is None:
                # Download failed: keep the last verdict and try again next run
                item = futures[future]
                kept = before.get(item["file_url"])
                if kept and kept.get("verification_signal") != EXCLUSION_SIGNAL:
                    writer.keep_pending(item["public_body_id"])
                    result = kept
            if result is not None:
                writer.append([result])
                results.append(result)

    if verbose:
        status_counts = Counter(r["verification_status"] for r in results)
        print(f"\nVerification: {dict(status_counts)}")


def main():
    parser = argparse.ArgumentParser(description="Content-verify disclosure log files for FOI signals")
    add_common_args(parser)
    parser.add_argument("--workers", type=int, default=4)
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

    writer = IncrementalWriter(
        output_path, STEP_NAME, key_field="file_url", force=args.force,
        override_path=override_path,
        upstream_dirty_path=Path(args.input).parent / "dirty_ids.json",
        target_public_body=args.public_body,
        input_path=args.input,
    )

    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    process(input_data, step_dir, writer, verbose=args.verbose, max_workers=args.workers,
            public_body=args.public_body, html_logs=html_logs, previous=previous)
    count = writer.finalize()
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
