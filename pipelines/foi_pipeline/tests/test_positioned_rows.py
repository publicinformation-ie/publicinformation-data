import io

import pytest
from reportlab.pdfgen import canvas

from steps.transform_disclosure_files.candidates import positioned_rows

HEADERS = ["ID", "Date Received", "Description", "Decision"]
POSITIONS = [54, 90, 200, 620]
SPEC = {"headers": HEADERS, "positions": POSITIONS, "reference": r"\d{4}", "rows": "rules"}
WIDTH, HEIGHT = 842, 595


def _text(pdf, x, top, text):
    pdf.drawString(x, HEIGHT - top - 8, text)


def _rule(pdf, top):
    pdf.line(50, HEIGHT - top, 800, HEIGHT - top)


def _pdf(*pages):
    """pages: lists of (top, x, text) and ("rule", top)."""
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(WIDTH, HEIGHT))
    for number, items in enumerate(pages, start=1):
        pdf.setFont("Helvetica", 7)
        _text(pdf, 300, 25, "Example Body Disclosure Log")
        for x, heading in zip(POSITIONS, HEADERS):
            _text(pdf, x, 55, heading)
        _rule(pdf, 52)
        _rule(pdf, 65)
        for item in items:
            if item[0] == "rule":
                _rule(pdf, item[1])
            else:
                _text(pdf, item[1], item[0], item[2])
        _text(pdf, 760, 560, f"{number} of {len(pages)}")
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def test_bottom_aligned_rows_are_the_text_between_two_rules():
    # "15/01/2025" runs into the next column's text; columns are cut by position
    data = _pdf([
        (70, 200, "First line of the first request"),
        (82, 54, "1001"), (82, 90, "15/01/2025"), (82, 200, "and its end"), (82, 620, "Granted"),
        ("rule", 93),
        (96, 54, "1002"), (96, 90, "16/01/2025"), (96, 200, "Second"), (96, 620, "Refused"),
        ("rule", 108),
    ])
    assert positioned_rows(data, SPEC).rows == [
        HEADERS,
        ["1001", "15/01/2025", "First line of the first request and its end", "Granted"],
        ["1002", "16/01/2025", "Second", "Refused"],
    ]


def test_a_request_that_starts_on_the_page_before_keeps_its_first_lines():
    data = _pdf(
        [(70, 54, "1001"), (70, 200, "One"), ("rule", 85), (90, 200, "Starts here"), ("rule", 110)],
        [(70, 54, "1002"), (70, 200, "and ends here"), ("rule", 85)],
    )
    assert positioned_rows(data, SPEC).rows[1:] == [
        ["1001", "", "One", ""],
        ["1002", "", "Starts here and ends here", ""],
    ]


def test_a_band_that_is_not_one_request_gives_no_rows():
    data = _pdf([
        (70, 54, "1001"), (70, 200, "One"), ("rule", 85),
        (90, 200, "No number"), ("rule", 100),
        (105, 54, "1002"), (105, 200, "Two"), ("rule", 120),
    ])
    with pytest.raises(ValueError, match="not one request"):
        positioned_rows(data, SPEC)


def test_references_start_rows_when_there_are_no_rules():
    spec = {**SPEC, "rows": "references"}
    data = _pdf(
        [(70, 54, "1001"), (70, 200, "One"), (82, 200, "wraps"), (100, 54, "1002"), (100, 200, "Two")],
        [(70, 200, "still two"), (90, 54, "1003"), (90, 200, "Three")],
    )
    assert [r[2] for r in positioned_rows(data, spec).rows[1:]] == [
        "One wraps", "Two still two", "Three"]


def test_text_left_of_the_first_column_gives_no_rows():
    data = _pdf([(70, 10, "stray"), (70, 54, "1001"), ("rule", 85)])
    with pytest.raises(ValueError, match="outside"):
        positioned_rows(data, SPEC)


