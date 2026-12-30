import io
import json

import docx
import pytest
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from steps.transform_disclosure_files.process import _extract_docx, _process_single_file

HEADER = ["Ref", "Date Received", "Request", "Decision"]
ROW1 = ["2026-001", "05/01/2026", "Minutes of board", "Granted"]
ROW2 = ["2026-002", "6th Jan 2026", "Travel costs", "Refused"]


def add_table(document, rows):
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            table.cell(i, j).text = value
    return table


def to_bytes(document):
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def docx_bytes(*tables):
    document = docx.Document()
    for rows in tables:
        add_table(document, rows)
        document.add_paragraph()
    return to_bytes(document)


def one_table():
    document = docx.Document()
    return document, add_table(document, [HEADER, ROW1])


def test_docx_tables_join_and_repeated_header_is_dropped():
    sheet, rows, fallback, has_multiple = _extract_docx(docx_bytes([HEADER, ROW1], [HEADER, ROW2]))
    assert rows == [HEADER, ROW1, ROW2]
    assert (sheet, fallback, has_multiple) == ("tables 1-2", [], False)


def test_docx_repeated_title_and_header_are_dropped():
    title = ["FOI Log", "", "", ""]
    _, rows, _, _ = _extract_docx(docx_bytes([title, HEADER, ROW1], [title, HEADER, ROW2]))
    assert rows == [["FOI Log", None, None, None], HEADER, ROW1, ROW2]


def test_docx_later_table_without_a_header_keeps_every_row():
    _, rows, _, _ = _extract_docx(docx_bytes([HEADER, ROW1], [ROW1, ROW2]))
    assert rows == [HEADER, ROW1, ROW1, ROW2]


def test_docx_table_of_another_width_is_flagged_not_joined():
    _, rows, _, has_multiple = _extract_docx(docx_bytes([HEADER, ROW1], [["a", "b"]]))
    assert rows == [HEADER, ROW1]
    assert has_multiple is True


def test_docx_blank_table_is_ignored():
    _, rows, _, has_multiple = _extract_docx(docx_bytes([[""]], [HEADER, ROW1]))
    assert rows == [HEADER, ROW1]
    assert has_multiple is False


def test_docx_single_column_title_table_before_the_log_raises():
    with pytest.raises(ValueError, match="one column"):
        _extract_docx(docx_bytes([["FOI Disclosure Log 2026"]], [HEADER, ROW1]))


def test_docx_without_a_table_raises():
    with pytest.raises(ValueError, match="no tables found"):
        _extract_docx(docx_bytes())


def test_docx_merged_cells_hold_the_value_once_like_xlsx():
    document = docx.Document()
    table = add_table(document, [HEADER, ["", "", "", ""], ["", "", "", ""]])
    table.cell(1, 0).merge(table.cell(2, 0)).text = "2026-001"
    table.cell(1, 2).merge(table.cell(1, 3)).text = "Withdrawn"
    _, rows, _, _ = _extract_docx(to_bytes(document))
    assert rows[1] == ["2026-001", None, "Withdrawn", None]
    assert rows[2] == [None, None, None, None]


def test_docx_cell_text_keeps_paragraphs_and_wrapped_runs():
    document, table = one_table()
    cell = table.cell(1, 2)
    cell.text = "First"
    paragraph = cell.add_paragraph("Second ")
    field = OxmlElement("w:fldSimple")
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "05/01/2026"
    run.append(text)
    field.append(run)
    paragraph._p.append(field)
    _, rows, _, _ = _extract_docx(to_bytes(document))
    assert rows[1][2] == "First\nSecond 05/01/2026"


def test_docx_row_inside_a_content_control_is_read():
    document, table = one_table()
    tr = table._tbl.tr_lst[1]
    sdt, content = OxmlElement("w:sdt"), OxmlElement("w:sdtContent")
    sdt.append(content)
    tr.addprevious(sdt)
    content.append(tr)
    _, rows, _, _ = _extract_docx(to_bytes(document))
    assert rows == [HEADER, ROW1]


@pytest.mark.parametrize("tag", ["w:ins", "w:del", "w:moveTo"])
def test_docx_tracked_changes_raise(tag):
    document, table = one_table()
    change = OxmlElement(tag)
    change.append(OxmlElement("w:r"))
    table.cell(1, 2).paragraphs[0]._p.append(change)
    with pytest.raises(ValueError, match="tracked changes"):
        _extract_docx(to_bytes(document))


