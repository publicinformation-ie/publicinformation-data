from steps.assemble_html.repair import (
    HyphenIndex, RepairContext, find_footnote_markers, is_keyed, normalise_action_ids)
from steps.assemble_html.sanitise import render_section


def sp(text, x0, y0, x1, y1, size=11.0, block=0, line=0, n=0):
    return {"text": text, "bbox": [x0, y0, x1, y1], "size": size, "font": "F",
            "block": block, "line": line, "span": n}


def blk(id, page, html, type="Text", level=None):
    return {"id": id, "page": page, "bbox": [0, 0, 1, 1], "type": type, "html": html,
            "images": [], "ocr": False, "furniture": False, "level": level}


def stub(block, path):
    return f"assets/{block['id']}.webp"


def render(blocks, ctx, seen=None):
    return render_section(blocks, asset_src=stub, repair=ctx,
                          on_cleanup=(lambda k, p, c: seen.append((k, p, c))) if seen is not None else None)


def ctx_for(pages, blocks, **flags):
    from steps.assemble_html.cut import html_text
    page_text = {}
    for b in blocks:
        page_text[b["page"]] = page_text.get(b["page"], "") + " " + html_text(b["html"])
    return RepairContext(pages, page_text, flags)


# --- 4.1 footnote markers ---
CAP25 = {120: [sp("Agriculture emissions in 2023", 51, 206.85, 459, 218.96, 11, n=0),
               sp("33", 459.8, 206.19, 467, 215.16, 6.41, n=1),
               sp(". Next", 467, 206.85, 500, 218.96, 11, n=2)]}


def test_marker_found_from_geometry():
    assert find_footnote_markers(CAP25[120]) == [("2023", "33")]


def test_fused_year_marker_restored():
    blocks = [blk("a", 120, "<p>Agriculture emissions in 202333. Next</p>")]
    seen = []
    out = render(blocks, ctx_for(CAP25, blocks), seen)
    assert "2023<sup>33</sup>. Next" in out
    assert ("footnote_marker_restored", 120, 1) in seen


def test_hyphenated_range_marker_restored():
    pages = {57: [sp("in 2024-2030", 10, 100, 80, 111, 11, n=0),
                  sp("7", 80, 99, 84, 107, 6.96, n=1)]}
    blocks = [blk("a", 57, "<p>to 2024-20307 now</p>")]
    assert "2024-2030<sup>7</sup> now" in render(blocks, ctx_for(pages, blocks))


def test_non_raised_number_left_alone():
    pages = {5: [sp("value 2030", 10, 100, 80, 111, 11, n=0),
                 sp("7", 80, 100, 86, 111, 11, n=1)]}
    blocks = [blk("a", 5, "<p>value 20307</p>")]
    assert "<sup>" not in render(blocks, ctx_for(pages, blocks))


def test_duplicate_fused_string_left_alone_and_logged():
    blocks = [blk("a", 120, "<p>in 202333 and again 202333.</p>")]
    seen = []
    out = render(blocks, ctx_for(CAP25, blocks), seen)
    assert "<sup>" not in out and "202333 and again 202333" in out
    assert ("footnote_marker_skipped", 120, 1) in seen


# --- 4.2 hyphens ---
def line(text, y, block=0, ln=0):
    return sp(text, 10, y, 10 + 6 * len(text), y + 11, block=block, line=ln)


HY = {31: [line("a lot of climate-", 100, ln=0), line("related policy and accessi-", 112, ln=1),
           line("bility to services", 124, ln=2)],
      34: [line("a climate-related plan", 100)]}


def test_hyphen_index_rule():
    idx = HyphenIndex(HY)
    assert idx.restore(31, "climaterelated") == "climate-related"
    assert idx.restore(31, "accessibility") is None


def test_hyphen_restored_in_text_keeps_punctuation():
    blocks = [blk("a", 31, "<p>The climaterelated, and accessibility.</p>")]
    seen = []
    out = render(blocks, ctx_for(HY, blocks), seen)
    assert "climate-related, and accessibility." in out
    assert ("hyphen_restored", 31, 1) in seen


