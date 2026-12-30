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
import re
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import append_error, read_json, write_json, write_status, IncrementalWriter
from lib.html_log_tables import load_pipeline_html_logs
from lib.http_utils import fetch
from lib.log_period import LOG_PERIOD_HEADER
from lib.redact_emails import DETAILS_PLACEHOLDER, redact_emails
from lib.redact_personal import redact_personal
from lib.redaction_key import fingerprint, require_key
from lib.requester_type_map import canonicalize_requester_type
from lib.tabular_files import read_csv, read_ods
from steps.transform_disclosure_files.hidden_text import remove_hidden_text
from steps.transform_disclosure_files.html_pages import NAME_PLACEHOLDER, drops_all_pages, html_records
from steps.transform_disclosure_files.mistral_ocr import call_mistral_ocr, markdown_to_pages

STEP_NAME = "transform_disclosure_files"

# {file_url: {"column": index, "keep": [cells]}} for logs whose requester column
# names people. The names themselves are not listed: every cell in that column
# that is neither a requester category nor in "keep" is replaced.
REQUESTER_NAME_COLUMNS = read_json(Path(__file__).parent / "requester_name_columns.json")


# {file_url: {"reason": text, "second_layout": [column names]}} for a CSV whose
# later rows are laid out differently from its header row.
CSV_LAYOUTS = read_json(Path(__file__).parent / "csv_layouts.json")

_DATE_CELL = re.compile(r"\s*(\d{1,2}[./]\d{1,2}[./]\d{4}|\d{4}-\d{2}-\d{2})\s*")


def apply_csv_layout(rows: list, second_layout: list[str] | None) -> tuple[list, list[int]]:
    """(rows, numbers of the rows left out, counted from 1).

    A date in the requester column shows a row is not laid out as the header
    says. Such a row is placed by name only when it fits ``second_layout``.
    """
    from lib.column_map import canonicalize_headers
    from lib.table_utils import detect_header_row

    if not rows:
        return rows, []
    start = detect_header_row(rows)
    header = list(rows[start])
    mapped = canonicalize_headers([c or "" for c in header])
    requester = next((i for i, c in enumerate(header)
                      if c and mapped.get(c) == "requester_type"), None)
    if requester is None:
        return rows, []

    def is_date(value):
        return bool(value and _DATE_CELL.fullmatch(value))

    extra = [n for n in second_layout or [] if n not in header]
    columns = header + extra
    out, left_out = [], []
    for number, row in enumerate(rows, start=1):
        if number <= start + 1 or requester >= len(row) or not is_date(row[requester]):
            out.append(list(row) + [None] * len(extra))
            continue
        named = dict(zip(second_layout or [], row))
        fits = (second_layout is not None and len(row) == len(second_layout)
                and canonicalize_requester_type(named.get(header[requester]) or "") is not None
                and all(is_date(named[n]) or not named[n] for n in named if "Date" in n)
                and any(is_date(named[n]) for n in extra))
        if fits:
            out.append([named.get(n) for n in columns])
        else:
            left_out.append(number)
    out[start] = columns
    return out, left_out


