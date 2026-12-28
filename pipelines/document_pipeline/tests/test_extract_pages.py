import json
from pathlib import Path

from steps.extract_pages.process import process

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "fixture.pdf"


def _upstream(tmp_path):
    return [{"doc_slug": "fixture-doc", "title": "Fixture Transport Strategy",
             "url": "https://example.org/fixture.pdf", "page_count": 4,
             "pdf_path": str(FIXTURE_PDF)}]


def test_process_writes_one_page_file_per_page(tmp_path, make_writer):
    writer = make_writer("extract_pages")
    process(_upstream(tmp_path), tmp_path, tmp_path, writer)
    writer.finalize()

    (record,) = json.loads((tmp_path / "output.json").read_text())["results"]
    assert len(record["pages"]) == 4
    for page in record["pages"]:
        assert (tmp_path / page["file"]).exists()


def test_page_files_carry_spans_with_font_and_size(tmp_path, make_writer):
    writer = make_writer("extract_pages")
    process(_upstream(tmp_path), tmp_path, tmp_path, writer)

    page = json.loads((tmp_path / "pages" / "fixture-doc" / "002.json").read_text())
    assert page["spans"], "expected text spans on page 2"
    span = page["spans"][0]
    assert set(span) >= {"text", "font", "size", "bbox", "block", "line", "span"}
    assert len(span["bbox"]) == 4


def test_coordinates_are_rounded_to_two_places(tmp_path, make_writer):
    writer = make_writer("extract_pages")
    process(_upstream(tmp_path), tmp_path, tmp_path, writer)

    page = json.loads((tmp_path / "pages" / "fixture-doc" / "002.json").read_text())
    for value in page["spans"][0]["bbox"]:
        assert round(value, 2) == value


def test_the_outline_is_recorded_when_present(tmp_path, make_writer):
    writer = make_writer("extract_pages")
    process(_upstream(tmp_path), tmp_path, tmp_path, writer)
    writer.finalize()

    (record,) = json.loads((tmp_path / "output.json").read_text())["results"]
    assert "outline" in record


def test_a_document_with_no_text_layer_is_skipped_with_an_error(tmp_path, make_writer, monkeypatch):
    monkeypatch.setattr("steps.extract_pages.process.extract_page",
                        lambda page, number: {"number": number, "width": 1.0,
                                              "height": 1.0, "rotation": 0,
                                              "spans": [], "drawings": [],
                                              "images": [], "tables": []})
    writer = make_writer("extract_pages")
    process(_upstream(tmp_path), tmp_path, tmp_path, writer)
    writer.finalize()

    assert json.loads((tmp_path / "output.json").read_text())["results"] == []
    (error,) = json.loads((tmp_path / "errors.json").read_text())
    assert error["error_type"] == "NoTextLayer"
    assert "scanned" in error["error_message"]


def test_one_malformed_document_does_not_prevent_the_others(tmp_path, make_writer):
    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.4\nnot really a pdf, just garbage bytes\n%%EOF")

    upstream = [
        {"doc_slug": "bad-doc", "title": "Corrupt Document",
         "url": "https://example.org/bad.pdf", "page_count": 1,
         "pdf_path": str(corrupt)},
        {"doc_slug": "fixture-doc", "title": "Fixture Transport Strategy",
         "url": "https://example.org/fixture.pdf", "page_count": 4,
         "pdf_path": str(FIXTURE_PDF)},
    ]
    writer = make_writer("extract_pages")
    process(upstream, tmp_path, tmp_path, writer)
    writer.finalize()

    results = json.loads((tmp_path / "output.json").read_text())["results"]
    assert [r["doc_slug"] for r in results] == ["fixture-doc"]
    assert len(results[0]["pages"]) == 4

    (error,) = json.loads((tmp_path / "errors.json").read_text())
    assert error["error_type"] == "PageExtractionFailed"
    assert error["context"]["doc_slug"] == "bad-doc"


LIGATURE_PDF = Path(__file__).parent / "fixtures" / "ligature_table.pdf"


def test_table_cell_text_survives_kerned_ligatures():
    import pymupdf
    from steps.extract_pages.process import extract_tables
    page = pymupdf.open(LIGATURE_PDF)[0]
    tables = extract_tables(page)
    cells = [cell for t in tables for row in t["text"] for cell in row]
    assert any(cell.startswith("700 battery-\n") for cell in cells)
    assert not any("batet" in cell for cell in cells)


def test_spans_on_the_ligature_page_are_unchanged():
    import pymupdf
    from steps.extract_pages.process import extract_spans
    page = pymupdf.open(LIGATURE_PDF)[0]
    assert any(s["text"].startswith("700 battery-") for s in extract_spans(page))


# --- rotated pages -------------------------------------------------------------

def _rotated_page():
    """A landscape page whose text was authored in the stored space and is
    displayed portrait by /Rotate 270 — the layout of climate-action-plan-
    2023-annex-of-actions' contents page, whose spans previously came out in
    the stored space while the record's width/height were the displayed rect,
    so downstream line grouping read the contents as a vertical band."""
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page(width=842, height=595)
    page.insert_text((72, 100), "Sideways contents", fontsize=12)
    page.draw_rect(pymupdf.Rect(50, 40, 150, 90))
    page.set_rotation(270)
    return doc[0]


def test_spans_on_a_rotated_page_are_extracted_in_displayed_coordinates():
    from steps.extract_pages.process import extract_page

    record = extract_page(_rotated_page(), 1)

    assert (round(record["width"]), round(record["height"])) == (595, 842)
    (span,) = record["spans"]
    # stored (72, 87.1, 172.04, 103.59) -> displayed x' = y, y' = 842 - x
    assert span["bbox"] == [87.1, 669.96, 103.59, 770.0]


def test_drawings_on_a_rotated_page_are_extracted_in_displayed_coordinates():
    from steps.extract_pages.process import extract_page

    record = extract_page(_rotated_page(), 1)

    (drawing,) = record["drawings"]
    # stored (50, 40, 150, 90) -> displayed x' 40..90, y' 692..792
    assert drawing["bbox"] == [40.0, 692.0, 90.0, 792.0]


def test_fully_transparent_images_are_skipped():
    import pymupdf
    from steps.extract_pages.process import extract_images

    doc = pymupdf.open()
    page = doc.new_page()
    # Supply explicit all-zero RGBA samples; the empty-pixmap constructor does
    # not guarantee zeroed memory on every platform.
    transparent = pymupdf.Pixmap(
        pymupdf.csRGB, 4, 4, b"\x00" * (4 * 4 * 4), True)
    assert not any(transparent.samples)
    page.insert_image(pymupdf.Rect(50, 50, 100, 100), pixmap=transparent)
    opaque = pymupdf.Pixmap(pymupdf.csRGB, 4, 4, b"\xff\x00\x00" * 16, False)
    page.insert_image(pymupdf.Rect(150, 50, 200, 100), pixmap=opaque)

    images = extract_images(page)

    assert len(images) == 1
    assert images[0]["bbox"] == [150.0, 50.0, 200.0, 100.0]
