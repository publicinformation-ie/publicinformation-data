#!/usr/bin/env python3
"""Stage-0 review server (stdlib only).

    python3 review.py --stage 0 [--port 8765]

Builds results/review/index.html from the run outputs, then serves it on the
LAN (0.0.0.0). Answers POST to /answer and are written atomically to
results/rubric.json (a list of entries; one per stage/doc/tool/rule, latest wins).

NO AUTHENTICATION. Run only on a trusted network and stop it when done.
"""
import argparse
import datetime
import html
import http.server
import json
import mimetypes
import os
import socket
import threading
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
RUBRIC = RESULTS / "rubric.json"
HELD = ["climate-action-plan-2023", "climate-action-plan-2023-annex-of-actions",
        "climate-action-plan-2025-annex-of-actions"]
STAGE1_DOCS = ["gda-transport-strategy-2022-2042", "gda-cycle-network-plan-2022",
               "sustainable-mobility-policy-action-plan-2022-2025", "climate-action-plan-2025-q4-progress-report",
               "all-island-strategic-rail-review-final-report"]
ALL_DOCS = HELD + STAGE1_DOCS
TOOLS = ["docling", "mineru", "ours"]
VLM_TOOLS = ["docling_vlm_500m", "docling_vlm_500m_bt", "docling_vlm_2b", "docling_vlm_500m_tf"]  # page-scoped rows
TOOLS1 = ["docling", "docling_img", "mineru", "marker", "marker1", "pymupdf4llm", "pdf2htmlex", "ours"] + VLM_TOOLS
ALL_TOOLS = TOOLS1
SERVED_TOP = {"review", "docling", "docling_img", "mineru", "ours", "marker", "marker1", "pymupdf4llm", "pdf2htmlex", "fragments",
              *VLM_TOOLS}  # never envs/, logs/, manifest
VERDICTS = {"yes", "no", "unsure"}
VERDICTS1 = {"pass", "fail", "n/a"}
RULES1 = [(1, "Reading order correct"), (2, "Table cells match the printed page"),
          (3, "Each figure present exactly once, near its caption"),
          (4, "No garbled text; unexplained text classified real/invented"),
          (5, "HTML semantics (headings, lists, tables used as such)")]
LOCK = threading.Lock()


def load_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def read_rubric():
    d = load_json(RUBRIC, {"entries": []})
    return d if isinstance(d, dict) and "entries" in d else {"entries": []}


def write_rubric(d):
    tmp = RUBRIC.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, RUBRIC)


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ------------------------------------------------------------------ page build
def tree_html(items):
    if not items:
        return "<p class=muted>no headings</p>"
    lo = min(i["level"] for i in items)
    rows = "".join(f"<div style='padding-left:{(i['level'] - lo) * 14}px'><span class=lv>h{i['level']}</span> "
                   f"{html.escape(i['text'])}</div>" for i in items)
    return f"<div class=tree>{rows}</div>"


def cell(doc, tool):
    d = RESULTS / tool / doc
    err = load_json(d / "error.json")
    if err:
        return (f"<div class=col><h3>{tool}</h3><p class=bad>FAILED at stage <b>{html.escape(err['stage'])}</b>: "
                f"{html.escape(err['exception'])}</p></div>")
    run = load_json(d / "run.json")
    if not run:
        return f"<div class=col><h3>{tool}</h3><p class=muted>not run yet</p></div>"
    items = load_json(d / ("headings_tree.json" if tool == "ours" else "headings.json"), [])
    src = "from assemble_sections/output.json chapter tree" if tool == "ours" else "h1–h6 in output HTML"
    spp = run.get("s_per_page")
    stats = (f"{spp} s/page · device: {html.escape(str(run.get('device')))} · "
             f"{len(items)} headings ({src})")
    if tool != "ours":
        stats += f" · peak RSS {run.get('peak_rss_mb')} MB · {html.escape(run.get('html_route', ''))}"
    else:
        stats += f" · publishable={run.get('publishable')} · {run.get('detection_method')}"
    key = f"{doc}|{tool}"
    return f"""<div class=col>
<h3>{tool}</h3>
<p class=stats>{stats}</p>
<p><a target=_blank href="/view/{tool}/{doc}">open full HTML output ↗</a></p>
{tree_html(items)}
<form class=rubric data-doc="{doc}" data-tool="{tool}">
 <b>Rule 1 — usable structure?</b>
 <label><input type=radio name="v-{key}" value=yes> yes</label>
 <label><input type=radio name="v-{key}" value=no> no</label>
 <label><input type=radio name="v-{key}" value=unsure> unsure</label>
 <textarea placeholder="note" rows=2></textarea>
 <span class=saved></span>
</form></div>"""


