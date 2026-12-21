"""Build document archives from committed loose and archive-only files."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import stat
import tarfile
import tempfile
from pathlib import Path

from .site_files import is_lfs_pointer

REQUIRED_LOOSE_FILES = (
    "meta.json",
    "toc.json",
    "llms.txt",
    "full.html",
    "full.md",
)
OPTIONAL_LOOSE_FILES = (
    "actions.json",
    "coverage.json",
    "targets.json",
    "glossary.json",
    "term-aliases.json",
    "crosswalk.json",
    "changelog.json",
    "action-register.json",
)
STYLESHEET_NAME = "style.css"
BUNDLE_NAME = "bundle.tar.gz"
_LOOSE_TOP_LEVEL = frozenset((*REQUIRED_LOOSE_FILES, *OPTIONAL_LOOSE_FILES, BUNDLE_NAME))


class DocumentBundleError(Exception):
    """A document archive cannot be built safely from the current tree."""


_UNSAFE_ARCNAME = re.compile(r"(^/|(^|/)\.\.(/|$))")


def _assert_safe_arcname(name: str) -> None:
    if _UNSAFE_ARCNAME.search(name):
        raise ValueError(f"unsafe archive path (escapes the bundle): {name!r}")


def build_bundle_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    """Deterministic `.tar.gz` bytes: every mutable TarInfo field pinned, and
    a `mtime=0` gzip wrapper built by hand — `tarfile.open(mode="w:gz")`
    embeds the current time in the gzip header, which would defeat the
    reproducibility guarantee on every single run."""
    tar_buffer = io.BytesIO()
    with tarfile.open(fileobj=tar_buffer, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for name, data in entries:
            _assert_safe_arcname(name)
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mtime = 0
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))

    gz_buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=gz_buffer, mode="wb", mtime=0, filename="") as gz:
        gz.write(tar_buffer.getvalue())
    return gz_buffer.getvalue()


def archive_only_paths(meta: dict) -> list[str]:
    """The archive-only member paths implied by a document's meta.json."""
    chapters = meta.get("chapters") if isinstance(meta, dict) else None
    if not isinstance(chapters, list):
        raise ValueError("meta.json has no chapters list")
    paths = {STYLESHEET_NAME}
    for chapter in chapters:
        if not isinstance(chapter, dict) or not isinstance(chapter.get("sections"), list):
            raise ValueError("meta.json chapter has no sections list")
        for section in chapter["sections"]:
            if not isinstance(section, dict):
                raise ValueError("meta.json section is not an object")
            file = section.get("file")
            if not isinstance(file, str) or not file:
                raise ValueError("meta.json section has no file")
            _assert_safe_arcname(file)
            paths.add(file)
            assets = section.get("assets")
            if not isinstance(assets, list):
                raise ValueError("meta.json section has no assets list")
            for name in assets:
                if not isinstance(name, str) or not name:
                    raise ValueError("meta.json section asset is not a name")
                _assert_safe_arcname(name)
                _assert_safe_arcname(f"assets/{name}")
                paths.add(f"assets/{name}")
    return sorted(paths)


def _safe_slug(slug: object, index_path: Path) -> str:
    if (not isinstance(slug, str) or not slug or slug in (".", "..")
            or "/" in slug or "\\" in slug or "\0" in slug):
        raise DocumentBundleError(f"unsafe doc_slug {slug!r} in {index_path}")
    return slug


