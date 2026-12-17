import json
from pathlib import Path

from audit_text_defects import audit_bundle, audit_corpus, main


def sp(text, x0, y0, x1, y1, size, block=0, line=0, n=0):
    return {"text": text, "bbox": [x0, y0, x1, y1], "size": size,
            "block": block, "line": line, "span": n, "font": "F"}


def make_bundle(root: Path, slug="doc"):
    b = root / slug
    (b / "sections" / "c").mkdir(parents=True)
    section = (
        '<h2 data-page="1">Heading</h2>\n'
        '<h4 data-page="1">Deep</h4>\n'
        '<p data-page="1">Emissions in 202333. Climate related climaterelated see IN/26/ 1</p>\n'
        '<p data-page="1">9.89 MtCO2eq.<sup>25</sup> and 280,0006</p>\n'
        '<p data-page="1"><strong>A</strong> <strong>B</strong></p>\n'
        '<table data-page="1"><thead><tr><th>ID</th><th>Action</th></tr></thead><tbody>'
        '<tr><td>BE/26/1</td><td>one</td></tr><tr><td></td><td>wrapped</td></tr>'
        '<tr><td>BE/26/2</td><td>two</td></tr><tr><td>BE/26/4</td><td>f</td></tr><tr><td>BE/26/5</td><td>g</td></tr><tr><td></td><td></td></tr>'
        '<tr><td colspan="3">over</td></tr></tbody></table>\n'
        '<table data-page="2"><thead><tr><th>ID</th><th>Action</th></tr></thead><tbody>'
        '<tr><td>BE/26/3</td><td>x</td></tr></tbody></table>\n'
        '<figure data-page="3" data-ocr="true"><img src="assets/p003-f01.webp" alt=""></figure>\n'
        '<table data-page="4"><tbody><tr><td>\u2714</td></tr></tbody></table>\n')
    (b / "sections" / "c" / "s.html").write_text(section, encoding="utf-8")
    html = "<html><body>" + section + "</body></html>"
    (b / "full.html").write_text(html, encoding="utf-8")
    (b / "full.md").write_text(
        "# H\n\n###### Deep\n\nEmissions in 202333.\n\n**A** **B**\n\n9.89 MtCO2eq.25\n\n"
        "**x****y**\n\n| a |\n", encoding="utf-8")
    (b / "meta.json").write_text(json.dumps({"chapters": []}), encoding="utf-8")
    return b


PAGES = {1: [sp("Emissions in 2023", 10, 100, 100, 111, 11),
             sp("33", 100, 99, 106, 108, 6.4, n=1),
             sp(". Climate", 106, 100, 140, 111, 11, n=2)]}


def test_audit_counts_fixture(tmp_path):
    b = make_bundle(tmp_path)
    r = audit_bundle(b, pages=PAGES)
    assert r["fused_markers"] == 1
    assert r["sup_flattened"] == 1
    assert r["adjacent_bold_lines"] == 1 and r["empty_bold_lines"] == 1
    assert r["heading_jumps"] == 1
    assert r["empty_key_rows"] == 1
    assert r["all_empty_rows"] == 1
    assert r["overhanging_rows"] == 1
    assert r["page_split_table_pairs"] == 1
    assert r["repeated_headers"] == 1
    assert r["spaced_action_ids"] == 1
    assert r["empty_alt_ocr_images"] == 1
    assert r["broken_kpi_cells"] == 1
    assert r["glyph_only_status_cells"] == 1


def test_audit_without_pages_skips_text_layer_counts(tmp_path):
    r = audit_bundle(make_bundle(tmp_path))
    assert r["fused_markers"] is None


def test_audit_writes_nothing(tmp_path):
    make_bundle(tmp_path)
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    audit_corpus(tmp_path)
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before
    assert main([str(tmp_path)]) == 0
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before