def build_index():
    contents = load_json(RESULTS / "contents_pages.json", {})
    sections = []
    for doc in HELD:
        c = contents.get(doc, {})
        imgs = "".join(f"<a target=_blank href='assets/{n}'><img loading=lazy src='assets/{n}'></a>"
                       for n in c.get("png", [])) or "<p class=muted>no contents pages rendered</p>"
        note = f"PDF pages {c.get('pages')} — {html.escape(c.get('method', ''))}" if c else ""
        cols = "".join(cell(doc, t) for t in TOOLS)
        sections.append(f"<section><h2>{doc}</h2><div class=row>"
                        f"<div class=toc><h3>Printed contents</h3><p class=stats>{note}</p>{imgs}</div>"
                        f"<div class=cols>{cols}</div></div></section>")
    page = f"""<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>PDF→HTML bake-off — stage 0 review</title>
<style>
body{{font:14px system-ui,sans-serif;margin:12px;color:#222}}
.row{{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}}
.toc{{flex:0 0 340px;max-width:100%}} .toc img{{width:100%;border:1px solid #ccc;margin-bottom:6px}}
.cols{{flex:1;display:flex;gap:10px;flex-wrap:wrap;min-width:0}}
.col{{flex:1 1 280px;min-width:260px;border:1px solid #ddd;border-radius:6px;padding:8px}}
.tree{{max-height:420px;overflow:auto;font-size:12.5px;background:#fafafa;border:1px solid #eee;padding:4px}}
.lv{{color:#999;font-size:10px}} .muted{{color:#888}} .stats{{color:#555;font-size:12px;margin:2px 0}}
.bad{{color:#b00}} textarea{{width:100%;box-sizing:border-box;margin-top:4px}}
.rubric{{margin-top:8px;padding-top:6px;border-top:1px dashed #ccc}} .saved{{color:#080;font-size:12px}}
section{{margin-bottom:28px}}
</style></head><body>
<h1>Stage 0 — held documents</h1>
<p class=muted>Judge rule 1 only: do the headings match the printed contents and hierarchy, with no level-1 chapter missing? Answers save automatically.</p>
{''.join(sections)}
<script>
async function load(){{
  const r=await (await fetch('/answers')).json();
  for(const e of r.entries){{
    if(e.stage!==undefined && e.stage!==0) continue; if(e.rule!==1) continue;
    const f=document.querySelector(`form[data-doc="${{e.doc_slug}}"][data-tool="${{e.tool}}"]`);
    if(!f) continue;
    const rb=f.querySelector(`input[value="${{e.verdict}}"]`); if(rb) rb.checked=true;
    f.querySelector('textarea').value=e.note||'';
  }}
}}
function save(f){{
  const v=f.querySelector('input:checked'); if(!v) return;
  fetch('/answer',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{
    stage:0,doc_slug:f.dataset.doc,tool:f.dataset.tool,rule:1,verdict:v.value,note:f.querySelector('textarea').value}})}})
  .then(r=>{{f.querySelector('.saved').textContent=r.ok?'saved '+new Date().toLocaleTimeString():'SAVE FAILED'}});
}}
document.querySelectorAll('form.rubric').forEach(f=>{{
  let t; f.addEventListener('change',()=>save(f));
  f.querySelector('textarea').addEventListener('input',()=>{{clearTimeout(t);t=setTimeout(()=>save(f),600)}});
}});
load();
</script></body></html>"""
    out = RESULTS / "review" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")


# ------------------------------------------------------------------- stage 1
NORM = __import__("re").compile(r"[^a-z0-9]+")


def _norm(t):
    return NORM.sub("", t.lower())


def _frag_text(path):
    import re
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<img[^>]*alt=['\"]([^'\"]*)['\"][^>]*>", r" \1 ", raw)
    return html.unescape(re.sub(r"<[^>]+>", " ", raw))


def missing_hint(doc, page, frag_path):
    """Reference segments (pdftotext -layout, split on 3+ spaces) not contained, after normalisation, in the fragment."""
    import re
    ref = RESULTS / "reference" / doc / f"p{page:03d}.txt"
    if not ref.exists():
        return None, "reference missing"
    lines = [seg for l in ref.read_text(encoding="utf-8", errors="replace").splitlines()
             for seg in re.split(r"\s{3,}", l.strip()) if seg.strip()]
    segs = [(seg, _norm(seg)) for seg in lines if len(_norm(seg)) >= 8]
    if not segs:
        return [], "reference has no text layer on this page (scanned) — hint unavailable"
    hay = _norm(_frag_text(frag_path))
    miss = [s for s, n in segs if n not in hay]
    return miss, f"{len(miss)} of {len(segs)} reference segments not found"


