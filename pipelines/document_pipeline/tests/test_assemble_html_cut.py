import json
from pathlib import Path

from steps.assemble_html.cut import cut_blocks, html_text, is_heading

TREE = json.loads((Path(__file__).parent / "fixtures/assemble_html/tree.json").read_text())


def blk(id, page, y, html="<p>x</p>", type="Text", furniture=False):
    return {"id": id, "page": page, "bbox": [50, y, 500, y + 10], "type": type,
            "html": html, "images": [], "ocr": False, "furniture": furniture, "level": None}


def h(id, page, y, text, type="SectionHeader"):
    return blk(id, page, y, f"<h2>{text}</h2>", type)


def ids(result, key):
    return [b["id"] for b in result.sections[key]]


def test_heading_at_section_start_is_dropped():
    blocks = [blk("a", 1, 20), h("h1", 1, 100, "1 Introduction"), blk("b", 1, 130),
              h("h2", 2, 300, "Scope", "section_header"), blk("c", 2, 330)]
    r = cut_blocks(blocks, TREE)
    assert ids(r, "front-matter/front-matter") == ["a"]
    assert ids(r, "1-introduction/overview") == ["b"]
    assert ids(r, "1-introduction/1-1-scope") == ["c"]
    assert [e["context"]["section"] for e in r.errors] == ["annex/overview"]  # no Annex heading


def test_no_matching_heading_cuts_by_position_and_logs():
    blocks = [blk("a", 1, 20), h("other", 1, 100, "Something else"), blk("b", 1, 130),
              blk("c", 2, 320)]
    r = cut_blocks(blocks, TREE, doc_slug="d")
    assert ids(r, "1-introduction/overview") == ["other", "b"]
    assert ids(r, "1-introduction/1-1-scope") == ["c"]
    unmatched = {e["context"]["section"] for e in r.errors}
    assert unmatched == {"1-introduction/overview", "1-introduction/1-1-scope", "annex/overview"}
    e = next(e for e in r.errors if e["context"]["section"] == "annex/overview")
    assert e["error_type"] == "BoundaryUnmatched"
    assert e["context"] == {"doc_slug": "d", "section": "annex/overview", "page": 3, "title": "Annex"}


def test_heading_at_page_top_belongs_to_new_section():
    blocks = [h("i", 1, 100, "Introduction"), blk("b", 2, 40),
              h("an", 3, 40, "Annex"), blk("c", 3, 70)]
    r = cut_blocks(blocks, TREE)
    assert ids(r, "annex/overview") == ["c"]
    assert "an" not in ids(r, "annex/overview")
    assert ids(r, "1-introduction/overview") == ["b"]
    assert not any(e["context"]["section"] == "annex/overview" for e in r.errors)


def test_tolerance_at_the_edges():
    # Section starts at page 1, y=100; block tops at 92 (inside 8 pt) and 91.9.
    tree = {"nodes": [TREE["nodes"][0]]}
    inside = cut_blocks([blk("in", 1, 92.0)], tree)
    assert ids(inside, "1-introduction/overview") == ["in"]
    outside = cut_blocks([blk("out", 1, 91.9)], tree)
    assert ids(outside, "front-matter/front-matter") == ["out"]
    wide = cut_blocks([blk("out", 1, 91.9)], tree, tolerance_pt=10.0)
    assert ids(wide, "1-introduction/overview") == ["out"]


def test_heading_window_edges():
    tree = {"nodes": [TREE["nodes"][0]]}
    near = cut_blocks([h("h", 1, 60, "Introduction"), blk("b", 1, 120)], tree)  # 40 pt away
    assert near.errors == [] and ids(near, "1-introduction/overview") == ["b"]
    far = cut_blocks([h("h", 1, 59, "Introduction"), blk("b", 1, 120)], tree, window_blocks=0)
    assert [e["error_type"] for e in far.errors] == ["BoundaryUnmatched"]
    # Outside 40 pt but within the next 3 blocks after the cut position.
    seq = [blk("a", 1, 101), blk("a2", 1, 102), h("h", 1, 103, "Introduction")]
    assert cut_blocks(seq, tree).errors == []
    seq = [blk("a", 1, 101), blk("a2", 1, 102), blk("a3", 1, 103), h("h", 1, 104, "Introduction")]
    assert cut_blocks(seq, tree, window_pt=0).errors != []


def test_furniture_excluded_and_returned_by_page():
    blocks = [blk("f1", 1, 5, type="PageHeader", furniture=True), h("h", 1, 100, "Introduction"),
              blk("b", 1, 130), blk("f2", 2, 800, type="PageFooter", furniture=True)]
    r = cut_blocks(blocks, TREE)
    assert ids(r, "1-introduction/overview") == ["b"]
    assert [b["id"] for b in r.furniture_by_page[1]] == ["f1"]
    assert [b["id"] for b in r.furniture_by_page[2]] == ["f2"]
    assert "front-matter/front-matter" not in r.sections


def test_converter_order_breaks_ties_and_non_heading_does_not_match():
    tree = {"nodes": [TREE["nodes"][0]]}
    r = cut_blocks([blk("t", 1, 100, "<p>Introduction</p>"), blk("b", 1, 100)], tree)
    assert [e["error_type"] for e in r.errors] == ["BoundaryUnmatched"]
    assert ids(r, "1-introduction/overview") == ["t", "b"]


def test_html_text_and_heading_predicate():
    assert html_text("<h2>1  <b>Intro</b>&amp;co</h2>") == "1 Intro&co"
    assert is_heading({"type": "SectionHeader"}) and is_heading({"type": "section_header"})
    assert is_heading({"type": "title"}) and not is_heading({"type": "Text"})


def test_a_printed_column_pipe_matches_the_toc_title():
    # national-investment-framework-for-transport-in-ireland prints its section
    # headings as `1.1 | Introduction`; the TOC entry's title is `Introduction`.
    tree = {"page_count": 2, "nodes": [
        {"level": 2, "number": "1.1", "title": "Introduction", "slug": "1-1-introduction",
         "start_page": 1, "start_y": 100.0, "parent": "1-chapter", "order": 0}]}
    blocks = [h("h1", 1, 100, "1.1 | Introduction"), blk("b", 1, 130)]
    r = cut_blocks(blocks, tree, doc_slug="d")

    assert r.errors == []
    assert ids(r, "1-1-introduction/overview") == ["b"]


def test_html_text_keeps_literal_less_than_slash():
    from steps.assemble_html.cut import html_text
    assert html_text("<p>cost </= €100,000.</p>") == "cost </= €100,000."
