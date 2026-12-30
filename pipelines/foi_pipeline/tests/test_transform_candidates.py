from pathlib import Path

import pytest

from steps.transform_disclosure_files import candidates as cand_mod
from steps.transform_disclosure_files.candidates import (
    CANDIDATE_NAMES,
    Candidate,
    extract_candidate,
)
from steps.transform_disclosure_files.process import _extract_pdf

FIXTURE = Path(__file__).parent / "fixtures" / "pdf" / "rte_2018_p1.pdf"
CAMELOT = {"camelot_lattice", "camelot_stream"}
GEOMETRIC = ["pdfplumber", "camelot_lattice", "pymupdf", "camelot_stream"]


@pytest.fixture(scope="module")
def pdf_bytes():
    return FIXTURE.read_bytes()


@pytest.mark.parametrize("name", GEOMETRIC)
def test_each_geometric_candidate_returns_rows_on_ruled_fixture(name, pdf_bytes, tmp_path):
    if name in CAMELOT:
        pytest.importorskip("cv2", reason="camelot needs opencv (absent in CI)")
    cand = extract_candidate(name, pdf_bytes, file_url="https://x/y.pdf", ocr_cache_dir=tmp_path)
    assert isinstance(cand, Candidate)
    assert cand.name == name
    assert len(cand.rows) > 5


def test_pdfplumber_candidate_matches_current_extract_pdf(pdf_bytes, tmp_path):
    _, rows, _, _, _, extractor, _ = _extract_pdf(pdf_bytes)
    assert extractor == "pdfplumber"
    cand = extract_candidate("pdfplumber", pdf_bytes, file_url="u", ocr_cache_dir=tmp_path)
    assert cand is not None
    assert cand.rows == rows


