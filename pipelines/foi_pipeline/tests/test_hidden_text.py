"""Text under a dark box is removed from a PDF before any extractor reads it."""
import io
import json

import pdfplumber
import pymupdf
import pytest

from steps.transform_disclosure_files.hidden_text import remove_hidden_text

BLACK, WHITE, NAVY = (0, 0, 0), (1, 1, 1), (0.05, 0.05, 0.3)


def make_pdf(draw) -> bytes:
    doc = pymupdf.open()
    draw(doc.new_page(width=400, height=300))
    return doc.tobytes()


def text_of(data: bytes) -> str:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return " ".join((p.extract_text() or "") for p in pdf.pages)


def cover(page, word: str, **kwargs):
    for rect in page.search_for(word):
        page.draw_rect(rect + (-1, -1, 1, 1), **{"color": None, "fill": BLACK, **kwargs})


def test_a_file_without_hidden_text_is_returned_unchanged():
    data = make_pdf(lambda p: p.insert_text((50, 50), "alpha bravo"))
    assert remove_hidden_text(data) == (data, [])


def test_text_under_a_later_black_box_is_removed_and_neighbours_stay():
    def draw(page):
        page.insert_text((50, 50), "alpha SECRET bravo")
        page.insert_text((50, 62), "line below")
        page.draw_line((40, 70), (300, 70))
        cover(page, "SECRET")

    clean, pages = remove_hidden_text(make_pdf(draw))
    assert pages == [1]
    assert text_of(clean).split() == ["alpha", "bravo", "line", "below"]
    assert b"SECRET" not in clean
    with pymupdf.open(stream=clean, filetype="pdf") as doc:
        assert len(doc[0].get_drawings()) == 2  # the line and the box survive


def test_dark_text_on_an_earlier_black_box_is_removed():
    def draw(page):
        page.draw_rect((45, 38, 200, 55), color=None, fill=BLACK)
        page.insert_text((50, 50), "SECRET")

    clean, pages = remove_hidden_text(make_pdf(draw))
    assert pages == [1] and "SECRET" not in text_of(clean)


def test_punctuation_alone_under_a_box_changes_nothing():
    def draw(page):
        page.insert_text((50, 50), "alpha . bravo")
        cover(page, ".")

    data = make_pdf(draw)
    assert remove_hidden_text(data) == (data, [])


@pytest.mark.parametrize("fill", [BLACK, NAVY])
def test_white_text_on_an_earlier_dark_header_stays(fill):
    def draw(page):
        page.draw_rect((45, 38, 200, 55), color=None, fill=fill)
        page.insert_text((50, 50), "Heading", color=WHITE)

    data = make_pdf(draw)
    assert remove_hidden_text(data) == (data, [])


@pytest.mark.parametrize("kwargs", [{"fill": (1, 1, 0)}, {"fill_opacity": 0.4}])
def test_a_light_or_see_through_box_hides_nothing(kwargs):
    def draw(page):
        page.insert_text((50, 50), "visible")
        cover(page, "visible", **kwargs)

    data = make_pdf(draw)
    assert remove_hidden_text(data) == (data, [])


def test_an_even_odd_frame_is_not_a_box():
    def draw(page):
        page.insert_text((50, 50), "inside")
        shape = page.new_shape()
        shape.draw_rect((20, 20, 300, 100))
        shape.draw_rect((22, 22, 298, 98))
        shape.finish(color=None, fill=BLACK, even_odd=True)
        shape.commit()

    data = make_pdf(draw)
    assert remove_hidden_text(data) == (data, [])


def test_text_under_a_black_highlight_annotation_is_removed():
    def draw(page):
        page.insert_text((50, 50), "alpha SECRET bravo")
        annot = page.add_highlight_annot(page.search_for("SECRET"))
        annot.set_colors(stroke=BLACK)
        annot.update()

    clean, pages = remove_hidden_text(make_pdf(draw))
    assert pages == [1] and text_of(clean).split() == ["alpha", "bravo"]


@pytest.mark.parametrize("rotation", [90, 270])
def test_rotated_pages(rotation):
    def draw(page):
        page.insert_text((50, 50), "alpha SECRET bravo")
        cover(page, "SECRET")
        page.set_rotation(rotation)

    clean, pages = remove_hidden_text(make_pdf(draw))
    assert pages == [1] and "SECRET" not in text_of(clean)


def test_the_step_publishes_no_hidden_text_and_logs_the_page(tmp_path):
    from steps.transform_disclosure_files.process import DisclosureFileCache, _process_single_file

    def draw(page):
        for y, row in enumerate([("Ref", "Date", "Description"), ("1", "01/02/2024", "from SECRET")]):
            for x, cell in enumerate(row):
                page.draw_rect((40 + x * 100, 40 + y * 30, 140 + x * 100, 70 + y * 30))
                page.insert_text((45 + x * 100, 60 + y * 30), cell)
        cover(page, "SECRET")

    url = "https://example.test/log.pdf"
    cache = DisclosureFileCache(tmp_path / "cache")
    cache._get_cache_path(url).write_bytes(make_pdf(draw))

    records, _ = _process_single_file(
        {"file_url": url, "file_type": "pdf", "public_body_id": 1}, cache, tmp_path)

    assert "from" in json.dumps(records[0]["rows"])
    assert "SECRET" not in json.dumps(records)
    errors = json.loads((tmp_path / "errors.json").read_text())
    hidden = [e for e in errors if e["error_type"] == "HiddenTextRemoved"]
    assert hidden[0]["context"] == {"file_url": url, "public_body_id": 1, "pages": [1]}
    assert "SECRET" not in json.dumps(errors)
