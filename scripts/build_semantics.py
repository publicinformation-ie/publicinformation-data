#!/usr/bin/env python3
"""Build every published semantics file from the reviewed sources in reference/semantics/.

Usage:
    uv run python scripts/build_semantics.py                    # write files under public/
    uv run python scripts/build_semantics.py --check            # verify committed files; never writes
    uv run python scripts/build_semantics.py --allow-unreviewed # draft run: skip the review gate

The sources are `reference/semantics/schemes/*.yml` (one per project-owned
scheme), and later `registry.yml`, `bindings.yml` and `metrics/*.yml`. Output is
a pure function of those sources, the committed `public/` data and the code
maps, so CI can check it. Run it after any `transform_*` refresh and after any
scheme, bindings or metrics edit. See reference/semantics/README.md.

A scheme without a review record (`review.reviewed_by` / `reviewed_on`) is not
published: the run fails, and `--check` fails, unless --allow-unreviewed is
given for a draft preview.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from src.lib import foi_vocab_sync, vocabulary_publish as vp  # noqa: E402

SEMANTICS_DIR = "reference/semantics"


class SemanticsError(Exception):
    pass


def scheme_paths(repo: Path) -> list[Path]:
    return sorted((repo / SEMANTICS_DIR / "schemes").glob("*.yml"))


def hidden_label_sources(scheme_id: str) -> dict[str, list[str]]:
    """Code-derived aliases per notation for schemes whose membership is checked against code maps."""
    return foi_vocab_sync.hidden_labels(scheme_id)


def bound_datasets(repo: Path, scheme_id: str) -> list[str]:
    """Dataset ids whose fields are bound to the scheme (for dct:relation)."""
    return []


def load_schemes(repo: Path, *, require_review: bool = True) -> list[vp.Scheme]:
    schemes = [vp.load_scheme(p, hidden_labels=hidden_label_sources(p.stem), require_review=require_review)
               for p in scheme_paths(repo)]
    for path, scheme in zip(scheme_paths(repo), schemes):
        if scheme.id != path.stem:
            raise vp.SchemeError(f"{path.name}: scheme id '{scheme.id}' must match the file name")
        if scheme.id in (foi_vocab_sync.STATUS_SCHEME, foi_vocab_sync.REQUESTER_SCHEME):
            foi_vocab_sync.check_canonical_agreement(scheme, foi_vocab_sync.canonical_values(scheme.id))
    return schemes


def render_all(repo: Path, *, require_review: bool = True, modified: str = "1970-01-01") -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for scheme in load_schemes(repo, require_review=require_review):
        ttl = repo / "public" / f"vocabularies/{scheme.id}.ttl"
        vp.check_no_deleted_concepts(scheme, ttl.read_text(encoding="utf-8") if ttl.exists() else None)
        out.update(vp.render_scheme(scheme, bound_datasets=bound_datasets(repo, scheme.id), modified=modified))
    return out


def check(repo: Path, *, require_review: bool = True) -> list[str]:
    """Problems found; empty when every committed file matches its source."""
    try:
        rendered = render_all(repo, require_review=require_review)
    except (vp.SchemeError, SemanticsError) as exc:
        return [str(exc)]
    return [f"{rel} differs from what build_semantics.py generates" for rel in vp.differing_files(repo / "public", rendered)]


def write(repo: Path, *, require_review: bool = True) -> list[str]:
    """Write changed files (restamping dct:modified only for changed schemes). Returns written schemes."""
    written = []
    render_all(repo, require_review=require_review)  # validate everything before writing anything
    for scheme in load_schemes(repo, require_review=require_review):
        if vp.publish(repo / "public", scheme, bound_datasets=bound_datasets(repo, scheme.id)):
            written.append(scheme.id)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="verify committed files; never writes")
    ap.add_argument("--allow-unreviewed", action="store_true", help="draft run: skip the review gate")
    args = ap.parse_args(argv)
    require_review = not args.allow_unreviewed
    if args.check:
        problems = check(REPO_ROOT, require_review=require_review)
        for p in problems:
            print(p, file=sys.stderr)
        return 1 if problems else 0
    try:
        written = write(REPO_ROOT, require_review=require_review)
    except (vp.SchemeError, SemanticsError) as exc:
        print(f"build_semantics: {exc}", file=sys.stderr)
        return 1
    print("Wrote: " + (", ".join(written) if written else "nothing (already up to date)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
