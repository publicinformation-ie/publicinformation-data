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


def render_events(blocks):
    events = []
    out = render_section(blocks, asset_src=stub,
                         on_cleanup=lambda k, p, c: events.append((k, p, c)))
    return out, events


# --- 2.1 empty artefacts ---

def test_empty_paragraph_dropped_and_logged():
    out, events = render_events([blk("a", 9, "<p></p><p>real</p>")])
    assert out == '<p data-page="9">real</p>'
    assert events == [("empty_paragraph", 9, 1)]


def test_empty_table_dropped_and_logged_no_image_substituted():
    out, events = render_events([
        blk("a", 9, "<table><tbody><tr><td></td><td> </td></tr></tbody></table>"
                    "<table><tr><td>cell</td></tr></table>")])
    assert out == '<table data-page="9"><tbody><tr><td>cell</td></tr></tbody></table>'
    assert events == [("empty_table", 9, 1)]


def test_nonempty_content_untouched_by_empty_rule():
    out, events = render_events([
        blk("a", 1, "<p><br></p><p>x</p><table><tr><td></td><td>y</td></tr></table>")])
    # <p><br></p> has no text: dropped. The table has cell text: kept whole,
    # including its empty cell.
    assert events == [("empty_paragraph", 1, 1)]
    assert '<td></td><td>y</td>' in out


# --- 2.2 escaped markup repair ---

def test_escaped_sup_repaired():
    out, events = render_events([blk("a", 9, "<p>&lt;sup&gt;149&lt;/sup&gt; describe</p>")])
    assert out == '<p data-page="9"><sup>149</sup> describe</p>'
    assert events == [("escaped_markup_repair", 9, 1)]


@pytest.mark.parametrize("html", [
    "<p>&lt;div&gt;x&lt;/div&gt;</p>",          # not allowed inline markup
    "<p>a &lt; b</p>",                        # legitimate escaped less-than
    "<p>&lt;sup&gt;unclosed</p>",             # no closing pair
    "<p>&lt;span&gt;y&lt;/span&gt;</p>",        # disallowed tag
])
def test_legitimate_escaped_text_preserved(html):
    out, events = render_events([blk("a", 9, html)])
    assert "&lt;" in out and ("<sup>" not in out and "<span>" not in out
                              and "<em>" not in out)
    assert not [e for e in events if e[0] == "escaped_markup_repair"]


def test_nested_escaped_only_inner_pair_repaired():
    out, events = render_events([
        blk("a", 9, "<p>&lt;em&gt;&lt;strong&gt;nested&lt;/strong&gt;&lt;/em&gt;</p>")])
    # The <em> pair's content contains markup, so it stays escaped; the inner
    # <strong> pair has tag-free content and is repaired on its own.
    assert out == '<p data-page="9">&lt;em&gt;<strong>nested</strong>&lt;/em&gt;</p>'
    assert events == [("escaped_markup_repair", 9, 1)]
    out2, events2 = render_events([blk("a", 9, out)])
    assert out2 == out and not events2


def test_escaped_repair_idempotent():
    out, _ = render_events([blk("a", 9, "<p>&lt;sub&gt;2&lt;/sub&gt; &lt;em&gt;e&lt;/em&gt;</p>")])
    assert sanitise_fragment(out) == out
    out2, events = render_events([blk("a", 9, out)])
    assert out2 == out and not events


# --- 2.3 caption binding ---

def test_table_caption_binds_same_page():
    out, events = render_events([
        blk("a", 9, "<p>Table 4.1 - Actions</p>"),
        blk("b", 9, "<table><tbody><tr><td>RE/24/1</td></tr></tbody></table>")])
    assert ('<table data-page="9"><caption>Table 4.1 - Actions</caption>'
            '<tbody><tr><td>RE/24/1</td></tr></tbody></table>') in out
    assert events == [("caption_bound", 9, 1)]
    assert sanitise_fragment(out.replace("\n", "")) == out.replace("\n", "")


