import re
from pathlib import Path

import pytest
from PIL import Image

from steps.assemble_html.assets import (
    ASSET_ID_PATTERN, asset_src_for, assign_figure_ids, convert_to_webp,
    copy_graphic_assets, substitute_graphic_pages)
from steps.assemble_html.cut import cut_blocks
from steps.assemble_html.sanitise import render_section, sanitise_fragment

TREE = [{"slug": "1-intro", "title": "1 Intro", "number": None, "level": 1, "parent": None,
         "start_page": 3, "start_y": 40}]


def blk(id, page, y, html="<p>x</p>", type="Text", images=(), furniture=False):
    return {"id": id, "page": page, "bbox": [50, y, 500, y + 10], "type": type,
            "html": html, "images": list(images), "ocr": False, "furniture": furniture,
            "level": None}


def graphic(page, **kw):
    return {"doc_id": "d", "page": page, "asset_id": f"p{page:03d}-g01",
            "caption": "Map of sites", "long_description": "Site A\nSite B & C", **kw}


def page3_blocks():
    return [blk("t1", 3, 50, "<p>Label one</p>"), blk("t2", 3, 90, "<p>Label two</p>"),
            blk("t3", 3, 130, "<p>Label three</p>"),
            blk("pic", 3, 170, "", "Picture", ["_page_3_Picture_0.jpeg"]),
            blk("foot", 3, 800, "<p>Page 3</p>", furniture=True)]


def test_graphic_page_becomes_one_figure():
    blocks = substitute_graphic_pages(page3_blocks() + [blk("n", 4, 50, "<p>Next page</p>")],
                                      [graphic(3)])
    html = render_section(blocks, asset_src=asset_src_for({}))
    assert html.count("<figure") == 1
    assert 'src="assets/p003-g01.webp"' in html
    for label in ("Label one", "Label two", "Label three"):
        assert label not in html
    assert "Next page" in html and "Page 3" not in html
    assert '<figure data-page="3"><img src="assets/p003-g01.webp" alt="Map of sites">' in html
    # figcaption is the last child of figure (element-permitted-order).
    assert ("<details><summary>Text on this page</summary><p>Site A</p>"
            "<p>Site B &amp; C</p></details>"
            "<figcaption>Map of sites</figcaption></figure>") in html


def test_details_only_with_long_description_and_text_inside_details():
    rec = graphic(3, long_description="")
    html = render_section(substitute_graphic_pages(page3_blocks(), [rec]),
                          asset_src=asset_src_for({}))
    assert "<details" not in html
    full = render_section(substitute_graphic_pages(page3_blocks(), [graphic(3)]),
                          asset_src=asset_src_for({}))
    outside = re.sub(r"<details>.*</details>", "", full)
    assert "Site A" not in outside and "Site A" in full


def test_furniture_kept_flagged_and_never_rendered():
    blocks = substitute_graphic_pages(page3_blocks(), [graphic(3)])
    foot = [b for b in blocks if b["id"] == "foot"]
    assert foot and foot[0]["furniture"]
    assert len([b for b in blocks if b["type"] == "GraphicPage"]) == 1
    assert [b["id"] for b in blocks if b["page"] == 3 and not b["furniture"]] == ["graphic-p003"]
    assert [b["id"] for b in cut_blocks(blocks, TREE).furniture_by_page[3]] == ["foot"]


def test_page_without_blocks_still_gets_figure_at_top_zero():
    blocks = substitute_graphic_pages([blk("a", 2, 10)], [graphic(3)])
    g = [b for b in blocks if b["type"] == "GraphicPage"][0]
    assert g["bbox"][1] == 0 and g["page"] == 3


def test_synthetic_block_takes_first_block_position():
    blocks = substitute_graphic_pages(
        [blk("late", 3, 300), blk("early", 3, 20), blk("other", 4, 5)], [graphic(3)])
    assert [b for b in blocks if b["type"] == "GraphicPage"][0]["bbox"][1] == 20


def test_graphic_page_starting_a_section_lands_in_it():
    # Page 3 opens section 1-intro with its heading at y=40 inside the raster.
    blocks = [blk("pre", 2, 100, "<p>Preface</p>"),
              blk("h", 3, 40, "<h2>1 Intro</h2>", "SectionHeader")] + page3_blocks()[:3] + [
        blk("after", 4, 50, "<p>After</p>")]
    r = cut_blocks(substitute_graphic_pages(blocks, [graphic(3)]), TREE)
    assert [b["id"] for b in r.sections["front-matter/front-matter"]] == ["pre"]
    assert [b["id"] for b in r.sections["1-intro/overview"]] == ["graphic-p003", "after"]
    assert [e["error_type"] for e in r.errors] == ["BoundaryUnmatched"]  # heading is in the raster


