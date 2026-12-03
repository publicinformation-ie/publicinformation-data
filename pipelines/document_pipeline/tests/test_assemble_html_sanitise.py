import re

import pytest

from steps.assemble_html.sanitise import render_section, sanitise_fragment


def blk(id, page, html, *, type="Text", level=None, ocr=False, images=(), furniture=False):
    return {"id": id, "page": page, "bbox": [0, 0, 1, 1], "type": type, "html": html,
            "images": list(images), "ocr": ocr, "furniture": furniture, "level": level}


def stub(block, path):
    return f"assets/{block['id']}.webp"


def render(blocks):
    return render_section(blocks, asset_src=stub)


def test_script_removed_without_text_leak():
    out = sanitise_fragment("<p>a<script>alert('boom')</script>b</p>")
    assert out == "<p>ab</p>" and "boom" not in out


def test_style_element_removed_without_leak():
    assert sanitise_fragment("<style>p{x:y}</style><p>t</p>") == "<p>t</p>"


def test_style_and_class_attrs_removed_text_kept():
    out = sanitise_fragment('<p style="color:red" class="has-continuation" block-type="Text">hi</p>')
    assert out == "<p>hi</p>"


def test_link_unwrapped_and_other_tags():
    out = sanitise_fragment('<p><a href="http://x.test">link</a> <span>s</span><content-ref src="x">c</content-ref></p>')
    assert out == "<p>link sc</p>"
    assert "href" not in out and "rel=" not in out


def test_data_uri_img_removed_entirely():
    out = sanitise_fragment('<p>x<img src="data:image/png;base64,AAAA" alt="a"></p>')
    assert out == "<p>x</p>"


@pytest.mark.parametrize("src", ["http://e.test/a.png", "//e.test/a.png", "/abs.png",
                                 "javascript:alert(1)", ""])
def test_non_relative_img_dropped(src):
    assert "img" not in sanitise_fragment(f'<p><img src="{src}"></p>')


def test_relative_img_kept():
    assert sanitise_fragment('<figure><img src="assets/a.webp" alt="A"></figure>') == \
        '<figure><img src="assets/a.webp" alt="A"></figure>'


def test_colspan_survives():
    html = '<table><tr><td colspan="2" style="x" class="c">a</td><td rowspan="x">b</td></tr></table>'
    out = sanitise_fragment(html)
    assert '<td colspan="2">a</td>' in out and "<td>b</td>" in out


def test_b_i_mapped_to_strong_em():
    assert sanitise_fragment("<p><b>x</b> <i>y</i></p>") == "<p><strong>x</strong> <em>y</em></p>"


def test_comment_stripped():
    assert sanitise_fragment("<p>a<!-- secret -->b</p>") == "<p>ab</p>"


def test_data_ocr_only_true():
    out = sanitise_fragment('<p data-ocr="yes" data-page="3x">a</p><p data-ocr="true" data-page="3">b</p>')
    assert out == '<p>a</p><p data-page="3" data-ocr="true">b</p>'


@pytest.mark.parametrize("html", [
    "<p><b>x</b><script>q</script><a href='u'>l</a></p><h1>T</h1><table><tr><td colspan=2>c</td></tr></table>",
    "bare <i>text</i>", "<ul><li>a</li></ul>"])
def test_idempotent(html):
    once = sanitise_fragment(html)
    assert sanitise_fragment(once) == once


def test_levels_1_and_4_map_to_h2_h3():
    out = render([blk("a", 1, "<h1>One</h1>", type="SectionHeader", level=1),
                  blk("b", 1, "<h4>Four</h4>", type="SectionHeader", level=4)])
    assert out == '<h2 data-page="1">One</h2>\n<h3 data-page="1">Four</h3>'


def test_level_7_with_three_shallower_is_h4():
    bs = [blk(str(lv), 1, f"<h2>L{lv}</h2>", type="SectionHeader", level=lv) for lv in (1, 2, 3, 7)]
    tags = re.findall(r"<(h\d)", render(bs))
    assert tags == ["h2", "h3", "h4", "h4"]


def test_heading_level_none_uses_deepest_or_h4():
    bs = [blk("a", 1, "<h1>A</h1>", type="SectionHeader", level=2),
          blk("b", 1, "<h1>B</h1>", type="SectionHeader", level=5),
          blk("c", 1, "C", type="SectionHeader")]
    assert re.findall(r"<(h\d)", render(bs)) == ["h2", "h3", "h3"]
    assert render([blk("c", 1, "C", type="SectionHeader")]) == '<h4 data-page="1">C</h4>'


def test_data_page_on_every_top_level_element():
    out = render([blk("a", 94, "<p>one</p><ul><li>x</li></ul>bare"),
                  blk("b", 95, "<table><tr><td>c</td></tr></table>")])
    tops = re.findall(r"^<(\w+)([^>]*)>", out, flags=re.M)
    assert [t for t, _ in tops] == ["p", "ul", "p", "table"]
    assert [re.search(r'data-page="(\d+)"', a).group(1) for _, a in tops] == ["94", "94", "94", "95"]
    assert "<p data-page=\"94\">bare</p>" in out
    assert "data-ocr" not in out


def test_data_ocr_only_for_ocr_blocks():
    out = render([blk("a", 2, "<p>x</p>", ocr=True), blk("b", 2, "<p>y</p>")])
    assert out == '<p data-page="2" data-ocr="true">x</p>\n<p data-page="2">y</p>'


def test_converter_supplied_attrs_cannot_override():
    out = render([blk("a", 2, '<p data-page="99" data-ocr="true">x</p>')])
    assert out == '<p data-page="2">x</p>'


def test_image_block_uses_asset_hook_and_figure():
    out = render([blk("p1", 7, "", type="Figure", images=["raw/p1.jpeg"], ocr=True)])
    assert out == '<figure data-page="7" data-ocr="true"><img src="assets/p1.webp" alt=""></figure>'


def test_image_hook_none_skips_and_unsafe_src_rejected():
    assert render_section([blk("p1", 1, "", images=["x"])], asset_src=lambda b, p: None) == ""
    assert render_section([blk("p1", 1, "", images=["x"])], asset_src=lambda b, p: "http://e/x") == ""


def test_inline_images_in_text_blocks_dropped():
    assert render([blk("a", 1, '<p>t<img src="assets/x.webp"></p>')]) == '<p data-page="1">t</p>'


def test_heading_in_body_block_demoted_and_furniture_skipped():
    out = render([blk("a", 1, "<h3>Sub</h3><p>t</p>"),
                  blk("f", 1, "<p>page 1</p>", type="PageFooter", furniture=True)])
    assert out == '<p data-page="1"><strong>Sub</strong></p>\n<p data-page="1">t</p>'


def test_render_idempotent_through_sanitise():
    out = render([blk("a", 3, "<p><b>x</b></p><table><tr><td colspan=2>c</td></tr></table>")])
    assert sanitise_fragment(out) == out.replace("\n", "")
