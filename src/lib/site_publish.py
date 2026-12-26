"""Manifest parsing and execution for publishing the built site tree."""
import hashlib
import http.client
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

MANIFEST_PATH = ".deploy-manifest.json"
MANIFEST_CONTENT_TYPE = "application/json; charset=utf-8"
MANIFEST_VERSION = 1
OBJECT_ID_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
DEFAULT_SITE_BASE_URL = "https://data.publicinformation.ie"
# Each changed file is purged by its own URL. A single folder purge left old
# copies being served until they expired, so it is only used above this limit.
MAX_EXACT_PURGES = 1000
LIVE_CHECK_FILES = 20
LIVE_CHECK_MAX_BYTES = 5_000_000
LIVE_CHECK_WAITS = (5, 15, 30, 60, 60, 60, 60)  # about 5 minutes in total


class ManifestError(Exception):
    pass


class PublishError(Exception):
    pass


@dataclass(frozen=True)
class LocalFile:
    path: str
    sha256: str
    content_type: str | None
    size: int


@dataclass(frozen=True)
class RemoteFile:
    sha256: str | None
    content_type: str | None


@dataclass
class RemoteState:
    part: str
    commit: str | None
    pending_commit: str | None
    files: dict[str, RemoteFile]
    notices: list[str] = field(default_factory=list)
    pending_paths: list[str] = field(default_factory=list)
    uncommitted: bool = False
    published_at: str | None = None
    has_manifest: bool = False


@dataclass(frozen=True)
class UploadBatch:
    index: bool
    depth: int | None
    files: tuple[LocalFile, ...]


@dataclass
class PartPlan:
    part: str
    local_files: list[LocalFile]
    remote: RemoteState | None
    uploads: list[LocalFile]
    deletes: list[str]
    batches: list[UploadBatch]
    excluded: list[str]
    upload_bytes: int
    remote_count: int
    notices: list[str] = field(default_factory=list)
    remote_error: str | None = None


@dataclass
class DeploymentPlan:
    root: Path
    parts: list[PartPlan]
    refusals: list[str]
    head: str | None = None
    uncommitted: bool = False


@dataclass(frozen=True)
class ParsedManifest:
    commit: str | None
    uncommitted: bool
    published_at: str | None
    files: dict[str, RemoteFile]
    pending_commit: str | None
    pending_paths: list[str]


@dataclass(frozen=True)
class PublishSummary:
    uploaded: int = 0
    deleted: int = 0
    failed_deletions: int = 0
    unchanged: int = 0


def plural(count, word):
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _validate_site_path(path):
    if not isinstance(path, str) or not path:
        raise ManifestError(f"invalid site path {path!r}")
    if (path.startswith("/") or "\\" in path or "\x00" in path
            or path.endswith("/")):
        raise ManifestError(f"invalid site path {path!r}")
    segments = path.split("/")
    if any(seg in {"", ".", ".."} for seg in segments):
        raise ManifestError(f"invalid site path {path!r}")
    if segments[-1] == MANIFEST_PATH:
        raise ManifestError(f"invalid site path {path!r}: reserved manifest name")
    return path


def _is_utc_iso(value):
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    offset = parsed.utcoffset()
    return offset is not None and offset.total_seconds() == 0