def test_mistral_cache_candidate_none_on_miss_no_client(pdf_bytes, tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("Mistral client constructed")

    monkeypatch.setattr("steps.transform_disclosure_files.mistral_ocr.Mistral", boom, raising=False)
    monkeypatch.setattr(cand_mod, "Mistral", boom, raising=False)
    assert extract_candidate(
        "mistral_cache", pdf_bytes, file_url="https://x/miss.pdf", ocr_cache_dir=tmp_path
    ) is None


def test_unknown_candidate_name_raises_value_error(pdf_bytes, tmp_path):
    with pytest.raises(ValueError):
        extract_candidate("nope", pdf_bytes, file_url="u", ocr_cache_dir=tmp_path)


def test_candidate_names_constant():
    assert CANDIDATE_NAMES == (
        "pdfplumber", "camelot_lattice", "pymupdf", "camelot_stream", "mistral_cache",
    )


def test_extractor_failure_propagates(pdf_bytes, tmp_path, monkeypatch):
    pytest.importorskip("cv2", reason="camelot needs opencv (absent in CI)")
    import camelot

    def boom(*a, **k):
        raise RuntimeError("camelot exploded")

    monkeypatch.setattr(camelot, "read_pdf", boom)
    for name in ("camelot_stream", "camelot_lattice"):
        with pytest.raises(RuntimeError):
            extract_candidate(name, pdf_bytes, file_url="u", ocr_cache_dir=tmp_path)


def test_mistral_cache_candidate_returns_rows_from_populated_cache(pdf_bytes, tmp_path, monkeypatch):
    import hashlib
    import json

    def boom(*a, **k):
        raise AssertionError("Mistral client constructed")

    monkeypatch.setattr(cand_mod, "Mistral", boom, raising=False)
    url = "https://x/hit.pdf"
    md = "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n"
    (tmp_path / f"{hashlib.sha256(url.encode()).hexdigest()}.json").write_text(json.dumps({"markdown": md}))
    cand = extract_candidate("mistral_cache", pdf_bytes, file_url=url, ocr_cache_dir=tmp_path)
    assert cand is not None and cand.name == "mistral_cache"
    assert [r for r in cand.rows if r[0] == "3"] == [["3", "4"]]


def test_mistral_cache_candidate_reports_one_page_and_no_multiple_tables(pdf_bytes, tmp_path):
    import hashlib
    import json

    from steps.transform_disclosure_files.mistral_ocr import _PAGE_BREAK_MARKER

    url = "https://x/multi.pdf"
    md = f"| A | B |\n|---|---|\n| 1 | 2 |\n{_PAGE_BREAK_MARKER}\n| A | B |\n|---|---|\n| 3 | 4 |\n"
    (tmp_path / f"{hashlib.sha256(url.encode()).hexdigest()}.json").write_text(json.dumps({"markdown": md}))
    cand = extract_candidate("mistral_cache", pdf_bytes, file_url=url, ocr_cache_dir=tmp_path)
    assert cand is not None
    assert cand.sheet_name == "page 1"
    assert cand.has_multiple is False


def test_camelot_lattice_does_not_group_first_letters_vertically(monkeypatch, pdf_bytes, tmp_path):
    """pdfminer's vertical grouping pulls each paragraph's first letter to the start
    of the cell ("I T S I am making... request ... his request")."""
    camelot = pytest.importorskip("camelot")
    seen = {}

    def read_pdf(path, **kwargs):
        seen.update(kwargs)
        return []

    monkeypatch.setattr(camelot, "read_pdf", read_pdf)
    extract_candidate("camelot_lattice", pdf_bytes, file_url="https://x/y.pdf", ocr_cache_dir=tmp_path)
    assert seen["layout_kwargs"] == {"detect_vertical": False}


def _unruled_pdf(pages):
    """A PDF with words at fixed positions and no ruling lines."""
    import pymupdf

    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        for y, cells in lines:
            for x, text in cells:
                page.insert_text((x, y), text, fontsize=8)
    return doc.tobytes()


def test_header_position_reads_columns_from_the_heading_positions():
    from steps.transform_disclosure_files.candidates import header_position

    headers = ["Case ID", "Requester Type", "Request", "Decision"]
    pdf = _unruled_pdf([
        [(80, [(40, "FOI log")]),
         (100, [(40, "Case ID"), (130, "Requester Type"), (240, "Request"), (450, "Decision")]),
         # The second cell starts left of its own heading and runs on from the first.
         (120, [(40, "24-0003 Other"), (240, "All records about"), (450, "Granted")]),
         (132, [(240, "the new bridge")]),
         (150, [(40, "23- 0150"), (130, "Journalist"), (240, "Diary"), (450, "Refused")])],
        # Later pages repeat no heading and have a page number at the foot.
        [(100, [(40, "24-0004"), (130, "Journalist"), (240, "Emails"), (450, "Granted")]),
         (820, [(300, "2")])],
    ])

    assert header_position(pdf, headers).rows == [
        headers,
        ["24-0003", "Other", "All records about the new bridge", "Granted"],
        ["23-0150", "Journalist", "Diary", "Refused"],
        ["24-0004", "Journalist", "Emails", "Granted"],
    ]


def test_header_position_finds_nothing_without_the_headings():
    from steps.transform_disclosure_files.candidates import header_position

    pdf = _unruled_pdf([[(100, [(40, "How to make a request")])]])

    assert header_position(pdf, ["Case ID", "Request", "Decision"]) is None


def test_header_position_handles_given_positions_wrapped_references_and_page_furniture():
    from steps.transform_disclosure_files.candidates import header_position

    headers = ["Case ID", "Requester Type", "Request", "Decision"]
    heading = [(70, "Case ID"), (120, "Requester Type"), (300, "Request"), (450, "Decision")]
    pdf = _unruled_pdf([
        [(100, heading),
         # The request column starts well left of its centred heading.
         (120, [(72, "23-"), (120, "Journalist"), (200, "Letters about"), (450, "Refused")]),
         (132, [(72, "0052"), (200, "excise duty")]),
         (700, [(280, "Page 1 of 2")])],
        # A title above the repeated heading belongs to no row.
        [(80, [(120, "FOI log, Quarter 2")]),
         (100, heading),
         (120, [(72, "23-0053"), (120, "Other"), (200, "Emails"), (450, "Granted")])],
    ])

    assert header_position(pdf, headers, [70, 120, 200, 450]).rows == [
        headers,
        ["23-0052", "Journalist", "Letters about excise duty", "Refused"],
        ["23-0053", "Other", "Emails", "Granted"],
    ]


def test_header_position_uses_row_rules_when_the_reference_is_centred():
    import pymupdf
    from steps.transform_disclosure_files.candidates import header_position

    headers = ["Case ID", "Requester Type", "Request", "Decision"]
    doc = pymupdf.open()
    page = doc.new_page()
    for y, x, text in [
        (100, 72, "Case ID"), (100, 130, "Requester Type"), (100, 260, "Request"), (100, 450, "Decision"),
        (120, 260, "First request"),
        (140, 260, "starts above"), (140, 72, "24-0001"),
        (160, 260, "its reference"), (160, 450, "Granted"),
        (180, 260, "Second request starts"),
        (200, 72, "24-0002"), (200, 260, "here too"), (200, 450, "Refused"),
        # The table goes on below the last rule drawn.
        (220, 72, "24-0003"), (220, 260, "Third request"), (220, 450, "Refused"),
    ]:
        page.insert_text((x, y), text, fontsize=8)
    for y in (108, 168, 208):
        page.draw_line((60, y), (520, y))

    assert header_position(doc.tobytes(), headers).rows == [
        headers,
        ["24-0001", "", "First request starts above its reference", "Granted"],
        ["24-0002", "", "Second request starts here too", "Refused"],
        ["24-0003", "", "Third request", "Refused"],
    ]


def test_references_with_a_spaced_year_start_a_row():
    """Crawford Art Gallery prints 'FOI 1001 - 2017' and 'FOI 1013 -2024'."""
    from steps.transform_disclosure_files.candidates import _ROW_START
    for text in ("FOI 1001 - 2017", "FOI 1013 -2024", "FOI 1005 – 2021"):
        assert _ROW_START.match(text).group(0) == text
    assert not _ROW_START.match("FOI 1001 requests")


def test_row_start_covers_references_that_open_with_the_body_acronym():
    from steps.transform_disclosure_files.candidates import _ROW_START
    assert _ROW_START.match("WDC/FOI/05/25").group(0) == "WDC/FOI/05/25"
    assert _ROW_START.match("DES-FOI-2026-0076").group(0) == "DES-FOI-2026-0076"
    assert _ROW_START.match("WDC/FOI/10/23.").group(0) == "WDC/FOI/10/23."
    assert not _ROW_START.match("WDC/FOI policy")


def test_pdfplumber_visible_skips_zero_size_text_and_a_quarter_label_column():
    import pymupdf
    from steps.transform_disclosure_files.candidates import extract_candidate

    doc = pymupdf.open()
    for xs, cells in (
        ((60, 100, 200, 420), [["", "No.", "Details"], ["Q1", "1-2025", "First request"]]),
        ((100, 200, 420), [["2-2025", "Second request"]]),
    ):
        page = doc.new_page()
        ys = [100 + 20 * i for i in range(len(cells) + 1)]
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]))
        for y in ys:
            page.draw_line((xs[0], y), (xs[-1], y))
        for y, row in zip(ys, cells):
            for x, value in zip(xs, row):
                if value:
                    page.insert_text((x + 3, y + 14), value, fontsize=8)
                    page.insert_text((x + 3, y + 14), "hidden", fontsize=0.01)

    cand = extract_candidate("pdfplumber_visible", doc.tobytes(), file_url="u", ocr_cache_dir="x")

    assert cand.rows == [["No.", "Details"], ["1-2025", "First request"],
                         ["2-2025", "Second request"]]


