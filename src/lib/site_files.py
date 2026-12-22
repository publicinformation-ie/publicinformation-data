"""Files and pointer checks shared by the site files check and publish tooling."""
import json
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
FOI_BUILT_FILES = (
    "public/foi-disclosures.json",
    "public/latest/foi-disclosures/foi-disclosures.csv",
    "public/latest/foi-disclosures/foi-disclosures.jsonld",
    "public/latest/foi-disclosures/foi-disclosures.xlsx",
    "public/latest/foi-disclosures/bodies/manifest.json",
)
# Repo-relative paths written by scripts/build_motions_combined.py (gitignored).
MOTIONS_BUILT_FILES = (
    "public/v3.1.0/motions/motions.csv",
    "public/v3.1.0/motions/motions.jsonld",
    "public/latest/motions/motions.csv",
    "public/latest/motions/motions.jsonld",
)
BUILT_FILES = FOI_BUILT_FILES + MOTIONS_BUILT_FILES

DOCUMENT_INDEX_PATH = "public/documents/index.json"
DOCUMENT_BUNDLE_NAME = "bundle.tar.gz"


def build_command_for(rel: str) -> str:
    """Return the script that writes repo-relative built file `rel`."""
    if rel in FOI_BUILT_FILES:
        return "scripts/build_foi_combined.py"
    if rel in MOTIONS_BUILT_FILES:
        return "scripts/build_motions_combined.py"
    if (rel.startswith("public/documents/")
            and rel.endswith(f"/{DOCUMENT_BUNDLE_NAME}")):
        return "scripts/build_document_bundles.py"
    raise SiteFilesError(f"no build command known for built file {rel!r}")


def missing_built_file_hint(rel: str) -> str:
    """A missing-file message naming `rel` and the command that builds it."""
    return f"{rel} (run `python {build_command_for(rel)}`)"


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


def safe_document_slug(slug: object, index_path: str | Path) -> str:
    """Return a safe doc_slug or raise SiteFilesError naming the index."""
    if (not isinstance(slug, str) or not slug or slug in (".", "..")
            or "/" in slug or "\\" in slug or "\0" in slug):
        raise SiteFilesError(f"unsafe doc_slug {slug!r} in {index_path}")
    return slug


def load_document_index(index_path: str | Path) -> dict:
    """Read and check a documents index, raising SiteFilesError if invalid."""
    index_path = Path(index_path)
    if not index_path.is_file():
        raise SiteFilesError(f"missing file: {index_path}")
    try:
        if is_lfs_pointer(index_path):
            raise SiteFilesError(
                f"Git LFS pointer file: {index_path}; run `git lfs pull`")
        raw = index_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SiteFilesError(f"cannot read {index_path}: {exc}") from exc
    try:
        index = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SiteFilesError(f"cannot read {index_path}: {exc}") from exc
    if not isinstance(index, dict):
        raise SiteFilesError(f"{index_path}: expected a JSON object")
    documents = index.get("documents")
    if not isinstance(documents, list) or not documents:
        raise SiteFilesError(f"{index_path}: documents is missing or empty")
    seen = set()
    for entry in documents:
        if not isinstance(entry, dict):
            raise SiteFilesError(f"{index_path}: documents entry is not an object")
        slug = safe_document_slug(entry.get("doc_slug"), index_path)
        if slug in seen:
            raise SiteFilesError(f"{index_path}: duplicate doc_slug {slug!r}")
        seen.add(slug)
        expected_bundle = f"{slug}/{DOCUMENT_BUNDLE_NAME}"
        bundle = entry.get("bundle")
        if bundle != expected_bundle:
            raise SiteFilesError(
                f"{slug}: index bundle {bundle!r} in {index_path} is not "
                f"{expected_bundle!r}")
    return index


def built_files_for(root: str | Path, parts) -> tuple[str, ...]:
    """Return repo-relative built files required by the selected site parts."""
    root = Path(root)
    files: list[str] = []
    for part in parts:
        if part == "data":
            files.extend(BUILT_FILES)
        elif part == "documents":
            index = load_document_index(root / DOCUMENT_INDEX_PATH)
            for entry in index["documents"]:
                files.append(
                    f"public/documents/{entry['doc_slug']}/{DOCUMENT_BUNDLE_NAME}")
        else:
            raise SiteFilesError(f"unknown site part {part!r}")
    return tuple(files)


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


def list_site_files(
        root: str | Path, built_files: tuple[str, ...] | None = None) -> SiteListing:
    """List publishable site paths under root/public and the files found but excluded."""
    root = Path(root)
    if built_files is None:
        built_files = built_files_for(root, ("data", "documents"))
    built_sites = []
    missing_built = []
    for rel in built_files:
        segments = rel.split("/")
        if (not rel.startswith("public/") or "\\" in rel
                or any(seg in {"", ".", ".."} for seg in segments)):
            raise SiteFilesError(f"invalid built file path {rel!r}")
        site = "/".join(segments[1:])
        if not site:
            raise SiteFilesError(f"invalid built file path {rel!r}")
        if not (root / rel).is_file():
            missing_built.append(missing_built_file_hint(rel))
        else:
            built_sites.append(site)
    if missing_built:
        raise SiteFilesError(
            "missing built file(s): " + "; ".join(missing_built))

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
