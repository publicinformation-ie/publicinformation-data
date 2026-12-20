#!/usr/bin/env python3
"""Fail before the published site outgrows the GitHub Pages 1 GB limit."""
import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib.site_files import BUILT_FILES, is_lfs_pointer  # noqa: E402

DEFAULT_LIMIT = 1_000_000_000


class SiteSizeError(Exception):
    pass


def check(root, limit=DEFAULT_LIMIT):
    """Return total bytes under `<root>/public`, raising on bad state or over limit."""
    root = Path(root)
    missing = [rel for rel in BUILT_FILES if not (root / rel).is_file()]
    if missing:
        raise SiteSizeError(
            f"missing built file(s): {', '.join(missing)}; "
            "run scripts/build_foi_combined.py first")

    public = root / "public"
    total = 0
    pointers = []
    for path in sorted(public.rglob("*")):
        if not path.is_file():
            continue
        total += path.stat().st_size
        if is_lfs_pointer(path):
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
