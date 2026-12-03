#!/usr/bin/env python3
"""PDF -> HTML bake-off harness (stage 0). Read-only on pipeline artifacts.

Writes only under ./results/ (gitignored). See README.md for the protocol.

    uv run --no-project --with pymupdf==1.28.0 --with markdown-it-py==4.3.0 \
        --with pyyaml python run.py --stage 0 [--steps-dir DIR] [--tool T] [--doc D] [--smoke]

The harness itself needs PyMuPDF (contents-page rendering), markdown-it-py (the
shared md->html converter) and PyYAML; each converter runs in its own venv
under results/envs/<tool>.
"""
import argparse
import datetime
import hashlib
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
DOCUMENTS_YML = HERE.parents[1] / "documents.yml"
DEFAULT_STEPS = "/Volumes/ext/dev/publicinformation/publicinformation-data/pipelines/document_pipeline/steps"

HELD = [
    "climate-action-plan-2023",
    "climate-action-plan-2023-annex-of-actions",
    "climate-action-plan-2025-annex-of-actions",
]
STAGE1_DOCS = [
    "gda-transport-strategy-2022-2042",
    "gda-cycle-network-plan-2022",
    "sustainable-mobility-policy-action-plan-2022-2025",
    "climate-action-plan-2025-q4-progress-report",
    "all-island-strategic-rail-review-final-report",
]
ALL_DOCS = HELD + STAGE1_DOCS
TOOLS = ["docling", "mineru", "ours"]
TOOLS1_BASE = ["docling", "mineru", "marker", "marker1", "pymupdf4llm", "pdf2htmlex", "ours"]  # what a bare run converts
TOOLS1 = TOOLS1_BASE + ["docling_vlm_500m", "docling_vlm_500m_bt", "docling_vlm_2b", "docling_vlm_500m_tf"]
# compare-granite-docling-v2: Granite Docling V2 rows. They share one environment and run page-scoped.
VLM_ROWS = {
    "docling_vlm_500m": {"preset": "granite_docling_v2_500m", "engine": "mlx", "backend_text": False},
    "docling_vlm_500m_bt": {"preset": "granite_docling_v2_500m", "engine": "mlx", "backend_text": True},
    "docling_vlm_2b": {"preset": "granite_docling_v2_2b", "engine": "mlx", "backend_text": False},
    "docling_vlm_500m_tf": {"preset": "granite_docling_v2_500m", "engine": "transformers", "backend_text": False},
}
ENV_OF = {t: "docling_vlm" for t in VLM_ROWS}
MODELS_DIR = RESULTS / "docling_models"
DETERMINISM_DOC = "gda-cycle-network-plan-2022"
PINS = {
    "marker1": "marker-pdf==1.10.2 six==1.17.0",
    "marker": "marker-pdf==2.2.0",
    "pymupdf4llm": "pymupdf4llm==2.1",
    "docling": "docling==2.151.1",
    "docling_vlm_500m": "docling[vlm]==2.155.0 mlx-vlm>=0.8.1 transformers>=5.23.0 pymupdf (hash-locked)",
    "docling_vlm_500m_bt": "docling[vlm]==2.155.0 mlx-vlm>=0.8.1 transformers>=5.23.0 pymupdf (hash-locked)",
    "docling_vlm_2b": "docling[vlm]==2.155.0 mlx-vlm>=0.8.1 transformers>=5.23.0 pymupdf (hash-locked)",
    "docling_vlm_500m_tf": "docling[vlm]==2.155.0 mlx-vlm>=0.8.1 transformers>=5.23.0 pymupdf (hash-locked)",
    "mineru": "mineru[core]==3.4.5 six==1.17.0",
}
MD_CONVERTER = "markdown-it-py==4.3.0 (commonmark + table, html enabled)"
SMOKE_PAGES = 5


# ---------------------------------------------------------------- utilities
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def md_to_html(md_text, title="document"):
    from markdown_it import MarkdownIt

    md = MarkdownIt("commonmark", {"html": True}).enable("table")
    body = md.render(md_text)
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
            "<style>img{max-width:100%}table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:2px 4px}</style>"
            f"</head><body>{body}</body></html>")


