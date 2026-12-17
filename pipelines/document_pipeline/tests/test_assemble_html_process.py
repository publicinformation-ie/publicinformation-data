"""assemble_html process: coverage, recall guard, OCR labelling, errors, --doc (task 5.4).

Synthetic fixtures only: no conversion, no PDFs. Blocks are fed through the
`read_blocks` hook, the text layer through `extracts`/`pages_base_dir`."""
import json
from pathlib import Path

import pytest
from lib.file_utils import IncrementalWriter, read_json

from steps.assemble_html import process as P

TREE = json.loads((Path(__file__).parent / "fixtures/assemble_html/tree.json").read_text())
CONFIG = P.load_config()

TEXT = {
    1: ["Welcome to the national plan for action", "1 Introduction",
        "This introduction explains the aims of the strategy"],
    2: ["Scope", "The scope covers every public body in the county area"],
    3: ["Annex", "The annex lists all the measures and their delivery dates"],
}
RUNNING = "Running header text"


def blk(id, page, y, html, type="Text", **kw):
    return {"id": id, "page": page, "bbox": [50, y, 500, y + 10], "type": type, "html": html,
            "images": [], "ocr": False, "furniture": False, "level": None, **kw}


def good_blocks():
    return [
        blk("f1", 1, 5, f"<p>{RUNNING}</p>", "PageHeader", furniture=True),
        blk("a", 1, 20, "<p>Welcome to the national plan for action</p>"),
        blk("h1", 1, 100, "<h2>1 Introduction</h2>", "SectionHeader"),
        blk("b", 1, 130, "<p>This introduction explains the aims of the strategy</p>"),
        blk("h2", 2, 300, "<h2>Scope</h2>", "SectionHeader"),
        blk("c", 2, 330, "<p>The scope covers every public body in the county area</p>"),
        blk("h3", 3, 50, "<h2>Annex</h2>", "SectionHeader"),
        blk("d", 3, 80, "<p>The annex lists all the measures and their delivery dates</p>"),
    ]


class Env:
    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.step_dir = tmp / "step"
        self.step_dir.mkdir(parents=True, exist_ok=True)
        self.pages_dir = tmp / "extract_pages"
        self.slugs = []
        self.blocks = {}
        self.text = {}

    def add_doc(self, slug, blocks=None, text=None, page_count=3, with_furniture_span=True,
                page_images=None, page_drawings=None):
        self.slugs.append(slug)
        self.blocks[slug] = {"pages": [], "page_count": page_count,
                             "blocks": blocks if blocks is not None else good_blocks()}
        self.text[slug] = dict(text if text is not None else TEXT)
        self.page_count = page_count
        self.page_images = getattr(self, "page_images", {})
        self.page_drawings = getattr(self, "page_drawings", {})
        self.page_images[slug] = page_images or {}
        self.page_drawings[slug] = page_drawings or {}

    def _extract(self, slug):
        pages = []
        for n, lines in sorted(self.text[slug].items()):
            spans = [{"text": t, "bbox": [50, 20 + 30 * i, 400, 30 + 30 * i],
                      "block": i, "line": 0, "span": 0} for i, t in enumerate(lines)]
            if n == 1:
                spans.append({"text": RUNNING, "bbox": [50, 5, 300, 15], "block": 99,
                              "line": 0, "span": 0})
            rel = f"pages/{slug}/{n:03d}.json"
            (self.pages_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.pages_dir / rel).write_text(json.dumps({
                "number": n, "spans": spans, "width": 612, "height": 792,
                "images": getattr(self, "page_images", {}).get(slug, {}).get(n, []),
                "drawings": [{}] * getattr(self, "page_drawings", {}).get(slug, {}).get(n, 0)}))
            pages.append({"number": n, "file": rel})
        return {"doc_slug": slug, "page_count": self.blocks[slug]["page_count"], "pages": pages}

    def run(self, *, doc=None, force=True, override=None, declared_ocr=None, config=None,
            slugs=None, structures=None, detect=None, rasterised=None, declared_graphic=None,
            read_blocks=None, force_ocr=None, text_alternatives=None,
            status_glyphs=None, infographic_subset=None):
        extracts = {s: self._extract(s) for s in self.slugs}
        converts = {s: {"converter": "marker", "converter_version": "1.0",
                        "converter_config_sha256": "c" * 8, "source_sha256": "s" * 8,
                        "cache_dir": s} for s in self.slugs}
        writer = IncrementalWriter(self.step_dir / "output.json", P.STEP_NAME,
                                   key_field="doc_slug", force=force, target_key=doc,
                                   record_completed_at=False)
        P.process(
            slugs if slugs is not None else sorted(self.slugs), converts=converts,
            structures=structures if structures is not None else {s: TREE for s in self.slugs},
            extracts=extracts, detect=detect or {}, rasterised=rasterised or {},
            declared_ocr=declared_ocr or {}, declared_graphic=declared_graphic or {},
            override=override or {}, config=config or CONFIG, store_root=self.tmp,
            pages_base_dir=self.pages_dir, rasterise_root=self.tmp / "ras",
            step_dir=self.step_dir, writer=writer, doc_slug=doc, force_ocr=force_ocr,
            text_alternatives=text_alternatives, status_glyphs=status_glyphs,
            infographic_subset=infographic_subset,
            read_blocks=read_blocks or (
                lambda root, rec: (self.blocks[rec["cache_dir"]], self.tmp / "img")))
        writer.finalize()
        return self.records(), self.errors()

    def records(self):
        return {r["doc_slug"]: r for r in read_json(self.step_dir / "output.json")["results"]}

    def errors(self):
        return read_json(self.step_dir / "errors.json")


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    e.add_doc("doc-a")
    return e