@pytest.mark.parametrize("blocks", [
    # different page
    [blk("a", 9, "<p>Table 4.1 - Actions</p>"),
     blk("b", 10, "<table><tr><td>x</td></tr></table>")],
    # intervening block
    [blk("a", 9, "<p>Table 4.1 - Actions</p><p>some text</p>"),
     blk("b", 9, "<table><tr><td>x</td></tr></table>")],
    # text that does not start with a table number
    [blk("a", 9, "<p>Actions taken under the plan</p>"),
     blk("b", 9, "<table><tr><td>x</td></tr></table>")],
    # table already has a caption
    [blk("a", 9, "<p>Table 4.1 - Actions</p>"),
     blk("b", 9, "<table><caption>Existing</caption><tr><td>x</td></tr></table>")],
])
def test_caption_not_bound_when_ambiguous(blocks):
    out, events = render_events(blocks)
    assert "<caption>Table" not in out
    assert not [e for e in events if e[0] == "caption_bound"]


# --- follow-up: split escaped markup repair (real converter-cache fixtures) ---

def test_split_escaped_sup_footnote_repaired():
    # national-cycle-network-plan p117 Footnote fixture (verbatim shape from
    # the converter cache): the escaped marker is split across an element
    # boundary, leaving "&lt;sup&gt;9&lt;/sup&gt;" as visible junk text.
    out, events = render_events([blk(
        "a", 117,
        "<p><sup>&amp;</sup>lt;sup&gt;9&lt;/sup&gt; As capture via market research, "
        "see Appendix D</p>", type="Footnote")])
    assert out == ('<p data-page="117"><sup>9</sup> As capture via market '
                   'research, see Appendix D</p>')
    assert events == [("escaped_markup_repair", 117, 1)]
    out2, events2 = render_events([blk("a", 117, out)])
    assert out2 == out and not events2


@pytest.mark.parametrize("tag,content", [("sub", "2"), ("em", "note"), ("strong", "x")])
def test_split_escaped_inline_repaired(tag, content):
    out, events = render_events([blk(
        "a", 9, f"<p>before <{tag}>&amp;</{tag}>lt;{tag}&gt;{content}&lt;/{tag}&gt; after</p>")])
    assert out == f'<p data-page="9">before <{tag}>{content}</{tag}> after</p>'
    assert events == [("escaped_markup_repair", 9, 1)]


def test_split_escaped_in_figure_alt_becomes_plain_text():
    # climate-action-plan-2024 / EMRA class: the escaped marker survives in a
    # figure's alt text. Alt text cannot carry markup, so the marker is
    # unwrapped to its plain content (the superscript number).
    out = render([blk("a", 278,
                      "<p>Figure 16.1 Projections&lt;sup&gt;112&lt;/sup&gt;</p>",
                      type="Figure", images=["raw/p1.jpeg"])])
    assert 'alt="Figure 16.1 Projections112"' in out
    assert "&lt;sup&gt;" not in out
    out2 = render([blk("b", 166,
                       "<p>Routes<sup>&amp;</sup>lt;sup&gt;51&lt;/sup&gt;</p>",
                       type="Figure", images=["raw/p2.jpeg"])])
    assert "&lt;sup&gt;" not in out2 and "&amp;" not in out2


# --- follow-up: recursive empty artefacts (design D3) ---

def test_empty_list_item_dropped_at_depth():
    out, events = render_events([
        blk("a", 9, "<ul><li><p></p></li><li>x</li></ul>")])
    assert out == '<ul data-page="9"><li>x</li></ul>'
    assert ("empty_paragraph", 9, 1) in events
    assert ("empty_list_item", 9, 1) in events


def test_list_with_no_surviving_items_dropped():
    out, events = render_events([
        blk("a", 9, "<ul><li></li><li> </li></ul><p>x</p>")])
    assert out == '<p data-page="9">x</p>'
    assert ("empty_list_item", 9, 2) in events
    assert ("empty_list", 9, 1) in events


def test_empty_figure_dropped():
    out, events = render_events([
        blk("a", 9, "<figure></figure><figure><p></p></figure><p>x</p>")])
    assert out == '<p data-page="9">x</p>'
    assert ("empty_figure", 9, 2) in events


def test_zero_width_only_paragraph_is_empty():
    out, events = render_events([
        blk("a", 9, "<p>\u200b</p><p>\ufeff</p><p>x</p>")])
    assert out == '<p data-page="9">x</p>'
    assert events == [("empty_paragraph", 9, 2)]


def test_caption_only_table_dropped_cell_text_judges():
    out, events = render_events([
        blk("a", 9, "<table><caption>Table 1</caption><tr><td></td></tr></table>"
                    "<p>x</p>")])
    assert out == '<p data-page="9">x</p>'
    assert events == [("empty_table", 9, 1)]


