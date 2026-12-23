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
import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from src.lib import foi_vocab_sync, glossary, llms_index, metric_defs, semantic_bindings as sb, vocab_registry as vr, vocabulary_publish as vp  # noqa: E402

SEMANTICS_DIR = "reference/semantics"
GENERATED_FILES = ("semantics/bindings.json", "semantics/metrics.json", "vocabularies/registry.json", "vocabularies/glossary.md", "llms.txt")


class SemanticsError(Exception):
    pass


def scheme_paths(repo: Path) -> list[Path]:
    return sorted((repo / SEMANTICS_DIR / "schemes").glob("*.yml"))


def hidden_label_sources(scheme_id: str) -> dict[str, list[str]]:
    """Code-derived aliases per notation for schemes whose membership is checked against code maps."""
    return foi_vocab_sync.hidden_labels(scheme_id)


def bound_datasets(repo: Path, scheme_id: str) -> list[str]:
    """Dataset ids whose fields are bound to the scheme (for dct:relation)."""
    raw = sb.load_source(repo)
    if not raw:
        return []
    found = {b.dataset for b in sb.parse_bindings(raw)
             if scheme_id in (b.target_scheme, (b.target_concept or "").split(":")[0])}
    return sorted(found & {p.stem.removeprefix("dataset-") for p in (repo / "public/catalog").glob("dataset-*.ttl")})


def reviewed_by(raw: dict, what: str, *, require_review: bool) -> str | None:
    review = raw.get("review") or {}
    if review.get("reviewed_by") and review.get("reviewed_on"):
        return str(review["reviewed_by"])
    if require_review:
        raise SemanticsError(f"{what} has no review record (review.reviewed_by / reviewed_on); not published")
    return None


def render_bindings(repo: Path, schemes: list[vp.Scheme], *, require_review: bool) -> dict[str, bytes]:
    raw = sb.load_source(repo)
    if not raw:
        return {}
    vocabs = vr.load_vocabs(repo, schemes)
    bindings = sb.parse_bindings(raw)
    sb.validate_bindings(repo, bindings, vocabs)
    problems = sb.value_problems(repo, bindings, vocabs) + sb.missingness_problems(repo, bindings) + sb.completeness_problems(repo, bindings)
    if problems:
        raise SemanticsError("bindings.yml: " + "; ".join(problems[:10]) + (f" (+{len(problems) - 10} more)" if len(problems) > 10 else ""))
    doc = sb.build_bindings_doc(bindings, vocabs, reviewed_by=reviewed_by(raw, "bindings.yml", require_review=require_review),
                                last_verified=str(raw["last_verified"]))
    out = {"semantics/bindings.json": (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")}
    metrics = metric_defs.build_metrics_doc(repo, bindings, vocabs, reviewed_by=metrics_reviewer(repo, require_review=require_review))
    doc_entries = doc["bindings"]
    registry = vr.build_registry(repo, vocabs, doc_entries)
    out["vocabularies/registry.json"] = (json.dumps(registry, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    out["vocabularies/glossary.md"] = glossary.build_glossary(vocabs, doc_entries).encode("utf-8")
    out["semantics/metrics.json"] = (json.dumps(metrics, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    out["llms.txt"] = llms_index.build_llms(repo, {b["dataset"] for b in doc_entries}, {m["dataset"] for m in metrics["metrics"]}).encode("utf-8")
    return out


def metrics_reviewer(repo: Path, *, require_review: bool) -> str | None:
    """Every metrics source file needs a review record; the reviewer is the one named in all of them."""
    names = set()
    for src in metric_defs.load_sources(repo):
        names.add(reviewed_by(src, f"metrics/{src['_file']}", require_review=require_review))
    return sorted(n for n in names if n)[0] if any(names) else None


def cofog_codes(repo: Path) -> set[str]:
    """Notations of the published COFOG 1999 vocabulary."""
    path = repo / "public/vocabularies/cofog-1999.csv"
    if not path.exists():
        return set()
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["notation"] for row in csv.DictReader(handle) if row.get("notation")}


def load_schemes(repo: Path, *, require_review: bool = True) -> list[vp.Scheme]:
    codes = cofog_codes(repo)
    schemes = [vp.load_scheme(p, hidden_labels=hidden_label_sources(p.stem), require_review=require_review,
                              cofog_codes=codes)
               for p in scheme_paths(repo)]
    for path, scheme in zip(scheme_paths(repo), schemes):
        if scheme.id != path.stem:
            raise vp.SchemeError(f"{path.name}: scheme id '{scheme.id}' must match the file name")
        if scheme.id in (foi_vocab_sync.STATUS_SCHEME, foi_vocab_sync.REQUESTER_SCHEME):
            foi_vocab_sync.check_canonical_agreement(scheme, foi_vocab_sync.canonical_values(scheme.id))
    return schemes


def render_all(repo: Path, *, require_review: bool = True, modified: str = "1970-01-01") -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    schemes = load_schemes(repo, require_review=require_review)
    out.update(render_bindings(repo, schemes, require_review=require_review))
    for scheme in schemes:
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
    rendered = render_all(repo, require_review=require_review)  # validate everything before writing anything
    for scheme in load_schemes(repo, require_review=require_review):
        if vp.publish(repo / "public", scheme, bound_datasets=bound_datasets(repo, scheme.id)):
            written.append(scheme.id)
    for rel in GENERATED_FILES:
        if rel in rendered:
            target = repo / "public" / rel
            if not target.exists() or target.read_bytes() != rendered[rel]:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(rendered[rel])
                written.append(rel)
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