def _read_bytes(path: Path, doc_slug: str | None = None) -> bytes:
    prefix = f"{doc_slug}: " if doc_slug else ""
    if not path.is_file():
        raise DocumentBundleError(f"{prefix}missing file: {path}")
    if is_lfs_pointer(path):
        raise DocumentBundleError(
            f"{prefix}Git LFS pointer file: {path}; run `git lfs pull`")
    return path.read_bytes()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_index(index_path: Path) -> tuple[list[dict], set[str]]:
    if not index_path.is_file():
        raise DocumentBundleError(f"missing file: {index_path}")
    try:
        if is_lfs_pointer(index_path):
            raise DocumentBundleError(
                f"Git LFS pointer file: {index_path}; run `git lfs pull`")
        raw = index_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DocumentBundleError(f"cannot read {index_path}: {exc}") from exc
    try:
        index = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DocumentBundleError(f"cannot read {index_path}: {exc}") from exc
    if not isinstance(index, dict):
        raise DocumentBundleError(f"{index_path}: expected a JSON object")
    documents = index.get("documents")
    if not isinstance(documents, list) or not documents:
        raise DocumentBundleError(f"{index_path}: documents is missing or empty")
    failed = index.get("failed", [])
    if not isinstance(failed, list):
        raise DocumentBundleError(f"{index_path}: failed is not a list")
    failed_slugs = set()
    for item in failed:
        if not isinstance(item, dict):
            raise DocumentBundleError(f"{index_path}: failed entry is not an object")
        failed_slugs.add(_safe_slug(item.get("doc_slug"), index_path))

    entries = []
    seen = set()
    for entry in documents:
        if not isinstance(entry, dict):
            raise DocumentBundleError(f"{index_path}: documents entry is not an object")
        slug = _safe_slug(entry.get("doc_slug"), index_path)
        if slug in seen:
            raise DocumentBundleError(f"{index_path}: duplicate doc_slug {slug!r}")
        seen.add(slug)
        expected_bundle = f"{slug}/{BUNDLE_NAME}"
        bundle = entry.get("bundle")
        if bundle != expected_bundle:
            raise DocumentBundleError(
                f"{slug}: index bundle {bundle!r} in {index_path} is not "
                f"{expected_bundle!r}")
        sha = entry.get("bundle_sha256")
        size = entry.get("bundle_bytes")
        if (not isinstance(sha, str)
                or not isinstance(size, int) or isinstance(size, bool) or size < 0):
            raise DocumentBundleError(
                f"{slug}: index entry in {index_path} lacks valid "
                "bundle_sha256/bundle_bytes")
        entries.append({
            "doc_slug": slug,
            "bundle_sha256": sha,
            "bundle_bytes": size,
        })
    return entries, failed_slugs


