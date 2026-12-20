"""Files and pointer checks shared by site size and publish tooling."""
from pathlib import Path


class SiteFilesError(Exception):
    pass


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