# Logs whose requests name a private person: file -> keyed fingerprints of the lower-case "first last".
_PERSON = frozenset({"4f62ea940fcc0e1a91f80d47b8c30da5bd7ca11ef9f0d927dcb32d0ab0529635"})
NAMED_PEOPLE = {
    "https://www.workplacerelations.ie/media/1qwljf3r/wrc-foi-log-october-2023.pdf": _PERSON,
    "https://www.workplacerelations.ie/media/oyrpq4cu/wrc-foi-log-december-2023.pdf": _PERSON,
    "https://assets.ombudsman.ie/media/285500/13f8b82e-c1cf-421d-83b9-2a5221e11f80.xlsx":
        frozenset({"0bdef0fce19230a7788a8f8ec1456528776d4227b80b44048a8f5b388f2558d9"}),
    "https://www.tuh.ie/media/0dwmqrcm/foi-disclosure-log-2021_.pdf":
        frozenset({"a30f3e7ccc07342fcb19a25f524d95039a73dcceda06556b41409b7f9091e816"}),
    "https://www.tuh.ie/media/m0zih3x4/foi-disclosure-log-2022.pdf":
        frozenset({"d95a856feb6b22b1d589985f0a2ab41cfa3037693758b2ad4517962c264563e6",
                   "6a29425f24c6238a76bda6b3271e2b1538299774a6cdaed5ca7d0b6dea4e6a43",
                   "969db840455dca417cfa46e284fa1d4b4bdb62b39ae7a52345156bca2ca603f3"}),
    "https://www.tuh.ie/media/lx1feiq5/tallaght-university-hospital-disclosure-log-2025-updatedpdf.pdf":
        frozenset({"92fc11f72a40080ecc422f1b39a381fd056204830cf1a8621a22005bce49a13b"}),
    "https://assets.gov.ie/static/documents/foi-decisions-q4-2017-14fed6f5-46bf-4000-88ae-d4a9fc59c8c3.pdf":
        frozenset({"5f9bd0ec725702fafe36fe4992a630da5e2cb66b6c3e21d1a812d03cf2ec6438"}),
    "https://assets.gov.ie/static/documents/foi-disclosure-log-q4-2021-d7864d56-51c8-41bd-9652-574c6436f863.pdf":
        frozenset({"a0f4ab76a84bfdb870f29742520bcbb9bfd115ac7b23b5b13dbdb7de79da9402",
                   "0738404879d8d39768a8004c47158234ef22d692a5ab148c500b7c2797a2b13e"}),
    "https://assets.gov.ie/static/documents/12997771/June_2025_2_Checks.pdf":
        frozenset({"40540326711f2dd0f29daea5d9fcab80a17edca80d8c43f6a6efe5b4a3acf925"}),
    "https://assets.gov.ie/static/documents/foi-decisions-q1-2017.pdf":
        frozenset({"a1c835e4635e9a5d088533aef95393c42c1e6347f0c52de201d4614d7358ec4d",
                   "f7e7db60c7ad6ef45133c8c03dfb517d0e1f8403e91f92ab9378675bb5f90d92"}),
    "https://www.ihrec.ie/downloads/Freedom-of-Information-Disclosure-Log-Q1-2026.docx":
        frozenset({"79a3dae748bfc0fe895f29c258e2b40a80c5b7c297644a61528f27b105f4cf9a"}),
    "https://assets.gov.ie/static/documents/foi-disclosure-log-quarter-4-2021.pdf":
        frozenset({"a0f4ab76a84bfdb870f29742520bcbb9bfd115ac7b23b5b13dbdb7de79da9402",
                   "0738404879d8d39768a8004c47158234ef22d692a5ab148c500b7c2797a2b13e"}),
    "https://drive.google.com/uc?export=download&id=1o-WlVrUt5Bri_xcTdxRqkj2BoQRRWrqZ":
        frozenset({"2787b773d7c32aa6984b939eab0ab913a2f40abe668883064c739936f70bc497"}),
    "https://www.rsa.ie/docs/default-source/about/freedom-of-information/2023/3rd-quarter-2023.pdf?sfvrsn=dbf8a92b_3":
        frozenset({"a9727f34a8cf00bce4bd596f65518d21816b62bba48f921c5760a0fe22a69f97"}),
    "https://www.fisheriesireland.ie/sites/default/files/2024-05/ifi-foi-disclosure-log_q1-q4-2022.pdf":
        frozenset({"f111233cfd2ff6c92c86f3b4e914d08a2b252d33adde57b1673b0dbfc560aab8", "5f45b5d6c0753c40a4c3f27a014c0f4a04dfc3ad3a6a09eb122c4369e114c5f2"}),
    "http://www.tusla.ie/uploads/content/2023_FOI_Disclosures_Log.pdf":
        frozenset({"0b3eea0d9dcec4100f914b8ab9ec39df997bad2cc2ec6b4362a51144e785082b"}),
    "https://www.tusla.ie/uploads/content/2023_FOI_Disclosures_Log.pdf":
        frozenset({"0b3eea0d9dcec4100f914b8ab9ec39df997bad2cc2ec6b4362a51144e785082b"}),
}
# The second name is a lookahead, so that "Dear Mary Murphy" also tries "Mary Murphy".
_NAME_PAIR = re.compile(r"\b([A-Z][a-z]+|[A-Z]{2})(?=(\s+)((?:Mc|O['’])?[A-Z][a-z]+)\b)")


def _remove_named_people(text: str, listed: frozenset) -> str:
    out, at = [], 0
    for m in _NAME_PAIR.finditer(text):
        if fingerprint(f"{m[1]} {m[3]}".lower()) in listed:
            # A three-word name is two pairs that overlap: one placeholder
            if m.start() >= at:
                out += [text[at:m.start()], NAME_PLACEHOLDER]
            at = m.end(3)
    return "".join(out) + text[at:]


def write_rows_on_one_line(path: Path) -> None:
    """Rewrite output.json with each table row on its own line.

    The file is committed: one cell per line put it over the 45 MB limit."""
    data = read_json(path)
    rows: list[str] = []

    def mark(row):
        rows.append(json.dumps(row, ensure_ascii=False))
        return f"@@row {len(rows) - 1}@@"

    for item in data["results"]:
        if item.get("rows"):
            item["rows"] = [mark(row) for row in item["rows"]]
    text = json.dumps(data, indent=2, ensure_ascii=False)
    text = re.sub(r'(?m)^( +)"@@row (\d+)@@"', lambda m: m[1] + rows[int(m[2])], text)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


# Logs that describe a private person in other ways: file -> pattern whose groups are removed.
PERSONAL_DETAIL_PATTERNS = {
    # A relative's dates of birth and death, and the home they were in
    "https://aai.gov.ie/en/media/238/download?inline": re.compile(
        r"(\(\d\d/\d\d/\d{4}\s*-\s*\d\d/\d\d/\d{4}\))\s+from\s+([^.]+)"),
    # The log blanks a person's name and leaves where they live or stay
    "https://www.fisheriesireland.ie/sites/default/files/2024-05/ifi-foi-disclosure-log_q1-q4-2023.pdf":
        re.compile(r"X{5,}\s*\(([^)]+)\)"
                   r"|periods\s+of\s+residence\s+at\s+((?s:.+?))(?=\s+(?:over|in)\s+the\s+last)"),
    # A cell that is nothing but a numbered house on a road
    "https://monaghan.ie/corporateservices/wp-content/uploads/sites/9/2026/09/"
    "Copy-of-Copy-of-disclosure-log-2025A.xlsx":
        re.compile(r"^\s*(\d+[a-z]?\s+[^,\n]+,\s+[^,\n]+\s+Road\s+\w+)\s*$"),
    # An Eircode picks out one property, here used to mark a place on a road
    "https://www.rsa.ie/docs/default-source/about/freedom-of-information/2023/"
    "2nd-quarter-2023.pdf?sfvrsn=40029ae9_3":
        re.compile(r"\b([A-Z]\d{2}\s?[A-Z0-9]{4})\b"),
}


