#!/usr/bin/env python3
"""Compare two copies of the public site, or the live site with this checkout.

  python scripts/check_site_parity.py https://old.example https://new.example
  python scripts/check_site_parity.py build https://new.example
  python scripts/check_site_parity.py build https://live.example --sample 100

REFERENCE is a base URL or `build` for the local public/ tree. CANDIDATE is a
base URL. Every difference is listed and the exit code is 1 when any is found.
"""
import argparse
import hashlib
import http.client
import json
import random
import re
import subprocess
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib import site_files  # noqa: E402

KIND_ORDER = (
    "status", "sha256", "type", "cors", "range", "directory", "missing-page", "network",
)
REDIRECT_STATUSES = frozenset({301, 302, 307, 308})
MISSING_PATHS = (
    "parity-check-missing",
    "documents/parity-check-missing/meta.json",
    "latest/parity-check-missing/",
)
# Always part of a --sample run: the pages and indexes other files are found from.
ENTRY_POINTS = (
    "README.md",
    "documents/index.html",
    "documents/index.json",
    "index.html",
    "latest/foi-disclosures/bodies/manifest.json",
    "latest/public-bodies/public-bodies.csv",
    "llms.txt",
    "status.json",
)
MISSING_VALUE = "(missing)"
MAX_ATTEMPTS = 3
RETRY_DELAY = 1.0
TIMEOUT = 60
PROGRESS_EVERY = 500
CHUNK_SIZE = 1024 * 1024
PREFIX_BYTES = 101


class ParityError(Exception):
    pass


class ParityUsageError(ParityError):
    pass


@dataclass(frozen=True)
class Difference:
    kind: str
    path: str
    reference: str
    candidate: str

    def to_dict(self):
        return {
            "kind": self.kind,
            "path": self.path,
            "reference": self.reference,
            "candidate": self.candidate,
        }


@dataclass(frozen=True)
class Fetch:
    status: int | None
    error: str | None
    headers: dict[str, str]
    sha256: str
    length: int
    prefix: bytes


@dataclass(frozen=True)
class ParityReport:
    reference: str
    candidate: str
    commit: str
    started_at: str
    only: str | None
    files_checked: int
    differences: list[Difference]

    def counts(self) -> dict[str, int]:
        return {
            kind: sum(1 for d in self.differences if d.kind == kind)
            for kind in KIND_ORDER
            if any(d.kind == kind for d in self.differences)
        }

    def type_counts(self) -> list[dict[str, object]]:
        pairs: dict[tuple[str, str, str], int] = {}
        for diff in self.differences:
            if diff.kind != "type":
                continue
            ext = PurePosixPath(diff.path).suffix.lower() or "(none)"
            key = (ext, diff.reference, diff.candidate)
            pairs[key] = pairs.get(key, 0) + 1
        return [
            {
                "extension": ext,
                "reference": reference,
                "candidate": candidate,
                "count": count,
            }
            for (ext, reference, candidate), count in sorted(pairs.items())
        ]

    def to_dict(self):
        return {
            "reference": self.reference,
            "candidate": self.candidate,
            "commit": self.commit,
            "started_at": self.started_at,
            "only": self.only,
            "files_checked": self.files_checked,
            "differences": [d.to_dict() for d in self.differences],
            "counts": self.counts(),
            "type_counts": self.type_counts(),
        }


def _utc_now() -> str:
    return (datetime.now(timezone.utc)
            .isoformat(timespec="seconds").replace("+00:00", "Z"))


def _head(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=root, capture_output=True, check=False)
    except OSError as exc:
        raise ParityError(f"git failed in {root}: {exc}") from None
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise ParityError(f"cannot read HEAD in {root}: {detail}")
    return proc.stdout.decode().strip()


def _validate_base(raw: str, label: str) -> str:
    if not isinstance(raw, str) or not raw or any(ch.isspace() for ch in raw):
        raise ParityUsageError(
            f"{label} must be an http:// or https:// URL, got {raw!r}")
    base = raw.rstrip("/")
    parsed = urllib.parse.urlsplit(base)
    try:
        parsed.port
    except ValueError:
        raise ParityUsageError(
            f"{label} must be an http:// or https:// URL, got {raw!r}") from None
    if (parsed.scheme not in {"http", "https"} or not parsed.netloc
            or parsed.query or parsed.fragment):
        raise ParityUsageError(
            f"{label} must be an http:// or https:// URL, got {raw!r}")
    return base


