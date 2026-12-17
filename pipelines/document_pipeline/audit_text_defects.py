#!/usr/bin/env python3
"""Read-only defect audit of published document bundles (change
`repair-document-text-and-tables`, task 1.1).

For each bundle directory under the given root it counts text and table
defects in `full.md`, `full.html` and `sections/**/*.html`. The three counts
that need the PDF text layer (fused footnote markers, joined compounds) are
computed only when `pages` ({page: spans}) is supplied, otherwise None.

Writes nothing: output goes to stdout only.

Usage: audit_text_defects.py BUNDLES_DIR [--pages-root extract_pages_dir] [--json]
"""
import argparse
import json
import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parents[1] / "src"))

from steps.assemble_html import repair  # noqa: E402
from steps.assemble_html.recall import published_text_by_page  # noqa: E402
from steps.assemble_html.sanitise import Node, _node_text, _parse  # noqa: E402

_KPI_RE = re.compile(r"(?<![\d,.])\d{1,3},\d{3}\d(?![\d,])")
_GLYPH_RE = re.compile(r"^[^\w\s]+$")
_HIGH_IMPACT_RE = re.compile(r"high[- ]impact", re.I)
_SPACED_RE = re.compile(r"(?<![A-Za-z0-9/])[A-Z]{2,4} ?/ ?\d{2} ?/ ?\d+[A-Za-z]?(?![A-Za-z0-9])")


def _walk(node: Node, tag: str):
    if node.tag == tag:
        yield node
    for c in node.children:
        yield from _walk(c, tag)


def _rows(table: Node) -> list:
    return [r for r in _walk(table, "tr")]


def _cells(row: Node) -> list:
    return [c for c in row.children if c.tag in ("td", "th")]


def _width(row: Node) -> int:
    return sum(int(c.attrs.get("colspan", 1) or 1) for c in _cells(row))


def _count_spaced(text: str) -> int:
    return sum(1 for m in _SPACED_RE.finditer(text) if " " in m.group(0))


def _md_stats(md: str) -> dict:
    adjacent = empty = unbalanced = jumps = 0
    last = 0
    for line in md.splitlines():
        if re.search(r"\*\* \*\*", line):
            adjacent += 1
        if re.search(r"\*\*\*\*", line):
            empty += 1
        if line.count("**") % 2:
            unbalanced += 1
        m = re.match(r"(#{1,6}) ", line)
        if m:
            level = len(m.group(1))
            if last and level - last > 1:
                jumps += 1
            last = level
    return {"adjacent_bold_lines": adjacent, "empty_bold_lines": empty,
            "unbalanced_bold_lines": unbalanced, "heading_jumps": jumps,
            "md_empty_rows": len(re.findall(r"^\|(?:\s*\|)+\s*$", md, re.M)),
            "md_spaced_ids": _count_spaced(md)}