def _remove_details(text: str, pattern: re.Pattern) -> str:
    """Replace what each group of the pattern matched, keeping the words around it."""
    spans = [m.span(g) for m in pattern.finditer(text)
             for g in range(1, pattern.groups + 1) if m[g] is not None]
    for start, end in reversed(spans):
        text = text[:start] + DETAILS_PLACEHOLDER + text[end:]
    return text


def redact_rows(file_url: str, rows: list) -> list:
    """Remove personal details and requester names from raw rows."""
    config = REQUESTER_NAME_COLUMNS.get(file_url)
    people = NAMED_PEOPLE.get(file_url)
    details = PERSONAL_DETAIL_PATTERNS.get(file_url)
    keep = {" ".join(v.split()) for v in config["keep"]} if config else set()

    def cell(index, value):
        if not isinstance(value, str):
            return value
        if config and index == config["column"]:
            text = " ".join(value.split())
            if text and text not in keep and canonicalize_requester_type(text) is None:
                return NAME_PLACEHOLDER
        value = redact_emails(redact_personal(value))
        if details:
            value = _remove_details(value, details)
        return _remove_named_people(value, people) if people else value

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


def _header_block(rows) -> list[tuple]:
    """Normalised title and header rows at the top of a log, the header last.

    Empty when the header row found names fewer than 2 columns: not a log header.
    """
    from lib.table_utils import detect_header_row

    header_idx = detect_header_row(rows)
    block = [tuple(_normalise_cell(c) for c in r) for r in rows[:header_idx + 1]]
    return block if block and sum(1 for c in block[-1] if c) >= 2 else []


def _column_key(cell) -> str:
    """A column name without case, spacing or punctuation."""
    text = unicodedata.normalize("NFKC", _normalise_cell(cell)).casefold()
    return "".join(c for c in text if c.isalnum()) or text


def _header_keys(row) -> list[str]:
    keys = [_column_key(c) for c in row]
    while keys and not keys[-1]:
        keys.pop()
    return keys


def _filled(row) -> list[int]:
    """Positions of the cells that hold something."""
    return [i for i, v in enumerate(row) if v is not None and str(v).strip()]


def _is_lookup_list(rows) -> bool:
    """One column of words only, as behind a drop-down: too little to be a log."""
    columns = {i for r in rows for i in _filled(r)}
    return len(columns) == 1 and all(
        isinstance(r[i], str) and not any(c.isdigit() for c in r[i])
        for r in rows for i in _filled(r))


def _match_sheet(first_rows, rows):
    """Rows of a further sheet in the first sheet's column order.

    Returns (rows, None), or (None, reason) when the sheet is not clearly more of
    the same log. Columns are matched by name only; a column with nothing under
    it is no obstacle, and every value must land in a column of the first sheet.
    """
    block = _header_block(first_rows)
    header_idx = len(block) - 1
    first = _header_keys(first_rows[header_idx])
    named = {k for k in first if k}

    # Rows with one value above the header are titles
    start = next((i for i, r in enumerate(rows) if len(_filled(r)) >= 2), None)
    if start is None:
        return None, "no header row"
    keys = _header_keys(rows[start])
    same_layout = keys == first
    if not same_layout:
        names = [k for k in keys if k]
        if not named <= set(names):
            return None, "header does not match the first sheet"
        if len(names) != len(set(names)) or len([k for k in first if k]) != len(named):
            return None, "a column name is repeated, so columns cannot be matched"

    data = [r for r in rows[start + 1:] if _filled(r) and _header_keys(r) != keys]
    first_used = {i for r in first_rows[header_idx + 1:] for i in _filled(r)}
    target = {}
    for i in sorted({i for r in data for i in _filled(r)}):
        key = keys[i] if i < len(keys) else ""
        if same_layout and (key or i in first_used):
            target[i] = i
        elif key in named:
            target[i] = first.index(key)
        else:
            return None, f"values in column {i + 1}, which the first sheet does not have"

    width = max(len(r) for r in first_rows)
    matched = []
    for row in data:
        out = [None] * width
        for i in _filled(row):
            out[target[i]] = row[i]
        matched.append(out)
    return matched, None


