"""Files and pointer checks shared by site size and publish tooling."""
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


class SiteFilesError(Exception):
    pass


@dataclass(frozen=True)
class SiteListing:
    files: list[str]
    excluded: list[str]
    missing: list[str]


# Content types measured on the live site; .ndjson is the one deliberate change.
CONTENT_TYPES = {
    ".md": "text/markdown; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".ndjson": "application/x-ndjson",
    ".txt": "text/plain; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".jsonld": "application/ld+json",
    ".gz": "application/gzip",
    ".ttl": "text/turtle; charset=utf-8",
    ".opml": "text/x-opml",
    ".sql": "application/sql",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
CONTENT_TYPES_BY_NAME = {
    "LICENSE": "application/octet-stream",
}

LFS_POINTER_PREFIX = b"version https://git-lfs.github.com/spec/v1"

# Repo-relative paths written by scripts/build_foi_combined.py (gitignored).
BUILT_FILES = (
    "public/foi-disclosures.json",
    "public/latest/foi-disclosures/foi-disclosures.csv",
    "public/latest/foi-disclosures/foi-disclosures.jsonld",
    "public/latest/foi-disclosures/foi-disclosures.xlsx",
    "public/latest/foi-disclosures/bodies/manifest.json",
)


def content_type(path: str | Path) -> str:
    """Return the content type for a published path; raise if unknown."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in CONTENT_TYPES:
        return CONTENT_TYPES[ext]
    if p.name in CONTENT_TYPES_BY_NAME:
        return CONTENT_TYPES_BY_NAME[p.name]
    raise SiteFilesError(f"no content type for {path}")


def is_lfs_pointer(path: str | Path) -> bool:
    """True when the file starts with the Git LFS pointer header."""
    with open(path, "rb") as f:
        return f.read(len(LFS_POINTER_PREFIX)) == LFS_POINTER_PREFIX


def part_of(site_path: str) -> str:
    """Return the storage part a site path belongs to."""
    return "documents" if site_path.startswith("documents/") else "data"


def _git_paths(root: Path, *args: str) -> list[str]:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, check=False)
    except OSError as exc:
        raise SiteFilesError(f"git failed: {exc}") from None
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise SiteFilesError(f"git {' '.join(args)} failed: {detail}")
    return [os.fsdecode(raw) for raw in proc.stdout.split(b"\0") if raw]


def _excluded_name(site_path: str) -> bool:
    parts = PurePosixPath(site_path).parts
    return any(part.startswith(".") for part in parts) or PurePosixPath(site_path).name == "Thumbs.db"


def list_site_files(root: str | Path, built_files: tuple[str, ...] = BUILT_FILES) -> SiteListing:
    """List publishable site paths under root/public and the files found but excluded."""
    root = Path(root)
    built_sites = []
    for rel in built_files:
        segments = rel.split("/")
        if (not rel.startswith("public/") or "\\" in rel
                or any(seg in {"", ".", ".."} for seg in segments)):
            raise SiteFilesError(f"invalid built file path {rel!r}")
        site = "/".join(segments[1:])
        if not site:
            raise SiteFilesError(f"invalid built file path {rel!r}")
        if not (root / rel).is_file():
            raise SiteFilesError(
                f"{rel} is missing; run `python scripts/build_foi_combined.py` to build it")
        built_sites.append(site)

    tracked = _git_paths(root, "ls-files", "-z", "--cached", "--", "public")
    untracked = _git_paths(root, "ls-files", "-z", "--others", "--exclude-standard", "--", "public")
    ignored = set(_git_paths(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", "public"))
    built_set = set(built_files)

    files: set[str] = set()
    excluded: set[str] = set()
    missing: set[str] = set()
    for rel in tracked:
        if not rel.startswith("public/") or rel == "public/":
            continue
        if not (root / rel).is_file():
            missing.add(rel[len("public/"):])
    for rel in sorted(set(tracked) | set(untracked) | ignored):
        if not (root / rel).is_file():
            continue
        if not rel.startswith("public/") or rel == "public/":
            continue
        site = rel[len("public/"):]
        if _excluded_name(site) or (rel in ignored and rel not in built_set):
            excluded.add(site)
        else:
            files.add(site)
    files.update(built_sites)
    excluded.difference_update(built_sites)
    return SiteListing(
        files=sorted(files), excluded=sorted(excluded), missing=sorted(missing))
