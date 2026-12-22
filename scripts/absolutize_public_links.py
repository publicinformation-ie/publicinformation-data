#!/usr/bin/env python3
"""Rewrite relative links to data files in the public documentation as absolute.

Data files under ``public/`` live in Git LFS, so a relative link to one serves a
~130-byte pointer file on GitHub. This script runs the published guides (and,
on request, any README given explicitly) through
``src.lib.public_links.absolutize_data_links``, which resolves each link against
the linking file's own directory below ``public/``.

Without arguments it covers the mutable documentation only:

* ``public/*.md`` (the hub and the guides)
* ``public/*.html`` (their HTML twins, and the generated homepage)
* ``public/latest/*/README.md`` (one per dataset)

Versioned snapshots (``public/v*/``) are never touched by default: they are
documented as immutable. When cutting a new snapshot, pass its README
explicitly, e.g. ::

    uv run python scripts/absolutize_public_links.py public/v3.3.0/motions/README.md

and its links are pinned to ``https://data.publicinformation.ie/v3.3.0/...``
because they resolve against that directory, never against ``latest/``.

Usage:
    uv run python scripts/absolutize_public_links.py            # rewrite
    uv run python scripts/absolutize_public_links.py --check     # verify only
    uv run python scripts/absolutize_public_links.py PATH ...
"""
import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.lib.public_links import absolutize_data_links

PUBLIC_DIR = REPO_ROOT / "public"


def default_targets(public_dir: Path = PUBLIC_DIR) -> list[Path]:
    """The mutable documentation files, sorted; never a versioned snapshot."""
    targets = sorted(public_dir.glob("*.md")) + sorted(public_dir.glob("*.html"))
    targets += sorted(public_dir.glob("latest/*/README.md"))
    return [path for path in targets if path.is_file()]


def desired_text(path: Path, public_dir: Path = PUBLIC_DIR) -> str:
    """The file's content with every relative data link made absolute."""
    doc_dir = path.parent.resolve().relative_to(public_dir.resolve()).as_posix()
    return absolutize_data_links(path.read_text(encoding="utf-8"), doc_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="*", type=Path, help="files to process (default: the mutable docs)")
    parser.add_argument("--check", action="store_true", help="report files that need rewriting; write nothing")
    args = parser.parse_args()

    targets = [path.resolve() for path in args.paths] if args.paths else default_targets()
    stale, changed = [], []
    for path in targets:
        if not path.is_file():
            print(f"missing: {path}", file=sys.stderr)
            return 2
        try:
            path.relative_to(PUBLIC_DIR)
        except ValueError:
            print(f"not under {PUBLIC_DIR}: {path}", file=sys.stderr)
            return 2
        updated = desired_text(path)
        original = path.read_text(encoding="utf-8")
        if updated == original:
            continue
        stale.append(path)
        if not args.check:
            path.write_text(updated, encoding="utf-8")
            changed.append(path)

    verb = "need rewriting" if args.check else "rewritten"
    if stale:
        print(f"{len(stale)} file(s) {verb}:")
        for path in stale:
            print(f"  {path.relative_to(REPO_ROOT)}")
    else:
        print(f"{len(targets)} file(s) checked, all data links absolute")
    if args.check and not changed:
        print("no relative data-file links remain")
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