def _validate_reference(raw: str) -> str:
    if raw == "build":
        return raw
    return _validate_base(raw, "reference")


def _validate_candidate(raw: str) -> str:
    if raw == "build":
        raise ParityUsageError("candidate must be a URL, not build")
    return _validate_base(raw, "candidate")


def _url(base: str, site_path: str) -> str:
    return f"{base}/{urllib.parse.quote(site_path, safe='/')}"


def _show(value: str | None) -> str:
    return MISSING_VALUE if value is None else value


def _normalize_type(value: str | None) -> str | None:
    if value is None:
        return None
    return ";".join(part.strip() for part in value.lower().split(";"))


def _net_value(fetch: Fetch) -> str:
    if fetch.error is not None:
        return fetch.error
    return str(fetch.status)


def _single_request(base: str, site_path: str,
                    extra_headers: dict[str, str] | None) -> Fetch:
    url = _url(base, site_path)
    parsed = urllib.parse.urlsplit(url)
    headers = {"Accept-Encoding": "identity"}
    if extra_headers:
        headers.update(extra_headers)
    connection: http.client.HTTPConnection | None = None
    response: http.client.HTTPResponse | None = None
    try:
        if parsed.scheme == "https":
            connection = http.client.HTTPSConnection(
                parsed.hostname, parsed.port, timeout=TIMEOUT)
        else:
            connection = http.client.HTTPConnection(
                parsed.hostname, parsed.port, timeout=TIMEOUT)
        target = parsed.path or "/"
        if parsed.query:
            target += "?" + parsed.query
        connection.request("GET", target, headers=headers)
        response = connection.getresponse()
        response_headers: dict[str, str] = {}
        for key, value in response.getheaders():
            lower = key.lower()
            if lower in response_headers:
                response_headers[lower] += ", " + value
            else:
                response_headers[lower] = value
        expected_length: int | None = None
        content_length = response_headers.get("content-length")
        if content_length is not None:
            text = content_length.strip()
            if not text.isdigit():
                return Fetch(None, f"error: invalid Content-Length {content_length!r}",
                             {}, "", 0, b"")
            expected_length = int(text)
        digest = hashlib.sha256()
        prefix = bytearray()
        length = 0
        while True:
            chunk = response.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
            length += len(chunk)
            if len(prefix) < PREFIX_BYTES:
                prefix.extend(chunk[:PREFIX_BYTES - len(prefix)])
        # http.client returns a short body without raising when the peer drops it.
        if expected_length is not None and length < expected_length:
            return Fetch(None, f"error: truncated body ({length} of {expected_length} bytes)",
                         {}, "", 0, b"")
        return Fetch(response.status, None, response_headers,
                     digest.hexdigest(), length, bytes(prefix))
    except (OSError, http.client.HTTPException) as exc:
        detail = str(exc) or type(exc).__name__
        return Fetch(None, f"error: {detail}", {}, "", 0, b"")
    finally:
        if response is not None:
            response.close()
        if connection is not None:
            connection.close()


def _fetch(base: str, site_path: str, extra_headers: dict[str, str] | None,
           sleep: Callable[[float], None]) -> Fetch:
    result: Fetch | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        result = _single_request(base, site_path, extra_headers)
        retryable = (
            result.error is not None
            or result.status == 429
            or (result.status is not None and 500 <= result.status < 600)
        )
        if not retryable:
            return result
        if attempt < MAX_ATTEMPTS:
            sleep(RETRY_DELAY)
    assert result is not None
    return result