def parse_manifest(data, part):
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ManifestError(f"invalid JSON: {exc}") from None
    if not isinstance(obj, dict):
        raise ManifestError("manifest is not an object")
    version = obj.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version != MANIFEST_VERSION:
        raise ManifestError(f"unsupported version {version!r}")
    if obj.get("part") != part:
        raise ManifestError(f"part is {obj.get('part')!r}, expected {part!r}")
    has_pending = "pending" in obj
    if "commit" not in obj:
        raise ManifestError("commit is required")
    commit = obj["commit"]
    if commit is None:
        if not has_pending:
            raise ManifestError("commit may be null only when pending is present")
    elif not isinstance(commit, str) or not OBJECT_ID_RE.fullmatch(commit):
        raise ManifestError(
            f"commit must be a full lowercase hex object id, got {commit!r}")
    uncommitted = obj.get("uncommitted")
    if not isinstance(uncommitted, bool):
        raise ManifestError("uncommitted must be a boolean")
    if "published_at" not in obj:
        raise ManifestError("published_at is required")
    published_at = obj["published_at"]
    if published_at is None:
        if not has_pending:
            raise ManifestError(
                "published_at may be null only when pending is present")
    elif not _is_utc_iso(published_at):
        raise ManifestError(
            f"published_at must be a UTC ISO timestamp, got {published_at!r}")
    files_raw = obj.get("files")
    if not isinstance(files_raw, dict):
        raise ManifestError("files must be an object")
    files: dict[str, RemoteFile] = {}
    for path, entry in files_raw.items():
        _validate_site_path(path)
        if not isinstance(entry, dict):
            raise ManifestError(f"files[{path!r}] must be an object")
        if "sha256" not in entry or "type" not in entry:
            raise ManifestError(f"files[{path!r}] must have sha256 and type")
        digest = entry["sha256"]
        ctype = entry["type"]
        if digest is not None and (
                not isinstance(digest, str) or not SHA256_RE.fullmatch(digest)):
            raise ManifestError(
                f"files[{path!r}].sha256 must be null or 64 lowercase hex characters")
        if ctype is not None and (not isinstance(ctype, str) or not ctype):
            raise ManifestError(
                f"files[{path!r}].type must be null or a non-empty string")
        files[path] = RemoteFile(digest, ctype)
    pending_commit = None
    pending_paths: list[str] = []
    if has_pending:
        pending = obj["pending"]
        if not isinstance(pending, dict):
            raise ManifestError("pending must be an object")
        if "commit" not in pending:
            raise ManifestError("pending.commit is required")
        pc = pending["commit"]
        if not isinstance(pc, str) or not OBJECT_ID_RE.fullmatch(pc):
            raise ManifestError(
                f"pending.commit must be a full lowercase hex object id, got {pc!r}")
        paths = pending.get("paths")
        if not isinstance(paths, list):
            raise ManifestError("pending.paths must be a list of paths")
        for path in paths:
            _validate_site_path(path)
        pending_commit = pc
        pending_paths = list(paths)
        for path in paths:
            existing = files.get(path)
            files[path] = RemoteFile(
                None, existing.content_type if existing is not None else None)
    return ParsedManifest(
        commit=commit, uncommitted=uncommitted, published_at=published_at,
        files=files, pending_commit=pending_commit, pending_paths=pending_paths)


def read_remote_state(zone, part):
    """Return (RemoteState | None, error message | None) for one part."""
    data = zone.get(MANIFEST_PATH)
    if data is None:
        listing = zone.list_files()
        if not isinstance(listing, dict):
            return None, f"malformed zone listing for {part}: listing is not an object"
        files = {}
        try:
            for path, digest in listing.items():
                _validate_site_path(path)
                files[path] = RemoteFile(digest, None)
        except ManifestError as exc:
            return None, f"malformed zone listing for {part}: {exc}"
        return RemoteState(part, None, None, files), None
    try:
        parsed = parse_manifest(data, part)
    except ManifestError as exc:
        return None, f"malformed {MANIFEST_PATH} for {part}: {exc}"
    notices = []
    if parsed.pending_commit is not None:
        notices.append(
            f"pending commit {parsed.pending_commit} has "
            f"{plural(len(set(parsed.pending_paths)), 'path')} with unknown content")
    return RemoteState(
        part, parsed.commit, parsed.pending_commit, parsed.files, notices,
        pending_paths=parsed.pending_paths, uncommitted=parsed.uncommitted,
        published_at=parsed.published_at, has_manifest=True), None


def _serialize_manifest(part, *, commit, uncommitted, published_at, files,
                        pending=None):
    obj = {
        "version": MANIFEST_VERSION,
        "part": part,
        "commit": commit,
        "uncommitted": bool(uncommitted),
        "published_at": published_at,
        "files": {
            path: {"sha256": entry.sha256, "type": entry.content_type}
            for path, entry in sorted(files.items())
        },
    }
    if pending is not None:
        pending_commit, pending_paths = pending
        obj["pending"] = {
            "commit": pending_commit,
            "paths": list(pending_paths),
        }
    return (json.dumps(obj, indent=2) + "\n").encode("utf-8")


