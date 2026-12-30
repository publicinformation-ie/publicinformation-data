"""A second copy of a page's text, typed too small to see, must not be read.

PDF "remediator" tools add one, and every cell then reads twice.
"""
import io

import pdfplumber
import pymupdf

from steps.transform_disclosure_files.candidates import extract_candidate
from steps.transform_disclosure_files.process import _extract_pdf, without_hidden_copy

COLS = [40, 140, 400, 550]
ROWS = [["FOI Ref", "Request", "Decision"],
        ["001-25", "Records about dog fines", "Granted"],
        ["002-25", "Records about road works", "Refused"]]


def make_pdf(hidden_rows):
    doc = pymupdf.open()
    page = doc.new_page()
    bottom = 100 + 40 * len(ROWS)
    for x in COLS:
        page.draw_line((x, 100), (x, bottom))
    for i in range(len(ROWS) + 1):
        page.draw_line((COLS[0], 100 + 40 * i), (COLS[-1], 100 + 40 * i))
    for i, row in enumerate(ROWS):
        for x, text in zip(COLS, row):
            page.insert_text((x + 4, 120 + 40 * i), text, fontsize=9)
    for i, row in enumerate(ROWS[:hidden_rows]):
        for x, text in zip(COLS, row):
            page.insert_text((x + 4, 130 + 40 * i), text, fontsize=0.01, render_mode=3)
    return doc.tobytes()


def test_the_hidden_copy_is_not_read(tmp_path):
    data = make_pdf(len(ROWS))
    assert _extract_pdf(data)[1] == ROWS
    candidate = extract_candidate("pdfplumber", data, file_url="u", ocr_cache_dir=tmp_path)
    assert candidate is not None and candidate.rows == ROWS


def test_a_little_tiny_text_is_left_alone():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "A long line of ordinary readable text", fontsize=9)
    page.insert_text((50, 70), "dot", fontsize=0.5)
    with pdfplumber.open(io.BytesIO(doc.tobytes())) as pdf:
        assert without_hidden_copy(pdf.pages[0]) is pdf.pages[0]


def test_a_page_of_only_tiny_text_is_left_alone():
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "nothing else", fontsize=0.5)
    with pdfplumber.open(io.BytesIO(doc.tobytes())) as pdf:
        assert without_hidden_copy(pdf.pages[0]) is pdf.pages[0]