def types(errors, slug="doc-a"):
    return sorted(e["error_type"] for e in errors if e["context"].get("doc_slug") == slug)


def test_clean_document_is_publishable(env):
    records, errors = env.run()
    r = records["doc-a"]
    assert r["publishable"] and r["blocking_errors"] == []
    assert r["converter"] == "marker" and r["converter_version"] == "1.0"
    assert [s["key"] for s in r["sections"]] == [
        "front-matter/front-matter", "1-introduction/overview", "1-introduction/1-1-scope",
        "annex/overview"]
    assert r["coverage"]["covered"] == [1, 2, 3] and r["coverage"]["gaps"] == []
    assert all(v == 1.0 for v in r["recall"].values()) and set(r["recall"]) == {"1", "2", "3"}
    html = (env.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()
    assert 'data-page="2"' in html and "Scope" not in html
    assert not [e for e in errors if e["error_type"] in P.BLOCKING]
    assert {e["step"] for e in errors} <= {"assemble_html"}


def test_converter_images_resolve_against_the_real_cache_layout(tmp_path):
    """Regression (task 7.3 smoke run): normalisers write image paths relative to the
    conversion dir ("images/<name>"), so read_conversion must return that dir, not
    its images/ subdir. Uses the real read_conversion over a gzipped cache entry."""
    import gzip
    from PIL import Image
    blocks = good_blocks() + [blk("pic", 2, 400, "<p>Map of the county</p>", "Figure",
                                  images=["images/page_1_Figure_0.jpg"])]
    e = Env(tmp_path)
    e.add_doc("doc-a", blocks=blocks)
    cache = tmp_path / "doc-a"                    # store_root / cache_dir
    (cache / "images").mkdir(parents=True)
    Image.new("RGB", (8, 8), "white").save(cache / "images/page_1_Figure_0.jpg")
    with gzip.open(cache / "blocks.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(e.blocks["doc-a"], fh)
    records, errors = e.run(read_blocks=P.read_conversion)
    assert "ImageMissing" not in types(errors)
    assert records["doc-a"]["publishable"]
    html = (e.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()
    assert "<img" in html and ".webp" in html


def test_injected_gap_blocks(env):
    blocks = [b for b in good_blocks() if b["page"] != 2]
    env.add_doc("doc-a", blocks=blocks)
    # second doc replaces nothing: re-add resets slugs list
    env.slugs = ["doc-a"]
    records, errors = env.run()
    r = records["doc-a"]
    assert not r["publishable"]
    assert {"error_type": "CoverageGap", "page": 2} in r["blocking_errors"]
    assert r["coverage"]["gaps"] == [2] and 2 not in r["coverage"]["covered"]
    gap = next(e for e in errors if e["error_type"] == "CoverageGap")
    assert gap["context"]["page"] == 2 and gap["step"] == "assemble_html" and gap["timestamp"]


def test_furniture_only_page_gap_unless_overridden(tmp_path):
    e = Env(tmp_path)
    blocks = [b for b in good_blocks() if b["page"] != 3] + [
        blk("pf", 3, 5, "<p>Page 3</p>", "PageFooter", furniture=True)]
    e.add_doc("doc-a", blocks=blocks, text={1: TEXT[1], 2: TEXT[2]})
    r, errors = e.run()
    assert not r["doc-a"]["publishable"] and r["doc-a"]["furniture_pages"] == [3]
    assert r["doc-a"]["coverage"]["gaps"] == [3]
    r, errors = e.run(override={"doc-a": {"furniture_pages": [3]}})
    assert r["doc-a"]["publishable"] and r["doc-a"]["furniture_pages"] == [3]
    assert r["doc-a"]["coverage"]["gaps"] == []


def test_blank_page_gap_and_stale_override(tmp_path):
    e = Env(tmp_path)
    blocks = [b for b in good_blocks() if b["page"] != 3]
    e.add_doc("doc-a", blocks=blocks, text={1: TEXT[1], 2: TEXT[2]})
    r, _ = e.run()
    assert not r["doc-a"]["publishable"] and r["doc-a"]["furniture_pages"] == []
    r, errors = e.run(override={"doc-a": {"furniture_pages": [3, 1]}})
    assert r["doc-a"]["publishable"] and r["doc-a"]["furniture_pages"] == [3]
    stale = [x for x in errors if x["error_type"] == "StaleFurnitureOverride"]
    assert [x["context"]["page"] for x in stale] == [1]


def test_furniture_override_accepts_reason_objects(tmp_path):
    e = Env(tmp_path)
    blocks = [b for b in good_blocks() if b["page"] != 3]
    e.add_doc("doc-a", blocks=blocks, text={1: TEXT[1], 2: TEXT[2]})
    r, errors = e.run(override={"doc-a": {"furniture_pages": [
        {"page": 3, "reason": "Blank page: only the running header."}]}})
    assert r["doc-a"]["publishable"] and r["doc-a"]["furniture_pages"] == [3]
    assert "StaleFurnitureOverride" not in types(errors)


def test_text_inside_a_kept_figure_is_not_loss(tmp_path):
    """A labelled chart is published as an image: its text-layer words are in the
    page, so they must not be scored as loss. Text outside the image still counts."""
    from PIL import Image

    def run(figure_bbox):
        e = Env(tmp_path / str(figure_bbox[1]))
        blocks = good_blocks()
        blocks.append(blk("fig", 2, 40, "", "Figure",
                          images=["images/page_1_Figure_0.jpg"], bbox=figure_bbox))
        text = dict(TEXT)
        text[2] = ["Scope", "Chart labels inside the picture area",
                   "The scope covers every public body in the county area"]
        e.add_doc("doc-a", blocks=blocks, text=text)
        img_dir = e.tmp / "img" / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8), "white").save(img_dir / "page_1_Figure_0.jpg")
        return e.run()

    records, errors = run([40, 45, 520, 70])          # covers the chart-label span only
    r = records["doc-a"]
    assert r["publishable"] and "TextLoss" not in types(errors)
    assert r["recall"]["2"] == 1.0

    records, errors = run([40, 200, 520, 260])        # image nowhere near the text
    assert not records["doc-a"]["publishable"]
    assert {"error_type": "TextLoss", "page": 2} in records["doc-a"]["blocking_errors"]


ALT = {"doc-a": [{"page": 2, "caption": "Governance structure",
                  "columns": ["Body", "Role"], "rows": [["Government", "Sets policy"]],
                  "source_pages": [2]}]}


def _alt_env(tmp_path, *, image_pages=(2,)):
    from PIL import Image
    e = Env(tmp_path)
    blocks = good_blocks() + [
        blk(f"pic{p}", p, 350 + i, "<p>chart labels</p>", "Figure", ocr=True,
            images=[f"images/p{p}_{i}.jpg"]) for i, p in enumerate(image_pages)]
    blocks.append(blk("lab", 2, 345, "<h3>Chart label</h3>", "SectionHeader", ocr=True))
    e.add_doc("doc-a", blocks=blocks)
    (e.tmp / "img" / "images").mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(image_pages):
        Image.new("RGB", (8, 8), "white").save(e.tmp / "img" / "images" / f"p{p}_{i}.jpg")
    return e


def test_text_alternative_renders_table_alt_and_demotes_ocr_headings(tmp_path):
    e = _alt_env(tmp_path)
    records, errors = e.run(text_alternatives=ALT, declared_ocr={"doc-a": [2]})
    html = (e.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()
    assert 'alt="Governance structure"' in html
    assert '<table data-page="2"><caption>Governance structure</caption>' in html
    assert '<th scope="col">Body</th>' in html and "<td>Sets policy</td>" in html
    assert html.index("<img") < html.index("<table")
    assert "<h3" not in html and "<p" in html and "Chart label" in html
    assert "TextAlternativeUnmatched" not in types(errors)


def test_text_alternative_on_a_page_without_an_image_is_blocking(tmp_path):
    e = _alt_env(tmp_path, image_pages=())
    records, errors = e.run(text_alternatives=ALT, declared_ocr={"doc-a": [2]})
    assert "TextAlternativeUnmatched" in types(errors)
    assert not records["doc-a"]["publishable"]


def test_text_alternative_beyond_page_count_is_blocking(tmp_path):
    e = _alt_env(tmp_path)
    far = {"doc-a": [{**ALT["doc-a"][0], "page": 40}]}
    records, errors = e.run(text_alternatives=far, declared_ocr={"doc-a": [2]})
    assert "TextAlternativeUnmatched" in types(errors)


def test_second_image_part_keeps_empty_alt(tmp_path):
    e = _alt_env(tmp_path, image_pages=(2, 2))
    e.run(text_alternatives=ALT, declared_ocr={"doc-a": [2]})
    html = (e.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()
    assert html.count('alt="Governance structure"') == 1 and 'alt=""' in html


def test_dropped_paragraph_is_text_loss(env):
    env.add_doc("doc-a", blocks=[b for b in good_blocks() if b["id"] != "c"])
    records, errors = env.run()
    r = records["doc-a"]
    assert not r["publishable"]
    assert {"error_type": "TextLoss", "page": 2} in r["blocking_errors"]
    loss = next(e for e in errors if e["error_type"] == "TextLoss")
    ctx = loss["context"]
    assert ctx["page"] == 2 and ctx["recall"] < CONFIG["recall_threshold"]
    assert "county" in ctx["missing_words"] and len(ctx["missing_words"]) <= 30
    assert r["recall"]["2"] == ctx["recall"]
    assert r["recall"]["1"] == 1.0


def test_accepted_loss_publishes_and_is_listed(env):
    env.add_doc("doc-a", blocks=[b for b in good_blocks() if b["id"] != "c"])
    # page 2 would be a CoverageGap-free page (heading present), only text lost
    records, errors = env.run(override={"doc-a": {"accepted_text_loss": [
        {"page": 2, "reason": "Reviewed: map legend dropped by design"}]}})
    r = records["doc-a"]
    assert r["publishable"] and r["blocking_errors"] == []
    accepted = r["coverage"]["accepted_text_loss"]
    assert [a["page"] for a in accepted] == [2] and "map legend" in accepted[0]["reason"]
    loss = next(e for e in errors if e["error_type"] == "TextLoss")
    assert loss["context"]["accepted"] is True


def test_stale_accepted_loss_is_informational(env):
    records, errors = env.run(override={"doc-a": {"accepted_text_loss": [
        {"page": 2, "reason": "old"}]}})
    assert records["doc-a"]["publishable"]
    assert "StaleAcceptedTextLoss" in types(errors)


def test_ligature_hyphenation_and_punctuation_do_not_cost_recall(env):
    text = dict(TEXT)
    text[2] = ["Scope", "The oﬃce of the trans-", "port authority, co-ordinates “work”"]
    blocks = [b for b in good_blocks() if b["id"] != "c"]
    blocks.append(blk("c", 2, 330, "<p>The office of the transport authority, co-ordinates "
                                    "“work”</p>"))
    env.add_doc("doc-a", blocks=blocks, text=text)
    records, _ = env.run()
    assert records["doc-a"]["publishable"] and records["doc-a"]["recall"]["2"] == 1.0


def test_short_pages_skipped(env):
    env.add_doc("doc-a", text={**TEXT, 3: ["Annex", "Ok"]})
    records, _ = env.run()
    assert "3" not in records["doc-a"]["recall"]       # 3 reference words < recall_min_words


def test_undeclared_ocr_page_blocks_and_declared_is_labelled(env):
    blocks = [dict(b, ocr=True) if b["id"] in ("c",) else b for b in good_blocks()]
    env.add_doc("doc-a", blocks=blocks)
    records, errors = env.run()
    r = records["doc-a"]
    assert not r["publishable"] and {"error_type": "UndeclaredOcrPage", "page": 2} in r["blocking_errors"]
    records, errors = env.run(declared_ocr={"doc-a": [2]})
    r = records["doc-a"]
    assert r["publishable"] and r["ocr_pages"] == [2]
    scope = next(s for s in r["sections"] if s["key"] == "1-introduction/1-1-scope")
    assert scope["ocr_pages"] == [2]
    html = (env.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()
    assert 'data-ocr="true"' in html
    assert "2" not in r["recall"]       # OCR pages have no reference text layer


def test_ocr_on_page_with_text_layer_needs_no_declaration(env):
    """Marker OCRs many typeset pages; that is converter behaviour, not a declaration."""
    blocks = [dict(b, ocr=True) if b["id"] == "c" else b for b in good_blocks()]
    rich = " ".join(f"word{i}" for i in range(60))
    env.add_doc("doc-a", blocks=blocks, text={1: TEXT[1], 2: ["Scope", rich], 3: TEXT[3]})
    records, errors = env.run()
    r = records["doc-a"]
    assert r["publishable"], r["blocking_errors"]
    assert "UndeclaredOcrPage" not in types(errors)
    assert r["ocr_pages"] == [2]


def test_accepted_ocr_page_with_sparse_text_layer_is_publishable(env):
    """A reviewed contents page the converter OCR'd need not be declared as OCR."""
    blocks = [dict(b, ocr=True) if b["id"] == "c" else b for b in good_blocks()]
    env.add_doc("doc-a", blocks=blocks)
    records, errors = env.run(
        override={"doc-a": {"accepted_ocr_pages": [{"page": 2, "reason": "contents page"}]}})
    r = records["doc-a"]
    assert r["publishable"], r["blocking_errors"]
    assert "UndeclaredOcrPage" not in types(errors)
    assert r["ocr_pages"] == [2]
    assert r["coverage"]["accepted_ocr_pages"] == [{"page": 2, "reason": "contents page"}]


def test_stale_accepted_ocr_page_is_informational(env):
    records, errors = env.run(
        override={"doc-a": {"accepted_ocr_pages": [{"page": 2, "reason": "contents page"}]}})
    assert records["doc-a"]["publishable"]
    assert "StaleAcceptedOcrPage" in types(errors)


def test_declared_ocr_page_not_ocred_is_informational(env):
    records, errors = env.run(declared_ocr={"doc-a": [2]})
    assert records["doc-a"]["publishable"]
    assert "DeclaredOcrPageNotOcred" in types(errors)
    assert "2" not in records["doc-a"]["recall"]


def test_boundary_unmatched_on_graphic_page_is_nonblocking(env):
    graphic = {"doc_id": "doc-a", "page": 2, "asset_id": "p002-g01",
               "caption": "Map", "long_description": "Scope text"}
    ras = env.tmp / "ras" / "doc-a"
    ras.mkdir(parents=True)
    (ras / "p002-g01.webp").write_bytes(b"RIFFfakewebp")
    records, errors = env.run(
        detect={"doc-a": {"rasterise_pages": [2], "publishable": True}},
        rasterised={"doc-a": {"doc_id": "doc-a", "pages": [graphic]}})
    r = records["doc-a"]
    assert r["publishable"] and r["graphic_pages"] == [2]
    un = [e for e in errors if e["error_type"] == "BoundaryUnmatched"
          and e["context"]["page"] == 2]
    assert un and un[0]["context"]["graphic_page"] is True
    assert "BoundaryUnmatched" not in {b["error_type"] for b in r["blocking_errors"]}
    assert (env.step_dir / "bundles/doc-a/assets/p002-g01.webp").read_bytes() == b"RIFFfakewebp"
    assert "2" not in r["recall"]


def test_upstream_failures_isolate_documents(tmp_path):
    e = Env(tmp_path)
    e.add_doc("doc-a")
    e.add_doc("doc-b")
    e.slugs = ["doc-a", "doc-b"]
    records, errors = e.run(structures={"doc-a": TREE})
    assert records["doc-a"]["publishable"]
    b = records["doc-b"]
    assert not b["publishable"] and b["upstream_failed"] and b["sections"] == []
    assert "StructureMissing" in types(errors, "doc-b")
    assert not (e.step_dir / "bundles/doc-b").exists()
    # failed graphic page declared but not rasterised
    records, errors = e.run(detect={"doc-a": {"rasterise_pages": [2], "publishable": True}},
                            structures={"doc-a": TREE, "doc-b": TREE})
    assert "GraphicPagesMissing" in types(errors, "doc-a") and records["doc-b"]["publishable"]


def test_doc_flag_limits_processing_and_keeps_other_records(tmp_path):
    e = Env(tmp_path)
    e.add_doc("doc-a")
    e.add_doc("doc-b", blocks=[b for b in good_blocks() if b["id"] != "c"])
    e.slugs = ["doc-a", "doc-b"]
    first, errors = e.run()
    assert first["doc-a"]["publishable"] and not first["doc-b"]["publishable"]
    before_a = json.dumps(first["doc-a"], sort_keys=True)
    bundle_a = (e.step_dir / "bundles/doc-a/sections/annex/overview.html").read_bytes()
    # fix doc-b only
    e.blocks["doc-b"]["blocks"] = good_blocks()
    second, errors = e.run(doc="doc-b", force=False)
    assert second["doc-b"]["publishable"]
    assert json.dumps(second["doc-a"], sort_keys=True) == before_a
    assert (e.step_dir / "bundles/doc-a/sections/annex/overview.html").read_bytes() == bundle_a
    assert not [x for x in errors if x["error_type"] == "TextLoss"]
    # the other doc's errors survive a scoped run
    e.blocks["doc-b"]["blocks"] = [b for b in good_blocks() if b["id"] != "c"]
    e.blocks["doc-a"]["blocks"] = [b for b in good_blocks() if b["id"] != "d"]
    third, errors = e.run(doc="doc-b", force=False)
    assert not third["doc-b"]["publishable"] and third["doc-a"]["publishable"]
    assert [x["context"]["doc_slug"] for x in errors if x["error_type"] == "TextLoss"] == ["doc-b"]


def test_deterministic_output(tmp_path):
    def snapshot(base):
        e = Env(base)
        e.add_doc("doc-a", blocks=[b for b in good_blocks() if b["id"] != "c"])
        e.run(override={"doc-a": {"accepted_text_loss": [{"page": 2, "reason": "r"}]}})
        out = {str(p.relative_to(e.step_dir)): p.read_bytes()
               for p in sorted(e.step_dir.rglob("*")) if p.is_file()
               and p.name not in ("errors.json", "pipeline-status.json")}
        return out
    a = snapshot(tmp_path / "one")
    (tmp_path / "two").mkdir()
    b = snapshot(tmp_path / "two")
    assert a == b and "output.json" in a and any(k.endswith(".html") for k in a)


def test_force_ocr_document_publishes_where_the_text_layer_is_garbled(tmp_path):
    """A document whose converter OCRs every page: the published text is the
    recogniser's, so it cannot match an obfuscated text layer. The declaration on
    the document replaces per-page ocr_pages, and recall is not applied."""
    e = Env(tmp_path)
    garbled = {1: ["/DFN RI ZHHNHQG HYHQLQJ"], 2: ["ZLWK WKH H[LVWLQJ QHWZRUN"],
               3: ["WUDQVSRUW VHUYLFHV"]}
    e.add_doc("doc-a", text=garbled)
    r, errors = e.run(force_ocr={"doc-a": True})
    assert r["doc-a"]["publishable"] and r["doc-a"]["blocking_errors"] == []
    assert types(errors) == []
    assert r["doc-a"]["ocr_pages"] == [1, 2, 3]


def test_without_force_ocr_the_same_pages_are_text_loss(tmp_path):
    e = Env(tmp_path)
    garbled = {1: ["/DFN RI ZHHNHQG HYHQLQJ"], 2: ["ZLWK WKH H[LVWLQJ QHWZRUN"],
               3: ["WUDQVSRUW VHUYLFHV"]}
    e.add_doc("doc-a", text=garbled)
    r, _ = e.run()
    assert not r["doc-a"]["publishable"]
    assert {b["error_type"] for b in r["doc-a"]["blocking_errors"]} == {"TextLoss"}


# --- heading-only sections -------------------------------------------------

def _without(*ids):
    return [b for b in good_blocks() if b["id"] not in ids]


def test_heading_only_section_is_written_with_its_heading(tmp_path):
    e = Env(tmp_path)
    blocks = _without("c")
    next(b for b in blocks if b["id"] == "h2")["level"] = 2
    e.add_doc("doc-a", blocks=blocks, text={**TEXT, 2: ["Scope"]})
    records, errors = e.run()
    section = {s["key"]: s for s in records["doc-a"]["sections"]}["1-introduction/1-1-scope"]
    assert section["word_count"] == 1 and section["source_pages"] == [2]
    html = (e.step_dir / "bundles/doc-a" / section["file"]).read_text()
    assert html == '<h2 data-page="2">Scope</h2>\n'
    assert "HeadingOnlySection" in types(errors) and "EmptySection" not in types(errors)
    assert records["doc-a"]["publishable"]


def test_empty_section_without_a_matched_heading_is_not_written(tmp_path):
    e = Env(tmp_path)
    e.add_doc("doc-a", blocks=_without("h2", "c"))
    records, errors = e.run()
    assert "1-introduction/1-1-scope" not in [s["key"] for s in records["doc-a"]["sections"]]
    assert "EmptySection" in types(errors) and "HeadingOnlySection" not in types(errors)


def test_written_heading_counts_once_in_the_recall_guard(tmp_path):
    # The text layer prints the heading's words twice; the converter kept them once.
    words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"
    blocks = _without("c")
    for b in blocks:
        if b["id"] == "h2":
            b["html"] = f"<h2>Scope {words}</h2>"
    tree = json.loads(json.dumps(TREE))
    for node in tree["nodes"]:
        if node["slug"] == "1-1-scope":
            node["title"] = f"Scope {words}"
    e = Env(tmp_path)
    e.add_doc("doc-a", blocks=blocks, text={**TEXT, 2: [f"Scope {words}", f"Scope {words}"]})
    records, _ = e.run(structures={"doc-a": tree})
    assert records["doc-a"]["recall"]["2"] == 0.5


def test_heading_only_section_records_its_ocr_page(tmp_path):
    blocks = _without("c")
    next(b for b in blocks if b["id"] == "h2")["ocr"] = True
    e = Env(tmp_path)
    e.add_doc("doc-a", blocks=blocks, text={**TEXT, 2: ["Scope"]})
    records, _ = e.run()
    section = {s["key"]: s for s in records["doc-a"]["sections"]}["1-introduction/1-1-scope"]
    assert section["ocr_pages"] == [2]


# --- semantic cleanup logging (task 2.1) ---

def test_cleanup_events_logged_and_counted(tmp_path):
    blocks = good_blocks() + [
        blk("e1", 2, 340, "<p></p>"),
        blk("e2", 2, 350, "<p>&lt;sup&gt;149&lt;/sup&gt; note</p>"),
        blk("cap", 2, 360, "<p>Table 4.1 - Actions</p>"),
        blk("tab", 2, 370, "<table><tr><td>cell</td></tr></table>"),
    ]
    e = Env(tmp_path)
    e.add_doc("doc-a", blocks=blocks)
    records, errors = e.run()
    r = records["doc-a"]
    assert r["publishable"]  # cleanup is informational, never blocking
    assert r["html_cleanup"] == {"empty_paragraphs": 1, "empty_tables": 0,
                                  "empty_list_items": 0, "empty_lists": 0,
                                  "empty_figures": 0,
                                  "escaped_markup_repairs": 1, "captions_bound": 1,
                                      **{k: 0 for k in (
                                          "inline_merges", "empty_table_rows", "cell_spans_trimmed",
                                          "footnote_markers_restored", "footnote_markers_skipped",
                                          "hyphens_restored", "continuation_rows_merged",
                                          "key_ids_normalised", "prose_ids_normalised",
                                          "tables_joined", "footnotes_moved", "headings_renumbered",
                                          "status_glyphs_replaced", "unmapped_status_glyphs",
                                          "kpi_cells_ambiguous")}}
    empty = next(x for x in errors if x["error_type"] == "EmptyArtefactRemoved")
    assert empty["context"]["page"] == 2 and empty["context"]["artefact"] == "paragraph"
    assert empty["context"]["section"] == "1-introduction/1-1-scope"
    assert "EscapedMarkupRepaired" in types(errors) and "CaptionBound" in types(errors)
    html = (e.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()
    assert "<caption>Table 4.1 - Actions</caption>" in html and "<sup>149</sup>" in html
    assert '<p data-page="2"></p>' not in html


# --- image coverage guard (tasks 3.1/3.2) ---

PHOTO = {2: [{"xref": 5, "bbox": [50, 100, 500, 400], "width": 800, "height": 400}]}


def test_image_loss_on_unaccounted_photo_page(tmp_path):
    e = Env(tmp_path)
    e.add_doc("doc-a", page_images=PHOTO)
    records, errors = e.run()
    r = records["doc-a"]
    assert not r["publishable"]
    assert {"error_type": "ImageLoss", "page": 2} in r["blocking_errors"]
    loss = next(x for x in errors if x["error_type"] == "ImageLoss")
    assert loss["context"]["page"] == 2 and loss["context"]["xrefs"][0]["xref"] == 5


def test_accepted_image_loss_published_in_coverage(tmp_path):
    e = Env(tmp_path)
    e.add_doc("doc-a", page_images=PHOTO)
    records, errors = e.run(override={"doc-a": {"accepted_image_loss": [
        {"page": 2, "reason": "photo missed by converter; page text complete"}]}})
    r = records["doc-a"]
    assert r["publishable"]
    accepted = r["coverage"]["accepted_image_loss"]
    assert accepted[0]["page"] == 2 and "converter" in accepted[0]["reason"]
    loss = next(x for x in errors if x["error_type"] == "ImageLoss")
    assert loss["context"]["accepted"] is True


def test_stale_accepted_image_loss_logged(tmp_path):
    e = Env(tmp_path)
    e.add_doc("doc-a")
    records, errors = e.run(override={"doc-a": {"accepted_image_loss": [
        {"page": 2, "reason": "nothing lost here"}]}})
    assert records["doc-a"]["publishable"]
    assert "StaleAcceptedImageLoss" in types(errors)


# --- recall-neutral guard (task 8.1) ---

def test_repair_that_deletes_a_word_blocks_with_before_and_after(env, monkeypatch):
    real = P.render_section

    def lossy(blocks, **kw):
        html = real(blocks, **kw)
        repair = kw.get("repair")
        if repair is not None and repair.on("inline_merge"):
            html = html.replace("county ", "")
        return html

    monkeypatch.setattr(P, "render_section", lossy)
    records, errors = env.run()
    (err,) = [e for e in errors if e["error_type"] == "RepairLowersRecall"]
    assert err["context"]["page"] == 2
    assert err["context"]["recall_after"] < err["context"]["recall_before"]
    assert "inline_merge" in err["context"]["repairs"]
    assert not records["doc-a"]["publishable"]


def test_neutral_repairs_log_no_recall_error(env):
    records, errors = env.run()
    assert "RepairLowersRecall" not in types(errors)
    assert records["doc-a"]["publishable"]


def test_all_flags_off_reproduces_legacy_html(env):
    from steps.assemble_html.repair import ALL_FLAGS
    off = {**CONFIG, "repairs": {f: False for f in ALL_FLAGS}}
    blocks = good_blocks() + [blk("t", 2, 400, "<table><tr><td>a</td><td></td></tr>"
                                  "<tr><td></td><td></td></tr></table>", "Table"),
                              blk("m", 2, 420, "<p><strong>a</strong><strong>b</strong></p>")]
    env.add_doc("doc-a", blocks=blocks)
    env.run(config=off)
    html = (env.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()
    assert "<tr><td>a</td><td></td></tr><tr><td></td><td></td></tr>" in html
    assert "<strong>a</strong><strong>b</strong>" in html
    assert "RepairLowersRecall" not in types(env.errors())


# --- round 2: status glyphs, infographic subset, ambiguous KPI cells (10.2-10.4) ---

def _glyph_env(tmp_path, table_html, para="<p>Delivered ✓ on time</p>"):
    e = Env(tmp_path)
    blocks = good_blocks() + [blk("t", 2, 400, table_html, "Table"), blk("g", 2, 450, para)]
    text = dict(TEXT)
    text[2] = TEXT[2] + ["Status", "Delivered ✓ on time"]
    e.add_doc("doc-a", blocks=blocks, text=text)
    return e


def _scope(e):
    return (e.step_dir / "bundles/doc-a/sections/1-introduction/1-1-scope.html").read_text()


def test_status_glyph_cell_and_inline_glyph_become_text(tmp_path):
    e = _glyph_env(tmp_path, "<table><tr><th>Action</th><th>Status</th></tr>"
                             "<tr><td>A</td><td>✓</td></tr></table>")
    records, errors = _run_with(e, {"doc-a": {"✓": "Delivered"}})
    html = _scope(e)
    assert "<td>[Delivered]</td>" in html and "Delivered [Delivered] on time" in html
    assert "UnmappedStatusGlyph" not in types(errors)


def test_unmapped_status_glyph_is_logged_and_unchanged(tmp_path):
    e = _glyph_env(tmp_path, "<table><tr><th>Action</th><th>Status</th></tr>"
                             "<tr><td>A</td><td>☓</td></tr></table>")
    records, errors = _run_with(e, {"doc-a": {"✓": "Delivered"}})
    assert "<td>☓</td>" in _scope(e)
    assert "UnmappedStatusGlyph" in types(errors)
    assert records["doc-a"]["html_cleanup"]["unmapped_status_glyphs"] == 1


def test_ambiguous_kpi_cell_is_logged_and_unchanged(tmp_path):
    e = _glyph_env(tmp_path, "<table><tr><th>KPI</th><th>Value</th></tr>"
                             "<tr><td>Vehicles</td><td>280,0006</td></tr></table>")
    records, errors = e.run()
    assert "<td>280,0006</td>" in _scope(e)
    assert "KpiCellAmbiguous" in types(errors)
    assert records["doc-a"]["html_cleanup"]["kpi_cells_ambiguous"] == 1


def _run_with(e, glyphs):
    return e.run(status_glyphs=glyphs)


def test_infographic_subset_renders_statement_and_alt(tmp_path):
    e = _alt_env(tmp_path)
    subset = {"doc-a": {"page": 2, "statement": "24 high impact actions", "count": 24}}
    records, errors = e.run(infographic_subset=subset, declared_ocr={"doc-a": [2]})
    html = _scope(e)
    assert "<p data-page=\"2\">24 high impact actions</p>" in html
    assert "24 high impact actions\"" in html.split("<img")[1].split(">")[0]
    assert "TextAlternativeUnmatched" not in types(errors)


def test_infographic_subset_on_page_without_image_is_blocking(tmp_path):
    e = _alt_env(tmp_path, image_pages=())
    subset = {"doc-a": {"page": 2, "statement": "24 high impact actions", "count": 24}}
    records, errors = e.run(infographic_subset=subset, declared_ocr={"doc-a": [2]})
    assert "TextAlternativeUnmatched" in types(errors)
