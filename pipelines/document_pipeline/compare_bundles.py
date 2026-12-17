#!/usr/bin/env python3
"""Read-only corpus comparison: candidate bundles vs published bundles.

Covers every documents.yml entry (held and failed included): publishability on
each side, coverage gaps, recall per page, image coverage per page, HTML
cleanup counts (empty-artefact removals, escaped-markup repairs, caption
bindings), section / word counts, figure and graphic-page counts, slug-set
changes and errors by type.

Writes ONLY to --out (and --json). Everything else is opened read-only.
Refuses an output path inside public/, any steps/<step>/ directory, or the
candidate / published directories.

Usage:
  compare_bundles.py --candidate DIR [--published public/documents]
      [--assemble-html DIR] --out REPORT.md [--json REPORT.json]
"""
from typing import Any
import argparse
import json
import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from documents import DOCUMENTS_PATH, load_documents  # noqa: E402

REPO_ROOT = _HERE.parent.parent
DEFAULT_PUBLISHED = REPO_ROOT / "public" / "documents"
ASSEMBLE_CONFIG = _HERE / "steps" / "assemble_html" / "config.json"
_ASSET_RE = re.compile(r"-([a-z])\d+\.[a-z0-9]+$")


class RefusedOutput(ValueError):
    pass


def _inside(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def check_out_path(out, candidate, published, documents_path=None):
    """Raise RefusedOutput if `out` could clobber inputs or pipeline outputs."""
    out = Path(out).resolve()
    guards = [REPO_ROOT / "public", Path(candidate).resolve(), Path(published).resolve()]
    for g in guards:
        if out == g or _inside(out, g):
            raise RefusedOutput(f"refusing to write {out}: inside {g}")
    parts = out.parts
    for i, part in enumerate(parts[:-1]):
        if part == "steps" and i + 2 < len(parts):
            raise RefusedOutput(f"refusing to write {out}: inside a steps/*/ directory")
    if documents_path is not None and out == Path(documents_path).resolve():
        raise RefusedOutput(f"refusing to overwrite {out}")
    return out


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _index(root):
    """Return (index_present, documents_by_slug, failed_by_slug)."""
    idx = _read_json(Path(root) / "index.json")
    if not isinstance(idx, dict):
        return False, {}, {}
    docs = {d["doc_slug"]: d for d in idx.get("documents") or [] if isinstance(d, dict) and "doc_slug" in d}
    failed = {d["doc_slug"]: d for d in idx.get("failed") or [] if isinstance(d, dict) and "doc_slug" in d}
    return True, docs, failed


def _meta_stats(root, slug):
    meta = _read_json(Path(root) / slug / "meta.json")
    if not isinstance(meta, dict):
        return None
    sections = {}
    f = g = 0
    for ch in meta.get("chapters") or []:
        for s in ch.get("sections") or []:
            key = f"{ch.get('slug')}/{s.get('slug')}"
            sections[key] = s.get("word_count") or 0
            for a in s.get("assets") or []:
                m = _ASSET_RE.search(a)
                if m and m.group(1) == "f":
                    f += 1
                elif m and m.group(1) == "g":
                    g += 1
    cov = meta.get("coverage") or {}
    return {
        "sections": sections,
        "figures": f,
        "graphic_pages": g,
        "gaps": cov.get("gaps") or [],
        "overlaps": cov.get("overlaps") or [],
        "accepted_image_loss_pages": sorted(
            a["page"] for a in cov.get("accepted_image_loss") or []
            if isinstance(a, dict) and isinstance(a.get("page"), int)),
        "converter": meta.get("converter"),
    }


def _side(root, slug, index_state):
    present, docs, failed = index_state
    if slug in docs:
        status, reason = "publishable", None
    elif slug in failed:
        status = "failed"
        f = failed[slug]
        reason = f"{f.get('reason')}: {f.get('message', '')}".strip(": ")
        if f.get("reason") == "held":
            status = "held"
    else:
        status = "missing" if present else "no-index"
        reason = None
    stats = _meta_stats(root, slug) if status == "publishable" else None
    idx_rec = docs.get(slug) or {}
    return {"status": status, "reason": reason, "stats": stats,
            "figure_count_index": idx_rec.get("figure_count")}


def recall_threshold(config_path=ASSEMBLE_CONFIG):
    """The guard's threshold, read from assemble_html/config.json."""
    cfg = _read_json(config_path)
    return float(cfg["recall_threshold"]) if isinstance(cfg, dict) and "recall_threshold" in cfg else 0.95


def _load_assemble_output(root):
    """assemble_html `output.json` records by doc_slug (`recall` is {page: share}),
    or None when no assemble_html directory was given."""
    if root is None:
        return None
    data = _read_json(Path(root) / "output.json")
    results = data.get("results") if isinstance(data, dict) else None
    return {r["doc_slug"]: r for r in results or [] if isinstance(r, dict) and "doc_slug" in r}


def _load_assemble_errors(root):
    """Group assemble_html errors by document slug.

    Reads `errors.json` as written by assemble_html: a list of
    `{step, timestamp, error_type, error_message, context}` where
    `context.doc_slug` names the document. TextLoss entries carry
    `context.page`, `context.recall`; CoverageGap entries `context.page`.
    """
    if root is None:
        return None
    data = _read_json(Path(root) / "errors.json")
    if isinstance(data, dict):
        data = data.get("errors")
    return data if isinstance(data, list) else []


def _entry_slug(entry, slugs):
    ctx = entry.get("context") if isinstance(entry.get("context"), dict) else {}
    for v in (entry.get("doc_slug"), entry.get("id"), ctx.get("doc_slug")):
        if isinstance(v, str) and v in slugs:
            return v
    for k in ("file", "source", "path", "input"):
        v = entry.get(k) or ctx.get(k)
        if isinstance(v, str):
            for s in sorted(slugs, key=len, reverse=True):
                if s in v:
                    return s
    return None


_CLEANUP_KEYS = ("empty_paragraphs", "empty_tables", "empty_list_items", "empty_lists",
                 "empty_figures", "escaped_markup_repairs", "captions_bound",
                 "inline_merges", "empty_table_rows", "cell_spans_trimmed",
                 "footnote_markers_restored", "footnote_markers_skipped", "hyphens_restored",
                 "tables_joined", "footnotes_moved", "headings_renumbered",
                 "continuation_rows_merged", "key_ids_normalised", "prose_ids_normalised",
                 "status_glyphs_replaced", "unmapped_status_glyphs", "kpi_cells_ambiguous")
_EMPTY_ARTEFACT_COUNTERS = {"paragraph": "empty_paragraphs", "table": "empty_tables",
                            "table_row": "empty_table_rows",
                            "list_item": "empty_list_items", "list": "empty_lists",
                            "figure": "empty_figures"}
_CLEANUP_ERROR_KEYS = {
    "EmptyArtefactRemoved": None,  # split by context.artefact below
    "EscapedMarkupRepaired": "escaped_markup_repairs",
    "CaptionBound": "captions_bound",
    "InlineMarkupMerged": "inline_merges",
    "CellSpanTrimmed": "cell_spans_trimmed",
    "FootnoteMarkerRestored": "footnote_markers_restored",
    "FootnoteMarkerSkipped": "footnote_markers_skipped",
    "HyphenRestored": "hyphens_restored",
    "TableJoined": "tables_joined",
    "FootnoteMoved": "footnotes_moved",
    "HeadingRenumbered": "headings_renumbered",
    "ContinuationRowMerged": "continuation_rows_merged",
    "StatusGlyphReplaced": "status_glyphs_replaced",
    "UnmappedStatusGlyph": "unmapped_status_glyphs",
    "KpiCellAmbiguous": "kpi_cells_ambiguous",
    "ActionIdNormalised": "key_ids_normalised",  # prose variant split by context.where
}


def _errors_for(entries, slug, slugs, threshold=None, recall=None, cleanup=None):
    """`recall` is the document's `output.json` {page: share} map: when present
    it supplies every page's recall (the errors only list pages below the
    threshold). `cleanup` is the record's `html_cleanup` counters when present;
    otherwise counts are summed from the cleanup error entries."""
    threshold = recall_threshold() if threshold is None else threshold
    out: dict[str, Any] = {"by_type": {}, "recall_min": None, "recall_pages": 0, "recall_below": 0,
                           "gaps": [], "recall_lowered": [], "image_loss_pages": [], "accepted_image_loss_pages": [],
                           "html_cleanup": {k: 0 for k in _CLEANUP_KEYS}}
    if entries is None:
        return None
    if recall:
        vals = [float(v) for v in recall.values()]
        out["recall_pages"] = len(vals)
        out["recall_min"] = min(vals) if vals else None
        out["recall_below"] = sum(v < threshold for v in vals)
    if isinstance(cleanup, dict):
        out["html_cleanup"] = {k: int(cleanup.get(k) or 0) for k in _CLEANUP_KEYS}
    for e in entries:
        if not isinstance(e, dict) or _entry_slug(e, slugs) != slug:
            continue
        t = e.get("error_type") or "unknown"
        out["by_type"][t] = out["by_type"].get(t, 0) + 1
        ctx: dict[str, Any] = e["context"] if isinstance(e.get("context"), dict) else {}
        if not recall and t == "TextLoss" and "page" in ctx and isinstance(ctx.get("recall"), (int, float)):
            r = float(ctx["recall"])
            out["recall_pages"] += 1
            out["recall_min"] = r if out["recall_min"] is None else min(out["recall_min"], r)
            if r < threshold:
                out["recall_below"] += 1
        if t == "RepairLowersRecall" and "page" in ctx:
            out["recall_lowered"].append({"page": ctx["page"],
                                          "before": ctx.get("recall_before"),
                                          "after": ctx.get("recall_after"),
                                          "repairs": ctx.get("repairs") or []})
        if t == "CoverageGap" and "page" in ctx:
            out["gaps"].append(ctx["page"])
        if t == "ImageLoss" and "page" in ctx:
            key = "accepted_image_loss_pages" if ctx.get("accepted") else "image_loss_pages"
            out[key].append(ctx["page"])
        if not isinstance(cleanup, dict) and t in _CLEANUP_ERROR_KEYS:
            count = int(ctx.get("count") or 1)
            ckey = _CLEANUP_ERROR_KEYS[t]
            if ckey is None:
                ckey = _EMPTY_ARTEFACT_COUNTERS.get(ctx.get("artefact"), "empty_paragraphs")
            elif t == "ActionIdNormalised" and ctx.get("where") == "prose":
                ckey = "prose_ids_normalised"
            out["html_cleanup"][ckey] += count
    out["image_loss_pages"] = sorted(set(out["image_loss_pages"]))
    out["accepted_image_loss_pages"] = sorted(set(out["accepted_image_loss_pages"]))
    return out


def build_report(documents, candidate, published, assemble_html=None):
    slugs = [d["doc_slug"] for d in documents]
    slugset = set(slugs)
    cidx, pidx = _index(candidate), _index(published)
    asm = _load_assemble_errors(assemble_html)
    asm_out = _load_assemble_output(assemble_html) or {}
    threshold = recall_threshold()
    rows = []
    for d in documents:
        slug = d["doc_slug"]
        new = _side(candidate, slug, cidx)
        old = _side(published, slug, pidx)
        ns = (new["stats"] or {}).get("sections", {})
        os_ = (old["stats"] or {}).get("sections", {})
        rows.append({
            "doc_slug": slug,
            "hold": d.get("hold"),
            "converter": d.get("converter"),
            "graphic_pages_configured": d.get("graphic_pages"),
            "published": {k: v for k, v in old.items() if k != "stats"} | {"sections": len(os_), "word_counts": os_,
                          **{k: (old["stats"] or {}).get(k)
                             for k in ("figures", "graphic_pages", "gaps", "accepted_image_loss_pages")}},
            "candidate": {k: v for k, v in new.items() if k != "stats"} | {"sections": len(ns), "word_counts": ns,
                          **{k: (new["stats"] or {}).get(k)
                             for k in ("figures", "graphic_pages", "gaps", "accepted_image_loss_pages")}},
            "slugs_added": sorted(set(ns) - set(os_)) if (new["stats"] and old["stats"]) else [],
            "slugs_removed": sorted(set(os_) - set(ns)) if (new["stats"] and old["stats"]) else [],
            "slug_set_changed": bool(new["stats"] and old["stats"] and set(ns) != set(os_)),
            "errors": _errors_for(asm, slug, slugset, threshold,
                                  (asm_out.get(slug) or {}).get("recall"),
                                  (asm_out.get(slug) or {}).get("html_cleanup")),
        })
    return {"recall_threshold": threshold, "documents": rows}


def _fmt_side(s):
    txt = s["status"]
    if s.get("reason"):
        txt += f" ({s['reason']})"
    return txt


def _cell(x):
    return "-" if x is None else str(x)


def render_markdown(report):
    rows = report["documents"]
    L = ["# Corpus comparison: candidate vs published", "",
         f"Documents: {len(rows)}. Recall threshold: {report['recall_threshold']}.", "",
         "| Document | Published | Candidate | Sections old/new | Figures old/new | Graphic pages old/new | Recall min (below) | ImageLoss pages | Slugs changed |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        p, c, e = r["published"], r["candidate"], r["errors"]
        rec = "-" if not e or e["recall_min"] is None else f"{e['recall_min']:.2f} ({e['recall_below']})"
        iloss = "-" if not e else str(len(e["image_loss_pages"]))
        L.append(f"| {r['doc_slug']} | {p['status']} | {c['status']} | {p['sections']}/{c['sections']} "
                 f"| {_cell(p['figures'])}/{_cell(c['figures'])} | {_cell(p['graphic_pages'])}/{_cell(c['graphic_pages'])} "
                 f"| {rec} | {iloss} | {'yes' if r['slug_set_changed'] else 'no'} |")
    L += ["", "## Slug-set changes", ""]
    changed = [r for r in rows if r["slug_set_changed"]]
    if not changed:
        L.append("None.")
    for r in changed:
        L.append(f"- **{r['doc_slug']}**: added {r['slugs_added'] or 'none'}; removed {r['slugs_removed'] or 'none'}")
    L += ["", "## Per-document detail", ""]
    for r in rows:
        p, c, e = r["published"], r["candidate"], r["errors"]
        L += [f"### {r['doc_slug']}", "",
              f"- documents.yml hold: {r['hold'] or 'no'}; converter: {_cell(r['converter'])}; "
              f"graphic_pages configured: {_cell(r['graphic_pages_configured'])}",
              f"- Published: {_fmt_side(p)}",
              f"- Candidate: {_fmt_side(c)}",
              f"- Coverage gaps old/new: {_cell(p['gaps'])} / {_cell(c['gaps'])}"]
        if e is None:
            L.append("- Errors by type: no assemble_html output given")
        else:
            L.append(f"- Errors by type: {e['by_type'] or 'none'}")
            L.append(f"- Recall: {e['recall_pages']} page(s) reported, min {_cell(e['recall_min'])}, "
                     f"{e['recall_below']} below {report['recall_threshold']}")
            if e["gaps"]:
                L.append(f"- Assemble coverage gaps: {e['gaps']}")
            L.append(f"- Image coverage: unaccepted ImageLoss pages {e['image_loss_pages'] or 'none'}; "
                     f"accepted {e['accepted_image_loss_pages'] or 'none'} "
                     f"(candidate meta accepted_image_loss pages: {_cell(c.get('accepted_image_loss_pages'))})")
            hc = e["html_cleanup"]
            L.append(f"- HTML cleanup (candidate): empty paragraphs {hc['empty_paragraphs']}, "
                     f"empty tables {hc['empty_tables']}, empty list items "
                     f"{hc.get('empty_list_items', 0)}, empty lists {hc.get('empty_lists', 0)}, "
                     f"empty figures {hc.get('empty_figures', 0)}, escaped-markup repairs "
                     f"{hc['escaped_markup_repairs']}, captions bound {hc['captions_bound']}")
            L.append("- Text repairs (candidate): "
                     + ", ".join(f"{k.replace('_', ' ')} {hc.get(k, 0)}" for k in _CLEANUP_KEYS[7:]))
            if e["recall_lowered"]:
                L.append("- Pages whose recall went down with repairs on (blocking): "
                         + "; ".join(f"p.{x['page']} {_cell(x['before'])} -> {_cell(x['after'])}"
                                     for x in e["recall_lowered"]))
            else:
                L.append("- Pages whose recall went down with repairs on: none")
        keys = sorted(set(p["word_counts"]) | set(c["word_counts"]))
        if keys:
            L += ["", "| Section | Words old | Words new |", "|---|---|---|"]
            for k in keys:
                L.append(f"| {k} | {_cell(p['word_counts'].get(k))} | {_cell(c['word_counts'].get(k))} |")
        L.append("")
    return "\n".join(L) + "\n"


def main(argv=None, documents=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--candidate", required=True, type=Path)
    ap.add_argument("--published", type=Path, default=DEFAULT_PUBLISHED)
    ap.add_argument("--assemble-html", type=Path, default=None)
    ap.add_argument("--documents", type=Path, default=DOCUMENTS_PATH)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--json", type=Path, default=None, dest="json_out")
    a = ap.parse_args(argv)
    try:
        outs = [check_out_path(p, a.candidate, a.published, a.documents)
                for p in (a.out, a.json_out) if p is not None]
    except RefusedOutput as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if documents is None:
        documents = load_documents(a.documents)
    report = build_report(documents, a.candidate, a.published, a.assemble_html)
    outs[0].write_text(render_markdown(report), encoding="utf-8")
    if a.json_out is not None:
        outs[1].write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