def status_table():
    rows = []
    for t in visible_tools():
        cells = []
        for d in ALL_DOCS:
            p = RESULTS / t / d
            err, run = load_json(p / "error.json"), load_json(p / "run.json")
            if err:
                cells.append(f"<td class=bad title='{html.escape(err['exception'])}'>error<br><small>{html.escape(err['stage'])}</small></td>")
            elif run:
                dev = str(run.get("device", ""))
                dev = "mps" if dev.startswith("mps") else ("cpu" if dev.startswith("cpu") else ("onnx/coreml-avail" if "onnx" in dev else dev[:12]))
                scope = f" · pp {html.escape(str(run['page_set']))}" if run.get("page_set") else ""
                cells.append(f"<td class=ok>{run.get('s_per_page')}<br><small>{html.escape(dev)} · {run.get('heading_count', '')}h{scope}</small></td>")
            else:
                cells.append("<td class=muted>—</td>")
        rows.append(f"<tr><th>{t}</th>{''.join(cells)}</tr>")
    head = "".join(f"<th><small>{d.replace('climate-action-plan', 'CAP').replace('gda-', '')}</small></th>" for d in ALL_DOCS)
    return (f"<div style='overflow-x:auto'><table class=st><tr><th>row</th>{head}</tr>{''.join(rows)}</table></div>"
            "<p class=stats>cell: s/page (wall, incl. model load) · device · heading count. 'error' = error.json (hover for reason).</p>")


def determinism_html():
    d = load_json(RESULTS / "determinism.json")
    if not d:
        return ""
    rows = ""
    for t, v in d.get("tools", {}).items():
        if "error" in v:
            rows += f"<tr><td>{t}</td><td colspan=4 class=bad>{html.escape(v['error'])}</td></tr>"
        else:
            rows += (f"<tr><td>{t}</td><td>{'identical' if v['bytes_identical'] else 'DIFFER'}</td>"
                     f"<td>{'identical' if v['normalised_text_identical'] else 'DIFFER'}</td>"
                     f"<td>{v['word_diff_ops']} ops / {v['words_changed']} words</td>"
                     f"<td>{v['s_per_page_run1']} / {v['s_per_page_run2']}</td></tr>")
    return (f"<h3>Determinism — {d['doc']}, two runs</h3><table class=st><tr><th>tool</th><th>bytes</th><th>normalised text</th>"
            f"<th>word diff</th><th>s/page run1/run2</th></tr>{rows}</table>")


def visible_tools():
    """Base rows always show. A VLM row shows once it has output for any document."""
    return [t for t in TOOLS1 if t not in VLM_TOOLS or (RESULTS / t).exists()]


