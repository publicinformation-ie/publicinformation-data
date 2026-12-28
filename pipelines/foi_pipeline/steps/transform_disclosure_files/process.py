#!/usr/bin/env python3
import argparse
import concurrent.futures
import datetime
import decimal
import fcntl
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import append_error, read_json, write_json, write_status, IncrementalWriter
from lib.html_log_tables import load_pipeline_html_logs
from lib.http_utils import fetch
from lib.redact_emails import redact_emails
from lib.redact_personal import redact_personal
from lib.requester_type_map import canonicalize_requester_type
from steps.transform_disclosure_files.html_pages import NAME_PLACEHOLDER, drops_all_pages, html_records
from steps.transform_disclosure_files.mistral_ocr import call_mistral_ocr, markdown_to_pages

STEP_NAME = "transform_disclosure_files"

# {file_url: {"column": index, "keep": [cells]}} for logs whose requester column
# names people. The names themselves are not listed: every cell in that column
# that is neither a requester category nor in "keep" is replaced.
REQUESTER_NAME_COLUMNS = read_json(Path(__file__).parent / "requester_name_columns.json")


def redact_rows(file_url: str, rows: list) -> list:
    """Remove personal details and requester names from raw rows."""
    config = REQUESTER_NAME_COLUMNS.get(file_url)
    keep = {" ".join(v.split()) for v in config["keep"]} if config else set()

    def cell(index, value):
        if not isinstance(value, str):
            return value
        if config and index == config["column"]:
            text = " ".join(value.split())
            if text and text not in keep and canonicalize_requester_type(text) is None:
                return NAME_PLACEHOLDER
        return redact_emails(redact_personal(value))

    return [[cell(i, v) for i, v in enumerate(row)] if row else row for row in rows]


class DisclosureFileCache:
    """Thread-safe cache for downloaded disclosure files.

    Stores files in a cache/ directory keyed by SHA256 hash of the URL.
    Uses file locking to prevent concurrent downloads of the same URL.
    """

    def __init__(self, cache_dir):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _url_hash(self, file_url):
        return hashlib.sha256(file_url.encode("utf-8")).hexdigest()

    def _get_cache_path(self, file_url):
        return self.cache_dir / f"{self._url_hash(file_url)}.bytes"

    def _lock_path(self, file_url):
        return self.cache_dir / f"{self._url_hash(file_url)}.lock"

    def _acquire_lock(self, lock_path, timeout=300):
        """Acquire an exclusive file lock. Returns the open fd holding the lock, or None on timeout."""
        lock_file = open(lock_path, "w")
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return lock_file
            except (IOError, OSError):
                time.sleep(0.1)
        # One final attempt — handles the case where the holder died without releasing
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lock_file
        except (IOError, OSError):
            lock_file.close()
            return None

    def _release_lock(self, lock_file):
        """Release a file lock."""
        try:
            fcntl.flock(lock_file, fcntl.LOCK_UN)
            lock_file.close()
        except Exception:
            pass

    def get_file_path(self, file_url, step_dir):
        """Download and cache file if not present, return path to cached file.

        Args:
            file_url: URL of the file to download
            step_dir: Step directory (for error reporting)

        Returns:
            Path to the cached file
        """
        from lib.http_utils import fetch
        from lib.file_utils import append_error

        cache_path = self._get_cache_path(file_url)
        lock_path = self._lock_path(file_url)

        # Check if file exists and is readable
        if cache_path.exists():
            try:
                with open(cache_path, "rb") as f:
                    f.read(1)  # Test read
                return cache_path
            except (IOError, OSError):
                # File exists but is corrupted
                cache_path.unlink(missing_ok=True)

        # Need to download - acquire lock
        lock_file = self._acquire_lock(lock_path)
        if lock_file is None:
            raise RuntimeError(f"Could not acquire lock for {file_url} after timeout")
        try:

            # Double-check another process didn't download while we waited
            if cache_path.exists():
                try:
                    with open(cache_path, "rb") as f:
                        f.read(1)
                    return cache_path
                except (IOError, OSError):
                    cache_path.unlink(missing_ok=True)

            # Download to temp file first (atomic write)
            temp_fd, temp_path = tempfile.mkstemp(dir=str(self.cache_dir))
            try:
                response = fetch("GET", file_url, allow_redirects=True)
                with os.fdopen(temp_fd, "wb") as f:
                    f.write(response.content)
                # Atomic rename
                os.replace(temp_path, str(cache_path))
                return cache_path
            except Exception as e:
                # Clean up temp file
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
    """Raised when file download fails."""
    pass


def serialise_cell(value):
    """Convert a cell value to a JSON-safe type. Returns (value, used_fallback)."""
    if value is None:
        return None, False
    if isinstance(value, bool):
        return value, False
    if isinstance(value, (str, int, float)):
        return value, False
    if isinstance(value, datetime.datetime):
        return value.isoformat(), False
    if isinstance(value, datetime.date):
        return value.isoformat(), False
    if isinstance(value, decimal.Decimal):
        return float(value), False
    return str(value), True