def _local_full(root: Path, site_path: str) -> Fetch:
    try:
        ctype = site_files.content_type(site_path)
    except site_files.SiteFilesError as exc:
        raise ParityError(f"public/{site_path}: {exc}") from None
    path = root / "public" / site_path
    digest = hashlib.sha256()
    prefix = bytearray()
    length = 0
    try:
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
                digest.update(chunk)
                length += len(chunk)
                if len(prefix) < PREFIX_BYTES:
                    prefix.extend(chunk[:PREFIX_BYTES - len(prefix)])
    except OSError as exc:
        raise ParityError(f"cannot read public/{site_path}: {exc}") from None
    return Fetch(200, None, {
        "content-type": ctype,
        "access-control-allow-origin": "*",
    }, digest.hexdigest(), length, bytes(prefix))


def _local_range(full: Fetch, end: int) -> Fetch:
    body = full.prefix[1:end + 1]
    return Fetch(206, None, {
        "content-range": f"bytes 1-{end}/{full.length}",
    }, hashlib.sha256(body).hexdigest(), len(body), body)


def _content_range_ok(value: str | None, start: int, end: int, total: int) -> bool:
    if value is None:
        return False
    match = re.fullmatch(
        r"\s*bytes\s+(\d+)-(\d+)/(\d+)\s*", value, re.IGNORECASE)
    if not match:
        return False
    return (int(match.group(1)) == start
            and int(match.group(2)) == end
            and int(match.group(3)) == total)


def _range_outcome(full: Fetch, response: Fetch) -> tuple[bool, str]:
    end = min(100, full.length - 1)
    expected_cr = f"bytes 1-{end}/{full.length}"
    passed = f"206 {expected_cr}"
    if response.status != 206:
        return False, f"{response.status} (expected 206)"
    content_range = response.headers.get("content-range")
    if not _content_range_ok(content_range, 1, end, full.length):
        detail = f"206 Content-Range {content_range!r} (expected {expected_cr!r})"
        if response.length != end or response.prefix[:end] != full.prefix[1:end + 1]:
            detail += " and body differs"
        return False, detail
    if response.length != end:
        return False, f"206 body length {response.length} (expected {end})"
    if response.prefix[:end] != full.prefix[1:end + 1]:
        return False, "206 body differs from full body"
    return True, passed


def _slash_outcome(response: Fetch, full: Fetch) -> tuple[bool, str]:
    if response.status != 200:
        return False, f"with-slash {response.status} (expected 200)"
    if response.sha256 != full.sha256:
        return False, "with-slash 200 bytes differ from file"
    return True, "with-slash 200 ok"


def _origin(parts: urllib.parse.SplitResult) -> tuple[str, str, int | None]:
    scheme = parts.scheme.lower()
    port = parts.port
    if port is None:
        port = 443 if scheme == "https" else 80 if scheme == "http" else None
    return scheme, (parts.hostname or "").lower(), port


def _noslash_outcome(response: Fetch, base: str, request_url: str,
                     required_url: str) -> tuple[bool, str]:
    if response.status not in REDIRECT_STATUSES:
        return False, f"no-slash {response.status} (expected redirect)"
    location = response.headers.get("location")
    if location is None:
        return False, f"no-slash {response.status} Location missing"
    resolved = urllib.parse.urljoin(request_url, location)
    base_parts = urllib.parse.urlsplit(base)
    resolved_parts = urllib.parse.urlsplit(resolved)
    required_parts = urllib.parse.urlsplit(required_url)
    try:
        same_origin = _origin(resolved_parts) == _origin(base_parts)
    except ValueError:
        same_origin = False
    if not same_origin:
        return False, f"no-slash {response.status} Location={location} (different host)"
    if resolved_parts.query or resolved_parts.fragment:
        return False, (
            f"no-slash {response.status} Location={location} "
            "(unexpected query or fragment)")
    if (urllib.parse.unquote(resolved_parts.path)
            != urllib.parse.unquote(required_parts.path)):
        return False, (
            f"no-slash {response.status} Location={location} "
            f"(expected path {required_parts.path})")
    return True, f"no-slash {response.status} Location={location}"