def test_table_with_caption_and_cell_text_kept():
    out, events = render_events([
        blk("a", 9, "<table><caption>Table 1</caption><tr><td>cell</td></tr></table>")])
    assert "<caption>Table 1</caption>" in out and "<td>cell</td>" in out
    assert not events


def test_nested_empty_paragraph_in_cell_dropped_text_kept():
    out, events = render_events([
        blk("a", 9, "<table><tr><td><p></p>cell</td></tr></table>")])
    assert "<td>cell</td>" in out
    assert events == [("empty_paragraph", 9, 1)]


def test_caption_binds_only_to_live_table():
    # The table is cell-less, so it is dropped before binding; the would-be
    # caption paragraph stays a paragraph (its text is not silently lost).
    out, events = render_events([
        blk("a", 9, "<p>Table 7 - Things</p>"),
        blk("b", 9, "<table><tr><td></td></tr></table>")])
    assert '<p data-page="9">Table 7 - Things</p>' in out
    assert "<caption>" not in out
    assert ("empty_table", 9, 1) in events


# --- follow-up: caption separator guard (design D4) ---

def test_prose_table_mention_not_bound():
    out, events = render_events([
        blk("a", 9, "<p>Table 3 below sets out the actions taken.</p>"),
        blk("b", 9, "<table><tr><td>x</td></tr></table>")])
    assert "<caption>" not in out
    assert "<p>Table 3 below sets out the actions taken.</p>" in out.replace(
        ' data-page="9"', "")
    assert not [e for e in events if e[0] == "caption_bound"]


@pytest.mark.parametrize("text", [
    # Space-separated short titles: the CAP progress-report class found by
    # the task 8.1 corpus audit (52 genuine captions in the 3.0.0 corpus).
    "Table 1 Delivery by Department on Q1 2025 actions",
    "Table 3.1 Minimum Provision for New Active Travel Infrastructure",
    "Table 2 Sectoral Delivery to date under CAP23",
])
def test_space_title_caption_binds(text):
    out, events = render_events([
        blk("a", 9, f"<p>{text}</p>"),
        blk("b", 9, "<table><tr><td>x</td></tr></table>")])
    assert f"<caption>{text}</caption>" in out
    assert events == [("caption_bound", 9, 1)]


@pytest.mark.parametrize("text", [
    "Table 3 shows the delivery pattern across departments this year",
    "Table 3 below sets out the actions taken during the year",
    "Table 3.1Actions glued to a word should not bind at all here",
    "Table 1 " + " ".join(["word"] * 30),
])
def test_prose_table_openers_do_not_bind(text):
    out, events = render_events([
        blk("a", 9, f"<p>{text}</p>"),
        blk("b", 9, "<table><tr><td>x</td></tr></table>")])
    assert "<caption>" not in out
    assert not [e for e in events if e[0] == "caption_bound"]


@pytest.mark.parametrize("text", ["Table 3.1 – Emissions", "Table 4.1 - Actions",
                                  "Table 2:", "Table 2", "Table 12.3.4. Data"])
def test_caption_with_separator_binds(text):
    out, events = render_events([
        blk("a", 9, f"<p>{text}</p>"),
        blk("b", 9, "<table><tr><td>x</td></tr></table>")])
    assert f"<caption>{text}</caption>" in out
    assert events == [("caption_bound", 9, 1)]


# --- repair-document-text-and-tables: HTML-only repairs (3.x) ---

def cleanups(blocks, **kw):
    seen = []
    html = render_section(blocks, asset_src=stub,
                          on_cleanup=lambda k, p, c: seen.append((k, p, c)), **kw)
    return html, seen


def test_per_word_bold_heading_becomes_plain_text():
    html, seen = cleanups([blk("h", 4, "<h3><strong>4.4</strong> <strong>The</strong> "
                               "<strong>Public</strong> <strong>Sector</strong></h3>",
                               type="SectionHeader", level=3)])
    assert html == '<h2 data-page="4">4.4 The Public Sector</h2>'
    assert any(k == "inline_merge" for k, _, _ in seen)


def test_split_emphasis_merged_to_one_element():
    html = render([blk("p", 1, "<ul><li><em> Carbon Budget 2 (2026</em><em>-2030): 96 MtCO2eq.</em></li></ul>",
                       type="ListGroup")])
    assert "<em> Carbon Budget 2 (2026-2030): 96 MtCO2eq.</em>" in html
    assert html.count("<em>") == 1


