from steps.assemble_html.joins import join_split_tables


def blk(id, page, html, type="Table", furniture=False):
    return {"id": id, "page": page, "bbox": [0, 0, 1, 1], "type": type, "html": html,
            "images": [], "ocr": False, "furniture": furniture, "level": None}


HEAD = "<tr><th>Ref</th><th>Action</th></tr>"


def table(*rows, head=True):
    return "<table>" + (HEAD if head else "") + "".join(
        f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>"


def run(blocks):
    events = []
    return join_split_tables(blocks, lambda k, p, c: events.append((k, p, c))), events


def test_repeated_header_joined_with_row_pages():
    out, events = run([blk("a", 20, table(("1", "x"))), blk("f", 20, "", "PageFooter", True),
                       blk("b", 21, table(("2", "y")))])
    tables = [b for b in out if b["type"] == "Table"]
    assert len(tables) == 1
    html = tables[0]["html"]
    assert html.count("<th>Ref</th>") == 1
    assert '<tr data-page="21"><td>2</td>' in html and "<tr><td>1</td>" in html
    assert ("table_joined", 20, 1) in events


def test_footnote_between_parts_moves_after():
    out, events = run([blk("a", 20, table(("1", "x"))),
                       blk("n", 20, "<p>47 More information</p>", "Footnote"),
                       blk("b", 21, table(("2", "y")))])
    assert [b["type"] for b in out] == ["Table", "Footnote"]
    assert ("footnote_moved", 20, 1) in events


def test_paragraph_between_prevents_join():
    out, events = run([blk("a", 20, table(("1", "x"))), blk("p", 20, "<p>text</p>", "Text"),
                       blk("b", 21, table(("2", "y")))])
    assert [b["type"] for b in out] == ["Table", "Text", "Table"] and not events


def test_heading_between_prevents_join():
    out, _ = run([blk("a", 20, table(("1", "x"))), blk("h", 21, "<h2>H</h2>", "SectionHeader"),
                  blk("b", 21, table(("2", "y")))])
    assert len(out) == 3


def test_same_column_count_alone_is_not_a_signal():
    out, events = run([blk("a", 20, table(("1", "x"))),
                       blk("b", 21, table(("2", "y"), head=False))])
    assert len(out) == 2 and not events


def test_continuation_row_signal_and_same_prefix_signal():
    out, _ = run([blk("a", 20, table(("1", "x"))), blk("b", 21, table(("", "more"), head=False))])
    assert len(out) == 1
    keyed_a = table(("TR/26/1", "a"), ("TR/26/2", "b"), ("TR/26/3", "c"))
    keyed_b = table(("TR/26/4", "d"), ("TR/26/5", "e"), ("TR/26/6", "f"), head=False)
    out, _ = run([blk("a", 20, keyed_a), blk("b", 21, keyed_b)])
    assert len(out) == 1
    other = table(("AG/26/4", "d"), ("AG/26/5", "e"), ("AG/26/6", "f"), head=False)
    out, _ = run([blk("a", 20, keyed_a), blk("b", 21, other)])
    assert len(out) == 2


def test_non_consecutive_pages_not_joined():
    out, _ = run([blk("a", 20, table(("1", "x"))), blk("b", 22, table(("2", "y")))])
    assert len(out) == 2


def test_dropped_repeated_header_text_is_reported_with_its_page():
    dropped = []
    join_split_tables([blk("a", 20, table(("1", "x"))), blk("b", 21, table(("2", "y")))],
                      None, lambda page, text: dropped.append((page, text)))
    assert dropped == [(21, "Ref Action")]


def test_new_table_with_blank_top_left_header_is_not_a_continuation():
    a = "<table><tr><th>Ref</th><th>Action</th></tr><tr><td>1</td><td>x</td></tr></table>"
    b = "<table><tr><th></th><th>2020</th></tr><tr><td>Total</td><td>5</td></tr></table>"
    out, _ = run([blk("a", 20, a), blk("b", 21, b)])
    assert len([x for x in out if x["type"] == "Table"]) == 2


def test_all_leading_header_rows_of_a_repeat_are_dropped():
    head = ('<tr><th rowspan="2">No.</th><th>Action</th></tr><tr><th>Output</th></tr>')
    a = f"<table>{head}<tr><td>1</td><td>x</td></tr></table>"
    b = f"<table>{head}<tr><td>2</td><td>y</td></tr></table>"
    dropped = []
    out, _ = run([blk("a", 31, a), blk("b", 32, b)])
    html = out[0]["html"]
    assert len(out) == 1 and html.count("Output") == 1 and html.count("<th") == 3
    assert html.index("Output") < html.index("<td>1</td>") < html.index("<td>2</td>")
    join_split_tables([blk("a", 31, a), blk("b", 32, b)], None, lambda p, t: dropped.append((p, t)))
    assert dropped == [(32, "No. Action Output")]


def test_keyed_table_whose_first_row_is_promoted_to_th_still_joins():
    a = "<table><tr><th>Ref</th><th>Action</th></tr><tr><td>EL/26/1</td><td>x</td></tr><tr><td>EL/26/11</td><td>v</td></tr><tr><td>EL/26/12</td><td>y</td></tr></table>"
    b = "<table><tr><th>EL/26/13</th><th>z</th></tr><tr><td>EL/26/14</td><td>w</td></tr><tr><td>EL/26/15</td><td>u</td></tr></table>"
    out, _ = run([blk("a", 51, a), blk("b", 52, b)])
    assert len([x for x in out if x["type"] == "Table"]) == 1


def test_matching_multi_row_header_with_blank_top_left_joins_and_is_dropped():
    head = ("<tr><th></th><th>  Option </th></tr>"
            "<tr><th>SEA Theme</th><th>Summary</th></tr>")
    a = f"<table>{head}<tr><td>Biodiversity</td><td>x</td></tr></table>"
    b = (f"<table>{head.replace('Option', 'OPTION')}"
         "<tr><td>Heritage</td><td>y</td></tr></table>")
    out, _ = run([blk("a", 423, a), blk("b", 424, b)])
    assert len(out) == 1
    html = out[0]["html"]
    assert html.count("SEA Theme") == 1 and "Heritage" in html


def test_different_multi_row_header_with_blank_top_left_stays_separate():
    a = "<table><tr><th></th><th>Option</th></tr><tr><th>SEA Theme</th><th>Corridor 77</th></tr><tr><td>B</td><td>x</td></tr></table>"
    b = "<table><tr><th></th><th>Option</th></tr><tr><th>SEA Theme</th><th>Corridor 78</th></tr><tr><td>H</td><td>y</td></tr></table>"
    out, _ = run([blk("a", 423, a), blk("b", 424, b)])
    assert len(out) == 2


def test_same_header_with_different_colspans_is_a_repeat():
    a = ('<table><tr><th></th><th></th><th></th><th>Option</th></tr>'
         '<tr><th>Theme</th><th>S</th><th>A</th><th>B</th></tr><tr><td>x</td><td>1</td><td>2</td><td>3</td></tr></table>')
    b = ('<table><tr><th></th><th colspan="2"></th><th>Option</th></tr>'
         '<tr><th>Theme</th><th>S</th><th>A</th><th>B</th></tr><tr><td>y</td><td>1</td><td>2</td><td>3</td></tr></table>')
    out, _ = run([blk("a", 423, a), blk("b", 424, b)])
    assert len(out) == 1 and out[0]["html"].count("Theme") == 1


def test_header_whose_span_moved_is_still_a_repeat():
    a = ('<table><tr><th colspan="2">Corridor</th><th>Sites</th></tr>'
         '<tr><td>1</td><td>a</td><td>b</td></tr></table>')
    b = ('<table><tr><th></th><th>Corridor</th><th>Sites</th></tr>'
         '<tr><td>2</td><td>c</td><td>d</td></tr></table>')
    out, _ = run([blk("a", 909, a), blk("b", 910, b)])
    assert len(out) == 1 and out[0]["html"].count("Corridor") == 1