def _normalise_cell(cell):
    """Normalise a cell for header fingerprint comparison."""
    if cell is None:
        return ""
    return " ".join(str(cell).strip().split()).lower()


def _build_fingerprint(
    page1_prefix: list[tuple], page2_prefix: list[tuple]
) -> list[tuple]:
    """Locate the repeating header block by aligning page 2's start against page 1.

    Page 1 often has title rows before the header that never repeat at page
    breaks (e.g. Meath's PDFs). Find where page 2's first row occurs within
    page 1's prefix, then compare forward from that offset — this finds the
    actual repeating block instead of assuming it starts at row 0 of page 1.
    """
    if not page2_prefix:
        return page1_prefix
    try:
        start = page1_prefix.index(page2_prefix[0])
    except ValueError:
        return page1_prefix
    fingerprint = []
    for r1, r2 in zip(page1_prefix[start:], page2_prefix):
        if r1 == r2:
            fingerprint.append(r1)
        else:
            break
    return fingerprint if fingerprint else page1_prefix


def _merge_page_splits(
    pages_rows: list[list[list]],
    header_k: int = 6,
    null_threshold: float = 0.5,
) -> tuple[list[list], dict]:
    """Merge rows split across page boundaries in a pdfplumber extraction.

    Returns (flat_rows, stats) where stats contains page_split_merges
    and header_rows_stripped counts.
    """
    if not pages_rows:
        return [], {"page_split_merges": 0, "header_rows_stripped": 0}

    page_split_merges = 0
    header_rows_stripped = 0

    # Build header fingerprint by locating the block that repeats between
    # page 1 and page 2 — handles page 1 having leading title rows that
    # don't repeat at page breaks.
    page1 = pages_rows[0]
    k = min(header_k, len(page1))
    page1_prefix = [tuple(_normalise_cell(c) for c in row) for row in page1[:k]]

    page2_prefix: list[tuple] = []
    if len(pages_rows) > 1:
        page2 = pages_rows[1]
        k2 = min(header_k, len(page2))
        page2_prefix = [tuple(_normalise_cell(c) for c in row) for row in page2[:k2]]

    fingerprint = _build_fingerprint(page1_prefix, page2_prefix)

    accumulated = list(page1)

    for page_rows in pages_rows[1:]:
        remaining = list(page_rows)

        # Strip rows from the top of this page that sequentially match the fingerprint
        fp_idx = 0
        while remaining and fp_idx < len(fingerprint):
            candidate = tuple(_normalise_cell(c) for c in remaining[0])
            if candidate == fingerprint[fp_idx]:
                remaining.pop(0)
                header_rows_stripped += 1
                fp_idx += 1
            else:
                break

        # Merge continuation row: both the continuation row and the preceding row
        # must meet null_threshold — the preceding row being partial confirms a split
        if remaining and accumulated:
            row = remaining[0]
            last = accumulated[-1]
            n_cells = len(row)
            n_last = len(last)
            row_null = sum(1 for c in row if c is None) / n_cells if n_cells > 0 else 0
            last_null = sum(1 for c in last if c is None) / n_last if n_last > 0 else 0
            if row_null >= null_threshold and last_null >= null_threshold:
                merged = []
                for a, b in zip(last, row):
                    if a is not None and b is not None:
                        merged.append(f"{a} {b}")
                    elif a is not None:
                        merged.append(a)
                    else:
                        merged.append(b)
                # Preserve any extra cells if row widths differ
                if len(row) > len(last):
                    merged.extend(row[len(last):])
                accumulated[-1] = merged
                remaining.pop(0)
                page_split_merges += 1

        accumulated.extend(remaining)

    return accumulated, {
        "page_split_merges": page_split_merges,
        "header_rows_stripped": header_rows_stripped,
    }