def audit_bundle(bundle: Path, pages: dict | None = None) -> dict:
    bundle = Path(bundle)
    full_html = (bundle / "full.html").read_text(encoding="utf-8") if (bundle / "full.html").exists() else ""
    full_md = (bundle / "full.md").read_text(encoding="utf-8") if (bundle / "full.md").exists() else ""
    sections = [p.read_text(encoding="utf-8")
                for p in sorted((bundle / "sections").rglob("*.html"))]
    if not sections and full_html:      # pre-3.0 bundles: Markdown sections, only full.html
        m = re.search(r"<body[^>]*>(.*)</body>", full_html, re.S)
        sections = [m.group(1) if m else full_html]
    out = _md_stats(full_md)
    out["sup_flattened"] = max(0, full_html.count("<sup>") - full_md.count("<sup>"))

    root = _parse("\n".join(sections))
    tables = []
    for t in _walk(root, "table"):
        tables.append(t)
    empty_key = all_empty = overhang = 0
    spaced_ids = 0
    for t in tables:
        rows = _rows(t)
        if not rows:
            continue
        width = _width(rows[0])
        first = [_node_text(_cells(r)[0]) if _cells(r) else "" for r in rows[1:]]
        keyed = repair.is_keyed(first)
        for r in rows:
            cells = _cells(r)
            if cells and all(not _node_text(c).strip() for c in cells):
                all_empty += 1
            elif keyed and cells and not _node_text(cells[0]).strip() and r is not rows[0]:
                empty_key += 1
            if _width(r) > width:
                overhang += 1
            if keyed and cells and _SPACED_RE.fullmatch(_node_text(cells[0]).strip()) \
                    and " " in _node_text(cells[0]).strip():
                spaced_ids += 1
    out.update(empty_key_rows=empty_key, all_empty_rows=all_empty, overhanging_rows=overhang)

    pairs = repeated = 0
    prev = None
    for t in tables:
        rows = _rows(t)
        page = t.attrs.get("data-page")
        if prev is not None and rows and page and prev[0] and page.isdigit() \
                and int(page) == int(prev[0]) + 1 and _width(rows[0]) == prev[1]:
            pairs += 1
            if _norm_row(rows[0]) == prev[2] and prev[2]:
                repeated += 1
        prev = (page, _width(rows[0]) if rows else 0, _norm_row(rows[0]) if rows else "")
    out.update(page_split_table_pairs=pairs, repeated_headers=repeated)

    text = _node_text(root)
    out["spaced_action_ids"] = spaced_ids + _count_spaced(
        "\n".join(_node_text(p) for p in _walk(root, "p")))
    out["empty_alt_ocr_images"] = sum(
        1 for f in _walk(root, "figure") if f.attrs.get("data-ocr") == "true"
        for i in _walk(f, "img") if not i.attrs.get("alt"))
    out["broken_kpi_cells"] = sum(
        1 for t in tables for c in _walk(t, "td") if _KPI_RE.search(_node_text(c))) \
        + sum(1 for p in _walk(root, "p") if _KPI_RE.search(_node_text(p)))
    out["glyph_only_status_cells"] = sum(
        1 for t in tables for c in _walk(t, "td")
        if _GLYPH_RE.match(_node_text(c).strip() or "a"))
    out["high_impact_mentions"] = len(_HIGH_IMPACT_RE.findall(text))

    if pages is None:
        out.update(fused_markers=None, marker_total=None, joined_compounds=None)
    else:
        # A marker already in <sup> is not fused: separate it from the word first.
        by_page = published_text_by_page(
            [re.sub(r"<sup\b[^>]*>.*?</sup>", " ", h, flags=re.S) for h in sections])
        total = fused = 0
        for number, spans in pages.items():
            for token, digits in repair.find_footnote_markers(spans):
                total += 1
                if (token + digits) in by_page.get(number, ""):
                    fused += 1
        idx = repair.HyphenIndex(pages)
        joined = 0
        for number, found in idx.pairs.items():
            # Keep in-word hyphens: "climate-related" is the repaired form and
            # must not count as the joined "climaterelated".
            words = {re.sub(r"[^\w-]", "", w.casefold()) for w in by_page.get(number, "").split()}
            joined += sum(1 for k in found if re.sub(r"[^\w-]", "", k) in words)
        out.update(fused_markers=fused, marker_total=total, joined_compounds=joined)
    return out


def _norm_row(row: Node) -> str:
    return "|".join(_node_text(c).strip().casefold() for c in _cells(row))


def load_pages(pages_root: Path, slug: str, extract_output: Path | None = None) -> dict | None:
    out_file = extract_output or Path(pages_root) / "output.json"
    try:
        results = json.loads(out_file.read_text(encoding="utf-8"))["results"]
    except (OSError, ValueError, KeyError):
        return None
    rec = next((r for r in results if r.get("doc_slug") == slug), None)
    if rec is None:
        return None
    pages = {}
    for e in rec["pages"]:
        data = json.loads((Path(pages_root) / e["file"]).read_text(encoding="utf-8"))
        pages[int(e["number"])] = data.get("spans", [])
    return pages


def audit_corpus(root: Path, pages_root: Path | None = None, slugs=None) -> dict:
    result = {}
    for d in sorted(Path(root).iterdir()):
        if not d.is_dir() or not (d / "full.html").exists():
            continue
        if slugs and d.name not in slugs:
            continue
        pages = load_pages(pages_root, d.name) if pages_root else None
        result[d.name] = audit_bundle(d, pages)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root")
    ap.add_argument("--pages-root", default=None, help="steps/extract_pages directory")
    ap.add_argument("--slug-prefix", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    res = audit_corpus(Path(args.root), Path(args.pages_root) if args.pages_root else None)
    if args.slug_prefix:
        res = {k: v for k, v in res.items() if k.startswith(args.slug_prefix)}
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    keys = sorted({k for v in res.values() for k in v})
    print("| document | " + " | ".join(keys) + " |")
    print("|---|" + "---|" * len(keys))
    for slug, v in res.items():
        print(f"| {slug} | " + " | ".join(str(v.get(k)) for k in keys) + " |")
    totals = {k: sum(v[k] or 0 for v in res.values() if isinstance(v.get(k), int)) for k in keys}
    print("| **total** | " + " | ".join(str(totals[k]) for k in keys) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
