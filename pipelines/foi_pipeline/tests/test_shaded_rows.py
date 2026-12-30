import io

import pytest
from reportlab.pdfgen import canvas

from steps.transform_disclosure_files.candidates import shaded_rows

HEADERS = ["Case ID", "Requestor Type", "Request", "FOI Decision"]
EDGES = [72, 116, 219, 674, 766]
PATTERN = r"\d\d-\d{3}"
WIDTH, HEIGHT = 842, 595


def _page(pdf, rows, heading=False):
    """rows: (top, bottom, shaded, [ref, type, [description lines], decision])."""
    pdf.setFont("Helvetica", 9)
    pdf.drawString(72, HEIGHT - 30, "Department FOI Disclosure Log")
    if heading:
        for x, text in zip(EDGES, HEADERS):
            pdf.drawString(x + 6, HEIGHT - 82, text)
    for top, bottom, shaded, cells in rows:
        ref, kind, lines, decision = cells
        for left, right in zip(EDGES, EDGES[1:]):
            if shaded:
                pdf.setFillGray(0.8)
                pdf.rect(left, HEIGHT - bottom, right - left, bottom - top, fill=1, stroke=0)
        for i, line in enumerate(lines):
            if shaded:  # each line has its own inset box, as Word draws them
                pdf.setFillGray(0.8)
                pdf.rect(EDGES[2] + 6, HEIGHT - top - 13 * (i + 1), 440, 13, fill=1, stroke=0)
        pdf.setFillGray(0)
        for x, text in zip(EDGES, (ref, kind, None, decision)):
            if text:
                pdf.drawString(x + 6, HEIGHT - top - 10, text)
        for i, line in enumerate(lines):
            pdf.drawString(EDGES[2] + 6, HEIGHT - top - 10 - 13 * i, line)
    pdf.drawString(400, 20, "Page 1 of 2")
    pdf.showPage()


def _pdf(*pages):
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(WIDTH, HEIGHT))
    for i, rows in enumerate(pages):
        _page(pdf, rows, heading=i == 0)
    pdf.save()
    return buf.getvalue()


FIRST = (90, 130, True, ["18-001", "Journalist", ["First line", "second line"], "Refused"])
WHITE = (130, 160, False, ["18-002", "Other", ["A white row"], "Granted"])
THIRD = (160, 190, True, ["18-003", "Other", ["Starts here"], "Granted"])


def test_rows_follow_cell_shading_and_run_over_the_page():
    rest = (72, 100, True, ["", "", ["and ends overleaf"], ""])
    rows = shaded_rows(_pdf([FIRST, WHITE, THIRD], [rest]), HEADERS, PATTERN).rows
    assert rows == [HEADERS,
                    ["18-001", "Journalist", "First line second line", "Refused"],
                    ["18-002", "Other", "A white row", "Granted"],
                    ["18-003", "Other", "Starts here and ends overleaf", "Granted"]]


@pytest.mark.parametrize("bad", [
    (130, 160, False, ["", "", ["text with no reference"], ""]),
    (130, 160, False, ["Note:", "", ["not a reference"], ""]),
])
def test_a_band_that_is_not_one_request_fails_the_file(bad):
    with pytest.raises(ValueError):
        shaded_rows(_pdf([FIRST, bad, THIRD]), HEADERS, PATTERN)


def test_two_references_between_borders_fail_the_file():
    both = (130, 160, False, ["18-002", "Other", ["One", "Two"], "Granted"])
    below = (143, 160, False, ["18-004", "", [], ""])
    with pytest.raises(ValueError):
        shaded_rows(_pdf([FIRST, both, below, THIRD]), HEADERS, PATTERN)