def test_other_headings_unaffected_by_substitution():
    blocks = [blk("h", 3, 40, "<h2>1 Intro</h2>", "SectionHeader"), blk("b", 3, 80),
              blk("g", 4, 50, "<p>raster</p>")]
    r = cut_blocks(substitute_graphic_pages(blocks, [graphic(4)]), TREE)
    assert not r.errors
    assert [b["id"] for b in r.sections["1-intro/overview"]] == ["b", "graphic-p004"]


def test_graphic_figure_survives_sanitise_idempotently():
    html = render_section(substitute_graphic_pages(page3_blocks(), [graphic(3)]),
                          asset_src=asset_src_for({}))
    inner = re.sub(r' data-page="3"', "", html, count=1)
    once = sanitise_fragment(html)
    assert once.count("<details>") == 1 and "<figcaption>" in once and 'src="assets/p003-g01.webp"' in once
    assert sanitise_fragment(once) == once
    assert "<figure>" in sanitise_fragment(inner)


def test_accepts_document_records():
    rec = {"doc_id": "d", "pages": [graphic(3), graphic(4)]}
    out = substitute_graphic_pages([blk("a", 3, 10)], [rec])
    assert [b["asset_id"] for b in out if b["type"] == "GraphicPage"] == ["p003-g01", "p004-g01"]


def test_figure_ids_across_pages_and_render():
    blocks = [blk("p4", 4, 20, "", "Picture", ["a.jpeg"]),
              blk("b", 3, 200, "<p>cap</p>", "Text", ["z.jpeg"]),
              blk("a", 3, 50, "", "Picture", ["x.jpeg", "y.jpeg"]),
              blk("fur", 3, 10, "", "Picture", ["logo.jpeg"], furniture=True)]
    ids = assign_figure_ids(blocks)
    assert ids == {("a", "x.jpeg"): "p003-f01", ("a", "y.jpeg"): "p003-f02",
                   ("b", "z.jpeg"): "p003-f03", ("p4", "a.jpeg"): "p004-f01"}
    html = render_section([blocks[2]], asset_src=asset_src_for(ids))
    assert 'src="assets/p003-f01.webp"' in html and 'src="assets/p003-f02.webp"' in html
    assert asset_src_for(ids)(blocks[0], "nope.jpeg") is None


def test_ids_two_pages_exact():
    blocks = [blk("a", 3, 50, "", "Picture", ["x.jpeg", "y.jpeg"]),
              blk("b", 4, 50, "", "Picture", ["z.jpeg"])]
    assert sorted(assign_figure_ids(blocks).values()) == ["p003-f01", "p003-f02", "p004-f01"]


def test_four_digit_pages_match_pattern():
    ids = assign_figure_ids([blk("a", 1204, 5, "", "Picture", ["x.jpeg"]),
                             blk("b", 7, 5, "", "Picture", ["y.jpeg"])])
    assert sorted(ids.values()) == ["p007-f01", "p1204-f01"]
    for v in [*ids.values(), "p003-g01", "p1204-g01", "p003-t01"]:
        assert re.match(ASSET_ID_PATTERN, v)


@pytest.fixture
def jpeg(tmp_path):
    path = tmp_path / "in.jpeg"
    Image.effect_noise((64, 48), 40).convert("RGB").save(path, format="JPEG")
    return path


def test_webp_conversion_is_deterministic(jpeg, tmp_path):
    size = convert_to_webp(jpeg, tmp_path / "o" / "a.webp")
    convert_to_webp(jpeg, tmp_path / "b.webp")
    a, b = (tmp_path / "o" / "a.webp").read_bytes(), (tmp_path / "b.webp").read_bytes()
    assert a == b and a[:4] == b"RIFF" and a[8:12] == b"WEBP"
    assert size == (64, 48)


def test_webp_drops_metadata_and_handles_palette(tmp_path):
    src = tmp_path / "p.png"
    Image.new("P", (8, 8)).save(src)
    assert convert_to_webp(src, tmp_path / "p.webp") == (8, 8)
    with Image.open(tmp_path / "p.webp") as im:
        assert not im.info.get("exif") and not im.info.get("icc_profile")


def test_copy_graphic_assets_is_byte_copy(tmp_path):
    src = tmp_path / "assets" / "d"
    src.mkdir(parents=True)
    (src / "p003-g01.webp").write_bytes(b"RIFFxxxxWEBPdata")
    done = copy_graphic_assets([{"doc_id": "d", "pages": [graphic(3)]}], tmp_path / "assets",
                               tmp_path / "bundle" / "assets")
    assert done == ["p003-g01"]
    assert (tmp_path / "bundle/assets/p003-g01.webp").read_bytes() == b"RIFFxxxxWEBPdata"
