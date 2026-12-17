"""Render TextLoss pages as a review worksheet (task 8.3).

Each page image is the PDF page with the spans that hold missing words boxed in
red, so the maintainer can see exactly what was not carried into the HTML.

    python render_textloss_review.py                    # pages at 0.90-0.95
    python render_textloss_review.py --max-recall 0.90 --docs a,b,c \
        --out .cache/document_pipeline/review/2026-12-02-small-docs \
        --title "Small-document blockers"

Read-only apart from the output directory.
"""
from __future__ import annotations

import argparse
import base64
import collections
import glob
import io
import json
import sys
from pathlib import Path

import fitz
from PIL import Image, ImageDraw

REPO = Path("/Volumes/ext/dev/publicinformation/publicinformation-data")
DP = REPO / "pipelines/document_pipeline"
HERE = REPO / "openspec/changes/adopt-marker-html-conversion"
sys.path.insert(0, str(REPO / "pipelines/document_pipeline"))
from steps.assemble_html import recall  # noqa: E402

DPI = 110
ZOOM = DPI / 72


def cause_for(triage: dict, doc: str, page: int) -> str:
    r = triage.get(f"{doc}|{page}")
    if r is None:
        return "prose"
    if r["caesar_share"] >= 0.4 or r["mojibake_share"] >= 0.02:
        return "garble"
    if r["toc_blocks"]:
        return "toc"
    if r["empty_lists"]:
        return "list"
    if r["table_blocks"] and r["missing_table"] > 0.3 * r["missing"]:
        return "table"
    if r["swallowed"] == 0:
        return "swallowed"
    return "prose"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / ".cache/document_pipeline/review/2026-12-02-near-miss"))
    ap.add_argument("--title", default="TextLoss near-miss review — 2026-12-02")
    ap.add_argument("--docs", default="", help="comma-separated doc slugs (default: all)")
    ap.add_argument("--min-recall", type=float, default=0.90)
    ap.add_argument("--max-recall", type=float, default=1.01)
    args = ap.parse_args()

    out = Path(args.out)
    wanted = {d for d in args.docs.split(",") if d}
    triage = {}
    triage_file = HERE / "textloss-triage-2026-12-02.json"
    if triage_file.exists():
        triage = {f"{r['doc']}|{r['page']}": r for r in json.load(open(triage_file))}

    errors = json.load(open(DP / "steps/assemble_html/errors.json"))
    groups = collections.defaultdict(list)
    for e in errors:
        c = e["context"]
        if e["error_type"] != "TextLoss" or c.get("accepted"):
            continue
        if wanted and c["doc_slug"] not in wanted:
            continue
        if args.min_recall <= c["recall"] < args.max_recall:
            groups[c["doc_slug"]].append(c)

    out.mkdir(parents=True, exist_ok=True)
    rows, cards = [], []
    for slug in sorted(groups):
        pages = sorted(groups[slug], key=lambda c: c["page"])
        rows.append(f"<h2 id='{slug}'>{slug}</h2><p class='note'>{len(pages)} page(s)"
                    f" at recall {pages[0]['recall']:.3f}–{pages[-1]['recall']:.3f}</p>")
        pdf = DP / "steps/fetch_pdfs/pdfs" / f"{slug}.pdf"
        doc = fitz.open(pdf)
        spans_by_page = {}
        for path in (DP / "steps/extract_pages/pages" / slug).glob("*.json"):
            d = json.load(open(path))
            spans_by_page[d["number"]] = d["spans"]
        bundle_files = glob.glob(
            str(DP / "steps/assemble_html/bundles" / slug / "sections/**/*.html"), recursive=True)
        published = recall.published_text_by_page([open(f).read() for f in sorted(bundle_files)])
        for ctx in pages:
            page = doc[ctx["page"] - 1]
            pub_norm = " " + " ".join(recall.normalise_words(published.get(ctx["page"], ""))) + " "
            pix = page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM), alpha=False)
            img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            draw = ImageDraw.Draw(img)
            for span in spans_by_page.get(ctx["page"], []):
                phrase = " ".join(recall.normalise_words(span["text"]))
                if phrase and phrase not in pub_norm:
                    x0, y0, x1, y1 = (v * ZOOM for v in span["bbox"])
                    draw.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], outline=(220, 0, 0), width=2)
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=80)
            b64 = base64.b64encode(buf.getvalue()).decode()
            cause = cause_for(triage, slug, ctx["page"])
            words = ", ".join(ctx["missing_words"][:30])
            cards.append({"doc": slug, "page": ctx["page"], "recall": ctx["recall"], "cause": cause})
            rows.append(
                f"<div class='card'><div class='meta'><b>{slug} — page {ctx['page']}</b> "
                f"<span class='cause'>{cause}</span><br>recall {ctx['recall']:.3f}<br>"
                f"<span class='words'>missing: {words}</span></div>"
                f"<img src='data:image/jpeg;base64,{b64}'></div>")

    html = f"""<!doctype html><meta charset=utf-8>
<title>{args.title}</title>
<style>
 body{{font:15px/1.45 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#111}}
 h1{{font-size:1.5rem}} h2{{margin-top:2.5rem;border-top:1px solid #ddd;padding-top:1rem;font-size:1.1rem}}
 .note{{color:#555;margin:-.4rem 0 1rem}} .card{{margin:0 0 2rem}}
 .meta{{margin-bottom:.4rem}} .words{{color:#a00;font-size:13px}}
 .cause{{background:#eef;border:1px solid #ccd;border-radius:3px;padding:0 .35em;font-size:12px}}
 img{{width:100%;border:1px solid #bbb}} code{{background:#f3f3f3;padding:0 .2em}}
</style>
<h1>{args.title}</h1>
<p>{len(cards)} page(s) in {len(groups)} documents, recall {args.min_recall:.2f}–{args.max_recall:.2f}
(unaccepted). Red boxes mark text-layer spans whose whole text is absent from the
published HTML for that page (a phrase match, not a per-word count), so a word that
appears once but fewer times than in the PDF is not boxed. Cause keys: <code>prose</code>, <code>table</code>, <code>toc</code>,
<code>list</code>, <code>garble</code> (source text layer), <code>swallowed</code>
(whole page classified as furniture).</p>
{''.join(rows)}
"""
    (out / "index.html").write_text(html)
    summary = [f"# {args.title}", ""]
    for slug in sorted(groups):
        pages = ", ".join(f"p{c['page']} ({c['recall']:.3f} {c['cause']})"
                          for c in sorted(cards, key=lambda c: c["page"]) if c["doc"] == slug)
        summary.append(f"- **{slug}**: {pages}")
    (out / "pages.md").write_text("\n".join(summary) + "\n")
    print(f"wrote {out/'index.html'} ({len(cards)} pages, {len(groups)} docs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