def site_base_url(env=None):
    env = os.environ if env is None else env
    raw = env.get("SITE_BASE_URL") or DEFAULT_SITE_BASE_URL
    base = raw.rstrip("/")
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
        raise PublishError(f"SITE_BASE_URL must be an https:// URL, got {raw!r}")
    return base


def _encode_site_path(path):
    return urllib.parse.quote(path, safe="/")


def _purge_entries(base_url, part, paths):
    entries: list[tuple[str, str]] = []
    seen = set()
    paths = list(paths)
    for path in paths:
        url = f"{base_url}/{_encode_site_path(path)}"
        if url not in seen:
            seen.add(url)
            entries.append((url, path))
        if path == "index.html" or path.endswith("/index.html"):
            if path == "index.html":
                dir_url = f"{base_url}/"
            else:
                prefix = path[:-len("index.html")]
                dir_url = f"{base_url}/{_encode_site_path(prefix)}"
            if dir_url not in seen:
                seen.add(dir_url)
                entries.append((dir_url, path))
    if len(entries) > MAX_EXACT_PURGES:
        wildcard = f"{base_url}/documents/*" if part == "documents" else f"{base_url}/*"
        label = paths[0] if paths else part
        return [(wildcard, label)]
    return entries


def purge_urls(base_url, part, paths):
    return [url for url, _ in _purge_entries(base_url, part, paths)]


class LiveSite:
    """Reads published files the way a visitor does. `opener` is injectable."""

    def __init__(self, opener=None):
        self._open = opener or urllib.request.urlopen

    def fetch(self, url):
        """Return the body, or None when the site has no such file."""
        req = urllib.request.Request(url, headers={"User-Agent": "deploy-check"})
        try:
            with self._open(req, timeout=60) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
            if status == 404:
                return None
            raise