class _Headings(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self._lvl, self._buf = [], None, []

    def handle_starttag(self, tag, attrs):
        if re.fullmatch(r"h[1-6]", tag):
            self._lvl, self._buf = int(tag[1]), []

    def handle_data(self, data):
        if self._lvl:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if self._lvl and tag == f"h{self._lvl}":
            text = " ".join("".join(self._buf).split())
            self.out.append({"level": self._lvl, "text": text})
            self._lvl = None


def html_headings(path):
    p = _Headings()
    p.feed(Path(path).read_text(encoding="utf-8", errors="replace"))
    return p.out


def dir_size(path):
    path = Path(path).expanduser()
    if not path.exists():
        return None
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


CACHE_DIRS = ["~/.cache/huggingface", "~/.cache/modelscope", "~/.cache/docling", "~/.cache/torch",
              "~/.cache/mineru", "~/mineru.json"]


def cache_sizes():
    return {d: dir_size(d) for d in CACHE_DIRS}


def run_child(cmd, log_path, env=None, cwd=None):
    """Run cmd, return (rc, wall_s, peak_rss_bytes, stderr_tail)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(log_path, "wb") as log:
        p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=cwd)
        _, status, ru = os.wait4(p.pid, 0)
    wall = time.time() - t0
    rc = os.waitstatus_to_exitcode(status)
    tail = log_path.read_bytes()[-3000:].decode("utf-8", "replace")
    return rc, wall, ru.ru_maxrss, tail  # ru_maxrss: bytes on macOS


# ----------------------------------------------------------------- manifest
def input_files(steps, docs):
    files = [DOCUMENTS_YML]
    for rel in ["fetch_pdfs/output.json", "extract_pages/output.json",
                "detect_structure/output.json", "assemble_sections/output.json"]:
        files.append(steps / rel)
    for d in docs:
        files.append(steps / "fetch_pdfs/pdfs" / f"{d}.pdf")
        for sub in [steps / "assemble_sections/sections" / d, steps / "extract_figures/assets" / d]:
            if sub.is_dir():
                files += sorted(p for p in sub.rglob("*") if p.is_file())
    return files


def hash_inputs(files):
    out = {}
    for f in files:
        if not f.exists():
            out[str(f)] = {"missing": True}
            continue
        out[str(f)] = {"sha256": sha256(f), "mtime": f.stat().st_mtime, "size": f.stat().st_size}
    return out


# ------------------------------------------------------------- contents pages
def find_contents_pages(pdf):
    import fitz

    doc = fitz.open(pdf)
    n = min(15, len(doc))
    title_re = re.compile(r"^\s*(table of )?contents\s*$", re.I)
    trail_num = re.compile(r".*\s\d{1,3}\s*$")
    hits, density = [], {}
    for i in range(n):
        lines = [l for l in doc[i].get_text().splitlines() if l.strip()]
        density[i + 1] = sum(1 for l in lines if trail_num.match(l) or re.search(r"\.{4,}", l))
        if any(title_re.match(l) for l in lines):
            hits.append(i + 1)
    if hits:
        # take the first hit page, then continuation pages with TOC-like density
        pages, method = [hits[0]], f"line 'Contents' on page(s) {hits}; first taken"
        p = hits[0] + 1
        while p <= n and density.get(p, 0) >= 8 and len(pages) < 4:
            pages.append(p)
            p += 1
        if len(pages) > 1:
            method += f"; continuation by TOC-like line density (>=8) -> {pages}"
    else:
        best = sorted(density, key=lambda k: -density[k])[:2]
        pages, method = sorted(best), "no 'Contents' line in first 15 pages; fallback: highest page-number-line density"
    return {"pages": pages, "method": method, "density": density}


def render_pages(pdf, pages, out_dir, slug, dpi=110):
    import fitz

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf)
    names = []
    for p in pages:
        name = f"{slug}-p{p:03d}.png"
        doc[p - 1].get_pixmap(dpi=dpi).save(out_dir / name)
        names.append(name)
    return names


# ------------------------------------------------------------------ the tools
def pdf_pages(pdf):
    import fitz
    return len(fitz.open(pdf))


def tool_env_python(tool):
    return RESULTS / "envs" / ENV_OF.get(tool, tool) / "bin" / "python"


def ensure_env(tool):
    py = tool_env_python(tool)
    if py.exists():
        return
    if tool in VLM_ROWS:
        env_dir = RESULTS / "envs" / ENV_OF[tool]
        subprocess.run(["uv", "venv", "--python", "3.12", "--allow-existing", str(env_dir)], check=True)
        subprocess.run(["uv", "pip", "install", "--python", str(py), "--require-hashes", "-r",
                        str(env_dir / "requirements.lock")], check=True)
        return
    subprocess.run(["uv", "venv", "--python", "3.12", str(RESULTS / "envs" / tool)], check=True)
    subprocess.run(["uv", "pip", "install", "--python", str(py), *PINS[tool].split()], check=True)


def freeze(tool):
    r = subprocess.run(["uv", "pip", "freeze", "--python", str(tool_env_python(tool))],
                       capture_output=True, text=True)
    return r.stdout


def docker_ok():
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=30)
        return r.returncode == 0, (r.stderr or r.stdout)[-400:]
    except (OSError, subprocess.SubprocessError) as e:
        return False, repr(e)


def marker_device(tool="marker"):
    code = ("import onnxruntime as o,torch;print('indra-onnx providers available=%s; torch mps=%s' % "
            "(o.get_available_providers(), torch.backends.mps.is_available()))") if tool == "marker" else \
        "import torch;from marker.settings import settings;print('torch device=%s (mps available=%s)' % (settings.TORCH_DEVICE_MODEL, torch.backends.mps.is_available()))"
    r = subprocess.run([str(tool_env_python(tool)), "-c", code],
                       capture_output=True, text=True)
    return r.stdout.strip() or f"unknown ({r.stderr[-200:]})"


def run_tool(tool, doc, pdf, out_dir, smoke, log_tag="", page_set=None):
    if tool == "pdf2htmlex":
        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True)
        ok, why = docker_ok()
        write_json(out_dir / "error.json", {
            "tool": tool, "doc_slug": doc, "stage": "preflight",
            "exception": "docker unavailable" if not ok else
            "docker is up but the pdf2htmlEX path is not implemented in this harness (never exercised)",
            "stderr_tail": why, "run": {}})
        print(f"!! {tool} x {doc}: docker unavailable", file=sys.stderr)
        return False
    n_pages = pdf_pages(pdf)
    pages = SMOKE_PAGES if smoke else n_pages
    if tool in VLM_ROWS:
        import vlm_lib
        pages = len(vlm_lib.parse_page_set(page_set)) if page_set else n_pages
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    env = dict(os.environ)
    if tool == "mineru":
        env["MINERU_PROCESSING_WINDOW_SIZE"] = "16"  # default 64 crashed silently on the 103-page doc (see README log)
    log = RESULTS / "logs" / f"{'smoke-' if smoke else ''}{log_tag}{tool}-{doc}.log"
    meta = {"tool": tool, "doc_slug": doc, "pages": pages, "smoke": smoke, "started": now()}
    stage = "convert"
    try:
        if tool == "docling":
            cmd = [str(tool_env_python("docling")), str(HERE / "worker_docling.py"), str(pdf), str(out_dir)]
            if smoke:
                cmd += ["--pages", str(SMOKE_PAGES)]
        elif tool in VLM_ROWS:
            row = VLM_ROWS[tool]
            cmd = [str(tool_env_python(tool)), str(HERE / "worker_docling_vlm.py"), str(pdf), str(out_dir),
                   "--preset", row["preset"], "--engine", row["engine"], "--tool", tool, "--doc-slug", doc]
            if page_set:
                cmd += ["--page-set", page_set]
            if row["backend_text"]:
                cmd += ["--backend-text"]
            env["DOCLING_ARTIFACTS_PATH"] = str(MODELS_DIR)
            env["HF_HOME"] = str(RESULTS / "hf_home")
            if os.environ.get("BAKEOFF_CROP_PICTURES") == "1":
                cmd += ["--crop-pictures"]
        elif tool == "pymupdf4llm":
            cmd = [str(tool_env_python("pymupdf4llm")), str(HERE / "worker_pymupdf4llm.py"), str(pdf), str(out_dir)]
            if smoke:
                raise RuntimeError("smoke not implemented for pymupdf4llm")
        elif tool in ("marker", "marker1"):
            cmd = [str(RESULTS / "envs" / tool / "bin/marker_single"), str(pdf), "--output_format", "html",
                   "--output_dir", str(out_dir / "raw"), "--disable_tqdm"]
            if smoke:
                cmd += ["--page_range", f"0-{SMOKE_PAGES - 1}"]
        else:  # mineru
            raw = out_dir / "raw"
            cmd = [str(RESULTS / "envs/mineru/bin/mineru"), "-p", str(pdf), "-o", str(raw), "-b", "pipeline"]
            if smoke:
                cmd += ["-s", "0", "-e", str(SMOKE_PAGES - 1)]
        rc, wall, rss, tail = run_child(cmd, log, env=env)
        meta.update(exit_status=rc, wall_s=round(wall, 1), s_per_page=round(wall / pages, 2),
                    peak_rss_mb=round(rss / 1e6), finished=now())
        if rc != 0:
            raise RuntimeError(f"{tool} exited {rc}")
        if tool == "docling":
            w = json.loads((out_dir / "worker.json").read_text())
            meta.update(device=w["device_decided"], device_detail=w, convert_s=w["convert_s"],
                        s_per_page_convert_only=round(w["convert_s"] / pages, 2))
            html_path = out_dir / "docling.html"
            stage = "headings"
            write_json(out_dir / "headings.json", html_headings(html_path))
            meta["html"] = "docling.html"
            meta["html_route"] = "native export_to_html()"
        elif tool in VLM_ROWS:
            w = json.loads((out_dir / "worker.json").read_text())
            html_name = "docling.html" if (out_dir / "docling.html").exists() else None
            meta.update(device=w["device"], device_detail=w, convert_s=w["convert_s"], page_set=page_set or "all",
                        s_per_page_convert_only=round(w["convert_s"] / pages, 2),
                        html_route="VLM pipeline, export_to_html(page_no=N) per page" +
                                   ("; full document export_to_html()" if html_name else ""),
                        truncated_pages=[r["page"] for r in w["per_page"] if r["truncated"]],
                        errored_pages=[r["page"] for r in w["per_page"] if r["errors"]])
            if html_name:
                meta["html"] = html_name
            if w.get("images"):
                meta["images"] = w["images"]
            stage = "headings"
        elif tool == "pymupdf4llm":
            stage = "html"
            w = json.loads((out_dir / "worker.json").read_text())
            md = out_dir / "pymupdf4llm.md"
            html_path = out_dir / "pymupdf4llm.html"
            html_path.write_text(md_to_html(md.read_text(encoding="utf-8").replace(
                f"results/pymupdf4llm/{doc}/images/", "images/"), doc), encoding="utf-8")  # emitted paths are cwd-relative
            meta.update(html="pymupdf4llm.html", device="cpu", device_detail=w, md="pymupdf4llm.md",
                        html_route="to_markdown(page_chunks=True, write_images=True) -> shared md->html converter")
            stage = "headings"
            write_json(out_dir / "headings.json", html_headings(html_path))
        elif tool in ("marker", "marker1"):
            stage = "html"
            htmls = sorted((out_dir / "raw").rglob("*.html"))
            if not htmls:
                raise RuntimeError("marker produced no .html file")
            meta.update(html=str(htmls[0].relative_to(out_dir)), html_route="native --output_format html",
                        device=marker_device(tool), mode="auto (-> 'fast' on MPS/CPU)" if tool == "marker" else "1.x default (surya torch models)")
            stage = "headings"
            write_json(out_dir / "headings.json", html_headings(htmls[0]))
        else:
            stage = "html"
            mds = sorted((out_dir / "raw").rglob("*.md"))
            if not mds:
                raise RuntimeError("mineru produced no .md file")
            md = mds[0]
            html_path = md.with_suffix(".html")
            html_path.write_text(md_to_html(md.read_text(encoding="utf-8"), doc), encoding="utf-8")
            meta.update(html=str(html_path.relative_to(out_dir)),
                        html_route="no native HTML: mineru Markdown -> shared md->html converter",
                        device=mineru_device(), md=str(md.relative_to(out_dir)))
            stage = "headings"
            write_json(out_dir / "headings.json", html_headings(html_path))
        meta["heading_count"] = len(json.loads((out_dir / "headings.json").read_text()))
        write_json(out_dir / "run.json", meta)
        return True
    except Exception as e:  # noqa: BLE001 - fail closed, never silent
        tail = log.read_bytes()[-3000:].decode("utf-8", "replace") if log.exists() else ""
        write_json(out_dir / "error.json", {"tool": tool, "doc_slug": doc, "stage": stage,
                                             "exception": repr(e), "stderr_tail": tail, "run": meta})
        print(f"!! {tool} x {doc} FAILED at {stage}: {e}", file=sys.stderr)
        return False


def mineru_device():
    r = subprocess.run([str(tool_env_python("mineru")), "-c",
                        "from mineru.utils.config_reader import get_device;print(get_device())"],
                       capture_output=True, text=True)
    return r.stdout.strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else f"unknown ({r.stderr[-200:]})"


def run_ours(doc, steps, out_dir, smoke):
    if smoke:
        return  # `ours` is not converted; nothing to smoke
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    t0 = time.time()
    try:
        data = json.loads((steps / "assemble_sections/output.json").read_text())
        entry = next(e for e in data["results"] if e["doc_slug"] == doc)
        base = steps / "assemble_sections"
        parts, tree = [], []
        for ch in sorted(entry["chapters"], key=lambda c: c["order"]):
            tree.append({"level": 1, "text": ch["title"], "pages": ch["source_pages"]})
            for sec in sorted(ch["sections"], key=lambda s: s["order"]):
                if sec["title"] != ch["title"] or len(ch["sections"]) > 1:
                    tree.append({"level": 2, "text": sec["title"], "pages": sec["source_pages"]})
                md_file = base / sec["file"]
                text = md_file.read_text(encoding="utf-8")
                # point relative asset links at the copied figure assets
                text = re.sub(r"\]\(assets/", "](assets/", text)
                parts.append(text.rstrip() + "\n")
        shutil.copytree(steps / "extract_figures/assets" / doc, out_dir / "assets", dirs_exist_ok=True) \
            if (steps / "extract_figures/assets" / doc).is_dir() else None
        md = "\n".join(parts)
        (out_dir / "ours.md").write_text(md, encoding="utf-8")
        (out_dir / "ours.html").write_text(md_to_html(md, doc), encoding="utf-8")
        write_json(out_dir / "headings_tree.json", tree)   # from assemble_sections/output.json
        write_json(out_dir / "headings.json", html_headings(out_dir / "ours.html"))  # from rendered md
        write_json(out_dir / "run.json", {
            "tool": "ours", "doc_slug": doc, "exit_status": 0, "device": "n/a (cached pipeline output)",
            "wall_s": round(time.time() - t0, 2), "s_per_page": "n/a — reads cached output",
            "heading_count": len(tree), "heading_count_html": len(json.loads((out_dir / "headings.json").read_text())),
            "html": "ours.html", "html_route": "assemble_sections Markdown -> shared md->html converter",
            "publishable": entry.get("publishable"), "detection_method": entry.get("detection_method")})
    except Exception as e:  # noqa: BLE001
        write_json(out_dir / "error.json", {"tool": "ours", "doc_slug": doc, "stage": "assemble",
                                             "exception": repr(e), "stderr_tail": ""})
        print(f"!! ours x {doc} FAILED: {e}", file=sys.stderr)


# ----------------------------------------------------------------------- main
def write_versions(tools, args, sizes_log):
    lines = ["# versions.md — generated by run.py", "", f"- generated: {now()}",
             f"- host: Apple M4, 24 GB, macOS arm64, no CUDA; Python for harness {sys.version.split()[0]}",
             f"- shared md->html converter: {MD_CONVERTER}", ""]
    for t in tools:
        if t == "ours":
            continue
        if t in VLM_ROWS:
            if (RESULTS / t).exists():
                row = VLM_ROWS[t]
                lines += [f"## {t}", f"- pin: `{PINS[t]}`", "- venv: `results/envs/docling_vlm` (Python 3.12, lock: `results/envs/docling_vlm/requirements.lock`)",
                          f"- config: preset `{row['preset']}`, engine `{row['engine']}`, `VlmPipelineOptions(generate_picture_images=True, images_scale=2.0, "
                          f"force_backend_text={row['backend_text']})`, `doclang.tasks=None`, `batch_size=1`; page-scoped, see each `run.json`", ""]
            continue
        if t == "pdf2htmlex":
            lines += [f"## {t}"]
        else:
            lines += [f"## {t}", f"- pin: `{PINS[t]}`", "- venv: `results/envs/%s` (Python 3.12)" % t]
        if t == "docling":
            lines += ["- config: `PdfPipelineOptions()` defaults (OCR/tables on), `AcceleratorOptions(device='auto')`; "
                      "`export_to_html()` default args (placeholder images)"]
        elif t == "marker":
            lines += ["- config: `marker_single <pdf> --output_format html --disable_tqdm` (default `--mode auto`, which "
                      "resolves to `fast` on MPS/CPU = in-process Indra ONNX layout+OCR). `--mode balanced` was tried on a "
                      "3-page smoke: it needs a `llama-server` binary (brew install llama.cpp = a system package, "
                      "not installed) and logged 'falling back to Indra full-page OCR' — i.e. a different, non-default "
                      "path with no server; so the default `auto` is what is measured. Page fragments come from a second "
                      "`--output_format json` pass (Marker's HTML has no page anchors); that pass is not timed.",
                      "- licence (from the installed `marker_pdf-2.2.0.dist-info/METADATA` + README): code **Apache-2.0** "
                      "(NOT GPL-3.0 — that was the 1.x line); model weights: modified AI Pubs Open RAIL-M, free for "
                      "research/personal use and startups under $5M funding/revenue; commercial use beyond that needs a "
                      "datalab.to licence. Surya (`surya-ocr==0.23.0`) and `indra_ocr==1.1.2` are separate dependencies."]
        elif t == "marker1":
            lines += ["- FALLBACK row, added because `marker` 2.2.0 crashes (TypeError in `SectionHeaderProcessor`, "
                      "`page.children` is None) on 6 of 8 documents. 1.10.2 is the newest 1.x and runs standalone "
                      "(no inference server): `marker_single <pdf> --output_format html --disable_tqdm`, surya torch models "
                      "(~3.2 GB in `~/Library/Caches/datalab`). `six==1.17.0` pinned (undeclared dependency).",
                      "- licence (installed METADATA): code **GPL-3.0-or-later**; weights: modified OpenRAIL-M "
                      "(revenue/funding threshold, as for 2.x)."]
        elif t == "pymupdf4llm":
            lines += ["- config: `pymupdf4llm.to_markdown(pdf, page_chunks=True, write_images=True, image_format='png')` -> "
                      "shared md->html converter; installs `pymupdf==2.1` + `pymupdf-layout==2.1` (its own venv; the harness "
                      "uses pymupdf 1.28.0). Device: cpu.", "- licence: AGPL-3.0 (PyMuPDF/PyMuPDF4LLM; commercial licence from Artifex otherwise)"]
        elif t == "pdf2htmlex":
            lines += ["- not run: docker daemon not running (`docker info` failed: socket missing); no Docker/system "
                      "packages installed per constraints. error.json written per document. Licence GPL-3.0."]
        else:
            lines += ["- config: `MINERU_PROCESSING_WINDOW_SIZE=16 mineru -p <pdf> -o <out> -b pipeline` (default `auto` method, default `-l ch` OCR model); "
                      "no native HTML output -> Markdown through the shared md->html converter",
                      "- note: 4.x is an agent/server redesign with a remote-by-default CLI, so the last 3.x "
                      "release (3.4.5, local `-b pipeline`) is used"]
        if t != "pdf2htmlex":
            lines += ["", "<details><summary>pip freeze</summary>", "", "```", freeze(t).strip(), "```", "</details>", ""]
        else:
            lines += [""]
    lines += ["## Model/cache sizes (bytes, per cache dir; caches are shared)", "", "```",
              json.dumps(sizes_log, indent=1), "```", ""]
    notes = RESULTS / "versions.vlm.md"  # hand-written VLM notes survive regeneration
    if notes.exists():
        lines += ["", notes.read_text(encoding="utf-8")]
    (RESULTS / "versions.md").write_text("\n".join(lines), encoding="utf-8")


def cell_done(out):
    return (out / "run.json").exists() or (out / "error.json").exists()


def main1(args):
    import stage1 as s1
    steps = Path(args.steps_dir)
    docs = [args.doc] if args.doc else ALL_DOCS
    tools = [args.tool] if args.tool else TOOLS1_BASE
    if args.tool in VLM_ROWS and not args.doc:
        sys.exit(f"{args.tool} needs --doc (VLM rows are page-scoped and never run over the whole corpus)")
    if args.page_set and args.tool not in VLM_ROWS:
        sys.exit("--page-set applies to the docling_vlm_* rows only")
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "logs").mkdir(exist_ok=True)

    files = input_files(steps, ALL_DOCS) + [steps / "ocr_pages/output.json", steps / "extract_figures/output.json"]
    manifest = {"created": now(), "steps_dir": str(steps), "files": hash_inputs(files)}
    missing = [k for k, v in manifest["files"].items() if v.get("missing")]
    if missing:
        sys.exit(f"missing inputs: {missing[:5]}")
    write_json(RESULTS / "manifest_stage1.json", manifest)
    ok = True
    sizes_log = {"before": cache_sizes()}

    if args.phase in ("all", "convert") and True:
        for tool in tools:
            if tool not in ("ours", "pdf2htmlex"):
                ensure_env(tool)
            for doc in docs:
                pdf = steps / "fetch_pdfs/pdfs" / f"{doc}.pdf"
                out = RESULTS / tool / doc
                if cell_done(out) and not args.force and tool != "pdf2htmlex":
                    print(f"-- {tool} x {doc}: already has run.json/error.json, kept", flush=True)
                    continue
                print(f"== {tool} x {doc}", flush=True)
                if tool == "ours":
                    run_ours(doc, steps, out, False)
                else:
                    ok &= run_tool(tool, doc, pdf, out, False, page_set=args.page_set if tool in VLM_ROWS else None)
            sizes_log[f"after {tool}"] = cache_sizes()

        # independent text reference
        refs = {}
        for doc in docs:
            try:
                refs[doc] = s1.build_reference(steps / "fetch_pdfs/pdfs" / f"{doc}.pdf", doc, RESULTS / "reference")
            except Exception as e:  # noqa: BLE001
                refs[doc] = f"ERROR {e!r}"
                ok = False
        write_json(RESULTS / "reference/_index.json", {"engine": s1.pdftotext_version(), "flags": "-layout",
                                                       "pages_per_doc": refs})

    if args.phase == "determinism" or (args.phase in ("all", "convert") and not args.doc and not args.tool):
        s1_ = s1
        det = json.loads((RESULTS / "determinism.json").read_text()) if (RESULTS / "determinism.json").exists() \
            else {"doc": DETERMINISM_DOC, "tools": {}}
        pdf = steps / "fetch_pdfs/pdfs" / f"{DETERMINISM_DOC}.pdf"
        for tool in ["docling", "mineru", "marker", "marker1"]:
            if tool in det["tools"] and "error" not in det["tools"][tool] and not args.force:
                continue
            run1 = RESULTS / tool / DETERMINISM_DOC
            if not (run1 / "run.json").exists():
                det["tools"][tool] = {"error": "first run has no run.json (failed or missing)"}
                continue
            out2 = RESULTS / "determinism" / tool
            print(f"== determinism rerun {tool}", flush=True)
            good = run_tool(tool, DETERMINISM_DOC, pdf, out2, False, log_tag="determinism-")
            if not good:
                det["tools"][tool] = {"error": "second run failed (see determinism/%s/error.json)" % tool}
                continue
            r1 = json.loads((run1 / "run.json").read_text())
            r2 = json.loads((out2 / "run.json").read_text())
            det["tools"][tool] = {"s_per_page_run1": r1["s_per_page"], "s_per_page_run2": r2["s_per_page"],
                                  **s1_.compare(run1 / r1["html"], out2 / r2["html"])}
        write_json(RESULTS / "determinism.json", det)

    if args.phase in ("all", "fragments"):
        ok &= build_fragments(steps, s1)

    write_versions(TOOLS1, args, sizes_log)
    again = hash_inputs(files)
    bad = [k for k in again if (again[k].get("sha256"), again[k].get("mtime")) !=
           (manifest["files"][k].get("sha256"), manifest["files"][k].get("mtime"))]
    write_json(RESULTS / "manifest_check_stage1.json", {"checked": now(), "files": len(again), "mismatches": bad})
    if bad:
        print(f"!!!! MANIFEST MISMATCH: {len(bad)} input file(s) changed: {bad[:5]}", file=sys.stderr)
        sys.exit(3)
    print(f"manifest OK ({len(again)} files unchanged)")
    sys.exit(0 if ok else 1)


def build_fragments(steps, s1):
    ok = True
    res = RESULTS
    frags, pages_meta = [], []
    by_doc = {}
    for doc, page, label, why in s1.REVIEW_PAGES:
        by_doc.setdefault(doc, []).append(page)
        pdf = steps / "fetch_pdfs/pdfs" / f"{doc}.pdf"
        png = render_pages(pdf, [page], res / "review/assets", doc, dpi=130)[0]
        pages_meta.append({"doc_slug": doc, "page": page, "label": label, "reason": why, "png": png})
    # docling: one worker call per doc
    for doc, pages in by_doc.items():
        try:
            s1.frag_docling(res, doc, pages, tool_env_python("docling"), HERE / "worker_docling_pages.py")
        except Exception as e:  # noqa: BLE001
            print(f"!! docling fragments {doc}: {e}", file=sys.stderr)
    # marker json pass (untimed)
    for mt, doc in [(m, d) for m in ("marker", "marker1") for d in by_doc]:
        jd = res / mt / doc / "json_pass"
        has_json = jd.exists() and any(j for j in jd.rglob("*.json") if "_meta" not in j.name)
        if (res / mt / doc / "run.json").exists() and not has_json:
            subprocess.run([str(RESULTS / "envs" / mt / "bin/marker_single"), str(steps / "fetch_pdfs/pdfs" / f"{doc}.pdf"),
                            "--output_format", "json", "--output_dir", str(jd), "--disable_tqdm"],
                           stdout=open(res / "logs" / f"{mt}-jsonpass-{doc}.log", "wb"), stderr=subprocess.STDOUT)
    for pm in pages_meta:
        doc, page = pm["doc_slug"], pm["page"]
        for tool in ["docling", "mineru", "marker", "marker1", "pymupdf4llm", "pdf2htmlex", "ours",
                     *[t for t in VLM_ROWS if (res / t / doc / "run.json").exists()]]:
            rec = {"doc_slug": doc, "page": page, "tool": tool}
            path = res / "fragments" / tool / doc / f"p{page:03d}.html"
            try:
                if (res / tool / doc / "error.json").exists():
                    raise RuntimeError("tool output for this document failed (see error.json)")
                if tool in VLM_ROWS:
                    src = res / tool / doc / "fragments" / f"p{page:03d}.html"
                    if not src.exists():
                        rec.update(not_converted=True, error="not converted (page outside this row's page set)")
                        frags.append(rec)
                        continue
                    body, iso, note = src.read_text(encoding="utf-8"), True, f"export_to_html(page_no={page}); {tool}"
                elif tool == "docling":
                    src = res / "docling" / doc / "fragments" / f"p{page:03d}.html"
                    if not src.exists():
                        raise RuntimeError("docling page export missing")
                    body, iso, note = src.read_text(encoding="utf-8"), True, "export_to_html(page_no=%d); figures are Docling placeholders" % page
                elif tool == "mineru":
                    body, iso, note = s1.frag_mineru(res, doc, page)
                elif tool in ("marker", "marker1"):
                    body, iso, note = s1.frag_marker(res, doc, page, tool, None)
                elif tool == "pymupdf4llm":
                    body, iso, note = s1.frag_pymupdf4llm(res, doc, page, md_to_html)
                elif tool == "ours":
                    body, iso, note = s1.frag_ours(res, steps, doc, page, md_to_html)
                else:
                    raise RuntimeError("pdf2htmlEX not run (docker unavailable)")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body, encoding="utf-8")
                rec.update(path=str(path.relative_to(res)), isolated=iso, note=note)
            except Exception as e:  # noqa: BLE001 - fail closed
                rec.update(error=repr(e))
                if not (res / tool / doc / "error.json").exists():   # tool-level failures are recorded outcomes, not harness failures
                    ok = False
                    print(f"!! fragment {tool} {doc} p{page}: {e}", file=sys.stderr)
            frags.append(rec)
    write_json(res / "review_pages.json", {"pages": pages_meta, "fragments": frags})
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", type=int, default=0)
    ap.add_argument("--steps-dir", default=DEFAULT_STEPS)
    ap.add_argument("--tool", choices=TOOLS1)
    ap.add_argument("--doc", choices=ALL_DOCS)
    ap.add_argument("--phase", choices=["all", "convert", "fragments", "determinism"], default="all")
    ap.add_argument("--force", action="store_true", help="stage 1: redo cells that already have run.json/error.json")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--page-set", default=None,
                    help="docling_vlm_* rows only: pages to convert, e.g. 1-5 or 3,4,188 (1-based PDF pages). "
                         "Not the same as the workers' --pages N, which means the first N pages.")
    ap.add_argument("--no-contents", action="store_true")
    args = ap.parse_args()
    if args.stage == 1:
        return main1(args)
    if args.stage != 0:
        sys.exit("only --stage 0 and 1 are implemented")

    steps = Path(args.steps_dir)
    docs = [args.doc] if args.doc else HELD
    tools = [args.tool] if args.tool else TOOLS
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "logs").mkdir(exist_ok=True)

    # 1. manifest (merge: keep earlier entries so partial runs don't drop coverage)
    files = input_files(steps, HELD)
    manifest = {"created": now(), "steps_dir": str(steps), "files": hash_inputs(files)}
    missing = [k for k, v in manifest["files"].items() if v.get("missing")]
    if missing:
        sys.exit(f"missing inputs: {missing[:5]}")
    write_json(RESULTS / "manifest.json", manifest)

    sizes_log = {"before": cache_sizes()}
    base_out = RESULTS / ("smoke" if args.smoke else "")
    ok = True
    for tool in tools:
        if tool != "ours":
            ensure_env(tool)
        for doc in docs:
            pdf = steps / "fetch_pdfs/pdfs" / f"{doc}.pdf"
            out = base_out / tool / doc
            print(f"== {tool} x {doc} {'(smoke)' if args.smoke else ''}", flush=True)
            if tool == "ours":
                run_ours(doc, steps, out, args.smoke)
            else:
                ok &= run_tool(tool, doc, pdf, out, args.smoke)
        sizes_log[f"after {tool}"] = cache_sizes()

    # contents pages (full runs only)
    if not args.smoke and not args.no_contents:
        info = {}
        for doc in docs:
            pdf = steps / "fetch_pdfs/pdfs" / f"{doc}.pdf"
            c = find_contents_pages(pdf)
            c["png"] = render_pages(pdf, c["pages"], RESULTS / "review/assets", doc)
            info[doc] = c
        old = {}
        if (RESULTS / "contents_pages.json").exists():
            old = json.loads((RESULTS / "contents_pages.json").read_text())
        old.update(info)
        write_json(RESULTS / "contents_pages.json", old)

    write_versions(TOOLS, args, sizes_log)

    # 2. re-hash
    again = hash_inputs(files)
    bad = [k for k in again if again[k] != manifest["files"][k] and
           (again[k].get("sha256") != manifest["files"][k].get("sha256") or again[k].get("mtime") != manifest["files"][k].get("mtime"))]
    write_json(RESULTS / "manifest_check.json", {"checked": now(), "files": len(again), "mismatches": bad})
    if bad:
        print(f"!!!! MANIFEST MISMATCH: {len(bad)} input file(s) changed during the run: {bad[:5]}", file=sys.stderr)
        sys.exit(3)
    print(f"manifest OK ({len(again)} files unchanged)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
