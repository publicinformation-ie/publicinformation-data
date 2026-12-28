#!/usr/bin/env python3
"""Step: convert_pdfs — convert each source PDF to page-addressed blocks with the
document's selected converter (Marker or Docling), cached by content.

Local compute, no paid call, but slow (hours on a first run). Each document is
converted by `converters/<name>/worker.py`, run with that converter's own venv
interpreter (`python -I`), one document per worker (`--workers N` runs N at once), under a timeout. The main
environment never imports marker or docling. See README.md for the store layout.

Reads only the source PDFs (via `fetch_pdfs/output.json`) and `documents.yml`;
no other step's output is modified. There is no failover: a document whose
selected converter fails gets a `ConversionFailed` error and no blocks.

Errors (errors.json): ConversionFailed, ConversionUnpositioned,
ConverterVersionMismatch, InsufficientDiskSpace.
"""
import argparse
import gzip
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import pymupdf

from documents import load_documents
from lib.cli_utils import add_doc_arg
from lib.file_utils import (IncrementalWriter, append_errors, read_json, retained_errors,
                            write_json, write_status)

# converters/ is a plain directory of stdlib helpers shared with the workers (no package).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "converters"))
import common  # noqa: E402  # pyright: ignore[reportMissingImports]

STEP_NAME = "convert_pdfs"
PAGE_FRAME_TOLERANCE_PT = 2.0   # worker page size may differ from PyMuPDF's by this much
GIB = 1024 ** 3
POLL_SECONDS = 0.2
STEP_DIR = Path(__file__).resolve().parent


def load_config(path: Path = STEP_DIR / "config.json") -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def worker_path(name: str) -> Path:
    return common.CONVERTERS_DIR / name / "worker.py"


def converter_config_path(name: str) -> Path:
    return common.CONVERTERS_DIR / name / "config.json"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cache_dir_for(store: Path, source_sha: str, converter: str, version: str,
                  config_hash: str) -> Path:
    return store / "conversions" / source_sha / f"{converter}-{version}-{config_hash[:8]}"


def free_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


class Unpositioned(Exception):
    """Block positions cannot be reconciled with the PDF's page frame."""


def reframe(doc: dict, pdf_path: Path) -> dict:
    """Rescale worker bboxes into the PyMuPDF page frame `extract_pages` uses.

    Every page must be within PAGE_FRAME_TOLERANCE_PT of the worker's size in
    each dimension (rounding, whole-point ceilings); anything larger means a
    rotation or crop mismatch, and the positions cannot be trusted.
    """
    pages = doc["pages"]
    with pymupdf.open(str(pdf_path)) as pdf:
        if len(pdf) != len(pages):
            raise Unpositioned(f"worker reported {len(pages)} pages, PDF has {len(pdf)}")
        frames = {i + 1: (float(pdf[i].rect.width), float(pdf[i].rect.height))
                  for i in range(len(pdf))}
    scale: dict[int, tuple[float, float]] = {}
    new_pages = []
    for page in pages:
        number = page["page"]
        if number not in frames:
            raise Unpositioned(f"worker page {number} is not in the PDF")
        pw, ph = frames[number]
        ww, wh = float(page["width"]), float(page["height"])
        if abs(pw - ww) > PAGE_FRAME_TOLERANCE_PT or abs(ph - wh) > PAGE_FRAME_TOLERANCE_PT:
            raise Unpositioned(
                f"page {number}: converter frame {ww:g}x{wh:g} pt vs PDF frame "
                f"{pw:.2f}x{ph:.2f} pt differs by more than {PAGE_FRAME_TOLERANCE_PT:g} pt")
        scale[number] = (pw / ww, ph / wh)
        new_pages.append({**page, "width": round(pw, 2), "height": round(ph, 2)})
    blocks = []
    for block in doc["blocks"]:
        sx, sy = scale[block["page"]]
        x0, y0, x1, y1 = block["bbox"]
        blocks.append({**block, "bbox": [round(x0 * sx, 2), round(y0 * sy, 2),
                                         round(x1 * sx, 2), round(y1 * sy, 2)]})
    return {**doc, "pages": new_pages, "blocks": blocks}