def test_url_hyphen_restored():
    pages = {3: [line("see epa.ie/our-", 100, ln=0), line("services/ now", 112, ln=1),
                 line("epa.ie/our-services/ x", 130, block=1)]}
    blocks = [blk("a", 3, "<p>see epa.ie/ourservices/ now</p>")]
    assert "epa.ie/our-services/ now" in render(blocks, ctx_for(pages, blocks))


# --- 4.3 / 4.4 keyed tables ---
def tbl(rows):
    return "<table><tr><th>ID</th><th>Action</th></tr>" + "".join(
        f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>"


KEY_SPANS = {83: [sp("BE/26/1", 50, 100, 90, 111), sp("BE/26/2", 50, 200, 90, 211),
                  sp("BE/26/3", 50, 300, 90, 311), sp("IN/26/ 1", 50, 320, 90, 331),
                  sp("Introduce grants for solar PV and battery systems for", 120, 200, 400, 211),
                  sp("households in receipt of certain Department of Social", 120, 212, 400, 223),
                  sp("Protection (DSP) payments.", 120, 224, 300, 235),
                  sp("Embed systemic approach to reducing travel demand", 50, 240, 400, 251)]}


def test_keyed_detection():
    assert is_keyed(["BE/26/1", "BE/26/2", "BE/26/3", ""])
    assert not is_keyed(["Term", "Another", "A/B/C"])
    assert not is_keyed(["BE/26/1", "BE/26/2"])


def test_continuation_rows_merged():
    html = tbl([("BE/26/1", "one"),
                ("BE/26/2", "Introduce grants for solar PV and battery systems for"),
                ("", "households in receipt of certain Department of Social"),
                ("", "Protection (DSP) payments."),
                ("BE/26/3", "three")])
    blocks = [blk("t", 83, html, type="Table")]
    seen = []
    out = render(blocks, ctx_for(KEY_SPANS, blocks), seen)
    assert out.count("<tr>") == 4          # header + 3 actions
    assert ("Introduce grants for solar PV and battery systems for "
            "households in receipt of certain Department of Social "
            "Protection (DSP) payments.") in out
    assert ("continuation_row_merged", 83, 2) in seen


def test_group_row_kept():
    html = tbl([("BE/26/1", "one"), ("BE/26/2", "two"), ("BE/26/3", "three"),
                ("", "Embed systemic approach to reducing travel demand")])
    blocks = [blk("t", 83, html, type="Table")]
    out = render(blocks, ctx_for(KEY_SPANS, blocks))
    assert out.count("<tr>") == 5


def test_unlocated_row_kept():
    html = tbl([("BE/26/1", "one"), ("BE/26/2", "two"), ("BE/26/3", "three"),
                ("", "Text that is not on the page at all")])
    blocks = [blk("t", 83, html, type="Table")]
    assert render(blocks, ctx_for(KEY_SPANS, blocks)).count("<tr>") == 5


def test_unkeyed_table_untouched():
    html = tbl([("Term", "def"), ("", "households in receipt of certain Department of Social")])
    blocks = [blk("t", 83, html, type="Table")]
    assert render(blocks, ctx_for(KEY_SPANS, blocks)).count("<tr>") == 3


def test_key_id_normalised_in_key_cell_and_prose():
    assert normalise_action_ids("see IN/26/ 1 and IN/26/2") == ("see IN/26/1 and IN/26/2", 1)
    html = tbl([("BE/26/1", "a"), ("BE/26/2", "b"), ("IN/26/ 1", "c")])
    blocks = [blk("t", 83, html, type="Table"), blk("p", 83, "<p>See IN/26/ 1 for more.</p>")]
    seen = []
    out = render(blocks, ctx_for(KEY_SPANS, blocks), seen)
    assert "<td>IN/26/1</td>" in out and "See IN/26/1 for more." in out
    assert ("key_id_normalised", 83, 1) in seen and ("prose_id_normalised", 83, 1) in seen