def build_index1():
    rp = load_json(RESULTS / "review_pages.json", {"pages": [], "fragments": []})
    frags = {(f["doc_slug"], f["page"], f["tool"]): f for f in rp["fragments"]}
    secs = []
    for pm in rp["pages"]:
        doc, page = pm["doc_slug"], pm["page"]
        cols = ""
        for t in visible_tools():
            f = frags.get((doc, page, t), {"error": "no fragment record"})
            if t in VLM_TOOLS and (f.get("not_converted") or (f.get("error") == "no fragment record")):
                cols += (f"<div class=col data-doc='{doc}' data-page={page} data-tool='{t}'><h3>{t}</h3>"
                         f"<p class=muted>not converted (page outside this row's page set)</p></div>")
                continue
            if f.get("error"):
                body = f"<p class=bad>no fragment: {html.escape(f['error'])}</p>"
                hint = ""
                src = ""
            else:
                miss, msg = missing_hint(doc, page, RESULTS / f["path"])
                tag = "" if f.get("isolated") else " <b class=bad>not page-isolated</b>"
                body = (f"<iframe sandbox='allow-same-origin' loading=lazy src='/files/{html.escape(f['path'])}'></iframe>"
                        f"<p class=stats>{html.escape(f.get('note', ''))}{tag}</p>")
                items = "".join(f"<li>{html.escape(m)}</li>" for m in (miss or [])[:40])
                hint = (f"<details><summary>HINT (not a verdict): {html.escape(msg)}</summary>"
                        f"<ul class=hint>{items}</ul></details>")
                src = f"<a target=_blank href='/view/{t}/{doc}'>full output ↗</a>"
                if t in VLM_TOOLS:
                    words = (load_json(RESULTS / t / doc / "invented_words.json", {}) or {}).get(str(page))
                    if words is not None:
                        src += (f"<details><summary>Item 4 evidence (not a verdict): {len(words)} output words not in the PDF text layer"
                                f"</summary><p class=hint>{html.escape(', '.join(words[:120]))}</p></details>")
            ctl = ""
            if not f.get("error") or True:
                for r, label in RULES1:
                    ctl += (f"<div class=rule><span>{r}. {html.escape(label)}</span> "
                            + "".join(f"<label><input type=radio name='p-{doc}-{page}-{t}-{r}' value='{v}'> {v}</label>"
                                      for v in ("pass", "fail", "n/a"))
                            + f"<input class=note data-r={r} placeholder='note'></div>")
            cols += (f"<div class=col data-doc='{doc}' data-page={page} data-tool='{t}'><h3>{t}</h3>{body}{src}{hint}"
                     f"<div class=rubric>{ctl}<span class=saved></span></div></div>")
        secs.append(f"<section><h2>{doc} — p.{page} <small>({html.escape(pm['label'])})</small></h2>"
                    f"<p class=stats>Why this page: {html.escape(pm['reason'])}</p><div class=row>"
                    f"<div class=toc><a target=_blank href='/assets/{pm['png']}'><img src='/assets/{pm['png']}'></a></div>"
                    f"<div class=cols>{cols}</div></div></section>")
    page = f"""<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>PDF→HTML bake-off — stage 1 review</title>
<style>
body{{font:14px system-ui,sans-serif;margin:12px;color:#222}}
.row{{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}}
.toc{{flex:0 0 380px;max-width:100%;position:sticky;top:4px}} .toc img{{width:100%;border:1px solid #ccc}}
.cols{{flex:1;display:flex;gap:10px;flex-wrap:wrap;min-width:0}}
.col{{flex:1 1 330px;min-width:300px;border:1px solid #ddd;border-radius:6px;padding:8px}}
iframe{{width:100%;height:380px;border:1px solid #ccc;background:#fff}}
.stats{{color:#555;font-size:12px;margin:2px 0}} .muted{{color:#888}} .bad{{color:#b00}} .ok{{color:#060}}
.hint{{font-size:12px;max-height:160px;overflow:auto;background:#fffbea;margin:2px 0;padding-left:20px}}
.rule{{font-size:12.5px;margin:3px 0}} .rule span{{display:block;color:#444}} .note{{width:55%;margin-left:6px}}
table.st{{border-collapse:collapse;font-size:12px}} .st td,.st th{{border:1px solid #ccc;padding:2px 5px;text-align:center}}
.saved{{color:#080;font-size:12px}} section{{margin-bottom:30px}}
</style></head><body>
<h1>Stage 1 — rubric pages</h1>
<p class=muted>Items 1–5 per page × row: pass / fail / n/a + note. Answers save automatically. The yellow HINT lists text in the independent pdftotext reference that is not found in the fragment; it is a hint only (reference is layout text; scanned pages have none).</p>
{status_table()}{determinism_html()}
{''.join(secs)}
<script>
async function load(){{
  const r=await (await fetch('/answers')).json();
  for(const e of r.entries){{
    if(e.stage!==1) continue;
    const c=document.querySelector(`.col[data-doc="${{e.doc_slug}}"][data-page="${{e.page}}"][data-tool="${{e.tool}}"]`);
    if(!c) continue;
    const rb=c.querySelector(`input[name="p-${{e.doc_slug}}-${{e.page}}-${{e.tool}}-${{e.rule}}"][value="${{e.verdict}}"]`); if(rb) rb.checked=true;
    const n=c.querySelector(`input.note[data-r="${{e.rule}}"]`); if(n) n.value=e.note||'';
  }}
}}
function save(c,rule){{
  const v=c.querySelector(`input[type=radio][name$="-${{rule}}"]:checked`); if(!v) return;
  fetch('/answer',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{
    stage:1,doc_slug:c.dataset.doc,page:+c.dataset.page,tool:c.dataset.tool,rule:+rule,verdict:v.value,
    note:c.querySelector(`input.note[data-r="${{rule}}"]`).value}})}})
  .then(r=>{{c.querySelector('.saved').textContent=r.ok?'saved '+new Date().toLocaleTimeString():'SAVE FAILED'}});
}}
document.querySelectorAll('.col').forEach(c=>{{
  c.addEventListener('change',e=>{{ if(e.target.type==='radio') save(c,e.target.name.split('-').pop()); }});
  c.querySelectorAll('input.note').forEach(n=>{{let t;n.addEventListener('input',()=>{{clearTimeout(t);t=setTimeout(()=>save(c,n.dataset.r),600)}})}});
}});
load();
</script></body></html>"""
    out = RESULTS / "review" / "index1.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")