def test_whitespace_between_merged_siblings_is_kept():
    assert render([blk("p", 1, "<p><strong>a</strong> <strong>b</strong></p>")]) \
        == '<p data-page="1"><strong>a b</strong></p>'


def test_empty_inline_dropped():
    assert render([blk("p", 1, "<p>x<strong></strong>y</p>")]) == '<p data-page="1">xy</p>'


def test_inline_repairs_idempotent():
    once = render([blk("p", 1, "<p><em>a</em><em>b</em> <strong></strong> <em>c</em></p>")])
    inner = once.split(">", 1)[1].rsplit("</p>", 1)[0]
    assert render([blk("p", 1, f"<p>{inner}</p>")]) == once


def test_all_empty_row_dropped_and_reported():
    html, seen = cleanups([blk("t", 5, "<table><tr><td>a</td><td>b</td></tr>"
                               "<tr><td></td><td> </td></tr></table>", type="Table")])
    assert html.count("<tr>") == 1
    assert ("empty_table_row", 5, 1) in seen


def test_colspan_trimmed_in_two_column_table():
    html, seen = cleanups([blk("t", 5, "<table><tr><th>ID</th><th>Action</th></tr>"
                               "<tr><td>BE/26/1</td><td colspan=\"2\">Text</td></tr></table>",
                               type="Table")])
    assert "colspan" not in html
    assert ("cell_span_trimmed", 5, 1) in seen


def test_colspan_kept_when_it_fits():
    html = render([blk("t", 5, "<table><tr><th>a</th><th>b</th><th>c</th></tr>"
                       "<tr><td colspan=\"2\">x</td><td>y</td></tr></table>", type="Table")])
    assert 'colspan="2"' in html


def test_row_page_kept_only_when_different_from_table():
    same = render([blk("t", 5, '<table><tr data-page="5"><td>a</td></tr></table>', type="Table")])
    assert "<tr>" in same
    diff = render([blk("t", 5, '<table><tr data-page="6"><td>a</td></tr></table>', type="Table")])
    assert '<tr data-page="6">' in diff


# --- heading levels from printed numbering (6.1) ---

def _h(i, text, level, page=37):
    return blk(f"h{i}", page, f"<h{level}>{text}</h{level}>", type="SectionHeader", level=level)


def test_numbering_sets_heading_depth_whatever_converter_level():
    heads = [(1, "4.1 Overview", 6), (2, "4.2 Governance", 5), (3, "4.2.1 Government", 3),
             (4, "4.2.2 Board", 6), (5, "4.2.5 Delivery", 5), (6, "4.4 Public Sector", 6),
             (7, "4.5 Next", 1), (8, "4.5.1 Detail", 6), (9, "4.6 End", 2)]
    html = render([_h(*x) for x in heads])
    tags = re.findall(r"<(h\d) data-page=\"37\">(\S+)", html)
    assert tags == [("h2", "4.1"), ("h2", "4.2"), ("h3", "4.2.1"), ("h3", "4.2.2"),
                    ("h3", "4.2.5"), ("h2", "4.4"), ("h2", "4.5"), ("h3", "4.5.1"),
                    ("h2", "4.6")]
    assert "4.3" not in html


def test_unnumbered_heading_never_skips_a_level():
    html = render([_h(1, "4.1 Overview", 2), _h(2, "Chart label", 6)])
    assert '<h3 data-page="37">Chart label' in html


def test_no_numbered_headings_keeps_rank_order_mapping():
    html = render([_h(1, "Alpha", 1), _h(2, "Beta", 4), _h(3, "Gamma", 6)])
    assert re.findall(r"<(h\d) ", html) == ["h2", "h3", "h4"]


def test_numbering_event_counted():
    seen = []
    render_section([_h(1, "4.1 A", 6), _h(2, "4.1.1 B", 6)], asset_src=stub,
                   on_cleanup=lambda k, p, c: seen.append(k))
    assert "heading_renumbered" in seen


def test_literal_less_than_or_equal_slash_text_is_kept():
    # Marker emits "</=" unescaped; an HTML parser reads "</" + non-letter as a
    # bogus comment and silently swallows everything up to the next ">".
    out = sanitise_fragment(
        "<table><tbody><tr><td>total cost </= €4,999,999.</td><td>b</td></tr></tbody></table>")
    assert "<td>total cost &lt;/= €4,999,999.</td><td>b</td>" in out
    assert sanitise_fragment(out) == out
