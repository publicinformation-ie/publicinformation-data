"""Empty converter headings filled from the text layer, only on listed pages."""
from steps.assemble_html.headings import apply_ocr_corrections, restore_empty_headings


def _block(id, page, bbox, html, type="SectionHeader"):
    return {"id": id, "page": page, "bbox": bbox, "type": type, "html": html}


SPANS = {1: [{"text": "Actions ", "bbox": [72, 100, 106, 111]},
             {"text": "1. Do the thing", "bbox": [72, 130, 300, 141]}]}


def test_an_empty_heading_on_a_listed_page_takes_the_text_inside_its_box():
    blocks = [_block("a", 1, [70, 100, 107, 110], ""),
              _block("b", 1, [70, 160, 107, 170], "<h4>Targets</h4>")]
    out, restored = restore_empty_headings(blocks, SPANS, {1})
    assert [b["html"] for b in out] == ["<h4>Actions</h4>", "<h4>Targets</h4>"]
    assert restored == [(1, "Actions")]
    assert blocks[0]["html"] == ""          # the cached conversion is not mutated


def test_unlisted_pages_other_block_types_and_boxes_without_text_are_left_alone():
    blocks = [_block("a", 1, [70, 100, 107, 110], ""),
              _block("b", 1, [70, 100, 107, 110], "", type="Text"),
              _block("c", 1, [70, 500, 107, 510], "")]
    assert restore_empty_headings(blocks, SPANS, set()) == (blocks, [])
    out, restored = restore_empty_headings(blocks[1:], SPANS, {1})
    assert out == blocks[1:] and restored == []


def test_the_text_is_escaped():
    spans = {1: [{"text": "R&D <plan>", "bbox": [72, 100, 106, 110]}]}
    out, _ = restore_empty_headings([_block("a", 1, [70, 99, 107, 111], "")], spans, {1})
    assert out[0]["html"] == "<h4>R&amp;D &lt;plan&gt;</h4>"


def test_a_listed_ocr_correction_needs_its_replacement_in_the_text_layer():
    spans = {1: [{"text": "2B4 DAFM", "bbox": [0, 0, 1, 1]}]}
    blocks = [_block("a", 1, [0, 0, 1, 1], "<td>284</td><td>1284</td><td>a\\nb</td>", "Table")]
    fixes = [{"page": 1, "from": "284", "to": "2B4"},
             {"page": 1, "from": "DAFM", "to": "NPWS"}]
    out, unused = apply_ocr_corrections(blocks, spans, fixes)
    assert out[0]["html"] == "<td>2B4</td><td>1284</td><td>a\\nb</td>"
    assert unused == [fixes[1]]
    out, _ = apply_ocr_corrections(blocks, spans, [], literal_newlines=True)
    assert out[0]["html"] == "<td>284</td><td>1284</td><td>a b</td>"


def test_a_correction_can_fill_an_empty_cell():
    spans = {1: [{"text": "5B6 DOT", "bbox": [0, 0, 1, 1]}]}
    fix = {"page": 1, "from": "<td></td><td>DOT", "to": "<td>5B6</td><td>DOT"}
    out, unused = apply_ocr_corrections(
        [_block("a", 1, [0, 0, 1, 1], "<td></td><td>DOT will</td>", "Table")], spans, [fix])
    assert out[0]["html"] == "<td>5B6</td><td>DOT will</td>"
    assert unused == []