# --------------------------------------------------------------------- server
def output_html(tool, doc):
    run = load_json(RESULTS / tool / doc / "run.json")
    return f"{tool}/{doc}/{run['html']}" if run and run.get("html") else None


class Handler(http.server.BaseHTTPRequestHandler):
    stage = 0

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.path.startswith("/files/"):   # tool output is untrusted: no scripts even if opened directly
            self.send_header("Content-Security-Policy", "sandbox allow-same-origin")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/index.html"):
            build_index1() if self.stage == 1 else build_index()
            return self._send(200, (RESULTS / ("review/index1.html" if self.stage == 1 else "review/index.html")).read_bytes())
        if path == "/answers":
            return self._send(200, json.dumps(read_rubric()), "application/json")
        if path.startswith("/view/"):
            parts = path.split("/")[2:]
            if len(parts) == 2 and parts[0] in ALL_TOOLS and parts[1] in ALL_DOCS:
                rel = output_html(*parts)
                if not rel:
                    return self._send(404, "no HTML output for this tool × doc")
                return self._send(200, f"<!doctype html><title>{html.escape(rel)}</title>"
                                       "<body style='margin:0'><iframe sandbox='allow-same-origin' "
                                       f"src='/files/{html.escape(rel)}' style='border:0;width:100vw;height:100vh'></iframe>")
            return self._send(404, "not found")
        if path.startswith("/files/") or path.startswith("/review/"):
            rel = path[len("/files/"):] if path.startswith("/files/") else path[1:]
            return self._static(rel)
        # review assets referenced relatively from index (assets/...)
        if path.startswith("/assets/"):
            return self._static("review" + path)
        self._send(404, "not found")

    def _static(self, rel):
        if ".." in rel.split("/"):
            return self._send(404, "not found")
        target = (RESULTS / rel).resolve()
        try:   # allowlist the top-level dir of the RESOLVED path, not of the raw string
            top = target.relative_to(RESULTS.resolve()).parts[0]
        except (ValueError, IndexError):
            return self._send(404, "not found")
        if top not in SERVED_TOP or not target.is_file():
            return self._send(404, "not found")
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/json",):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    def do_POST(self):
        if urlparse(self.path).path != "/answer":
            return self._send(404, "not found")
        # CSRF guard: the page sends JSON (which a cross-site form cannot), and any Origin must be this server.
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self._send(415, "application/json required")
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            return self._send(403, "cross-origin write refused")
        try:
            n = int(self.headers.get("Content-Length", "0"))
            e = json.loads(self.rfile.read(n))
            stg = int(e["stage"])
            assert stg in (0, 1) and e["doc_slug"] in ALL_DOCS and e["tool"] in ALL_TOOLS
            assert e["verdict"] in (VERDICTS if stg == 0 else VERDICTS1)
            page = e.get("page")
            assert (page is None) == (stg == 0)
            entry = {"stage": stg, "doc_slug": e["doc_slug"], "tool": e["tool"], "page": None if page is None else int(page),
                     "rule": int(e["rule"]), "verdict": e["verdict"], "note": str(e.get("note", ""))[:5000],
                     "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
        except (ValueError, KeyError, AssertionError, TypeError):
            return self._send(400, "bad answer")
        except OSError:
            return self._send(500, "write failed")
        with LOCK:
            d = read_rubric()
            k = lambda x: (x["stage"], x["doc_slug"], x.get("page"), x["tool"], x["rule"])  # noqa: E731
            d["entries"] = [x for x in d["entries"] if k(x) != k(entry)] + [entry]
            write_rubric(d)
        self._send(200, '{"ok":true}', "application/json")

    def log_message(self, fmt, *a):  # quiet
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", type=int, default=0)
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    if args.stage not in (0, 1):
        raise SystemExit("only --stage 0 and 1 are implemented")
    Handler.stage = args.stage
    build_index1() if args.stage == 1 else build_index()
    port = args.port or (8765 if args.stage == 0 else 8766)
    srv = None
    for p in range(port, port + 20):   # never touch a server we did not start: just move on to the next free port
        try:
            srv = http.server.ThreadingHTTPServer(("0.0.0.0", p), Handler)
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit(f"no free port in {port}..{port + 19}")
    args.port = srv.server_address[1]
    print(f"Review page: http://{lan_ip()}:{args.port}/", flush=True)
    print("WARNING: no authentication — trusted LAN only; stop the server (Ctrl-C) when the review is done.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