def test_docx_nested_table_raises():
    document, table = one_table()
    table.cell(1, 2).add_table(rows=1, cols=1).cell(0, 0).text = "inner"
    with pytest.raises(ValueError, match="nested table"):
        _extract_docx(to_bytes(document))


def test_docx_log_inside_an_empty_layout_table_is_read():
    document = docx.Document()
    frame = document.add_table(rows=2, cols=2)
    inner = frame.cell(1, 1).add_table(rows=2, cols=4)
    for i, row in enumerate([HEADER, ROW1]):
        for j, value in enumerate(row):
            inner.cell(i, j).text = value
    sheet, rows, _, has_multiple = _extract_docx(to_bytes(document))
    assert (sheet, rows, has_multiple) == ("table 1", [HEADER, ROW1], False)


def numbered(document, table):
    cell = table.cell(1, 2)
    cell.paragraphs[0].text = "Records of:"
    for text in ("minutes", "costs"):
        cell.add_paragraph(text, style="List Number")
    return document


def numbering_level(document):
    """Level 0 of the list that the "List Number" style uses."""
    style = document.styles["List Number"].element
    num_id = style.find(f'{qn("w:pPr")}/{qn("w:numPr")}/{qn("w:numId")}').get(qn("w:val"))
    numbering = document.part.numbering_part.element
    num = next(n for n in numbering.findall(qn("w:num")) if n.get(qn("w:numId")) == num_id)
    abstract_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
    abstract = next(a for a in numbering.findall(qn("w:abstractNum"))
                    if a.get(qn("w:abstractNumId")) == abstract_id)
    return num, abstract.find(qn("w:lvl"))


def test_docx_simple_numbered_list_keeps_the_numbers_word_draws():
    document = numbered(*one_table())
    _, rows, _, _ = _extract_docx(to_bytes(document))
    assert rows[1][2] == "Records of:\n1. minutes\n2. costs"


def test_docx_numbered_list_counts_on_from_earlier_paragraphs():
    document, table = one_table()
    table._tbl.addprevious(document.add_paragraph("before", style="List Number")._p)
    table.cell(1, 2).paragraphs[0].style = document.styles["List Number"]
    _, rows, _, _ = _extract_docx(to_bytes(document))
    assert rows[1][2] == "2. Minutes of board"


@pytest.mark.parametrize("change", ["roman", "override"])
def test_docx_numbering_that_cannot_be_worked_out_raises(change):
    document = numbered(*one_table())
    num, level = numbering_level(document)
    if change == "roman":
        level.find(qn("w:numFmt")).set(qn("w:val"), "lowerRoman")
    else:
        override = OxmlElement("w:lvlOverride")
        override.set(qn("w:ilvl"), "0")
        num.append(override)
    with pytest.raises(ValueError, match="numbering"):
        _extract_docx(to_bytes(document))


def test_docx_bulleted_cell_is_read():
    document, table = one_table()
    table.cell(1, 2).paragraphs[0].style = document.styles["List Bullet"]
    _, rows, _, _ = _extract_docx(to_bytes(document))
    assert rows == [HEADER, ROW1]


def test_docx_symbol_in_a_cell_raises():
    document, table = one_table()
    symbol = OxmlElement("w:sym")
    symbol.set(qn("w:char"), "F0FC")
    table.cell(1, 3).paragraphs[0].runs[0]._r.append(symbol)
    with pytest.raises(ValueError, match="symbol"):
        _extract_docx(to_bytes(document))


class _Cache:
    def __init__(self, path):
        self.path = path

    def get_file_path(self, file_url, step_dir):
        return self.path


def test_docx_file_is_extracted_and_unread_tables_are_logged(tmp_path):
    path = tmp_path / "log.docx"
    path.write_bytes(docx_bytes([HEADER, ROW2], [["a", "b"]]))
    item = {"file_url": "https://example.ie/log.docx", "file_type": "docx", "public_body_id": 1}

    results, processed = _process_single_file(item, _Cache(path), tmp_path)

    assert processed is True
    assert results[0]["rows"] == [HEADER, ROW2]
    assert results[0]["multiple_sheets"] is True
    assert "pdf_extractor" not in results[0]
    errors = json.loads((tmp_path / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["DocxTablesNotRead"]