def _join_sheets(sheets, not_read):
    """One log from a workbook's sheets, given as (name, hidden, rows).

    The first sheet is taken as it is, so its rows keep their positions. Rows of
    further matching sheets follow. Sheets with content that is left out are
    added to not_read as (name, reason). Returns (sheet_name, rows).
    """
    first_name, _, first_rows = sheets[0]
    rows = list(first_rows)
    names = [first_name]
    is_log = bool(_header_block(first_rows))
    for name, hidden, sheet_rows in sheets[1:]:
        if not any(_filled(r) for r in sheet_rows) or (is_log and _is_lookup_list(sheet_rows)):
            continue
        matched, reason = None, None
        if hidden:
            reason = "hidden sheet"
        elif not is_log:
            reason = "the first sheet has no log header to compare with"
        else:
            matched, reason = _match_sheet(first_rows, sheet_rows)
        if matched is None:
            not_read.append((name, reason))
        elif matched:
            rows.extend(matched)
            names.append(name)
    return ", ".join(names), rows


def _load_sheet_overrides(step_dir: Path) -> dict:
    """file_url -> entry of sheet_overrides.json; a bad entry stops the step."""
    path = Path(step_dir) / SHEET_OVERRIDES_FILE
    entries = read_json(path) if path.exists() else {}
    for url, entry in entries.items():
        if not str(entry.get("reason") or "").strip() or not entry.get("sheets"):
            raise ValueError(f"{SHEET_OVERRIDES_FILE}: {url} needs a reason and sheets")
    return entries


def _mapped_sheet_rows(name, rows, first_keys, columns, width):
    """Data rows of one listed sheet, in the first sheet's column order."""
    listed = {_column_key(k): v for k, v in columns.items()}
    start = next((i for i, r in enumerate(rows) if len(_filled(r)) >= 2), None)
    keys = _header_keys(rows[start]) if start is not None else []
    if len(keys) != len(set(keys)) or set(keys) - {""} != set(listed):
        raise ValueError(f"sheet {name}: header does not match {SHEET_OVERRIDES_FILE}")
    target = {}
    for i, key in enumerate(keys):
        if key and listed[key] is not None:
            target[i] = first_keys.index(_column_key(listed[key]))
    out = []
    for row in rows[start + 1:]:
        if not _filled(row) or _header_keys(row) == keys:
            continue
        if any(i >= len(keys) or not keys[i] for i in _filled(row)):
            raise ValueError(f"sheet {name}: a value in a column with no heading")
        mapped = [None] * width
        for i in _filled(row):
            if i in target:
                mapped[target[i]] = row[i]
        out.append(mapped)
    return out


def _join_listed_sheets(sheets, spec, not_read):
    """As _join_sheets, for a workbook whose sheets are named in sheet_overrides.json.

    With period_from_sheet_name, a last column LOG_PERIOD_HEADER holds the year
    that each row's sheet is named after.
    """
    first_name, _, first_rows = sheets[0]
    header_idx = len(_header_block(first_rows)) - 1
    if header_idx < 0:
        raise ValueError(f"sheet {first_name}: no log header")
    first_keys = _header_keys(first_rows[header_idx])
    by_name = {name: rows for name, hidden, rows in sheets[1:] if not hidden}
    listed = {s["name"]: s["columns"] for s in spec["sheets"]}
    missing = sorted(set(listed) - set(by_name))
    if missing:
        raise ValueError(f"sheets listed in {SHEET_OVERRIDES_FILE} not found: {missing}")
    for name, _, rows in sheets[1:]:
        if name not in listed and any(_filled(r) for r in rows):
            not_read.append((name, f"not listed in {SHEET_OVERRIDES_FILE}"))

    width = max(len(r) for r in first_rows)
    blocks = [(first_name, [list(r) for r in first_rows])]
    blocks += [(name, _mapped_sheet_rows(name, by_name[name], first_keys, listed[name], width))
               for name in by_name if name in listed]
    rows = []
    for index, (name, block) in enumerate(blocks):
        if spec.get("period_from_sheet_name"):
            if not re.fullmatch(r"20\d\d", name):
                raise ValueError(f"sheet {name}: the name is not a year")
            for i, row in enumerate(block):
                row += [None] * (width - len(row))
                if index == 0 and i == header_idx:
                    row.append(LOG_PERIOD_HEADER)
                else:
                    row.append(name if (index or i > header_idx) and _filled(row) else None)
        rows.extend(block)
    return ", ".join(name for name, _ in blocks), rows


def _extract_xlsx(file_bytes, not_read=None, sheet_spec=None):
    """Parse XLSX bytes. Returns (sheet_name, rows, fallback_cells, has_multiple_sheets).

    has_multiple_sheets is True when a sheet with content was not read; those
    are added to not_read as (name, reason).
    """
    import openpyxl
    not_read = [] if not_read is None else not_read
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    sheets = []
    fallback_cells = []
    for sheet_idx, ws in enumerate(wb.worksheets):
        rows = []
        for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
            serialised_row = []
            for col_idx, cell_val in enumerate(row):
                val, used_fallback = serialise_cell(cell_val)
                if used_fallback and sheet_idx == 0:
                    fallback_cells.append(
                        (row_idx, col_idx, type(cell_val).__name__, repr(cell_val)[:50])
                    )
                serialised_row.append(val)
            rows.append(serialised_row)
        sheets.append((ws.title, ws.sheet_state != "visible", rows))
    wb.close()
    if sheet_spec:
        sheet_name, rows = _join_listed_sheets(sheets, sheet_spec, not_read)
    else:
        sheet_name, rows = _join_sheets(sheets, not_read)
    return sheet_name, rows, fallback_cells, bool(not_read)


