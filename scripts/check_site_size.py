#!/usr/bin/env python3
"""Fail before the published site outgrows the GitHub Pages 1 GB limit."""
import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib import site_files  # noqa: E402

DEFAULT_LIMIT = 1_000_000_000


class SiteSizeError(Exception):
    pass


def check(root, limit=DEFAULT_LIMIT):
    """Return total bytes under `<root>/public`, raising on bad state or over limit."""
    root = Path(root)
    try:
        built_files = site_files.built_files_for(root, ("data", "documents"))
    except site_files.SiteFilesError as exc:
        raise SiteSizeError(str(exc)) from None
    missing = [rel for rel in built_files if not (root / rel).is_file()]
    if missing:
        details = []
        for rel in missing:
            command = ("scripts/build_document_bundles.py"
                       if site_files.part_of(rel[len("public/"):]) == "documents"
                       else "scripts/build_foi_combined.py")
            details.append(f"{rel} (run `python {command}`)")
        raise SiteSizeError(
            "missing built file(s): " + "; ".join(details))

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
        raise SiteSizeError(
            f"Git LFS pointer file(s) in public/: {shown}{more}; run git lfs pull")

    if total > limit:
        raise SiteSizeError(
            f"public/ is {total} bytes, over the limit of {limit} bytes")
    return total


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--root", default=str(REPO), help="repo root (default: this checkout)")
    args = ap.parse_args(argv)
    try:
        total = check(args.root)
    except SiteSizeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    pct = 100 * total / DEFAULT_LIMIT
    print(f"public/ is {total} bytes of the {DEFAULT_LIMIT} byte limit ({pct:.1f}% used)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
