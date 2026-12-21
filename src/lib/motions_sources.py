"""Read and check the committed motions per-council manifest and CSV files."""
import json
from pathlib import Path

from .site_files import is_lfs_pointer

MANIFEST_NAME = "manifest.json"
BODIES_DIR = "bodies"


class MotionsSourcesError(ValueError):
    """The committed motions manifest or its per-council files are incomplete or invalid."""


def read_body_manifest(latest_dir: str | Path) -> tuple[list[tuple[Path, dict]], int]:
    """Return ([((path, manifest entry), ...)], total_motions) in manifest order.

    The manifest must be valid JSON (not an LFS pointer), every kind:body entry
    must have a safe bodies/<slug>.csv path with a sha256 and non-negative
    row_count, every listed file must exist, and no unlisted non-hidden file
    may be present under bodies/.
    """
    latest_dir = Path(latest_dir)
    manifest_path = latest_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        raise MotionsSourcesError(f"missing manifest: {manifest_path}")
    try:
        if is_lfs_pointer(manifest_path):
            raise MotionsSourcesError(
                f"Git LFS pointer file: {manifest_path}; run `git lfs pull`")
        raw = manifest_path.read_bytes()
    except OSError as exc:
        raise MotionsSourcesError(f"cannot read {manifest_path}: {exc}") from exc
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MotionsSourcesError(f"invalid JSON in {manifest_path}: {exc}") from exc
    if not isinstance(manifest, dict):
        raise MotionsSourcesError(f"{manifest_path}: expected a JSON object")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise MotionsSourcesError(f"{manifest_path}: files is missing or not a list")
    total = manifest.get("total_motions")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise MotionsSourcesError(
            f"{manifest_path}: total_motions is not a non-negative integer")

    entries: list[tuple[Path, dict]] = []
    seen = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise MotionsSourcesError(
                f"{manifest_path}: files entry is not an object")
        if entry.get("kind") != "body":
            continue
        rel = entry.get("path")
        if (not isinstance(rel, str) or not rel.startswith(f"{BODIES_DIR}/")
                or not rel.endswith(".csv")
                or "/" in rel[len(BODIES_DIR) + 1:]):
            raise MotionsSourcesError(
                f"{manifest_path}: invalid body path {rel!r}")
        if rel in seen:
            raise MotionsSourcesError(
                f"{manifest_path}: duplicate body entry {rel!r}")
        sha = entry.get("sha256")
        if not isinstance(sha, str) or not sha:
            raise MotionsSourcesError(f"{manifest_path}: {rel} has no sha256")
        row_count = entry.get("row_count")
        if (not isinstance(row_count, int) or isinstance(row_count, bool)
                or row_count < 0):
            raise MotionsSourcesError(
                f"{manifest_path}: {rel} has invalid row_count")
        seen.add(rel)
        entries.append((latest_dir / rel, entry))

    bodies_dir = latest_dir / BODIES_DIR
    if not bodies_dir.is_dir():
        raise MotionsSourcesError(f"missing bodies directory: {bodies_dir}")
    try:
        actual = set()
        for path in bodies_dir.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(bodies_dir)
            if any(part.startswith(".") for part in rel.parts):
                continue
            actual.add(f"{BODIES_DIR}/{rel.as_posix()}")
    except OSError as exc:
        raise MotionsSourcesError(f"cannot list {bodies_dir}: {exc}") from exc
    missing = sorted(seen - actual)
    if missing:
        raise MotionsSourcesError(
            f"missing per-council file: {latest_dir / missing[0]}")
    extra = sorted(actual - seen)
    if extra:
        raise MotionsSourcesError(
            f"unexpected file in bodies/: {latest_dir / extra[0]}")
    return entries, total


def body_csv_files(latest_dir: str | Path) -> list[Path]:
    """Return the committed kind:body CSV paths in manifest order."""
    entries, _ = read_body_manifest(latest_dir)
    return [path for path, _ in entries]