def _spread(items, limit):
    if len(items) <= limit:
        return list(items)
    return [items[i * len(items) // limit] for i in range(limit)]


def _live_sample(part_plan):
    """Map a sample of changed paths to the hash they should have, None if deleted."""
    small = [f for f in part_plan.uploads if f.size <= LIVE_CHECK_MAX_BYTES]
    sample: dict[str, str | None] = {
        f.path: f.sha256 for f in _spread(small, LIVE_CHECK_FILES)}
    sample.update(dict.fromkeys(_spread(part_plan.deletes, LIVE_CHECK_FILES)))
    return sample


def _fetch_sample(live, base_url, paths):
    """Return {path: hash, or None when missing}; a failed request has no entry."""
    found: dict[str, str | None] = {}
    for path in paths:
        try:
            body = live.fetch(f"{base_url}/{_encode_site_path(path)}")
        except (OSError, http.client.HTTPException):
            continue
        found[path] = None if body is None else hashlib.sha256(body).hexdigest()
    return found


def _check_live(live, base_url, expected, sleep):
    """Return {path: problem} for sampled paths that are still not current."""
    waiting = dict(expected)
    for wait in (*LIVE_CHECK_WAITS, None):
        found = _fetch_sample(live, base_url, waiting)
        waiting = {
            path: digest for path, digest in waiting.items()
            if path not in found or found[path] != digest}
        if not waiting or wait is None:
            break
        sleep(wait)
    return {
        path: "old copy still served" if path in found else "request failed"
        for path in waiting}


def _utc_now():
    return datetime.now(timezone.utc)


def _timestamp(clock):
    value = (clock or _utc_now)()
    if not isinstance(value, datetime):
        raise PublishError("clock must return a datetime")
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _put_manifest(zone, part, data):
    try:
        zone.put(MANIFEST_PATH, data, MANIFEST_CONTENT_TYPE)
    except Exception as exc:
        raise PublishError(f"write {MANIFEST_PATH} for {part} failed: {exc}") from exc


def _warn_stderr(message):
    print(message, file=sys.stderr)


def _upload_batch(zone, root, batch, workers):
    if not batch.files:
        return
    stop = threading.Event()
    gate = threading.Lock()
    failures: list[PublishError] = []
    failures_lock = threading.Lock()

    def fail_upload(error):
        with gate:
            stop.set()
        with failures_lock:
            failures.append(error)

    def upload_one(f):
        try:
            path = f.path
            if stop.is_set():
                return
            full = Path(root) / "public" / path
            try:
                data = full.read_bytes()
            except OSError as exc:
                error = PublishError(f"read public/{path} failed: {exc}")
                error.__cause__ = exc
                fail_upload(error)
                return
            if hashlib.sha256(data).hexdigest() != f.sha256:
                fail_upload(PublishError(f"public/{path} changed after planning"))
                return
            if f.content_type is None:
                fail_upload(PublishError(f"public/{path} has no content type"))
                return
            # A worker that passes the gate before a failure is an in-flight upload.
            with gate:
                if stop.is_set():
                    return
            try:
                zone.put(path, data, f.content_type)
            except Exception as exc:
                error = PublishError(f"upload {path} failed: {exc}")
                error.__cause__ = exc
                fail_upload(error)
        except BaseException:
            with gate:
                stop.set()
            raise

    pool = ThreadPoolExecutor(max_workers=workers)
    futures = {}
    try:
        for f in batch.files:
            futures[pool.submit(upload_one, f)] = f
        for future in as_completed(futures):
            f = futures[future]
            try:
                future.result()
            except Exception as exc:
                with gate:
                    stop.set()
                if isinstance(exc, PublishError):
                    error = exc
                else:
                    error = PublishError(f"upload {f.path} failed: {exc}")
                    error.__cause__ = exc
                with failures_lock:
                    failures.append(error)
    except BaseException:
        with gate:
            stop.set()
        for future in futures:
            future.cancel()
        raise
    finally:
        pool.shutdown(wait=True)
    if failures:
        failures.sort(key=str)
        if len(failures) == 1:
            raise failures[0]
        combined = PublishError("; ".join(str(e) for e in failures))
        combined.__cause__ = failures[0]
        raise combined


def publish(plan, zones, *, purger=None, clock=None, workers=8, base_url=None,
            emit=print, warn=None, live=None, sleep=time.sleep):
    if workers < 1:
        raise PublishError("workers must be at least 1")
    if plan.refusals:
        raise PublishError("cannot publish a refused plan: " + "; ".join(plan.refusals))
    new_commit = plan.head
    if not isinstance(new_commit, str) or not OBJECT_ID_RE.fullmatch(new_commit):
        raise PublishError(f"invalid commit to publish: {new_commit!r}")
    base = None
    if purger is not None:
        base = site_base_url() if base_url is None else site_base_url(
            {"SITE_BASE_URL": base_url})
    if warn is None:
        warn = _warn_stderr
    for part_plan in plan.parts:
        if zones.get(part_plan.part) is None:
            raise PublishError(f"no zone for part {part_plan.part}")
        if part_plan.remote is None:
            raise PublishError(
                f"no remote state for part {part_plan.part}: {part_plan.remote_error}")

    uploaded = 0
    deleted = 0
    failed_deletions = 0
    unchanged = 0
    live_problems: dict[str, str] = {}
    for part_plan in plan.parts:
        part = part_plan.part
        zone = zones[part]
        remote = part_plan.remote
        if remote is None:
            raise PublishError(
                f"no remote state for part {part}: {part_plan.remote_error}")
        unchanged += len(part_plan.local_files) - len(part_plan.uploads)

        if not part_plan.uploads and not part_plan.deletes:
            if (remote.commit == new_commit and remote.pending_commit is None
                    and remote.uncommitted == plan.uncommitted):
                emit(f"{part}: nothing to do ({len(part_plan.local_files)} files unchanged)")
                continue
            final_files = {
                f.path: RemoteFile(f.sha256, f.content_type)
                for f in part_plan.local_files
            }
            data = _serialize_manifest(
                part, commit=new_commit, uncommitted=plan.uncommitted,
                published_at=_timestamp(clock), files=final_files)
            _put_manifest(zone, part, data)
            emit(f"{part}: manifest saved ({len(part_plan.local_files)} files unchanged)")
            continue

        pending_paths = sorted(
            {f.path for f in part_plan.uploads}
            | set(part_plan.deletes)
            | set(remote.pending_paths))
        pending_data = _serialize_manifest(
            part, commit=remote.commit, uncommitted=remote.uncommitted,
            published_at=remote.published_at, files=remote.files,
            pending=(new_commit, pending_paths))
        _put_manifest(zone, part, pending_data)
        emit(f"{part}: pending manifest saved ({len(pending_paths)} paths)")

        live_expected: dict[str, str | None] = {}
        if live is not None and base is not None:
            live_expected = _live_sample(part_plan)
            # Put the old copies in the cache, so the later check proves the purge.
            _fetch_sample(live, base, live_expected)

        for batch in part_plan.batches:
            _upload_batch(zone, plan.root, batch, workers)
        emit(
            f"{part}: upload: {len(part_plan.uploads)} files uploaded, "
            f"{part_plan.upload_bytes} bytes in {len(part_plan.batches)} batches")

        upload_paths = [f.path for f in part_plan.uploads]
        if purger is None:
            emit(f"{part}: purge uploads: skipped (local target has no CDN)")
        else:
            count = _run_purge(purger, base, part, upload_paths, "uploads")
            emit(f"{part}: purge uploads: {count} URLs")

        successful_deletes = []
        failed_delete_paths = []
        for path in part_plan.deletes:
            try:
                zone.delete(path)
            except Exception as exc:
                warn(f"warning: delete {path} failed: {exc}")
                failed_delete_paths.append(path)
            else:
                successful_deletes.append(path)
        emit(
            f"{part}: delete: {len(successful_deletes)} deleted, "
            f"{len(failed_delete_paths)} failed")

        if purger is None:
            emit(f"{part}: purge deletes: skipped (local target has no CDN)")
        else:
            count = _run_purge(purger, base, part, successful_deletes, "deletes")
            emit(f"{part}: purge deletes: {count} URLs")

        final_files = {
            f.path: RemoteFile(f.sha256, f.content_type)
            for f in part_plan.local_files
        }
        for path in failed_delete_paths:
            final_files[path] = remote.files.get(path, RemoteFile(None, None))
        data = _serialize_manifest(
            part, commit=new_commit, uncommitted=plan.uncommitted,
            published_at=_timestamp(clock), files=final_files)
        _put_manifest(zone, part, data)
        emit(f"{part}: final manifest saved ({len(final_files)} files)")

        for path in failed_delete_paths:
            live_expected.pop(path, None)
        if live_expected and live is not None and base is not None:
            problems = _check_live(live, base, live_expected, sleep)
            live_problems.update(problems)
            if not problems:
                emit(f"{part}: live check: {len(live_expected)} changed files are current")

        uploaded += len(part_plan.uploads)
        deleted += len(successful_deletes)
        failed_deletions += len(failed_delete_paths)

    emit(
        f"summary: uploaded {uploaded}, deleted {deleted}, "
        f"failed deletions {failed_deletions}, unchanged {unchanged}")
    if live_problems:
        detail = "; ".join(f"{why}: {path}" for path, why in sorted(live_problems.items()))
        raise PublishError(
            "published, but the live check failed (cached copies expire after about "
            f"10 minutes; purge the zone in Bunny to clear them now): {detail}")
    return PublishSummary(
        uploaded=uploaded, deleted=deleted,
        failed_deletions=failed_deletions, unchanged=unchanged)


def _run_purge(purger, base_url, part, paths, phase):
    entries = _purge_entries(base_url, part, paths)
    for url, label in entries:
        try:
            purger.purge(url)
        except Exception as exc:
            raise PublishError(
                f"purge {phase} failed for {label} ({url}): {exc}") from exc
    return len(entries)
