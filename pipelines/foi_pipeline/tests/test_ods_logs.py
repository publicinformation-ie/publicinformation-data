"""ODS disclosure logs, listed in find_disclosure_files/override.json."""
import io
import zipfile

import pytest

from lib.tabular_files import read_ods

NS = " ".join(f'xmlns:{p}="urn:oasis:names:tc:opendocument:xmlns:{n}:1.0"' for p, n in
              (("office", "office"), ("table", "table"), ("text", "text"), ("style", "style")))


def ods(tables, styles="", prolog=""):
    xml = (f'<?xml version="1.0"?>{prolog}<office:document-content {NS}>'
           f'<office:automatic-styles>{styles}</office:automatic-styles>'
           f'<office:body><office:spreadsheet>{tables}</office:spreadsheet></office:body>'
           '</office:document-content>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("content.xml", xml)
    return data.getvalue()


def cell(text, extra=""):
    return f"<table:table-cell {extra}><text:p>{text}</text:p></table:table-cell>"


def test_values_repeats_and_padding():
    rows = (
        "<table:table-row>" + cell("a<text:s text:c=\"2\"/>b<text:line-break/>c")
        + cell("05/02/2025", 'office:value-type="date" office:date-value="2025-02-05"')
        + cell("3", 'office:value-type="float" office:value="3"')
        + '<table:table-cell table:number-columns-repeated="16000"/></table:table-row>'
        + '<table:table-row table:number-rows-repeated="2"><table:table-cell/></table:table-row>'
        + "<table:table-row><table:table-cell table:number-columns-repeated=\"2\"/>"
        + cell("x") + "</table:table-row>"
        + '<table:table-row table:number-rows-repeated="1000000"><table:table-cell/></table:table-row>'
    )
    sheets = read_ods(ods(f'<table:table table:name="S">{rows}</table:table>'))
    assert sheets == [("S", False, [["a  b\nc", "2025-02-05", 3], [None] * 3, [None] * 3,
                                    [None, None, "x"]])]


def test_hidden_sheet_is_marked():
    styles = ('<style:style style:name="h" style:family="table">'
              '<style:table-properties table:display="false"/></style:style>')
    table = f'<table:table table:name="H" table:style-name="h"><table:table-row>{cell("a")}</table:table-row></table:table>'
    assert read_ods(ods(table, styles))[0][1] is True


@pytest.mark.parametrize("data", [
    b"not a zip",
    ods("", prolog='<!DOCTYPE x [<!ENTITY a "a">]>'),
    ods('<table:table table:name="S"><table:table-row table:number-rows-repeated="999999">'
        f'{cell("a")}</table:table-row></table:table>'),
])
def test_unreadable_is_an_error(data):
    with pytest.raises(ValueError):
        read_ods(data)