def _check_directory(reference: str, candidate: str, site_path: str,
                     ref_full: Fetch, cand_full: Fetch,
                     sleep: Callable[[float], None]) -> list[Difference]:
    is_build = reference == "build"
    is_root = site_path == "index.html"
    dir_prefix = "" if is_root else site_path[:-len("index.html")]
    slash_site = dir_prefix
    no_slash_site = dir_prefix.rstrip("/") if not is_root else ""

    if is_build:
        cand_slash = _fetch(candidate, slash_site, None, sleep)
        if cand_slash.error is not None:
            return [Difference("network", site_path, "with-slash 200 ok",
                               _net_value(cand_slash))]
        cand_slash_ok, cand_slash_val = _slash_outcome(cand_slash, cand_full)
        ref_slash_ok, ref_slash_val = True, "with-slash 200 ok"
    else:
        ref_slash = _fetch(reference, slash_site, None, sleep)
        cand_slash = _fetch(candidate, slash_site, None, sleep)
        if ref_slash.error is not None or cand_slash.error is not None:
            return [Difference("network", site_path, _net_value(ref_slash),
                               _net_value(cand_slash))]
        ref_slash_ok, ref_slash_val = _slash_outcome(ref_slash, ref_full)
        cand_slash_ok, cand_slash_val = _slash_outcome(cand_slash, cand_full)

    if is_root:
        if is_build:
            if not cand_slash_ok:
                return [Difference("directory", site_path,
                                   ref_slash_val, cand_slash_val)]
        elif not ref_slash_ok or not cand_slash_ok:
            return [Difference("directory", site_path,
                               ref_slash_val, cand_slash_val)]
        return []

    if is_build:
        cand_noslash = _fetch(candidate, no_slash_site, None, sleep)
        if cand_noslash.error is not None:
            return [Difference("network", site_path, "no-slash redirect",
                               _net_value(cand_noslash))]
        required_url = _url(candidate, slash_site)
        cand_noslash_ok, cand_noslash_val = _noslash_outcome(
            cand_noslash, candidate,
            _url(candidate, no_slash_site), required_url)
        required_path = urllib.parse.urlsplit(required_url).path
        ref_value = (
            f"{ref_slash_val}; no-slash redirect (301/302/307/308) "
            f"Location->{required_path}")
        cand_value = f"{cand_slash_val}; {cand_noslash_val}"
        if not cand_slash_ok or not cand_noslash_ok:
            return [Difference("directory", site_path, ref_value, cand_value)]
        return []

    ref_noslash = _fetch(reference, no_slash_site, None, sleep)
    cand_noslash = _fetch(candidate, no_slash_site, None, sleep)
    if ref_noslash.error is not None or cand_noslash.error is not None:
        return [Difference("network", site_path, _net_value(ref_noslash),
                           _net_value(cand_noslash))]
    ref_noslash_ok, ref_noslash_val = _noslash_outcome(
        ref_noslash, reference,
        _url(reference, no_slash_site), _url(reference, slash_site))
    cand_noslash_ok, cand_noslash_val = _noslash_outcome(
        cand_noslash, candidate,
        _url(candidate, no_slash_site), _url(candidate, slash_site))
    bad = (not ref_slash_ok or not cand_slash_ok
           or not ref_noslash_ok or not cand_noslash_ok
           or ref_noslash.status != cand_noslash.status)
    if bad:
        ref_value = f"{ref_slash_val}; {ref_noslash_val}"
        cand_value = f"{cand_slash_val}; {cand_noslash_val}"
        return [Difference("directory", site_path, ref_value, cand_value)]
    return []