def _extract_ods(file_bytes, not_read=None):
    """Parse ODS bytes. Returns (sheet_name, rows, fallback_cells, has_multiple_sheets)."""
    not_read = [] if not_read is None else not_read
    sheet_name, rows = _join_sheets(read_ods(file_bytes), not_read)
    return sheet_name, rows, [], bool(not_read)


# Elements whose presence means the text read might not be the text shown
_DOCX_UNREADABLE = {
    "tracked changes": ("w:ins", "w:del", "w:moveFrom", "w:moveTo",
                        "w:cellIns", "w:cellDel", "w:cellMerge"),
    "embedded content": ("w:altChunk",),
}


def _docx_numbering_format(document, paragraph):
    """Format of the number Word draws before a paragraph, or None if it draws none.

    "unknown" when the file does not say.
    """
    from docx.oxml.ns import qn

    def val(element, path):
        for name in path:
            element = None if element is None else element.find(qn(name))
        return None if element is None else element.get(qn("w:val"))

    styles = {s.get(qn("w:styleId")): s for s in document.styles.element.findall(qn("w:style"))}
    num_id = val(paragraph, ("w:pPr", "w:numPr", "w:numId"))
    level = val(paragraph, ("w:pPr", "w:numPr", "w:ilvl"))
    style = styles.get(val(paragraph, ("w:pPr", "w:pStyle")))
    seen = []
    while style is not None and style not in seen:
        seen.append(style)
        num_id = num_id or val(style, ("w:pPr", "w:numPr", "w:numId"))
        level = level or val(style, ("w:pPr", "w:numPr", "w:ilvl"))
        style = styles.get(val(style, ("w:basedOn",)))
    if num_id is None or num_id == "0":
        return None
    level = level or "0"

    def level_format(parent):
        for lvl in parent.findall(qn("w:lvl")):
            if lvl.get(qn("w:ilvl")) == level:
                return val(lvl, ("w:numFmt",))
        return None

    try:
        numbering = document.part.numbering_part.element
    except (KeyError, NotImplementedError):
        return "unknown"
    for num in numbering.findall(qn("w:num")):
        if num.get(qn("w:numId")) != num_id:
            continue
        for override in num.findall(qn("w:lvlOverride")):
            if override.get(qn("w:ilvl")) == level and (fmt := level_format(override)):
                return fmt
        abstract_id = val(num, ("w:abstractNumId",))
        for abstract in numbering.findall(qn("w:abstractNum")):
            if abstract.get(qn("w:abstractNumId")) == abstract_id:
                return level_format(abstract) or "unknown"
    return "unknown"


_LETTERS = "abcdefghijklmnopqrstuvwxyz"
_LIST_MARKS = {
    "decimal": str,
    "lowerLetter": lambda n: _LETTERS[n - 1] if n <= 26 else None,
    "upperLetter": lambda n: _LETTERS[n - 1].upper() if n <= 26 else None,
}


def _docx_list_marks(document) -> dict:
    """The number Word draws before each paragraph of a simple list.

    Simple: one top-level list with its own counter and no overrides, such as
    "1." or "a)". Paragraphs of any other numbering are left out: their number
    cannot be worked out reliably.
    """
    from docx.oxml.ns import qn

    def val(element, name):
        child = None if element is None else element.find(qn(name))
        return None if child is None else child.get(qn("w:val"))

    try:
        numbering = document.part.numbering_part.element
    except (KeyError, NotImplementedError):
        return {}
    nums = {n.get(qn("w:numId")): n for n in numbering.findall(qn("w:num"))}
    users = Counter(val(n, "w:abstractNumId") for n in nums.values())
    simple = {}
    for num_id, num in nums.items():
        abstract_id = val(num, "w:abstractNumId")
        if users[abstract_id] != 1 or num.find(qn("w:lvlOverride")) is not None:
            continue
        for abstract in numbering.findall(qn("w:abstractNum")):
            if abstract.get(qn("w:abstractNumId")) != abstract_id:
                continue
            for level in abstract.findall(qn("w:lvl")):
                fmt, text = val(level, "w:numFmt"), val(level, "w:lvlText") or ""
                if (level.get(qn("w:ilvl")) == "0" and fmt in _LIST_MARKS
                        and text.count("%") == 1 and "%1" in text):
                    simple[num_id] = (int(val(level, "w:start") or 1), fmt, text)

    styles = {s.get(qn("w:styleId")): s for s in document.styles.element.findall(qn("w:style"))}
    counts: Counter = Counter()
    marks = {}
    for p in document.element.body.iter(qn("w:p")):
        properties = p.find(qn("w:pPr"))
        direct = None if properties is None else properties.find(qn("w:numPr"))
        num_id, level = val(direct, "w:numId"), val(direct, "w:ilvl")
        style, seen = styles.get(val(properties, "w:pStyle")), []
        while style is not None and style not in seen:
            seen.append(style)
            inherited = style.find(f'{qn("w:pPr")}/{qn("w:numPr")}')
            num_id = num_id or val(inherited, "w:numId")
            level = level or val(inherited, "w:ilvl")
            style = styles.get(val(style, "w:basedOn"))
        if num_id not in simple or (level or "0") != "0":
            continue
        start, fmt, text = simple[num_id]
        mark = _LIST_MARKS[fmt](start + counts[num_id])
        counts[num_id] += 1
        if mark is not None:
            marks[p] = text.replace("%1", mark)
    return marks


