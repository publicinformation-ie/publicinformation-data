#!/usr/bin/env python3
"""Fail when a built file is missing or public/ holds a Git LFS pointer."""
import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib import site_files  # noqa: E402


class SiteCheckError(Exception):
    pass


def check(root):
    """Return total bytes under `<root>/public`, raising on bad state."""
    root = Path(root)
    try:
        built_files = site_files.built_files_for(root, ("data", "documents"))
    except site_files.SiteFilesError as exc:
        raise SiteCheckError(str(exc)) from None
    missing = [rel for rel in built_files if not (root / rel).is_file()]
    if missing:
        raise SiteCheckError(
            "missing built file(s): "
            + "; ".join(site_files.missing_built_file_hint(rel)
                        for rel in missing))

    public = root / "public"
    total = 0
    pointers = []
    for path in sorted(public.rglob("*")):
        if not path.is_file():
            continue
        total += path.stat().st_size
        if site_files.is_lfs_pointer(path):
            pointers.append(str(path.relative_to(root)))
    if pointers:
        shown = ", ".join(pointers[:5])
        more = f" and {len(pointers) - 5} more" if len(pointers) > 5 else ""
        raise SiteCheckError(
            f"Git LFS pointer file(s) in public/: {shown}{more}; run git lfs pull")
    return total


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--root", default=str(REPO), help="repo root (default: this checkout)")
    args = ap.parse_args(argv)
    try:
        total = check(args.root)
    except SiteCheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"public/ is complete: {total} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