def _check_file(reference: str, candidate: str, site_path: str, root: Path,
                sleep: Callable[[float], None]) -> list[Difference]:
    is_build = reference == "build"
    diffs: list[Difference] = []
    if is_build:
        ref_full = _local_full(root, site_path)
    else:
        ref_full = _fetch(reference, site_path, None, sleep)
    cand_full = _fetch(candidate, site_path, None, sleep)

    if ref_full.error is not None or cand_full.error is not None:
        diffs.append(Difference("network", site_path,
                                _net_value(ref_full), _net_value(cand_full)))
        return diffs
    if ref_full.status != 200 or cand_full.status != 200:
        diffs.append(Difference("status", site_path,
                                str(ref_full.status), str(cand_full.status)))
        return diffs
    if ref_full.sha256 != cand_full.sha256:
        diffs.append(Difference("sha256", site_path,
                                ref_full.sha256, cand_full.sha256))

    ref_type = ref_full.headers.get("content-type")
    cand_type = cand_full.headers.get("content-type")
    ref_missing = ref_type is None or not ref_type.strip()
    cand_missing = cand_type is None or not cand_type.strip()
    if (ref_missing or cand_missing
            or _normalize_type(ref_type) != _normalize_type(cand_type)):
        diffs.append(Difference(
            "type", site_path,
            MISSING_VALUE if ref_missing else ref_type,
            MISSING_VALUE if cand_missing else cand_type))

    ref_cors = ref_full.headers.get("access-control-allow-origin")
    cand_cors = cand_full.headers.get("access-control-allow-origin")
    if ref_cors != "*" or cand_cors != "*":
        diffs.append(Difference("cors", site_path,
                                _show(ref_cors), _show(cand_cors)))

    if ref_full.length >= 2 and cand_full.length >= 2:
        ref_end = min(100, ref_full.length - 1)
        cand_end = min(100, cand_full.length - 1)
        if is_build:
            ref_range = _local_range(ref_full, ref_end)
        else:
            ref_range = _fetch(
                reference, site_path, {"Range": f"bytes=1-{ref_end}"}, sleep)
        cand_range = _fetch(
            candidate, site_path, {"Range": f"bytes=1-{cand_end}"}, sleep)
        if ref_range.error is not None or cand_range.error is not None:
            diffs.append(Difference("network", site_path,
                                    _net_value(ref_range), _net_value(cand_range)))
        else:
            ref_ok, ref_val = _range_outcome(ref_full, ref_range)
            cand_ok, cand_val = _range_outcome(cand_full, cand_range)
            if not ref_ok or not cand_ok:
                diffs.append(Difference("range", site_path, ref_val, cand_val))

    if site_path == "index.html" or site_path.endswith("/index.html"):
        diffs.extend(_check_directory(
            reference, candidate, site_path, ref_full, cand_full, sleep))
    return diffs


def _check_missing(reference: str, candidate: str,
                   sleep: Callable[[float], None]) -> list[Difference]:
    diffs: list[Difference] = []
    for site_path in MISSING_PATHS:
        if reference == "build":
            ref_resp = Fetch(404, None, {}, "", 0, b"")
        else:
            ref_resp = _fetch(reference, site_path, None, sleep)
        cand_resp = _fetch(candidate, site_path, None, sleep)
        if ref_resp.error is not None or cand_resp.error is not None:
            diffs.append(Difference("network", site_path,
                                    _net_value(ref_resp), _net_value(cand_resp)))
            continue
        if ref_resp.status != 404 or cand_resp.status != 404:
            diffs.append(Difference("missing-page", site_path,
                                    str(ref_resp.status), str(cand_resp.status)))
    return diffs


def sample_files(files: Iterable[str], count: int, seed: str) -> list[str]:
    """Every entry point plus `count` other files, chosen by `seed` (the commit),
    so a run can be repeated and each commit checks different files."""
    if count < 1:
        raise ParityUsageError("--sample must be at least 1")
    everything = set(files)
    absent = [path for path in ENTRY_POINTS if path not in everything]
    if absent:
        raise ParityError(f"entry point(s) not in the site files: {', '.join(absent)}")
    others = sorted(everything.difference(ENTRY_POINTS))
    chosen = random.Random(seed).sample(others, min(count, len(others)))
    return sorted([*ENTRY_POINTS, *chosen])