def _prepare_document(public_docs: Path, bundle_assets_root: Path, entry: dict):
    """Validate one document's inputs and build its archive bytes in memory."""
    doc_slug = entry["doc_slug"]
    doc_dir = public_docs / doc_slug
    if not doc_dir.is_dir():
        raise DocumentBundleError(
            f"{doc_slug}: document directory missing: {doc_dir}")
    for child in sorted(doc_dir.iterdir()):
        if child.name.startswith("."):
            continue
        if child.is_file() and child.name not in _LOOSE_TOP_LEVEL:
            raise DocumentBundleError(
                f"{doc_slug}: unexpected file: {child}")

    loose_entries: dict[str, bytes] = {}
    for name in REQUIRED_LOOSE_FILES:
        loose_entries[name] = _read_bytes(doc_dir / name, doc_slug)
    for name in OPTIONAL_LOOSE_FILES:
        path = doc_dir / name
        if path.is_file():
            loose_entries[name] = _read_bytes(path, doc_slug)

    meta_path = doc_dir / "meta.json"
    try:
        meta = json.loads(loose_entries["meta.json"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DocumentBundleError(
            f"{doc_slug}: invalid JSON in {meta_path}: {exc}") from exc
    try:
        expected_archive = archive_only_paths(meta)
    except (TypeError, ValueError) as exc:
        raise DocumentBundleError(
            f"{doc_slug}: invalid {meta_path}: {exc}") from exc

    assets_dir = bundle_assets_root / doc_slug
    expected_set = set(expected_archive)
    if assets_dir.is_dir():
        for path in sorted(assets_dir.rglob("*")):
            if not path.is_file():
                continue
            rel_parts = path.relative_to(assets_dir).parts
            if any(part.startswith(".") for part in rel_parts):
                continue
            rel = path.relative_to(assets_dir).as_posix()
            if rel not in expected_set:
                raise DocumentBundleError(
                    f"{doc_slug}: unexpected file in bundle_assets: {path}")
    archive_entries = {
        rel: _read_bytes(assets_dir / rel, doc_slug)
        for rel in expected_archive
    }

    overlap = sorted(set(loose_entries) & set(archive_entries))
    if overlap:
        raise DocumentBundleError(
            f"{doc_slug}: archive-only path clashes with loose file: {overlap[0]}")

    entries = {**loose_entries, **archive_entries}
    try:
        data = build_bundle_bytes(sorted(entries.items()))
    except ValueError as exc:
        raise DocumentBundleError(f"{doc_slug}: {exc}") from exc
    return doc_dir / BUNDLE_NAME, data, hashlib.sha256(data).hexdigest(), len(data)


def build(root) -> int:
    """Build every archived document under `root`; return how many were built.

    All archives are built and checked before any file is replaced. An
    archive whose bytes already match is left untouched.
    """
    root = Path(root)
    public_docs = root / "public" / "documents"
    index_path = public_docs / "index.json"
    bundle_assets_root = root / "pipelines" / "document_pipeline" / "bundle_assets"

    documents, failed_slugs = _load_index(index_path)
    allowed_slugs = {entry["doc_slug"] for entry in documents} | failed_slugs
    if bundle_assets_root.is_dir():
        try:
            children = sorted(bundle_assets_root.iterdir())
        except OSError as exc:
            raise DocumentBundleError(
                f"cannot list {bundle_assets_root}: {exc}") from exc
        for child in children:
            if child.is_dir() and child.name not in allowed_slugs:
                raise DocumentBundleError(
                    f"unexpected folder in {bundle_assets_root}: {child}")

    pending: list[tuple[Path, Path]] = []
    built_count = 0
    try:
        for entry in documents:
            doc_slug = entry["doc_slug"]
            doc_dir = public_docs / doc_slug
            try:
                target, data, built_sha, built_size = _prepare_document(
                    public_docs, bundle_assets_root, entry)
                built_count += 1
                if (built_sha != entry["bundle_sha256"]
                        or built_size != entry["bundle_bytes"]):
                    raise DocumentBundleError(
                        f"{doc_slug}: built archive {target} does not match index: "
                        f"sha256 {built_sha} (index {entry['bundle_sha256']}), "
                        f"size {built_size} (index {entry['bundle_bytes']})")
                try:
                    existing = target.stat()
                except FileNotFoundError:
                    existing = None
                if (existing is not None and stat.S_ISREG(existing.st_mode)
                        and existing.st_size == built_size
                        and _sha256_file(target) == built_sha):
                    if stat.S_IMODE(existing.st_mode) != 0o644:
                        os.chmod(target, 0o644)
                    continue

                fd, tmp_name = tempfile.mkstemp(
                    prefix="tmp-bundle-", suffix=".tmp", dir=doc_dir)
                tmp_path = Path(tmp_name)
                pending.append((tmp_path, target))
                try:
                    handle = os.fdopen(fd, "wb")
                except BaseException:
                    os.close(fd)
                    raise
                with handle:
                    handle.write(data)
                os.chmod(tmp_path, 0o644)
            except OSError as exc:
                path = exc.filename or doc_dir
                raise DocumentBundleError(
                    f"{doc_slug}: filesystem error for {path}: {exc}") from exc

        for tmp_path, target in pending:
            try:
                os.replace(tmp_path, target)
            except OSError as exc:
                raise DocumentBundleError(
                    f"cannot replace {target} with {tmp_path}: {exc}") from exc
    except BaseException:
        for tmp_path, _target in pending:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return built_count
