"""Files and pointer checks shared by site size and publish tooling."""
from pathlib import Path

LFS_POINTER_PREFIX = b"version https://git-lfs.github.com/spec/v1"

# Repo-relative paths written by scripts/build_foi_combined.py (gitignored).
BUILT_FILES = (
    "public/foi-disclosures.json",
    "public/latest/foi-disclosures/foi-disclosures.csv",
    "public/latest/foi-disclosures/foi-disclosures.jsonld",
    "public/latest/foi-disclosures/foi-disclosures.xlsx",
    "public/latest/foi-disclosures/bodies/manifest.json",
)


def is_lfs_pointer(path: str | Path) -> bool:
    """True when the file starts with the Git LFS pointer header."""
    with open(path, "rb") as f:
        return f.read(len(LFS_POINTER_PREFIX)) == LFS_POINTER_PREFIX