def test_listed_glyphs_are_put_back_and_unlisted_ones_fail():
    data = _pdf([(70, 54, "1001"), (70, 200, "pa(cid:415)ents"), ("rule", 85)])
    assert positioned_rows(data, {**SPEC, "ligatures": {"415": "ti"}}).rows[1][2] == "patients"
    with pytest.raises(ValueError, match="glyph"):
        positioned_rows(data, {**SPEC, "ligatures": {"425": "tt"}})


CENTRED = {**SPEC, "positions": [54, 90, 200, 620], "reference": r"\d{4}", "rows": "centred",
           "reference_column": 1}


def test_centred_rows_are_the_lines_centred_on_each_reference():
    # No rule parts the two requests
    data = _pdf([
        (72, 200, "one a"), (80, 90, "1001"), (80, 200, "one b"), (88, 200, "one c"),
        (104, 200, "two a"), (112, 90, "1002"), (120, 200, "two b"),
    ])
    assert [r[2] for r in positioned_rows(data, CENTRED).rows[1:]] == [
        "one a one b one c", "two a two b"]


def test_centred_rows_that_no_split_fits_give_no_rows():
    data = _pdf([(72, 200, "one a"), (80, 90, "1001"), (88, 200, "one b"),
                 (96, 200, "lop"), (104, 200, "sided"), (140, 90, "1002")])
    with pytest.raises(ValueError, match="not one request"):
        positioned_rows(data, CENTRED)


def test_columns_can_be_read_from_each_pages_borders_within_listed_pages():
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(WIDTH, HEIGHT))
    pdf.drawString(100, 300, "Title page")
    pdf.showPage()
    for shift in (0, 30):  # the table sits elsewhere on each page
        edges = [x + shift for x in (50, 90, 200, 620, 700)]
        pdf.setFont("Helvetica", 7)
        for x, heading in zip(edges, HEADERS):
            _text(pdf, x + 4, 55, heading)
        for x in edges:
            pdf.line(x, HEIGHT - 52, x, HEIGHT - 100)
        for top in (52, 65, 100):
            pdf.line(edges[0], HEIGHT - top, edges[-1], HEIGHT - top)
        for x, value in zip(edges, ("1001" if not shift else "1002", "d", "words", "Granted")):
            _text(pdf, x + 4, 78, value)
        pdf.showPage()
    pdf.save()
    spec = {**SPEC, "positions": "borders", "pages": [2, 3]}
    assert positioned_rows(buf.getvalue(), spec).rows[1:] == [
        ["1001", "d", "words", "Granted"], ["1002", "d", "words", "Granted"]]


def test_lines_that_overlap_in_height_do_not_repeat_each_others_text():
    data = _pdf([(70, 54, "1001"), (70, 200, "left column"), (74, 620, "Granted"), ("rule", 90)])
    assert positioned_rows(data, SPEC).rows[1] == ["1001", "", "left column", "Granted"]


STARTS = {**CENTRED, "rows": "starts", "starts": {"1": [74, 106]}}


def test_rows_begin_at_the_listed_heights():
    data = _pdf([
        (72, 200, "one a"), (80, 90, "1001"), (88, 200, "one b"),
        (104, 90, "1002"), (112, 200, "two b"), (120, 200, "two c"),
    ])
    assert [r[2] for r in positioned_rows(data, STARTS).rows[1:]] == [
        "one a one b", "two b two c"]


def test_a_listed_height_with_no_line_gives_no_rows():
    data = _pdf([(72, 90, "1001"), (110, 90, "1002")])
    with pytest.raises(ValueError, match="no line starts"):
        positioned_rows(data, STARTS)


def test_a_space_drawn_on_top_of_a_letter_does_not_split_the_word():
    data = _pdf([(70, 54, "1001"), (70, 200, "Does"), (70, 200, " "), ("rule", 90)])
    assert positioned_rows(data, SPEC).rows[1][2] == "Does"
