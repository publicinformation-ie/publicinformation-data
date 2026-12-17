from steps.assemble_html.coverage import check_coverage
from steps.assemble_html.recall import (
    margin_furniture_boxes, normalise_words, page_recall, published_text_by_page,
    reference_text)


def span(text, x0, y0, x1, y1, block=0, line=0, n=0):
    return {"text": text, "bbox": [x0, y0, x1, y1], "block": block, "line": line, "span": n}


def test_normalise():
    assert normalise_words("Ofﬁce “Co-op”, trans-\nport") == ["office", "co", "op", "transport"]


def test_furniture_spans_excluded_from_reference():
    spans = [span("Header words here", 10, 5, 200, 15, block=1),
             span("Body text of the page", 10, 100, 200, 110, block=2)]
    assert reference_text(spans, [[0, 0, 300, 20]]) == "Body text of the page"
    assert "Header" in reference_text(spans, [])


def test_adjacent_spans_in_one_line_join_without_gap():
    spans = [span("trans", 10, 10, 40, 20, n=0), span("port", 40, 10, 70, 20, n=1)]
    assert normalise_words(reference_text(spans, [])) == ["transport"]


def test_page_recall_multiset_and_cap():
    res = page_recall("a b c d e f g h", "a b c d", min_words=5, max_missing=2)
    assert res and res["recall"] == 0.5 and res["missing"] == ["e", "f"]
    assert page_recall("a b", "a b", min_words=5, max_missing=30) is None
    assert page_recall("the the the cat dog", "the cat dog", min_words=5, max_missing=30)["recall"] == 0.6


def test_published_text_by_page_uses_top_level_data_page():
    html = '<p data-page="3">one <em>two</em></p>\n<ul data-page="4"><li>three</li></ul>'
    assert published_text_by_page([html]) == {3: "one two ", 4: "three  "}


def test_margin_furniture_finds_repeated_running_head_and_footer():
    def page(n, extra=None):
        spans = [span("Annual Report", 10, 20, 200, 30, block=0),           # top band
                 span(f"Page {n}", 280, 770, 340, 780, block=1),            # bottom band
                 span("Body words for this page", 10, 300, 300, 310, block=2)]
        return {"width": 600, "height": 800, "spans": spans + (extra or [])}

    pages = {n: page(n) for n in (1, 2, 3)}
    boxes = margin_furniture_boxes(pages)
    assert set(boxes) == {1, 2, 3}
    assert len(boxes[1]) == 2                    # running head + page number line
    assert all(b[1] != 300 for b in boxes[1])   # never the body line

    # A one-off line in the margin on a single page is not furniture.
    pages[3] = page(3, extra=[span("Draft only", 10, 760, 200, 770, block=3)])
    assert len(margin_furniture_boxes(pages)[3]) == 2

    # A line repeated in the body is not furniture either.
    body = {n: {"width": 600, "height": 800,
                "spans": [span("Repeated body sentence", 10, 400, 300, 410)]}
            for n in (1, 2, 3)}
    assert margin_furniture_boxes(body) == {}


def test_check_coverage_gaps_furniture_and_stale():
    r = check_coverage(5, {"a": {1, 2}, "b": {2, 3}}, {4: [{}]}, [5, 1])
    assert r["covered"] == [1, 2, 3] and r["gaps"] == [4]
    assert r["furniture_pages"] == [4, 5] and r["stale_override"] == [1] and r["overlaps"] == []


def test_restored_hyphen_counts_as_found():
    ref = reference_text([span("the climate-", 10, 10, 80, 20, line=0),
                          span("related policy here ok", 10, 22, 120, 32, line=1)], [])
    res = page_recall(ref, "the climate-related policy here ok", min_words=5, max_missing=5)
    assert res and res["recall"] == 1.0
    res = page_recall("the climate-related policy here ok", "the climaterelated policy here ok",
                      min_words=5, max_missing=5)
    assert res and res["recall"] == 1.0


def test_row_page_wins_inside_joined_table():
    html = ('<table data-page="83"><tbody><tr><td>one</td></tr>'
            '<tr data-page="84"><td>two</td></tr><tr><td>three</td></tr></tbody></table>')
    by = published_text_by_page([html])
    assert "two" in by[84] and "two" not in by[83]
    assert "one" in by[83] and "three" in by[83]
