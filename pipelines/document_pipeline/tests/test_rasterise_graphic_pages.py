import hashlib
import io
import json
from pathlib import Path

import pymupdf
from PIL import Image

from lib.file_utils import IncrementalWriter
from steps.rasterise_graphic_pages.process import (
    DPI,
    asset_id,
    long_description,
    page_caption,
    process,
    render_page,
)

FIXTURE = Path(__file__).parent / "fixtures" / "rasterise_graphic_pages" / "cycle-plan-p3.pdf"
LABELS = ["Navan", "Gormanston", "Stamullen", "Kentstown"]


def run(tmp_path, pages, pdf=FIXTURE, doc_id="cycle-plan"):
    step_dir = tmp_path / "step"
    step_dir.mkdir(exist_ok=True)
    writer = IncrementalWriter(step_dir / "output.json", "rasterise_graphic_pages",
                               key_field="doc_id", force=True)
    process([{"doc_id": doc_id, "rasterise_pages": pages}], {doc_id: pdf}, step_dir, writer)
    writer.finalize()
    return step_dir, json.loads((step_dir / "output.json").read_text())["results"]


def test_asset_id_widths():
    assert asset_id(3) == "p003-g01"
    assert asset_id(999) == "p999-g01"
    assert asset_id(1200) == "p1200-g01"


def test_render_is_deterministic():
    with pymupdf.open(FIXTURE) as pdf:
        a, w, h = render_page(pdf[0])
        b, _, _ = render_page(pdf[0])
    assert hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest()
    image = Image.open(io.BytesIO(a))
    assert image.format == "WEBP" and image.mode == "RGB"
    assert image.size == (w, h)
    assert round(1190.24 / 72 * DPI) == w
    assert "exif" not in image.info and "icc_profile" not in image.info


def test_labels_only_in_long_description(tmp_path):
    step_dir, results = run(tmp_path, [1])
    [page] = results[0]["pages"]
    assert page["asset_id"] == "p001-g01"
    for label in LABELS:
        assert label in page["long_description"]
        assert label not in page["caption"]
    assert set(page) == {"doc_id", "page", "asset_id", "asset", "sha256", "width",
                         "height", "caption", "long_description"}
    data = (step_dir / page["asset"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == page["sha256"]


def test_idempotent_across_runs(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    _, first = run(tmp_path / "a", [1])
    _, second = run(tmp_path / "b", [1])
    assert first == second


def test_title_caption_from_largest_type():
    with pymupdf.open(FIXTURE) as pdf:
        caption = page_caption(pdf[0], 3)
    assert caption == ("2022 GREATER DUBLIN AREA CYCLE NETWORK PLAN -"
                       " DUBLIN METROPOLITAN AREA")


def test_caption_fallback_and_empty_text_layer():
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 300, 300), fill=(0, 0.5, 0))
    assert page_caption(page, 7) == "Graphic from page 7"
    assert long_description(page) == ""


def test_same_size_text_has_no_title():
    doc = pymupdf.open()
    page = doc.new_page()
    for i, word in enumerate(["Alpha", "Beta", "Gamma"]):
        page.insert_text((72, 100 + 30 * i), word, fontsize=10)
    assert page_caption(page, 2) == "Graphic from page 2"
    assert long_description(page) == "Alpha\nBeta\nGamma"


def test_only_listed_pages_rendered(tmp_path):
    doc = pymupdf.open()
    for n in range(3):
        doc.new_page().insert_text((72, 100), f"page {n + 1}")
    pdf = tmp_path / "three.pdf"
    doc.save(pdf)
    step_dir, results = run(tmp_path, [3], pdf=pdf)
    assert [p["page"] for p in results[0]["pages"]] == [3]
    assert sorted(f.name for f in (step_dir / "assets" / "cycle-plan").iterdir()) == ["p003-g01.webp"]


def test_missing_pdf_logged(tmp_path):
    step_dir, results = run(tmp_path, [1], pdf=tmp_path / "nope.pdf")
    assert results == []
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["SourcePdfMissing"]


def test_render_failure_logged_and_document_not_recorded(tmp_path):
    step_dir, results = run(tmp_path, [1, 9])
    assert results == []
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["GraphicPageRenderFailed"]
    assert errors[0]["context"]["page"] == 9


def test_no_declared_pages_clears_assets(tmp_path):
    step_dir, _ = run(tmp_path, [1])
    step_dir, results = run(tmp_path, [])
    assert results == [{"doc_id": "cycle-plan", "pages": []}]
    assert list((step_dir / "assets" / "cycle-plan").glob("*.webp")) == []