def check(reference: str, candidate: str, files: Iterable[str], root: str | Path,
          *, commit: str | None = None, workers: int = 8, only: str | None = None,
          sleep: Callable[[float], None] = time.sleep,
          start_time: str | None = None) -> ParityReport:
    """Compare every file on both hosts and return the report."""
    ref = _validate_reference(reference)
    cand = _validate_candidate(candidate)
    if workers < 1:
        raise ParityUsageError("--workers must be at least 1")
    file_list = list(files)
    if only is not None:
        file_list = [path for path in file_list if path.startswith(only)]
        if not file_list:
            raise ParityUsageError(f"--only {only!r} matched no site files")
    root_path = Path(root)
    head = _head(root_path) if commit is None else commit
    started_at = _utc_now() if start_time is None else start_time

    results: list[list[Difference]] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(_check_file, ref, cand, site_path, root_path, sleep): index
            for index, site_path in enumerate(file_list)
        }
        results = [[] for _ in file_list]
        done = 0
        for future in as_completed(futures):
            results[futures[future]] = future.result()
            done += 1
            if done % PROGRESS_EVERY == 0:
                print(f"checked {done}/{len(file_list)} files",
                      file=sys.stderr, flush=True)
    differences: list[Difference] = []
    for file_diffs in results:
        differences.extend(file_diffs)
    differences.extend(_check_missing(ref, cand, sleep))
    order = {kind: index for index, kind in enumerate(KIND_ORDER)}
    differences.sort(key=lambda diff: (
        order.get(diff.kind, len(KIND_ORDER)), diff.path,
        diff.reference, diff.candidate))
    return ParityReport(
        reference=ref,
        candidate=cand,
        commit=head,
        started_at=started_at,
        only=only,
        files_checked=len(file_list),
        differences=differences,
    )


def format_report(report: ParityReport) -> str:
    if not report.differences:
        return (f"no differences: {report.files_checked} files checked "
                f"({report.reference} vs {report.candidate})")
    lines = [
        f"reference: {report.reference}",
        f"candidate: {report.candidate}",
        f"files checked: {report.files_checked}",
        f"differences: {len(report.differences)}",
    ]
    for kind in KIND_ORDER:
        items = [diff for diff in report.differences if diff.kind == kind]
        if not items:
            continue
        lines.append(f"{kind}: {len(items)}")
        if kind == "type":
            for entry in report.type_counts():
                lines.append(
                    f"  {entry['extension']} {entry['reference']} -> "
                    f"{entry['candidate']}: {entry['count']}")
        for diff in items[:20]:
            lines.append(
                f"  {diff.path}  reference={diff.reference}  candidate={diff.candidate}")
        if len(items) > 20:
            lines.append(f"  ... and {len(items) - 20} more")
    return "\n".join(lines)


def main(argv: list[str] | None = None, *, root: str | Path = REPO,
         files: Iterable[str] | None = None, commit: str | None = None,
         sleep: Callable[[float], None] = time.sleep) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("reference")
    parser.add_argument("candidate")
    parser.add_argument("--report", metavar="FILE")
    parser.add_argument("--only", metavar="PREFIX")
    parser.add_argument("--sample", type=int, metavar="N",
                        help="check the entry points and N other files, chosen by commit")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    report: ParityReport | None = None
    try:
        root_path = Path(root)
        if args.sample is not None and args.only is not None:
            raise ParityUsageError("--sample cannot be used with --only")
        if files is None:
            listing = site_files.list_site_files(root_path)
            if listing.missing:
                shown = ", ".join(f"public/{site}" for site in listing.missing[:5])
                more = (f" and {len(listing.missing) - 5} more"
                        if len(listing.missing) > 5 else "")
                word = "file" if len(listing.missing) == 1 else "files"
                raise ParityError(
                    f"{len(listing.missing)} tracked {word} missing from disk "
                    f"under public/: {shown}{more}")
            files = listing.files
        if args.sample is not None:
            commit = _head(root_path) if commit is None else commit
            files = sample_files(files, args.sample, commit)
        report = check(
            args.reference, args.candidate, files, root_path,
            commit=commit, workers=args.workers, only=args.only, sleep=sleep)
        if args.report:
            try:
                Path(args.report).write_text(
                    json.dumps(report.to_dict(), indent=2) + "\n",
                    encoding="utf-8")
            except OSError as exc:
                raise ParityError(
                    f"cannot write report {args.report}: {exc}") from None
    except (ParityError, site_files.SiteFilesError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    assert report is not None
    print(format_report(report))
    return 1 if report.differences else 0


if __name__ == "__main__":
    sys.exit(main())
