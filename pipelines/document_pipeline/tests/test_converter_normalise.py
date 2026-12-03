"""Offline tests of the Marker and Docling normalisers (stdlib-only modules).

Fixtures are trimmed from the bake-off's cached outputs for the CAP 2025 Q4 progress
report (pages 4, 5, 6, 9; base64 images and PNGs replaced by tiny valid ones).
marker and docling are never imported here.
"""

import base64
import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

CONVERTERS = Path(__file__).resolve().parents[1] / "converters"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "converters"
sys.path.insert(0, str(CONVERTERS))
common = importlib.import_module("common")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"converter_normalise_{name}", CONVERTERS / name / "normalise.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


marker_n = _load("marker")
docling_n = _load("docling")

BLOCK_KEYS = ["id", "page", "bbox", "type", "html", "images", "ocr", "furniture", "level"]


def test_converters_not_imported():
    assert "marker" not in sys.modules
    assert "docling" not in sys.modules
    assert "torch" not in sys.modules


# ---------------------------------------------------------------- Marker

@pytest.fixture(scope="module")
def marker_fixture():
    return json.loads((FIXTURES / "marker_cap_q4.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def marker(marker_fixture):
    return marker_n.normalise(marker_fixture["document"], marker_fixture["metadata"])


def test_marker_fixture_size():
    assert (FIXTURES / "marker_cap_q4.json").stat().st_size < 300_000


def test_marker_pages_are_one_based_from_ids(marker):
    result, _ = marker
    # fixture keeps Marker pages 3, 4, 5, 8 (zero-based) -> PDF pages 4, 5, 6, 9
    assert [p["page"] for p in result["pages"]] == [4, 5, 6, 9]
    assert result["page_count"] == 4
    assert {b["page"] for b in result["blocks"]} == {4, 5, 6, 9}
    for block in result["blocks"]:
        m = re.match(r"/page/(\d+)/", block["id"])
        assert m
        n = int(m.group(1))
        assert block["page"] == n + 1
        assert list(block) == BLOCK_KEYS


def test_marker_block_count_and_no_double_counting(marker, marker_fixture):
    result, _ = marker
    top = sum(len(p["children"]) for p in marker_fixture["document"]["children"])
    assert len(result["blocks"]) == top == 42
    ids = [b["id"] for b in result["blocks"]]
    assert len(set(ids)) == len(ids)
    # children folded into their group, never emitted on their own
    assert not any(b["type"] in ("ListItem", "Caption", "TableCell") for b in result["blocks"])
    assert any(b["type"] == "ListGroup" for b in result["blocks"])


def test_marker_content_refs_resolved(marker):
    result, _ = marker
    for block in result["blocks"]:
        assert "content-ref" not in block["html"], block["id"]
    group = next(b for b in result["blocks"] if b["type"] == "ListGroup")
    assert group["html"].startswith("<ul>")
    assert "<li" in group["html"] and "<p block-type='ListGroup'>" not in group["html"]
    table_group = next(b for b in result["blocks"] if b["type"] == "TableGroup")
    assert "<table>" in table_group["html"]
    assert "Delivery by Department" in table_group["html"]  # caption child resolved


def test_marker_table_is_self_contained(marker):
    result, _ = marker
    table = next(b for b in result["blocks"] if b["type"] == "Table")
    assert table["html"].startswith("<table>") and table["html"].endswith("</table>")


def test_marker_unresolvable_ref_is_dropped(marker_fixture):
    doc = copy.deepcopy(marker_fixture["document"])
    table = next(
        c for p in doc["children"] for c in p["children"] if c["block_type"] == "Table"
    )
    table["html"] = "<content-ref src='/page/9/Reference/9'></content-ref>" + table["html"]
    result, _ = marker_n.normalise(doc, marker_fixture["metadata"])
    out = next(b for b in result["blocks"] if b["id"] == table["id"])
    assert out["html"] == table["html"].split("</content-ref>", 1)[1]


def test_marker_images_written_and_decodable(marker):
    result, images = marker
    with_images = [b for b in result["blocks"] if b["images"]]
    assert {b["type"] for b in with_images} >= {"Figure", "Picture", "FigureGroup"}
    assert len(images) == 8
    for block in with_images:
        for rel in block["images"]:
            assert rel in images
            assert re.fullmatch(r"images/[A-Za-z0-9._-]+\.jpg", rel)
    for data in images.values():
        assert data[:3] == b"\xff\xd8\xff"
    pil = pytest.importorskip("PIL.Image")
    import io

    for data in images.values():
        assert pil.open(io.BytesIO(data)).size == (4, 4)
    # image blocks carry no html of their own
    assert all(b["html"] == "" for b in result["blocks"] if b["type"] in ("Figure", "Picture"))
    # a FigureGroup's html is its resolved caption, its image is the child figure's
    group = next(b for b in result["blocks"] if b["type"] == "FigureGroup")
    assert "Figure 1" in group["html"] and len(group["images"]) == 1


def test_marker_images_are_the_fixture_bytes(marker, marker_fixture):
    _, images = marker
    page = marker_fixture["document"]["children"][2]
    fig = next(c for c in page["children"] if c["block_type"] == "Figure")
    (block_id, b64), = fig["images"].items()
    assert images[f"images/{common.safe_image_name(block_id)}.jpg"] == base64.b64decode(b64)


def test_marker_furniture(marker):
    result, _ = marker
    furniture = [b for b in result["blocks"] if b["furniture"]]
    assert {b["type"] for b in furniture} == {"PageHeader", "PageFooter"}
    assert all(b["html"] == "" and b["images"] == [] for b in furniture)
    assert not any(b["furniture"] for b in result["blocks"] if b["type"] == "Text")
    assert len(furniture) == 4


def test_marker_ocr_from_page_stats(marker, marker_fixture):
    result, _ = marker
    stats = {s["page_id"] + 1: s["text_extraction_method"] for s in marker_fixture["metadata"]["page_stats"]}
    assert set(stats.values()) == {"pdftext", "surya"}
    for page in result["pages"]:
        assert page["ocr"] == (stats[page["page"]] == "surya")
    by_page = {p["page"]: p["ocr"] for p in result["pages"]}
    assert all(b["ocr"] == by_page[b["page"]] for b in result["blocks"])


def test_marker_heading_level(marker):
    result, _ = marker
    headings = {b["id"]: b["level"] for b in result["blocks"] if b["type"] == "SectionHeader"}
    assert headings["/page/4/SectionHeader/0"] == 2
    assert headings["/page/5/SectionHeader/0"] == 1
    assert all(b["level"] is None for b in result["blocks"] if b["type"] != "SectionHeader")


def test_marker_bbox_within_page(marker):
    result, _ = marker
    sizes = {p["page"]: (p["width"], p["height"]) for p in result["pages"]}
    for block in result["blocks"]:
        w, h = sizes[block["page"]]
        x0, y0, x1, y1 = block["bbox"]
        assert 0 <= x0 <= x1 <= w and 0 <= y0 <= y1 <= h, block["id"]


def test_marker_rescales_to_exact_page_size(marker_fixture):
    exact = [(595.28, 841.89)] * 9
    result, _ = marker_n.normalise(marker_fixture["document"], marker_fixture["metadata"], exact)
    assert result["pages"][0]["width"] == 595.28 and result["pages"][0]["height"] == 841.89
    heading = next(b for b in result["blocks"] if b["id"] == "/page/4/SectionHeader/0")
    sx, sy = 595.28 / 596.0, 841.89 / 842.0
    assert heading["bbox"] == [
        round(76.828125 * sx, 2), round(62.9033203125 * sy, 2),
        round(190.23199462890625 * sx, 2), round(81.39501953125 * sy, 2),
    ]  # fmt: skip


def test_marker_deterministic(marker_fixture):
    a = marker_n.normalise(copy.deepcopy(marker_fixture["document"]), marker_fixture["metadata"])
    b = marker_n.normalise(copy.deepcopy(marker_fixture["document"]), marker_fixture["metadata"])
    assert json.dumps(a[0]) == json.dumps(b[0])
    assert a[1] == b[1]


@pytest.mark.parametrize("damage", ["no-bbox", "bad-bbox", "no-id", "wrong-page", "no-page-bbox"])
def test_marker_unpositioned(marker_fixture, damage):
    doc = copy.deepcopy(marker_fixture["document"])
    block = doc["children"][1]["children"][0]
    if damage == "no-bbox":
        del block["bbox"]
    elif damage == "bad-bbox":
        block["bbox"] = [1, 2, 3]
    elif damage == "no-id":
        del block["id"]
    elif damage == "wrong-page":
        block["id"] = "/page/77/Text/1"
    else:
        del doc["children"][1]["bbox"]
    with pytest.raises(common.Unpositioned):
        marker_n.normalise(doc, marker_fixture["metadata"])


def test_marker_missing_page_stats_is_an_error_not_a_guess(marker_fixture):
    with pytest.raises(ValueError, match="page_stats"):
        marker_n.normalise(marker_fixture["document"], {"page_stats": []})


def test_write_blocks_marker(tmp_path, marker):
    result, images = marker
    common.write_blocks(tmp_path, "marker", "1.10.2", "abc", result, images)
    doc = json.loads((tmp_path / "blocks.json").read_text(encoding="utf-8"))
    assert list(doc) == [
        "converter", "converter_version", "config_sha256", "page_count", "pages", "blocks",
    ]  # fmt: skip
    assert doc["converter"] == "marker" and doc["converter_version"] == "1.10.2"
    assert sorted(p.name for p in (tmp_path / "images").iterdir()) == sorted(
        r.split("/", 1)[1] for r in images
    )
    assert not (tmp_path / "blocks.json.tmp").exists()
    first = (tmp_path / "blocks.json").read_bytes()
    out2 = tmp_path / "again"
    out2.mkdir()
    common.write_blocks(out2, "marker", "1.10.2", "abc", result, images)
    assert (out2 / "blocks.json").read_bytes() == first


# ---------------------------------------------------------------- Docling

DOCLING_DIR = FIXTURES / "docling_cap_q4"


def _read(uri: str) -> bytes:
    return (DOCLING_DIR / uri).read_bytes()


@pytest.fixture(scope="module")
def docling_fixture():
    return json.loads((DOCLING_DIR / "docling.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def docling(docling_fixture):
    return docling_n.normalise(docling_fixture, _read)


def test_docling_fixture_size():
    total = sum(p.stat().st_size for p in DOCLING_DIR.rglob("*") if p.is_file())
    assert total < 300_000


def test_docling_pages_and_schema(docling):
    result, _ = docling
    assert [p["page"] for p in result["pages"]] == [4, 5, 6, 9]
    assert result["page_count"] == 4
    assert all(p["ocr"] is False for p in result["pages"])  # unknown without worker input
    for block in result["blocks"]:
        assert list(block) == BLOCK_KEYS
        assert block["page"] in (4, 5, 6, 9)


def test_docling_y_flip_on_known_heading(docling, docling_fixture):
    result, _ = docling
    heading = next(b for b in result["blocks"] if b["type"] == "section_header" and b["page"] == 5)
    assert "2 Agriculture" in heading["html"]
    raw = next(
        t for t in docling_fixture["texts"] if t["label"] == "section_header" and t["prov"][0]["page_no"] == 5
    )["prov"][0]["bbox"]
    assert raw["coord_origin"] == "BOTTOMLEFT" and raw["t"] > 700  # heading is at the page top
    height = docling_fixture["pages"]["5"]["size"]["height"]
    x0, y0, x1, y1 = heading["bbox"]
    assert y0 == pytest.approx(height - raw["t"], abs=0.01)
    assert y1 == pytest.approx(height - raw["b"], abs=0.01)
    assert y0 < y1 and x0 == pytest.approx(raw["l"], abs=0.01)
    # cross-check against Marker's box for the same heading (top-left origin, points)
    assert (x0, y0, x1, y1) == pytest.approx((76.83, 62.90, 190.23, 81.40), abs=4)


def test_docling_bbox_within_page(docling):
    result, _ = docling
    sizes = {p["page"]: (p["width"], p["height"]) for p in result["pages"]}
    for block in result["blocks"]:
        w, h = sizes[block["page"]]
        x0, y0, x1, y1 = block["bbox"]
        assert -0.01 <= x0 <= x1 <= w + 0.01 and -0.01 <= y0 <= y1 <= h + 0.01, block["id"]


def test_docling_heading_levels_and_html(docling):
    result, _ = docling
    heading = next(b for b in result["blocks"] if b["type"] == "section_header")
    assert heading["level"] == 2 and heading["html"].startswith("<h2>")
    assert all(b["level"] is None for b in result["blocks"] if b["type"] == "text")


def test_docling_tables_built_from_cells(docling, docling_fixture):
    result, _ = docling
    tables = [b for b in result["blocks"] if b["type"] == "table"]
    assert len(tables) == 3
    first = tables[0]["html"]
    assert "<table><tbody><tr><th>Department</th>" in first
    cells = docling_fixture["tables"][0]["data"]["table_cells"]
    assert first.count("<tr>") == docling_fixture["tables"][0]["data"]["num_rows"]
    assert all(c["text"] in first for c in cells if c["text"])


def test_docling_lists_one_block_per_group(docling, docling_fixture):
    result, _ = docling
    lists = [b for b in result["blocks"] if b["type"] == "list"]
    assert lists and all(b["html"].startswith(("<ul>", "<ol>")) for b in lists)
    body_groups = {
        c["$ref"] for c in docling_fixture["body"]["children"] if c["$ref"].startswith("#/groups/")
    }
    assert {b["id"] for b in lists} == body_groups
    # list items are folded into the group, never emitted separately
    assert not any(b["type"] == "list_item" for b in result["blocks"])


def test_docling_pictures_images(docling):
    result, images = docling
    pictures = [b for b in result["blocks"] if b["type"] == "picture"]
    assert pictures
    with_image = [b for b in pictures if b["images"]]
    assert len(with_image) == len(images) > 0
    for data in images.values():
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
    for block in with_image:
        assert all(r in images and r.endswith(".png") for r in block["images"])
    pil = pytest.importorskip("PIL.Image")
    import io

    assert all(pil.open(io.BytesIO(d)).size == (4, 4) for d in images.values())
    # captions fold into the picture's html
    assert any("Figure 1" in b["html"] for b in pictures)


def test_docling_no_double_counting(docling, docling_fixture):
    result, _ = docling
    ids = [b["id"] for b in result["blocks"]]
    assert len(set(ids)) == len(ids)
    body_texts = [
        c for c in docling_fixture["body"]["children"] if c["$ref"].startswith("#/texts/")
    ]
    top = [b for b in result["blocks"] if b["id"].startswith("#/texts/")]
    assert len(top) == len(body_texts)
    # text inside pictures (parent is a picture) is not emitted
    inside = {
        t["self_ref"] for t in docling_fixture["texts"] if t["parent"]["$ref"].startswith("#/pictures/")
    }
    assert inside and not inside & set(ids)


def test_docling_furniture(docling):
    result, _ = docling
    furniture = [b for b in result["blocks"] if b["furniture"]]
    assert furniture and {b["type"] for b in furniture} <= {"page_header", "page_footer"}
    assert all(b["html"] == "" for b in furniture)


def test_docling_ocr_pages_passed_by_worker(docling_fixture):
    result, _ = docling_n.normalise(docling_fixture, _read, ocr_pages=[5])
    assert {p["page"]: p["ocr"] for p in result["pages"]} == {4: False, 5: True, 6: False, 9: False}
    assert all(b["ocr"] == (b["page"] == 5) for b in result["blocks"])


def test_docling_topleft_origin_is_not_flipped(docling_fixture):
    doc = copy.deepcopy(docling_fixture)
    for item in doc["texts"]:
        for prov in item["prov"]:
            prov["bbox"]["coord_origin"] = "TOPLEFT"
    result, _ = docling_n.normalise(doc, _read)
    heading = next(b for b in result["blocks"] if b["type"] == "section_header")
    raw = next(t for t in doc["texts"] if t["label"] == "section_header")["prov"][0]["bbox"]
    assert heading["bbox"][1] == pytest.approx(min(raw["t"], raw["b"]), abs=0.01)


@pytest.mark.parametrize("damage", ["no-prov", "no-bbox", "no-page-size"])
def test_docling_unpositioned(docling_fixture, damage):
    doc = copy.deepcopy(docling_fixture)
    item = next(t for t in doc["texts"] if t["label"] == "section_header")
    if damage == "no-prov":
        item["prov"] = []
    elif damage == "no-bbox":
        del item["prov"][0]["bbox"]
    else:
        del doc["pages"][str(item["prov"][0]["page_no"])]
    with pytest.raises(common.Unpositioned):
        docling_n.normalise(doc, _read)


def test_docling_deterministic(docling_fixture):
    a = docling_n.normalise(copy.deepcopy(docling_fixture), _read)
    b = docling_n.normalise(copy.deepcopy(docling_fixture), _read)
    assert json.dumps(a[0]) == json.dumps(b[0]) and a[1] == b[1]


def test_still_no_converter_imports():
    test_converters_not_imported()


# ---------------------------------------------------------------- shared

def test_model_cache_env_under_store(tmp_path):
    env = common.model_cache_env(tmp_path)
    assert set(env) == {"HF_HOME", "TORCH_HOME", "MODEL_CACHE_DIR", "DOCLING_ARTIFACTS_PATH"}
    assert all(Path(v).is_relative_to(tmp_path / "models") for v in env.values())


def test_set_model_cache_env(tmp_path, monkeypatch):
    for key in common.model_cache_env(tmp_path):
        monkeypatch.delenv(key, raising=False)
    common.set_model_cache_env(tmp_path)
    import os

    assert os.environ["MODEL_CACHE_DIR"] == str(tmp_path / "models" / "datalab")
    assert (tmp_path / "models" / "docling").is_dir()
    for key in common.model_cache_env(tmp_path):
        monkeypatch.delenv(key, raising=False)


def test_image_ext_and_safe_name():
    assert common.image_ext(b"\xff\xd8\xff\xe0") == "jpg"
    assert common.image_ext(b"\x89PNG\r\n\x1a\n....") == "png"
    with pytest.raises(ValueError):
        common.image_ext(b"nope")
    assert common.safe_image_name("/page/5/Figure/1") == "page_5_Figure_1"
    assert common.safe_image_name("#/pictures/3") == "pictures_3"
