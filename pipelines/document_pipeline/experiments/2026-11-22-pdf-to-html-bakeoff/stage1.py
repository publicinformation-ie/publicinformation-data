"""Stage-1 helpers imported by run.py: reference text, review-page fragments,
determinism. Runs in the harness env (PyMuPDF + markdown-it-py)."""
import base64
import difflib
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

# (doc_slug, 1-based page, label, reason) — recorded verbatim in the README log
REVIEW_PAGES = [
    ("gda-cycle-network-plan-2022", 3, "map page (recorded figure)",
     "full-page map; the only large `figure` record in extract_figures (p003-f01, 2353x1673)"),
    ("gda-cycle-network-plan-2022", 4, "map page (vector, no figure record)",
     "densest vector map (55,678 drawings, 564 words) with no extract_figures record"),
    ("gda-transport-strategy-2022-2042", 218, "table + charts",
     "densest data-table page after the maps: Table 17.2 beside Figure 17.5; the strategy has no action table"),
    ("gda-transport-strategy-2022-2042", 188, "multi-column text",
     "three-column running text with a section heading (14.12 Car Parking)"),
    ("climate-action-plan-2025-q4-progress-report", 4, "scanned page (early)", "ocr_pages page, 24 OCR spans"),
    ("climate-action-plan-2025-q4-progress-report", 12, "scanned page (middle)", "ocr_pages page, 36 OCR spans"),
    ("climate-action-plan-2025-q4-progress-report", 20, "scanned page (late)", "ocr_pages page, 28 OCR spans"),
]


def _w(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


# ------------------------------------------------------------------ reference
def build_reference(pdf, doc, out_root):
    """poppler `pdftotext -layout`, split per page on form feeds."""
    r = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext exit {r.returncode}: {r.stderr[-300:]}")
    pages = r.stdout.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    d = out_root / doc
    shutil.rmtree(d, ignore_errors=True)
    for i, t in enumerate(pages, 1):
        _w(d / f"p{i:03d}.txt", t)
    return len(pages)


def pdftotext_version():
    r = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True)
    return (r.stderr or r.stdout).strip().splitlines()[0]


# ------------------------------------------------------------------ fragments
def _page(body, base=None, note=""):
    b = f"<base href='{html.escape(base)}'>" if base else ""
    n = f"<div style='background:#fff3cd;padding:3px;font:12px sans-serif'>{html.escape(note)}</div>" if note else ""
    return (f"<!doctype html><meta charset=utf-8>{b}<style>img{{max-width:100%}}table{{border-collapse:collapse}}"
            "td,th{border:1px solid #bbb;padding:2px 4px}body{font:14px sans-serif}"
            ".furn{color:#888;font-size:11px;border-left:3px solid #ddd;padding-left:4px}</style>"
            f"{n}{body}")


def frag_mineru(res, doc, page):
    out = res / "mineru" / doc
    run = json.loads((out / "run.json").read_text())
    md = out / run["md"]
    cl = next(md.parent.glob("*_content_list.json"))
    items = [x for x in json.loads(cl.read_text()) if x.get("page_idx") == page - 1]
    parts = []
    for x in items:
        t = x.get("type")
        if t == "text":
            lvl = x.get("text_level")
            parts.append(f"<h{min(int(lvl), 6)}>{x['text']}</h{min(int(lvl), 6)}>" if lvl else f"<p>{x['text']}</p>")
        elif t in ("header", "footer", "page_number", "aside_text", "page_footnote"):
            parts.append(f"<div class=furn>[{t}] {html.escape(str(x.get('text', '')))}</div>")
        elif t == "image":
            cap = " ".join(x.get("image_caption") or [])
            parts.append(f"<figure><img src='{html.escape(x.get('img_path', ''))}'><figcaption>{html.escape(cap)}</figcaption></figure>")
        elif t == "table":
            cap = " ".join(x.get("table_caption") or [])
            body = x.get("table_body") or f"<img src='{html.escape(x.get('img_path', ''))}'>"
            parts.append(f"<div>{html.escape(cap)}</div>{body}")
        elif t == "equation":
            parts.append(f"<pre>{html.escape(x.get('text', ''))}</pre>")
        elif t == "list":
            parts.append("<ul>" + "".join(f"<li>{i}</li>" for i in x.get("list_items", [])) + "</ul>")
        else:  # unknown type: show raw, never drop
            parts.append(f"<pre>[{html.escape(str(t))}] {html.escape(json.dumps(x, ensure_ascii=False))}</pre>")
    base = f"/files/mineru/{doc}/{md.parent.relative_to(res / 'mineru' / doc)}/"
    return _page("\n".join(parts) or "<p><i>(mineru emitted no content items for this page)</i></p>", base), True, \
        f"content_list.json page_idx={page - 1}: {len(items)} items"