def _extract_xlsx(file_bytes):
    """Parse XLSX bytes. Returns (sheet_name, rows, fallback_cells, has_multiple_sheets)."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    has_multiple_sheets = any(
        any(v is not None for row in ws.iter_rows(values_only=True) for v in row)
        for ws in wb.worksheets[1:]
    )
    ws = wb.worksheets[0]
    sheet_name = ws.title
    rows = []
    fallback_cells = []
    for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
        serialised_row = []
        for col_idx, cell_val in enumerate(row):
            val, used_fallback = serialise_cell(cell_val)
            if used_fallback:
                fallback_cells.append(
                    (row_idx, col_idx, type(cell_val).__name__, repr(cell_val)[:50])
                )
            serialised_row.append(val)
        rows.append(serialised_row)
    wb.close()
    return sheet_name, rows, fallback_cells, has_multiple_sheets


def _xlrd_cell_to_python(cell, datemode):
    """Convert an xlrd Cell to a Python value suitable for serialise_cell."""
    import xlrd
    if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return None
    if cell.ctype == xlrd.XL_CELL_TEXT:
        return cell.value
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        return cell.value  # always float from xlrd
    if cell.ctype == xlrd.XL_CELL_DATE:
        return datetime.datetime(*xlrd.xldate_as_tuple(cell.value, datemode))
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(cell.value)
    return cell.value  # XL_CELL_ERROR — hits str() fallback in serialise_cell


def _extract_xls_csv_fallback(file_bytes):
    """Parse CSV-as-XLS bytes (government sites often export CSV with .xls extension).

    Returns (sheet_name, rows, fallback_cells, has_multiple_sheets).
    """
    import csv
    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        # Excel on Windows saves CSV as Windows-1252.
        text = file_bytes.decode("cp1252", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = [[cell if cell != "" else None for cell in row] for row in reader]
    # Drop trailing all-None rows that csv.reader may produce from trailing newlines
    while rows and all(c is None for c in rows[-1]):
        rows.pop()
    return "Sheet1", rows, [], False


def _extract_xls(file_bytes):
    """Parse XLS bytes. Returns (sheet_name, rows, fallback_cells, has_multiple_sheets).

    Falls back to CSV parsing when the file has a .xls extension but is actually
    a CSV (a common pattern on Irish government websites).
    """
    import xlrd
    try:
        wb = xlrd.open_workbook(file_contents=file_bytes)
    except xlrd.XLRDError as e:
        if "Expected BOF record" in str(e):
            return _extract_xls_csv_fallback(file_bytes)
        raise
    has_multiple_sheets = any(ws.nrows > 0 for ws in wb.sheets()[1:])
    ws = wb.sheets()[0]
    sheet_name = ws.name
    rows = []
    fallback_cells = []
    for row_idx in range(ws.nrows):
        serialised_row = []
        for col_idx in range(ws.ncols):
            raw = _xlrd_cell_to_python(ws.cell(row_idx, col_idx), wb.datemode)
            val, used_fallback = serialise_cell(raw)
            if used_fallback:
                fallback_cells.append(
                    (row_idx, col_idx, type(raw).__name__, repr(raw)[:50])
                )
            serialised_row.append(val)
        rows.append(serialised_row)
    return sheet_name, rows, fallback_cells, has_multiple_sheets


_DEFAULT_PDF_TABLE_SETTINGS = {
    "snap_y_tolerance": 3,
    "snap_tolerance": 6,
    "edge_min_length": 10,
}


_EDGE_SLACK = 3        # points; edges this close to the table belong to it
_MIN_OPEN_GAP = 4      # points; smaller gaps are drawing noise, not a row
_MAX_OPEN_GAP = 500    # points; a long request can fill most of a page


def settings_for_page(page, table_settings: dict) -> dict:
    """Return table settings that also keep a row with no outer border.

    When a table continues on a new page, some logs draw the side borders of the
    first row but not its top border. pdfplumber then leaves the whole row out.
    Add the missing line, but only across the table's own columns, where its side
    borders run past the detected table and the gap holds text. Full-width lines
    are not safe: they join the table to page frames and change its columns.
    """
    tables = page.find_tables(table_settings)
    if not tables:
        return table_settings
    sides = [e for e in page.edges if e["orientation"] == "v" and e["height"] > 10]
    lines = []
    for table in tables:
        x0, top, x1, bottom = table.bbox
        own = [e for e in sides if e["x0"] >= x0 - _EDGE_SLACK and e["x1"] <= x1 + _EDGE_SLACK]
        above = [e for e in own
                 if e["top"] < top - _MIN_OPEN_GAP and e["bottom"] >= top - _EDGE_SLACK]
        below = [e for e in own
                 if e["bottom"] > bottom + _MIN_OPEN_GAP and e["top"] <= bottom + _EDGE_SLACK]
        for edges, y, start, end in (
            (above, min((e["top"] for e in above), default=top), None, top),
            (below, max((e["bottom"] for e in below), default=bottom), bottom, None),
        ):
            if not edges:
                continue
            start = y if start is None else start
            end = y if end is None else end
            left, right = min(e["x0"] for e in edges), max(e["x1"] for e in edges)
            if end - start > _MAX_OPEN_GAP or right - left < 0.5 * (x1 - x0):
                continue
            if not any(start - 2 <= w["top"] and w["bottom"] <= end + 2
                       and x0 - _EDGE_SLACK <= w["x0"] and w["x1"] <= x1 + _EDGE_SLACK
                       for w in page.extract_words()):
                continue
            # The row has a column the detected table lacks, so its cells would land
            # in the wrong columns: leave it for the missing-reference check.
            if any(abs(e["top"] - start) <= _EDGE_SLACK and abs(e["bottom"] - end) <= _EDGE_SLACK
                   and e not in own for e in sides):
                continue
            lines.append({"object_type": "line", "x0": left, "x1": right, "top": y,
                          "bottom": y, "width": right - left, "height": 0})
    if not lines:
        return table_settings
    return {**table_settings, "explicit_horizontal_lines": lines}


def _score_rows(rows: list[list]) -> int:
    """Return count of distinct non-None canonical columns mapped from the header row."""
    from lib.table_utils import detect_header_row
    from lib.column_map import canonicalize_headers
    if not rows:
        return 0
    header_idx = detect_header_row(rows)
    header = [str(c) if c is not None else "" for c in rows[header_idx]]
    col_map = canonicalize_headers(header)
    return len({v for v in col_map.values() if v is not None})


def _extract_with_camelot_stream(file_bytes: bytes) -> list[list] | None:
    """Try camelot stream extraction. Returns rows or None on any failure."""
    try:
        import camelot  # type: ignore[import-untyped]
    except ImportError:
        return None
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".pdf")
    try:
        try:
            f = os.fdopen(tmp_fd, "wb")
        except Exception:
            os.close(tmp_fd)
            raise
        with f:
            f.write(file_bytes)
        tables = camelot.read_pdf(tmp_path, flavor="stream", pages="all")
        rows = []
        for table in tables:
            for _, row in table.df.iterrows():
                rows.append([cell if cell != "" else None for cell in row.tolist()])
        return rows if rows else None
    except Exception:
        return None
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _load_column_mappings(step_dir: Path) -> dict:
    mappings_path = Path(step_dir).parent / "extract_disclosures_canonicalize" / "column_mappings.json"
    if not mappings_path.exists():
        return {}
    return json.loads(mappings_path.read_text())


def _load_manual_override_urls(step_dir: Path) -> set[str]:
    """Return every file_url with an entry in the sibling
    extract_disclosures_canonicalize step's column_mappings.json.

    Each manual override's position-based column_mapping was calibrated
    against the pre-selection extractor output, so these files bypass
    select_pdf_table and use _extract_pdf (pdfplumber, with the
    n_mapped < 2 camelot_stream fallback unless the entry also sets
    skip_camelot_fallback; see _load_skip_camelot_urls).
    """
    return set(_load_column_mappings(step_dir))


def _load_skip_camelot_urls(step_dir: Path) -> set[str]:
    """Return the file_urls whose override entry sets skip_camelot_fallback:
    true — their camelot output is worse than pdfplumber's, or they need
    _merge_page_splits()'s page-break header stripping. These never take the
    camelot_stream fallback in _extract_pdf."""
    return {url for url, e in _load_column_mappings(step_dir).items() if e.get("skip_camelot_fallback")}


def _load_skip_mistral_urls(step_dir: Path) -> set[str]:
    """Return the set of file_urls whose manual column_mapping override in
    the sibling extract_disclosures_canonicalize step's column_mappings.json
    opts into skip_mistral.

    These are files whose column_mapping was calibrated against
    pdfplumber's row structure; routing them through Mistral OCR (a
    different row structure) would silently break the mapping. This flag
    is independent of skip_camelot_fallback and the two can coexist on the
    same entry.
    """
    mappings_path = Path(step_dir).parent / "extract_disclosures_canonicalize" / "column_mappings.json"
    if not mappings_path.exists():
        return set()
    mappings = json.loads(mappings_path.read_text())
    return {url for url, entry in mappings.items() if entry.get("skip_mistral")}


EXTRACTOR_OVERRIDES_FILE = "extractor_overrides.json"
# Only reachable through an override: it needs the file's headings.
_HEADER_POSITION = "header_position"


def _load_extractor_overrides(step_dir: Path) -> dict[str, str]:
    """file_url -> candidate name for extractor_overrides.json entries.

    An entry is {"extractor": <candidate name>, "reason": <non-empty text>}.
    It makes that file use the named candidate and skips structure-based
    selection. A name that is not a known candidate, a missing reason, or the
    same file also setting pdf_extractor in column_mappings.json raises: an
    unknown name is never replaced by a fallback.
    """
    path = Path(step_dir) / EXTRACTOR_OVERRIDES_FILE
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    mapped = _load_column_mappings(step_dir)
    out = {}
    for url, entry in data.items():
        name = entry.get("extractor")
        if name == _HEADER_POSITION:
            headers = entry.get("headers")
            if not (isinstance(headers, list) and len(headers) > 2
                    and all(isinstance(h, str) and h.strip() for h in headers)):
                raise ValueError(
                    f"{EXTRACTOR_OVERRIDES_FILE}: {url}: {name} needs a list of headers")
            positions = entry.get("positions")
            if positions is not None and len(positions) != len(headers):
                raise ValueError(
                    f"{EXTRACTOR_OVERRIDES_FILE}: {url}: one position is needed per header")
        elif name not in CANDIDATE_ORDER:
            raise ValueError(
                f"{EXTRACTOR_OVERRIDES_FILE}: {url}: extractor {name!r} not in {CANDIDATE_ORDER}")
        reason = entry.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{EXTRACTOR_OVERRIDES_FILE}: {url}: a non-empty reason is required")
        if url in mapped and "pdf_extractor" in mapped[url]:
            raise ValueError(
                f"{url}: set in both {EXTRACTOR_OVERRIDES_FILE} and column_mappings.json "
                f"(pdf_extractor); keep one")
        out[url] = (name, entry["headers"], entry.get("positions")) if name == _HEADER_POSITION else name
    return out


def _load_override_extractors(step_dir: Path) -> dict[str, str]:
    """file_url -> candidate name for overrides that set pdf_extractor: the
    override's column_mapping was calibrated against that candidate's table.
    Entries from extractor_overrides.json are added to the same map."""
    out = {}
    for url, entry in _load_column_mappings(step_dir).items():
        name = entry.get("pdf_extractor")
        if name is None:
            continue
        if name not in CANDIDATE_ORDER:
            raise ValueError(f"{url}: pdf_extractor {name!r} not in {CANDIDATE_ORDER}")
        out[url] = name
    out.update(_load_extractor_overrides(step_dir))
    return out


def _extract_pdf(file_bytes, table_settings=None, skip_canonicalization_check=False):
    """Parse PDF bytes. Returns (sheet_name, rows, fallback_cells, has_multiple_tables, merge_stats, pdf_extractor, camelot_info).

    pdf_extractor is "pdfplumber" or "camelot_stream".
    camelot_info is None when no fallback was attempted; otherwise a dict with
    pdfplumber_n_mapped, camelot_n_mapped, and used keys.
    This is the manual-override path only: files with a manual column_mapping
    override are extracted here exactly as before structure-based selection;
    everything else goes through select_pdf_table.
    When skip_canonicalization_check is True, the pdfplumber result is
    returned immediately (no n_mapped < 2 camelot fallback) once a table was
    found; used for overrides that set skip_camelot_fallback.
    """
    import pdfplumber
    pages_rows = []
    total_tables = 0
    _ts = table_settings if table_settings is not None else _DEFAULT_PDF_TABLE_SETTINGS
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        n_pages = len(pdf.pages)
        for page in pdf.pages:
            tables = page.extract_tables(table_settings=settings_for_page(page, _ts))
            total_tables += len(tables)
            page_rows = []
            for table in tables:
                for row in table:
                    page_rows.append([serialise_cell(cell)[0] for cell in row])
            pages_rows.append(page_rows)
    if total_tables == 0:
        # pdfplumber found no tables - try camelot as fallback
        camelot_rows = _extract_with_camelot_stream(file_bytes)
        if camelot_rows is not None:
            camelot_n_mapped = _score_rows(camelot_rows)
            camelot_info = {"pdfplumber_n_mapped": 0, "camelot_n_mapped": camelot_n_mapped, "used": "camelot_stream"}
            sheet_name = "page 1" if n_pages == 1 else f"pages 1-{n_pages}"
            return sheet_name, camelot_rows, [], False, {}, "camelot_stream", camelot_info
        else:
            raise ValueError("no tables found")
    rows, merge_stats = _merge_page_splits(pages_rows)
    sheet_name = "page 1" if n_pages == 1 else f"pages 1-{n_pages}"

    if skip_canonicalization_check:
        return sheet_name, rows, [], total_tables > 1, merge_stats, "pdfplumber", None

    n_mapped = _score_rows(rows)
    if n_mapped < 2:
        camelot_rows = _extract_with_camelot_stream(file_bytes)
        camelot_n_mapped = _score_rows(camelot_rows) if camelot_rows is not None else 0
        if camelot_rows is not None and camelot_n_mapped >= n_mapped:
            camelot_info = {"pdfplumber_n_mapped": n_mapped, "camelot_n_mapped": camelot_n_mapped, "used": "camelot_stream"}
            return sheet_name, camelot_rows, [], False, {}, "camelot_stream", camelot_info
        camelot_info = {"pdfplumber_n_mapped": n_mapped, "camelot_n_mapped": camelot_n_mapped, "used": "pdfplumber"}
        return sheet_name, rows, [], total_tables > 1, merge_stats, "pdfplumber", camelot_info

    return sheet_name, rows, [], total_tables > 1, merge_stats, "pdfplumber", None


CANDIDATE_ORDER: tuple[str, ...] = (
    "pdfplumber", "camelot_lattice", "pymupdf", "mistral_cache", "camelot_stream",
)
_INCUMBENT = "pdfplumber"


def select_pdf_table(
    file_bytes: bytes, *, file_url: str, ocr_cache_dir: Path,
    exclude: frozenset[str] = frozenset(),
):
    """Choose the PDF extractor whose table has the best measured structure.

    pdfplumber (the incumbent) runs first; if its table passes the structure
    thresholds nothing else runs. Otherwise every other non-excluded candidate
    runs (one that raises is recorded and skipped) and the best passing one
    wins. Candidates are ranked by lowest worst-column role contamination
    (unmeasured = 1.0), then highest anchored-row share, composite, _score_rows,
    and earliest in CANDIDATE_ORDER. If none pass, the same ranking is applied to
    all candidates and the winner is returned unchanged (it is gated later by
    assess_table_structure, not here). Raises
    ValueError("no tables found") when no candidate produced a table.

    Returns (Candidate, report) where report is
    {"chosen", "kept_incumbent", "scores": {name: score dict | {"error"} | None}}.
    """
    from dataclasses import asdict
    from lib.table_structure import passes, score_table
    from steps.transform_disclosure_files import candidates

    scores: dict = {}
    results: list = []  # (order, candidate, score)

    def run(name):
        try:
            cand = candidates.extract_candidate(
                name, file_bytes, file_url=file_url, ocr_cache_dir=ocr_cache_dir
            )
        except Exception as e:
            scores[name] = {"error": str(e)}
            return
        if cand is None:
            scores[name] = None
            return
        sc = score_table(cand.rows)
        scores[name] = asdict(sc)
        results.append((CANDIDATE_ORDER.index(name), cand, sc))

    def report(cand):
        return {"chosen": cand.name, "kept_incumbent": cand.name == _INCUMBENT, "scores": scores}

    run(_INCUMBENT)
    if results and passes(results[0][2]):
        return results[0][1], report(results[0][1])

    for name in CANDIDATE_ORDER:
        if name != _INCUMBENT and name not in exclude:
            run(name)
    if not results:
        raise ValueError("no tables found")

    def key(item):
        order, cand, sc = item
        measured = not sc.roles_unmapped and sc.worst_role_contamination is not None
        return (
            -(sc.worst_role_contamination if measured else 1.0),
            (sc.anchored_row_share or 0.0) if not sc.roles_unmapped else 0.0,
            sc.composite, _score_rows(cand.rows), -order,
        )

    passing = [r for r in results if passes(r[2])]
    best = max(passing or results, key=key)
    return best[1], report(best[1])


def _missing_from_table(file_bytes: bytes, rows: list) -> list[str]:
    """References in the PDF text that the table lacks."""
    from lib.reference_completeness import missing_references
    try:
        text = subprocess.run(["pdftotext", "-layout", "-", "-"], input=file_bytes,
                              capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as e:
        # The table is still usable; say that it was not checked.
        print(f"Warning: references not checked against the PDF text: {e}", file=sys.stderr)
        return []
    return missing_references(text, rows)


def _process_single_file(
    item, cache, step_dir, manual_override_urls=frozenset(),
    skip_mistral_urls=frozenset(), mistral_enabled=False,
    ocr_cache_dir=None, mistral_base_url=None, mistral_api_key=None,
    mistral_semaphore=None, skip_camelot_urls=frozenset(),
    override_extractors=None,
):
    """Process a single file. Called by worker processes.

    Args:
        item: A result item from input_data
        cache: DisclosureFileCache instance
        step_dir: Step directory path
        manual_override_urls: Set of file_urls with a manual column_mapping
            override (from extract_disclosures_canonicalize); these bypass
            select_pdf_table and use _extract_pdf
        skip_camelot_urls: Subset of the overrides with skip_camelot_fallback;
            _extract_pdf does not try the camelot_stream fallback for them
        override_extractors: {file_url: candidate name} for overrides with a
            pdf_extractor key; extracted with that candidate, not _extract_pdf
        skip_mistral_urls: Set of file_urls with skip_mistral: true in their
            manual override; these go straight to the pdfplumber/camelot path
        mistral_enabled: Whether MISTRAL_API_KEY was set at process() startup
        ocr_cache_dir, mistral_base_url, mistral_api_key, mistral_semaphore:
            Passed through to call_mistral_ocr when the Mistral branch is used

    Returns:
        List of result dicts to append (typically 0 or 1 items)
    """
    file_url = item["file_url"]
    file_type = item["file_type"]

    try:
        # Get file from cache (downloads if needed)
        cached_path = cache.get_file_path(file_url, step_dir)
        with open(cached_path, "rb") as f:
            file_bytes = f.read()

        pdf_extractor = "pdfplumber"
        merge_stats = {}
        pdf_table_selection = None
        pdf_camelot_attempted = False
        if file_type == "xlsx":
            sheet_name, rows, _, has_multiple = _extract_xlsx(file_bytes)
        elif file_type == "xls":
            sheet_name, rows, _, has_multiple = _extract_xls(file_bytes)
        else:  # pdf
            pdf_extractor = None
            use_mistral = (mistral_enabled and file_url not in skip_mistral_urls
                           and not (override_extractors and file_url in override_extractors))
            if use_mistral:
                try:
                    markdown = call_mistral_ocr(
                        file_url, ocr_cache_dir, mistral_base_url, mistral_api_key,
                        semaphore=mistral_semaphore,
                    )
                except Exception:
                    # Any exception from call_mistral_ocr (e.g. misconfigured
                    # base_url, corrupt cache entry) is treated identically to
                    # a None return — fall through to pdfplumber/camelot below
                    # rather than letting it escape to the file-level handler
                    # and mark this file as a permanent zero-row failure.
                    markdown = None
                if markdown is None:
                    append_error(step_dir, {
                        "step": STEP_NAME,
                        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "error_type": "MistralOCRWarning",
                        "error_message": "Mistral OCR failed after retries",
                        "context": {"file_url": file_url},
                    })
                else:
                    pages_candidate = markdown_to_pages(markdown)
                    if pages_candidate:
                        rows, merge_stats = _merge_page_splits(pages_candidate)
                        sheet_name = "page 1"
                        has_multiple = False
                        pdf_extractor = "mistral_ocr"
                    else:
                        append_error(step_dir, {
                            "step": STEP_NAME,
                            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                            "error_type": "MistralOCREmptyWarning",
                            "error_message": "Mistral OCR returned no tables",
                            "context": {"file_url": file_url},
                        })
            if pdf_extractor is None:
                if override_extractors and file_url in override_extractors:
                    from steps.transform_disclosure_files import candidates
                    spec = override_extractors[file_url]
                    if isinstance(spec, tuple):
                        cand = candidates.header_position(file_bytes, spec[1], spec[2])
                    else:
                        cand = candidates.extract_candidate(
                            spec, file_bytes, file_url=file_url,
                            ocr_cache_dir=Path(ocr_cache_dir) if ocr_cache_dir else Path(step_dir) / "ocr_cache",
                        )
                    if cand is None:
                        raise ValueError(f"no tables found ({spec})")
                    sheet_name, rows, has_multiple = cand.sheet_name, cand.rows, cand.has_multiple
                    merge_stats, pdf_extractor = cand.merge_stats, cand.name
                elif file_url in manual_override_urls:
                    # Manual overrides were calibrated against the pre-selection
                    # extractor output; they bypass structure-based selection.
                    sheet_name, rows, _, has_multiple, merge_stats, pdf_extractor, camelot_info = _extract_pdf(
                        file_bytes, skip_canonicalization_check=file_url in skip_camelot_urls
                    )
                    if camelot_info is not None:
                        pdf_camelot_attempted = True
                else:
                    exclude = set()
                    if file_url in skip_mistral_urls or mistral_enabled:
                        # In live mode the pre-emptive call above already tried Mistral.
                        exclude.add("mistral_cache")
                    chosen, pdf_table_selection = select_pdf_table(
                        file_bytes, file_url=file_url,
                        ocr_cache_dir=Path(ocr_cache_dir) if ocr_cache_dir else Path(step_dir) / "ocr_cache",
                        exclude=frozenset(exclude),
                    )
                    sheet_name, rows, has_multiple = chosen.sheet_name, chosen.rows, chosen.has_multiple
                    merge_stats, pdf_extractor = chosen.merge_stats, chosen.name

        if file_type == "pdf":
            missing = _missing_from_table(file_bytes, rows)
            if missing:
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "error_type": "ReferencesMissingFromTable",
                    "error_message": f"{len(missing)} request reference(s) printed in the PDF are not in the extracted table",
                    "context": {"file_url": file_url, "public_body_id": item.get("public_body_id"),
                                "references": missing},
                })
            result_record = {
                **item,
                "sheet_name": sheet_name,
                "rows": rows,
                "pdf_merge_stats": merge_stats,
                "pdf_extractor": pdf_extractor,
            }
            if pdf_table_selection is not None:
                result_record["pdf_table_selection"] = pdf_table_selection
            if pdf_camelot_attempted:
                result_record["pdf_camelot_attempted"] = True
            if has_multiple:
                result_record["pdf_multiple_tables"] = True
        else:
            result_record = {**item, "sheet_name": sheet_name, "rows": rows}
            if has_multiple:
                result_record["multiple_sheets"] = True
        return [result_record], True

    except DownloadError:
        # Already logged by cache - don't re-log
        return [], False  # not marked processed — allows retry on next run

    except Exception as e:
        try:
            append_error(step_dir, {
                "step": STEP_NAME,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "error_type": type(e).__name__,
                "error_message": str(e),
                "context": {"file_url": file_url},
            })
        except Exception:
            pass
        return [], True  # marked processed — parse errors are permanent failures


MistralMode = Literal["cache_only", "live"]


class MistralConfigError(RuntimeError):
    """--allow-paid-ocr was given but Mistral configuration is incomplete."""


def resolve_mistral_mode(env: Mapping[str, str], allow_paid_ocr: bool) -> MistralMode:
    """cache_only unless allow_paid_ocr; live needs both env vars, else fail loud."""
    if not allow_paid_ocr:
        return "cache_only"
    missing = [v for v in ("MISTRAL_API_KEY", "MISTRAL_OCR_PDF_BASE_URL") if not env.get(v)]
    if missing:
        raise MistralConfigError(
            f"--allow-paid-ocr requires {' and '.join(missing)} to be set"
        )
    return "live"


_SINGLE_THREAD_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                      "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS")


def _init_worker_process():
    """Keep each worker process to one core: native libraries (BLAS, OpenCV via
    camelot) otherwise start their own thread pools and oversubscribe the CPU."""
    for var in _SINGLE_THREAD_ENV:
        os.environ[var] = "1"
    try:
        import cv2
        cv2.setNumThreads(1)
    except ImportError:
        pass


def _make_executor(workers, processes):
    """Threads by default; processes when asked. pdfplumber/pdfminer and the
    structure scorer are pure Python and hold the GIL, so threads use about one
    core; processes scale with --processes."""
    if processes:
        for var in _SINGLE_THREAD_ENV:
            os.environ.setdefault(var, "1")
        return concurrent.futures.ProcessPoolExecutor(
            max_workers=processes, initializer=_init_worker_process,
        )
    return concurrent.futures.ThreadPoolExecutor(max_workers=workers)


def process(input_data, step_dir, writer, verbose=False, workers=8, mistral_workers=2,
            allow_paid_ocr=False, processes=0, html_logs=None, previous=()):
    """``previous`` is this step's last committed records, read before the writer evicts any."""
    errors_path = Path(step_dir) / "errors.json"
    if not errors_path.exists():
        write_json(errors_path, [])

    # Initialize cache
    cache = DisclosureFileCache(Path(step_dir).parent / "verify_disclosure_files" / "cache")
    manual_override_urls = _load_manual_override_urls(step_dir)
    skip_camelot_urls = _load_skip_camelot_urls(step_dir)
    override_extractors = _load_override_extractors(step_dir)
    skip_mistral_urls = _load_skip_mistral_urls(step_dir)

    mistral_mode = resolve_mistral_mode(os.environ, allow_paid_ocr)
    if processes and mistral_mode == "live":
        # The Mistral semaphore is a threading.Semaphore: it cannot bound calls
        # across processes, so paid OCR stays on the threaded path.
        raise ValueError("--processes cannot be combined with --allow-paid-ocr")
    mistral_enabled = mistral_mode == "live"
    mistral_api_key = os.environ.get("MISTRAL_API_KEY") if mistral_enabled else None
    mistral_base_url = os.environ.get("MISTRAL_OCR_PDF_BASE_URL") if mistral_enabled else None
    ocr_cache_dir = Path(step_dir) / "ocr_cache"
    mistral_semaphore = threading.Semaphore(mistral_workers) if mistral_enabled else None

    status_counts = {}
    for item in input_data["results"]:
        s = item.get("verification_status", "unknown")
        status_counts[s] = status_counts.get(s, 0) + 1
    rejected = status_counts.get("rejected", 0)
    unverified = status_counts.get("unverified", 0)
    if rejected or unverified:
        print(f"Verification status: {status_counts}")

    # Web pages are read from their saved copies, below; nothing is downloaded for them
    pages = [item for item in input_data["results"] if item.get("file_type") == "html"]
    eligible = [
        item for item in input_data["results"]
        if item.get("file_type") != "html"
        and item.get("verification_status") not in ("rejected", "unverified")
    ]
    if rejected:
        print(f"Skipping {rejected} rejected item(s)")
    if unverified:
        print(f"Skipping {unverified} unverified item(s)")

    # Filter out already processed items
    items_to_process = [
        item for item in eligible
        if not writer.is_processed(item["file_url"])
    ]

    page_records = html_records(pages, list(previous), html_logs or {}, cache.cache_dir,
                                Path(step_dir), writer)
    if not items_to_process:
        if page_records:
            writer.append(page_records)
        return

    # Threads by default; --processes N for CPU-bound (cached) runs. Worker
    # side effects are cross-process safe: the download cache uses flock and
    # append_error locks errors.json across processes.
    with _make_executor(workers, processes) as executor:
        # Submit all tasks and collect futures to preserve order
        futures = [
            executor.submit(
                _process_single_file, item, cache, step_dir, manual_override_urls,
                skip_mistral_urls, mistral_enabled, ocr_cache_dir, mistral_base_url,
                mistral_api_key, mistral_semaphore, skip_camelot_urls,
                override_extractors,
            )
            for item in items_to_process
        ]
        results = [f.result() for f in futures]

    all_results = []
    for i, (result_list, mark_processed) in enumerate(results):
        file_url = items_to_process[i]["file_url"]
        for result in result_list:
            result["rows"] = redact_rows(file_url, result["rows"])
        all_results.extend(result_list)
        if not result_list and mark_processed:
            writer.processed_keys.add(file_url)

    # One append, so an interrupted run never writes the output without its pages
    writer.append(all_results + page_records)

    if verbose:
        print(".", end="", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Download and convert disclosure log files (XLSX/XLS/PDF) to JSON arrays"
    )
    add_common_args(parser)
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Number of parallel workers for file processing (default: 8)",
    )
    parser.add_argument(
        "--allow-paid-ocr",
        action="store_true",
        help="Allow paid live Mistral OCR API calls (default: off, no Mistral calls are made)",
    )
    parser.add_argument(
        "--mistral-workers",
        type=int,
        default=2,
        help="Number of concurrent Mistral OCR API calls, independent of --workers (default: 2)",
    )
    parser.add_argument(
        "--processes",
        type=int,
        default=0,
        help="Use N worker processes instead of threads (CPU-bound runs; not with --allow-paid-ocr)",
    )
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
    html_logs = load_pipeline_html_logs(step_dir.parent)
    previous = read_json(output_path).get("results", []) if output_path.exists() else []
    previous = filter_by_public_body({"results": previous}, args.public_body)["results"]
    if args.public_body is not None and not (
        input_data.get("results") or input_data.get("public_bodies")
    ) and not drops_all_pages(previous, html_logs, args.public_body):
        print(f"No input record for public_body_id={args.public_body}", file=sys.stderr)
        sys.exit(0)


    writer = IncrementalWriter(
        output_path, STEP_NAME, key_field="file_url", force=args.force,
        override_path=override_path,
        upstream_dirty_path=Path(args.input).parent / "dirty_ids.json",
        target_public_body=args.public_body,
        record_completed_at=False,  # output.json is committed: no per-run timestamp,
        input_path=args.input,
    )

    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    process(input_data, step_dir, writer, verbose=args.verbose, workers=args.workers, mistral_workers=args.mistral_workers,
            allow_paid_ocr=args.allow_paid_ocr, processes=args.processes,
            html_logs=html_logs, previous=previous)
    count = writer.finalize()
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