def _docx_cell(document, tc, marks):
    """Text of one table cell, or None when empty. Raises for what text cannot hold."""
    from docx.oxml.ns import qn
    from lib.docx_text import paragraph_text

    if next(tc.iter(qn("w:sym")), None) is not None:
        raise ValueError("symbol character in a table cell")
    if next(tc.iter(qn("w:txbxContent")), None) is not None:
        raise ValueError("text box in a table cell")
    paragraphs = []
    for p in tc.iter(qn("w:p")):
        text = paragraph_text(p)
        if _docx_numbering_format(document, p) not in (None, "bullet", "none"):
            if p not in marks:
                raise ValueError("automatic numbering in a table cell: the number is not in the text")
            text = f"{marks[p]} {text}" if text.strip() else text
        paragraphs.append(text)
    return "\n".join(paragraphs).strip() or None


def _is_layout_frame(table) -> bool:
    """True for a table that holds nothing but one other table."""
    from docx.oxml.ns import qn
    from lib.docx_text import paragraph_text

    cells = [tc for tr in table.findall(qn("w:tr")) for tc in tr.findall(qn("w:tc"))]
    return (sum(len(tc.findall(qn("w:tbl"))) for tc in cells) == 1
            and not any(paragraph_text(p).strip() for tc in cells for p in tc.findall(qn("w:p"))))


def _docx_table_rows(document, table, marks):
    """Rows of one table, a merged cell's value in its first position only, as in xlsx."""
    from docx.oxml.ns import qn

    rows = []
    for tr in table.iter(qn("w:tr")):  # also rows inside content controls
        row = [None] * tr.grid_before
        for tc in tr.iter(qn("w:tc")):
            value = _docx_cell(document, tc, marks)
            if tc.vMerge == "continue":
                if value is not None:
                    raise ValueError("text in a merged-away table cell")
            row.append(value)
            row.extend([None] * (tc.grid_span - 1))
        row.extend([None] * tr.grid_after)
        rows.append(row)
    width = max((len(r) for r in rows), default=0)
    return [r + [None] * (width - len(r)) for r in rows]


def _extract_docx(file_bytes):
    """Parse DOCX bytes. Returns (sheet_name, rows, fallback_cells, has_multiple_tables).

    Tables with the first table's column count are one log (Word logs are often
    one table per page); a repeated header is dropped. Tables of another width
    are not read and set has_multiple_tables. Raises ValueError when the text of
    a table cannot be read reliably.
    """
    import docx
    from docx.oxml.ns import qn

    document = docx.Document(io.BytesIO(file_bytes))
    body = document.element.body
    for problem, tags in _DOCX_UNREADABLE.items():
        if next(body.iter(*(qn(t) for t in tags)), None) is not None:
            raise ValueError(f"document has {problem}")

    tables = []
    marks = _docx_list_marks(document)
    for table in body.iter(qn("w:tbl")):
        if _is_layout_frame(table):
            continue
        if not all(_is_layout_frame(t) for t in table.iterancestors(qn("w:tbl"))):
            raise ValueError("nested table")
        if next(table.iterancestors(qn("w:txbxContent")), None) is not None:
            raise ValueError("table in a text box")
        rows = _docx_table_rows(document, table, marks)
        if any(v is not None for r in rows for v in r):
            tables.append(rows)
    if not tables:
        raise ValueError("no tables found")

    rows = list(tables[0])
    width = len(rows[0])
    if width == 1 and any(len(t[0]) > 1 for t in tables[1:]):
        raise ValueError("first table has one column and a later table has more: "
                         "it may be a title above the log")

    header = _header_block(rows)

    joined, has_multiple = 1, False
    for table in tables[1:]:
        if len(table[0]) != width:
            has_multiple = True
            continue
        start = [tuple(_normalise_cell(c) for c in r) for r in table[:len(header)]]
        # The longest end of the header block (titles, then header) that the table repeats
        repeated = next((n for n in range(len(header), 0, -1) if start[:n] == header[-n:]), 0)
        rows.extend(table[repeated:])
        joined += 1

    sheet_name = "table 1" if joined == 1 else f"tables 1-{joined}"
    return sheet_name, rows, [], has_multiple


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