def frag_pymupdf4llm(res, doc, page, md_to_html):
    out = res / "pymupdf4llm" / doc
    chunks = json.loads((out / "chunks.json").read_text())
    c = next((c for c in chunks if c["page"] == page), None)
    if c is None:
        raise RuntimeError(f"no page chunk {page}")
    page_html = md_to_html(c["text"].replace(f"results/pymupdf4llm/{doc}/images/", "images/"), doc)
    return page_html.replace("<head>", f"<head><base href='/files/pymupdf4llm/{doc}/'>", 1), True, "page_chunks[%d]" % (page - 1)


def frag_ours(res, steps, doc, page, md_to_html):
    data = json.loads((steps / "assemble_sections/output.json").read_text())
    entry = next(e for e in data["results"] if e["doc_slug"] == doc)
    best = None
    for ch in entry["chapters"]:
        for sec in ch["sections"]:
            a, b = sec["source_pages"]
            if a <= page <= b and (best is None or (b - a) < (best[1]["source_pages"][1] - best[1]["source_pages"][0])):
                best = (ch, sec)
    if not best:
        raise RuntimeError(f"no section covers page {page}")
    ch, sec = best
    text = (steps / "assemble_sections" / sec["file"]).read_text(encoding="utf-8")
    h = md_to_html(text, doc).replace("<head>", f"<head><base href='/files/ours/{doc}/'>", 1)
    return h, False, (f"NOT PAGE-ISOLATED: smallest enclosing section '{sec['title']}' "
                      f"(pages {sec['source_pages'][0]}–{sec['source_pages'][1]}); look for page {page}")


def resolve_marker_page(page_block, by_id):
    def sub(m):
        child = by_id.get(m.group(1))
        return render(child) if child else f"<!-- missing {m.group(1)} -->"

    def render(b):
        h = b.get("html") or ""
        h = re.sub(r"<content-ref src='([^']*)'></content-ref>", sub, h)
        imgs = b.get("images") or {}
        if imgs and "<img" not in h:
            for k, v in imgs.items():
                h += f"<img alt='{html.escape(k)}' src='data:image/jpeg;base64,{v}'>"
        return h
    return render(page_block)


def frag_marker(res, doc, page, tool, pdf):
    """Marker's own JSON output carries page ids; resolve content-refs per page."""
    jdir = res / tool / doc / "json_pass"
    jf = next((j for j in jdir.rglob("*.json") if "_meta" not in j.name), None) if jdir.exists() else None
    if jf is None:
        raise RuntimeError("marker json pass missing")
    data = json.loads(jf.read_text())
    by_id = {}

    def walk(b):
        by_id[b.get("id")] = b
        for c in b.get("children") or []:
            walk(c)
    walk(data)
    pages = [c for c in data["children"] if c.get("block_type") == "Page"]
    pb = next((p for p in pages if p["id"].startswith(f"/page/{page - 1}/")), None)
    if pb is None:
        raise RuntimeError(f"marker json has no page {page - 1}")
    body = resolve_marker_page(pb, by_id)
    return _page(body), True, f"json pass block {pb['id']}"


def frag_docling(res, doc, pages, env_py, worker):
    out = res / "docling" / doc
    r = subprocess.run([str(env_py), str(worker), str(out / "docling.json"), str(out / "fragments"),
                        *map(str, pages)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"docling pages worker failed: {r.stderr[-500:]}")


# ---------------------------------------------------------------- determinism
def _norm_text(html_text):
    t = re.sub(r"<[^>]+>", " ", html_text)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def compare(a_path, b_path):
    a, b = Path(a_path).read_bytes(), Path(b_path).read_bytes()
    ta, tb = _norm_text(a.decode("utf-8", "replace")), _norm_text(b.decode("utf-8", "replace"))
    wa, wb = ta.split(), tb.split()
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != "equal"]
    return {"bytes_identical": a == b, "size_a": len(a), "size_b": len(b),
            "normalised_text_identical": ta == tb, "words_a": len(wa), "words_b": len(wb),
            "word_diff_ops": len(ops), "words_changed": sum(max(i2 - i1, j2 - j1) for _, i1, i2, j1, j2 in ops),
            "sample_diffs": [{"a": " ".join(wa[i1:i2])[:120], "b": " ".join(wb[j1:j2])[:120]}
                             for _, i1, i2, j1, j2 in ops[:5]]}
