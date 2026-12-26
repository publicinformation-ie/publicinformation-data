"""Rows whose outer border was not drawn (first row after a page break)."""
import io

import pdfplumber
import pymupdf

from steps.transform_disclosure_files.candidates import extract_candidate
from steps.transform_disclosure_files.process import (
    _DEFAULT_PDF_TABLE_SETTINGS,
    _extract_pdf,
    settings_for_page,
)

COLS = [40, 140, 400, 550]
HEADER = ["FOI Ref", "Request", "Decision Made"]


def draw(page, top, rows, *, top_border=True, bottom_border=True, height=40):
    bottom = top + height * len(rows)
    for x in COLS:
        page.draw_line((x, top), (x, bottom))
    for i in range(len(rows) + 1):
        if (i == 0 and not top_border) or (i == len(rows) and not bottom_border):
            continue
        page.draw_line((COLS[0], top + i * height), (COLS[-1], top + i * height))
    for i, row in enumerate(rows):
        for x, text in zip(COLS, row):
            page.insert_text((x + 4, top + i * height + 20), text, fontsize=9)


def pdf(*pages):
    doc = pymupdf.open()
    for build in pages:
        build(doc.new_page())
    return doc.tobytes()


def first_page(page):
    draw(page, 80, [HEADER, ["FOI-1", "Roads", "Granted"], ["FOI-2", "Water", "Refused"]])


def refs(data):
    cand = extract_candidate("pdfplumber", data, file_url="u", ocr_cache_dir=None)
    return [row[0] for row in cand.rows]


def test_first_row_without_a_top_border_is_kept():
    data = pdf(first_page, lambda p: draw(
        p, 80, [["FOI-3", "Parks", "Granted"], ["FOI-4", "Libraries", "Granted"],
                ["FOI-5", "Housing", "Refused"]], top_border=False))
    assert refs(data) == ["FOI Ref", "FOI-1", "FOI-2", "FOI-3", "FOI-4", "FOI-5"]
    assert [r[0] for r in _extract_pdf(data)[1]] == refs(data)


def test_last_row_without_a_bottom_border_is_kept():
    data = pdf(lambda p: draw(
        p, 80, [HEADER, ["FOI-1", "Roads", "Granted"], ["FOI-2", "Water", "Refused"]],
        bottom_border=False))
    assert refs(data) == ["FOI Ref", "FOI-1", "FOI-2"]


def extra_lines(build):
    with pdfplumber.open(io.BytesIO(pdf(build))) as doc:
        settings = settings_for_page(doc.pages[0], _DEFAULT_PDF_TABLE_SETTINGS)
    return settings.get("explicit_horizontal_lines", [])


def test_a_closed_table_with_a_title_and_page_frame_is_left_alone():
    def build(page):
        page.draw_rect(pymupdf.Rect(20, 20, 575, 800))
        page.insert_text((60, 50), "FOI Disclosure Log 2024", fontsize=12)
        first_page(page)
    assert extra_lines(build) == []


def test_side_borders_past_the_table_with_no_text_add_no_row():
    def build(page):
        first_page(page)
        for x in COLS:
            page.draw_line((x, 200), (x, 240))
    assert extra_lines(build) == []


def test_row_with_a_column_the_table_lacks_is_not_guessed():
    def build(page):
        first_page(page)
        for x in [10, *COLS]:
            page.draw_line((x, 200), (x, 240))
        page.insert_text((150, 220), "FOI-3 roads", fontsize=9)
    assert extra_lines(build) == []