def _extract_xls(file_bytes, not_read=None):
    """Parse XLS bytes. Returns (sheet_name, rows, fallback_cells, has_multiple_sheets).

    Sheets are joined as in _extract_xlsx. Falls back to CSV parsing when the
    file has a .xls extension but is actually a CSV (a common pattern on Irish
    government websites).
    """
    import xlrd
    not_read = [] if not_read is None else not_read
    try:
        wb = xlrd.open_workbook(file_contents=file_bytes)
    except xlrd.XLRDError as e:
        if "Expected BOF record" in str(e):
            return _extract_xls_csv_fallback(file_bytes)
        raise
    sheets = []
    fallback_cells = []
    for sheet_idx, ws in enumerate(wb.sheets()):
        rows = []
        for row_idx in range(ws.nrows):
            serialised_row = []
            for col_idx in range(ws.ncols):
                raw = _xlrd_cell_to_python(ws.cell(row_idx, col_idx), wb.datemode)
                val, used_fallback = serialise_cell(raw)
                if used_fallback and sheet_idx == 0:
                    fallback_cells.append(
                        (row_idx, col_idx, type(raw).__name__, repr(raw)[:50])
                    )
                serialised_row.append(val)
            rows.append(serialised_row)
        sheets.append((ws.name, ws.visibility != 0, rows))
    sheet_name, rows = _join_sheets(sheets, not_read)
    return sheet_name, rows, fallback_cells, bool(not_read)


_DEFAULT_PDF_TABLE_SETTINGS = {
    "snap_y_tolerance": 3,
    "snap_tolerance": 6,
    "edge_min_length": 10,
}


_EDGE_SLACK = 3        # points; edges this close to the table belong to it
_MIN_OPEN_GAP = 4      # points; smaller gaps are drawing noise, not a row
_MAX_OPEN_GAP = 500    # points; a long request can fill most of a page