def write_gzip_json(path: Path, doc: dict) -> None:
    """Deterministic gzip: mtime 0, no embedded filename."""
    payload = (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    with open(path, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as gz:
            gz.write(payload)


class _Job:
    """One running worker subprocess and everything needed to finish its document."""

    def __init__(self, slug, name, version, config_hash, source_sha, pdf_path, final, rel,
                 work, stderr_path, proc, err_handle, timeout):
        self.slug, self.name, self.version = slug, name, version
        self.config_hash, self.source_sha = config_hash, source_sha
        self.pdf_path, self.final, self.rel = pdf_path, final, rel
        self.work, self.stderr_path, self.proc, self.err_handle = work, stderr_path, proc, err_handle
        self.timeout = timeout
        self.started = time.monotonic()
        self.deadline = self.started + timeout
        self.code: int | None = None
        self.peak = 0
        self.seconds = 0.0


def _start_job(slug, name, version, config_hash, config_path, source_sha, pdf_path, final,
               rel, store, tmp_root, timeout) -> _Job:
    work = Path(tempfile.mkdtemp(prefix=f"{slug}-", dir=tmp_root))   # distinct per document
    stderr_path = tmp_root / f"{work.name}.stderr"
    out = work / "out"
    out.mkdir()
    cmd = [str(common.venv_python(name)), "-I", str(worker_path(name)),
           "--pdf", str(pdf_path), "--out", str(out),
           "--config", str(config_path), "--store", str(store)]
    err = open(stderr_path, "wb")
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=err,
                                start_new_session=True)
    except BaseException:
        err.close()
        shutil.rmtree(work, ignore_errors=True)
        stderr_path.unlink(missing_ok=True)
        raise
    return _Job(slug, name, version, config_hash, source_sha, pdf_path, final, rel, work,
                stderr_path, proc, err, timeout)


def effective_config(name: str, overrides: dict | None, tmp_root: Path) -> tuple[Path, str]:
    """The worker config file and its hash for one document.

    A document without `converter_options` uses the converter's committed
    `config.json` bytes unchanged, so its cache key — and therefore the whole
    corpus cache — does not move. A document with options gets a deterministic
    merged copy under the run's temp root; the worker hashes those exact bytes,
    so only that document's cache entry is new.
    """
    base = converter_config_path(name)
    if not overrides:
        return base, common.config_sha256(base)
    merged = {**json.loads(base.read_text(encoding="utf-8")), **overrides}
    configs = tmp_root / "configs"
    configs.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(json.dumps(overrides, sort_keys=True).encode("utf-8")).hexdigest()
    path = configs / f"{name}-{digest[:12]}.json"
    path.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path, common.config_sha256(path)


def _poll_job(job: _Job) -> bool:
    """Non-blocking check of one worker; True once it is reaped (code and peak RSS set).

    Peak RSS is per document: `os.wait4` returns the resource usage of exactly
    that child (and descendants it reaped), so `ru_maxrss` is this document's
    high-water mark, even with several workers running. `getrusage(RUSAGE_CHILDREN)`
    is a running maximum over all children, not a per-document value, and
    `/usr/bin/time` differs by OS. ru_maxrss is bytes on macOS and KiB on Linux.
    A worker past its own deadline has its process group killed (timeout, code None).
    """
    pid, status, usage = os.wait4(job.proc.pid, os.WNOHANG)
    timed_out = False
    if not pid:
        if time.monotonic() < job.deadline:
            return False
        timed_out = True
        try:
            os.killpg(job.proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        _, status, usage = os.wait4(job.proc.pid, 0)
    job.err_handle.close()
    code = os.waitstatus_to_exitcode(status)
    job.proc.returncode = code      # reaped here; keep Popen from warning
    unit = 1 if sys.platform == "darwin" else 1024
    job.code = None if timed_out else code
    job.peak = int(usage.ru_maxrss) * unit
    job.seconds = round(time.monotonic() - job.started, 1)
    return True



def _last_line(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    except OSError:
        return ""
    return lines[-1].strip() if lines else ""


def clean_tmp(store: Path) -> Path:
    tmp_root = store / "conversions" / ".tmp"
    if tmp_root.exists():
        shutil.rmtree(tmp_root, ignore_errors=True)   # leftovers of a killed run
    tmp_root.mkdir(parents=True, exist_ok=True)
    return tmp_root


def _read_errors(step_dir) -> list:
    try:
        data = read_json(Path(step_dir) / "errors.json")
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _error(error_type: str, message: str, **context) -> dict:
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def process(records, pdf_paths, converters, step_dir, writer, store, config,
            doc_slug=None, verbose=False, workers=None, converter_options=None):
    """`records`: fetch_pdfs records; `pdf_paths`: slug -> PDF; `converters`: slug -> name;
    `converter_options`: slug -> per-document converter option overrides (optional).

    Up to `workers` worker subprocesses run at once, one document each (default:
    config["workers"], else 1). Documents are dispatched in sorted doc_slug order and
    each document's records and errors are committed in that same order, whatever
    order the workers finish in, so output.json and errors.json do not depend on
    `workers`. `workers` is a run setting, not part of the cache key.
    """
    step_dir, store = Path(step_dir), Path(store)
    n_workers = int(workers if workers is not None else config.get("workers", 1))
    if n_workers < 1:
        raise ValueError(f"workers must be >= 1, got {n_workers}")
    errors_path = step_dir / "errors.json"
    previous_errors = _read_errors(step_dir)
    input_keys = {r["doc_slug"] for r in records}
    processed_keys: set[str] = set()
    new_errors: list[dict] = []
    force = bool(getattr(writer, "_force", False))

    def write_errors() -> None:
        drop = input_keys if (force and doc_slug is None) else processed_keys
        write_json(errors_path,
                   retained_errors(previous_errors, input_keys, drop) + new_errors)

    (store / "conversions").mkdir(parents=True, exist_ok=True)
    tmp_root = clean_tmp(store)
    min_free = float(config["min_free_gib"]) * GIB
    timeout = float(config["timeout_seconds"])

    def low_disk(started: bool) -> dict | None:
        """The InsufficientDiskSpace error if free space is under the minimum."""
        free = free_bytes(store / "conversions")
        if free < min_free:
            tail = "no further documents started" if started else "nothing converted"
            return _error("InsufficientDiskSpace",
                          f"{free / GIB:.1f} GiB free under {store}, minimum is "
                          f"{min_free / GIB:g} GiB; {tail}",
                          store=str(store), free_bytes=free, min_free_bytes=int(min_free))
        return None

    slots: dict[str, dict] = {}
    failure = low_disk(started=False)
    if failure:
        new_errors.append(failure)
        write_errors()
        return

    documents = sorted((r for r in records if doc_slug is None or r["doc_slug"] == doc_slug),
                       key=lambda r: r["doc_slug"])
    order = [r["doc_slug"] for r in documents]
    slots = {slug: {"errors": [], "record": None, "done": False} for slug in order}
    committed = 0

    def commit() -> None:
        """Write finished documents' errors and records, strictly in slug order."""
        nonlocal committed
        while committed < len(order) and slots[order[committed]]["done"]:
            slot = slots[order[committed]]
            new_errors.extend(slot["errors"])
            write_errors()
            if slot["record"] is not None:
                writer.append([slot["record"]])
            committed += 1

    def settle(slug: str, *errors: dict, record: dict | None = None) -> None:
        slots[slug]["errors"].extend(errors)
        slots[slug]["record"] = record
        slots[slug]["done"] = True
        commit()

    env_state: dict[str, str] = {}      # converter -> "ready" | "missing" | "skip"
    versions: dict[str, str] = {}
    running: list[_Job] = []
    in_flight: set[Path] = set()        # cache dirs being written by a running worker

    def finish(job: _Job) -> None:
        running.remove(job)
        in_flight.discard(job.final)
        result, errors = _finish_job(job, verbose)
        if result == "version-mismatch":
            env_state[job.name] = "skip"        # start no further document of this converter
            result = None
        record = None if result is None else _record(job.slug, result, job.rel, cached=False)
        settle(job.slug, *errors, record=record)

    def reap(block: bool) -> None:
        """Finish every worker that has exited; if `block`, wait for at least one."""
        while running:
            done = [job for job in running if _poll_job(job)]
            for job in done:
                finish(job)
            if done or not block:
                return
            time.sleep(POLL_SECONDS)

    stopped = False
    try:
        for record in documents:
            slug = record["doc_slug"]
            processed_keys.add(slug)
            name = converters.get(slug)
            pdf_path = pdf_paths.get(slug)
            ctx = {"doc_slug": slug, "converter": name}
            if name not in common.CONVERTER_PACKAGES:
                settle(slug, _error("ConversionFailed",
                                    f"no valid converter for {slug} in documents.yml", **ctx))
                continue
            if pdf_path is None or not Path(pdf_path).exists():
                settle(slug, _error("ConversionFailed", f"source PDF not found: {pdf_path}",
                                    **ctx))
                continue
            if env_state.get(name) == "skip":
                settle(slug)
                continue

            if name not in versions:
                versions[name] = common.pinned_version(name)
            version = versions[name]
            config_path, config_hash = effective_config(
                name, (converter_options or {}).get(slug), tmp_root)
            source_sha = file_sha256(Path(pdf_path))
            final = cache_dir_for(store, source_sha, name, version, config_hash)
            rel = final.relative_to(store).as_posix()

            # Two documents with identical bytes share one cache entry: let the first
            # finish, then this one is a cache hit (or retries if the first failed).
            while final in in_flight:
                reap(block=True)

            prior = next((r for r in writer.results if r.get("doc_slug") == slug), None)
            if prior is not None and not writer._force:
                if prior.get("cache_dir") == rel and (final / "meta.json").exists():
                    processed_keys.discard(slug)     # skipped: its old errors are kept
                    settle(slug)
                    continue
                writer.results = [r for r in writer.results if r.get("doc_slug") != slug]
                writer.processed_keys.discard(slug)

            if (final / "meta.json").exists():
                meta = read_json(final / "meta.json")
                if verbose:
                    print(f"  {slug} ({name}) [cached]", flush=True)
                settle(slug, record=_record(slug, meta, rel, cached=True))
                continue

            if name not in env_state:
                status, _ = common.check(name)
                if status.startswith("version-mismatch"):
                    settle(slug, _error(
                        "ConverterVersionMismatch",
                        f"{name} environment is {status}, pinned {version}; "
                        f"run converters/{name}/setup_env.py. No document using {name} "
                        f"is converted", converter=name, status=status, pinned=version))
                    env_state[name] = "skip"
                    continue
                env_state[name] = "missing" if status == "missing" else "ready"
            if env_state[name] == "missing":
                settle(slug, _error(
                    "ConversionFailed",
                    f"environment missing: run converters/{name}/setup_env.py",
                    converter_version=version, **ctx))
                continue

            while len(running) >= n_workers:
                reap(block=True)
            if env_state[name] == "skip":       # a worker finished meanwhile: version mismatch
                settle(slug)
                continue

            failure = low_disk(started=True)
            if failure:
                settle(slug, failure)
                stopped = True
                break

            try:
                job = _start_job(slug, name, version, config_hash, config_path, source_sha,
                                 Path(pdf_path), final, rel, store, tmp_root, timeout)
            except OSError as exc:
                settle(slug, _error("ConversionFailed",
                                    f"{name} {version}: could not start worker: {exc}",
                                    converter_version=version, **ctx))
                continue
            running.append(job)
            in_flight.add(final)
            reap(block=False)
        while running:
            reap(block=True)
        if stopped:     # documents never started produce nothing
            for slug in order:
                slots[slug]["done"] = True
        commit()
    finally:
        for job in list(running):       # only on an unexpected exception: leave no orphans
            try:
                os.killpg(job.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.wait4(job.proc.pid, 0)
            job.err_handle.close()
        shutil.rmtree(tmp_root, ignore_errors=True)
    write_errors()


def _record(slug: str, meta: dict, rel: str, cached: bool) -> dict:
    return {
        "doc_slug": slug,
        "converter": meta["converter"],
        "converter_version": meta["converter_version"],
        "converter_config_sha256": meta["converter_config_sha256"],
        "source_sha256": meta["source_sha256"],
        "cache_dir": rel,
        "page_count": meta["page_count"],
        "cached": cached,
        "seconds": meta["seconds"],
        "peak_rss_bytes": meta["peak_rss_bytes"],
    }


def _finish_job(job: _Job, verbose: bool):
    """Validate, compress and cache the output of an exited worker.

    Returns (meta dict | "version-mismatch" | None, [error dicts]); None means the
    errors say why and nothing was cached.
    """
    slug, name, version = job.slug, job.name, job.version
    ctx = {"doc_slug": slug, "converter": name, "converter_version": version}
    code, timeout = job.code, job.timeout
    try:
        out = job.work / "out"
        reason = _last_line(job.stderr_path)

        if code == common.WORKER_UNPOSITIONED:
            return None, [_error("ConversionUnpositioned",
                                 reason or "block without page or bbox", **ctx)]
        if code == common.WORKER_VERSION_MISMATCH:
            return "version-mismatch", [_error(
                "ConverterVersionMismatch", reason or "worker reported a mismatch",
                converter=name, pinned=version)]
        if code != common.WORKER_OK:
            detail = "timeout" if code is None else f"exit {code}"
            if code is None:
                detail += f" after {timeout:g}s"
            return None, [_error(
                "ConversionFailed",
                f"{name} {version}: {detail}" + (f": {reason}" if reason else ""),
                exit=("timeout" if code is None else code), stderr_last_line=reason, **ctx)]

        try:
            doc = json.loads((out / "blocks.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return None, [_error(
                "ConversionFailed",
                f"{name} {version}: worker exited 0 but blocks.json is unreadable: {exc}",
                exit=0, **ctx)]
        try:
            doc = reframe(doc, job.pdf_path)
        except Unpositioned as exc:
            return None, [_error("ConversionUnpositioned", str(exc), **ctx)]

        write_gzip_json(out / "blocks.json.gz", doc)
        (out / "blocks.json").unlink()
        meta = {
            "converter": name,
            "converter_version": version,
            "converter_config_sha256": job.config_hash,
            "source_sha256": job.source_sha,
            "page_count": doc["page_count"],
            "seconds": job.seconds,
            "peak_rss_bytes": job.peak,
        }
        write_json(out / "meta.json", meta)     # last: its presence marks a complete entry
        job.final.parent.mkdir(parents=True, exist_ok=True)
        if job.final.exists():
            shutil.rmtree(job.final)            # incomplete entry without meta.json
        os.rename(out, job.final)
        if verbose:
            print(f"  {slug} ({name}) {doc['page_count']} pages, {job.seconds}s", flush=True)
        return meta, []
    except Exception as exc:  # isolate: one bad document never stops the run
        return None, [_error("ConversionFailed",
                             f"{name} {version}: {type(exc).__name__}: {exc}", **ctx)]
    finally:
        shutil.rmtree(job.work, ignore_errors=True)
        job.stderr_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="Convert each source PDF with its selected converter (cached by content)")
    parser.add_argument("--input", required=True, help="Path to fetch_pdfs/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true",
                        help="Rebuild output.json; cached conversions are still reused")
    parser.add_argument("--workers", type=int, default=None, metavar="N",
                        help="Worker subprocesses to run concurrently, one document each "
                             "(default: config.json `workers`, initially 1). Mind memory: "
                             "keep N x peak RSS under the machine's RAM")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    add_doc_arg(parser)
    args = parser.parse_args()
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be >= 1")

    output_path = Path(args.output) if args.output else STEP_DIR / "output.json"
    input_path = Path(args.input)
    records = read_json(input_path).get("results", [])
    pdf_paths = {r["doc_slug"]: input_path.parent / r["pdf_path"]
                 for r in records if r.get("pdf_path")}
    documents = load_documents()
    converters = {d["doc_slug"]: d["converter"] for d in documents}
    converter_options = {d["doc_slug"]: d["converter_options"]
                         for d in documents if d.get("converter_options")}

    writer = IncrementalWriter(output_path, STEP_NAME, key_field="doc_slug",
                               force=args.force, target_key=args.doc, input_path=args.input)
    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    process(records, pdf_paths, converters, STEP_DIR, writer, common.store_root(),
            load_config(), doc_slug=args.doc, verbose=args.verbose, workers=args.workers,
            converter_options=converter_options)

    count = writer.finalize()
    write_status(STEP_DIR, count)
    print(f"Wrote {count} of {len(records)} conversion record(s) to {output_path}")


if __name__ == "__main__":
    main()
