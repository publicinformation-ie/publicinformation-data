#!/usr/bin/env python3
"""Build public/documents/<doc_slug>/bundle.tar.gz from committed files.

Needs no network. Run it after changing loose document files or
pipelines/document_pipeline/bundle_assets/<doc_slug>/:
  uv run python scripts/build_document_bundles.py
"""
import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib.document_bundles import DocumentBundleError, build  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--root", default=str(REPO), help="repo root (default: this checkout)")
    args = ap.parse_args(argv)
    try:
        count = build(Path(args.root))
    except DocumentBundleError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Document archives ready: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