def without_hidden_copy(page):
    """The page without a second copy of its text typed too small to see.

    PDF "remediator" tools lay the text again at about 0.01pt, and every cell
    then reads twice. Only a copy of some size is dropped (half as many
    characters as the readable text, or more); a few tiny marks are left alone.
    """
    chars = page.chars
    hidden = sum(c["size"] < 1 for c in chars)
    readable = len(chars) - hidden
    if not readable or hidden * 2 < readable:
        return page
    return page.filter(lambda o: o.get("object_type") != "char" or o["size"] >= 1)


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
SHEET_OVERRIDES_FILE = "sheet_overrides.json"
# Only reachable through an override: header_position needs the file's headings,
# pdfplumber_visible is for files with a hidden text layer and
# pymupdf_without_titles for page titles drawn inside the table.
_HEADER_POSITION = "header_position"
_OVERRIDE_ONLY = ("pdfplumber_visible", "pymupdf_without_titles")
_LABELLED_BLOCKS = "labelled_blocks"  # needs the file's labels and pages
_SHADED_ROWS = "shaded_rows"  # needs the file's headings and reference pattern
_POSITIONED_ROWS = "positioned_rows"  # needs headings, column positions and a reference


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
        elif name == _SHADED_ROWS:
            headers = entry.get("headers")
            if not (isinstance(headers, list) and len(headers) == 4
                    and isinstance(entry.get("reference"), str) and entry["reference"]):
                raise ValueError(
                    f"{EXTRACTOR_OVERRIDES_FILE}: {url}: {name} needs four headers and a reference")
        elif name == _POSITIONED_ROWS:
            headers, positions = entry.get("headers"), entry.get("positions")
            by_borders = positions == "borders"
            if not (isinstance(headers, list) and len(headers) > 2
                    and (by_borders or isinstance(positions, list)
                         and len(headers) == len(positions)
                         and positions == sorted(set(positions)))
                    and isinstance(entry.get("reference"), str) and entry["reference"]
                    and entry.get("rows") in ("rules", "references", "centred", "starts")
                    and (entry["rows"] != "starts" or isinstance(entry.get("starts"), dict))):
                raise ValueError(
                    f"{EXTRACTOR_OVERRIDES_FILE}: {url}: {name} needs headers, increasing "
                    "positions, a reference and rows")
        elif name == _LABELLED_BLOCKS:
            labels, pages = entry.get("labels"), entry.get("pages")
            if not (isinstance(labels, list) and len(labels) > 2
                    and isinstance(pages, list) and len(pages) == 2
                    and isinstance(entry.get("end"), str) and isinstance(entry.get("footer"), str)):
                raise ValueError(
                    f"{EXTRACTOR_OVERRIDES_FILE}: {url}: {name} needs labels, pages, end and footer")
        elif name not in CANDIDATE_ORDER + _OVERRIDE_ONLY:
            raise ValueError(
                f"{EXTRACTOR_OVERRIDES_FILE}: {url}: extractor {name!r} not in {CANDIDATE_ORDER}")
        columns = entry.get("positions") if name == "camelot_stream" else None
        if columns is not None and not (
                columns and all(isinstance(x, (int, float)) for x in columns)
                and columns == sorted(set(columns))):
            raise ValueError(f"{EXTRACTOR_OVERRIDES_FILE}: {url}: positions must be increasing numbers")
        reason = entry.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{EXTRACTOR_OVERRIDES_FILE}: {url}: a non-empty reason is required")
        if url in mapped and "pdf_extractor" in mapped[url]:
            raise ValueError(
                f"{url}: set in both {EXTRACTOR_OVERRIDES_FILE} and column_mappings.json "
                f"(pdf_extractor); keep one")
        if name in (_LABELLED_BLOCKS, _SHADED_ROWS, _POSITIONED_ROWS):
            out[url] = entry
        elif name == _HEADER_POSITION:
            out[url] = (name, entry["headers"], entry.get("positions"), entry.get("titles", []))
        else:
            out[url] = (name, columns) if columns else name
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
        for page in map(without_hidden_copy, pdf.pages):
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
    override_extractors=None, csv_layouts=None, sheet_overrides=None,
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

        if file_type == "pdf":
            # Before any extractor sees the file
            file_bytes, hidden_pages = remove_hidden_text(file_bytes)
            if hidden_pages:
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "error_type": "HiddenTextRemoved",
                    "error_message": "Text hidden under a dark box was removed before extraction",
                    "context": {"file_url": file_url, "public_body_id": item.get("public_body_id"),
                                "pages": hidden_pages},
                })

        pdf_extractor = "pdfplumber"
        merge_stats = {}
        pdf_table_selection = None
        pdf_camelot_attempted = False
        csv_encoding = None
        if file_type == "csv":
            rows, csv_encoding = read_csv(file_bytes)
            layouts = CSV_LAYOUTS if csv_layouts is None else csv_layouts
            rows, left_out = apply_csv_layout(
                rows, layouts.get(file_url, {}).get("second_layout"))
            sheet_name, has_multiple = "csv", False
            print(f"CSV read as {csv_encoding}: {file_url}")
            if left_out:
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "error_type": "CsvRowsNotInHeaderLayout",
                    "error_message": f"{len(left_out)} row(s) are not laid out as the header row; left out",
                    "context": {"file_url": file_url, "public_body_id": item.get("public_body_id"),
                                "row_numbers": left_out},
                })
        elif file_type in ("xlsx", "xls", "ods"):
            extract = {"xlsx": _extract_xlsx, "xls": _extract_xls, "ods": _extract_ods}[file_type]
            not_read = []
            sheet_spec = (sheet_overrides or {}).get(file_url)
            sheet_name, rows, _, has_multiple = (
                _extract_xlsx(file_bytes, not_read, sheet_spec) if sheet_spec
                else extract(file_bytes, not_read))
            if not_read:
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "error_type": "SheetsNotRead",
                    "error_message": f"{len(not_read)} sheet(s) with content were not read",
                    "context": {"file_url": file_url, "public_body_id": item.get("public_body_id"),
                                "sheets": [{"sheet": n, "reason": r} for n, r in not_read]},
                })
        elif file_type == "docx":
            sheet_name, rows, _, has_multiple = _extract_docx(file_bytes)
            if has_multiple:
                append_error(step_dir, {
                    "step": STEP_NAME,
                    "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "error_type": "DocxTablesNotRead",
                    "error_message": "Tables with another column count than the first were not read",
                    "context": {"file_url": file_url, "public_body_id": item.get("public_body_id")},
                })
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
                    if isinstance(spec, dict) and spec["extractor"] == _SHADED_ROWS:
                        cand = candidates.shaded_rows(file_bytes, spec["headers"], spec["reference"])
                    elif isinstance(spec, dict) and spec["extractor"] == _POSITIONED_ROWS:
                        cand = candidates.positioned_rows(file_bytes, spec)
                    elif isinstance(spec, dict):
                        cand = candidates.labelled_blocks(file_bytes, spec)
                    elif isinstance(spec, tuple) and spec[0] == _HEADER_POSITION:
                        cand = candidates.header_position(file_bytes, spec[1], spec[2], spec[3])
                    elif isinstance(spec, tuple):
                        cand = candidates.camelot_stream_columns(file_bytes, spec[1])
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
            if csv_encoding:
                result_record["csv_encoding"] = csv_encoding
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
    require_key()  # before any download or paid OCR, not at redaction after them
    errors_path = Path(step_dir) / "errors.json"
    if not errors_path.exists():
        write_json(errors_path, [])

    # Initialize cache
    cache = DisclosureFileCache(Path(step_dir).parent / "verify_disclosure_files" / "cache")
    manual_override_urls = _load_manual_override_urls(step_dir)
    skip_camelot_urls = _load_skip_camelot_urls(step_dir)
    override_extractors = _load_override_extractors(step_dir)
    sheet_overrides = _load_sheet_overrides(step_dir)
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
                override_extractors, sheet_overrides=sheet_overrides,
            )
            for item in items_to_process
        ]
        results = [f.result() for f in futures]

    before = {r["file_url"]: r for r in previous if r.get("file_type") != "html"}
    all_results, kept = [], []
    for i, (result_list, mark_processed) in enumerate(results):
        file_url = items_to_process[i]["file_url"]
        for result in result_list:
            result["rows"] = redact_rows(file_url, result["rows"])
        all_results.extend(result_list)
        if not result_list and mark_processed:
            writer.processed_keys.add(file_url)
        elif not result_list and file_url in before:
            # Download failed: keep the last rows and try again next run
            writer.keep_pending(items_to_process[i]["public_body_id"])
            kept.append(before[file_url])

    # One append, so an interrupted run never writes the output without its pages
    writer.append(all_results + kept + page_records)

    if verbose:
        print(".", end="", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Download and convert disclosure log files (XLSX/XLS/DOCX/PDF) to JSON arrays"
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
    require_key()  # before anything is read, written or fetched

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
    write_rows_on_one_line(output_path)
    write_status(step_dir, count)
    if args.verbose:
        print()
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