def test_drop_running_titles_removes_single_cell_rows_repeated_across_pages():
    from steps.transform_disclosure_files.candidates import drop_running_titles

    title = ["Quarter 3\nrequests", None, None]
    pages = [
        [["Ref", "Date", "Summary"], ["1", "d", "a"], ["", "", "more"]],
        [title, ["", None, None], ["", "", "more"], ["2", "d", "b"]],
        [title, ["2025", None, None], ["3", "d", "c"]],
        [title, ["4", "d", "d"]],
    ]

    assert drop_running_titles(pages) == [
        [["Ref", "Date", "Summary"], ["1", "d", "a"], ["", "", "more"]],
        [["", "", "more"], ["2", "d", "b"]],
        [["2025", None, None], ["3", "d", "c"]],
        [["4", "d", "d"]],
    ]


def test_header_position_drops_listed_page_titles():
    from steps.transform_disclosure_files.candidates import header_position

    headers = ["Case ID", "Requester Type", "Request", "Decision"]
    heading = [(70, "Case ID"), (120, "Requester Type"), (200, "Request"), (450, "Decision")]
    row = [(120, "Other"), (200, "Emails"), (450, "Granted")]
    pdf = _unruled_pdf([
        [(100, heading), (120, [(70, "24-0001"), *row])],
        [(60, [(200, "- Disclosure Log Report")]), (120, [(70, "24-0002"), *row])],
    ])

    assert header_position(pdf, headers, [70, 120, 200, 450],
                           titles=["- Disclosure Log Report"]).rows == [
        headers,
        ["24-0001", "Other", "Emails", "Granted"],
        ["24-0002", "Other", "Emails", "Granted"],
    ]
